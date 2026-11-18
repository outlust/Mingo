import hashlib
import http.client
import logging
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

from mingo.core.config import IS_WINDOWS, bundled_dir, data_dir

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# The engines work at low priority: when you use the PC your programs come first, so it never feels stuck.
LOW_PRIORITY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
logger = logging.getLogger(__name__)


class EngineUnavailable(Exception):
    pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_binary(name: str, subdir: str = "") -> Path | None:
    exe = name + (".exe" if IS_WINDOWS else "")
    for base in (bundled_dir() / "bin", data_dir() / "bin"):
        candidate = base / subdir / exe if subdir else base / exe
        if candidate.exists():
            return candidate
    found = shutil.which(name)
    return Path(found) if found else None


def stop_leftovers() -> None:
    """Engines left running by a Mingo that crashed or was closed from Task Manager hold 1-2 GB until reboot."""
    folders = [bundled_dir() / "bin", data_dir() / "bin"]
    for p in psutil.process_iter(["name", "exe"]):
        name, exe = (p.info["name"] or "").lower(), p.info["exe"]
        if name.removesuffix(".exe") in ("llama-server", "whisper-server") and exe                 and any(Path(exe).is_relative_to(f) for f in folders):  # only Mingo's own, never the user's
            try:
                p.terminate()
            except psutil.Error:
                pass


class Download:
    """Resumable download with progress, used for the AI and voice models."""

    def __init__(self, url: str, dest: Path, sha256: str = ""):
        self.url, self.dest, self.sha256 = url, dest, sha256
        self.state = {"active": False, "done": 0, "total": 0, "error": None}

    def start(self) -> None:
        if self.state["active"] or self.dest.exists():
            return
        self.state = {"active": True, "done": 0, "total": 0, "error": None}
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        self.dest.parent.mkdir(parents=True, exist_ok=True)
        part = self.dest.with_suffix(self.dest.suffix + ".part")
        try:
            for attempt in range(5):
                have = part.stat().st_size if part.exists() else 0
                req = urllib.request.Request(self.url, headers={"User-Agent": "Mingo/0.2"})
                if have:
                    req.add_header("Range", f"bytes={have}-")
                try:
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        if have and resp.status != 206:
                            have = 0
                        total = int(resp.headers.get("Content-Length", 0)) + have
                        self.state.update(total=total, done=have)
                        with open(part, "ab" if have else "wb") as f:
                            while chunk := resp.read(1 << 20):
                                f.write(chunk)
                                self.state["done"] += len(chunk)
                    if total and self.state["done"] < total:
                        raise ConnectionError("download ended early")  # retried, resuming where it stopped
                    break
                except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError):
                    if attempt == 4:
                        raise
                    time.sleep(2 ** (attempt + 1))
            if self.sha256:
                h = hashlib.sha256()
                with open(part, "rb") as f:
                    for block in iter(lambda: f.read(1 << 20), b""):
                        h.update(block)
                if h.hexdigest().lower() != self.sha256.lower():
                    part.unlink(missing_ok=True)
                    raise ValueError("Il file scaricato è danneggiato, riprova.")
            part.replace(self.dest)
        except Exception as exc:
            self.state["error"] = str(exc)
        finally:
            self.state["active"] = False


class ManagedServer:
    """A local engine (llama-server, whisper-server) started on demand on 127.0.0.1 and stopped when idle."""

    binary_name = ""
    binary_subdir = ""
    health_path = "/health"
    idle_shutdown = 600
    legacy_files: tuple[str, ...] = ()  # older models still used while the current one downloads

    def __init__(self, model: dict):
        self.model = model
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.last_used = 0.0
        self.ready = False
        self.loaded_model: Path | None = None
        self._lock = threading.Lock()
        self.download = Download(model["url"], self.model_path, model.get("sha256", ""))
        threading.Thread(target=self._idle_watch, daemon=True).start()

    @property
    def model_path(self) -> Path:
        return data_dir() / "models" / self.model["file"]

    def usable_model(self) -> Path | None:
        """The model to run now: the current one, or an older one while the current one downloads."""
        if self.model_path.exists():
            return self.model_path
        for name in self.legacy_files:
            old = self.model_path.with_name(name)
            if old.exists():
                return old
        return None

    def upgrade_pending(self) -> bool:
        return not self.model_path.exists() and self.usable_model() is not None

    def _drop_legacy(self) -> None:
        for name in self.legacy_files:
            if name == self.model_path.name:
                continue  # on a weaker PC the "old" model is still the one in use
            try:
                self.model_path.with_name(name).unlink(missing_ok=True)
            except OSError:
                logger.warning("cannot delete the old model %s", name)

    def binary(self) -> Path | None:
        return find_binary(self.binary_name, self.binary_subdir)

    def command(self, binary: Path) -> list[str]:
        raise NotImplementedError

    def status(self) -> dict:
        usable = self.usable_model()
        if usable is None:
            state = "download" if self.download.state["active"] else "missing"
        elif not self.binary():
            state = "no_engine"
        elif self.proc and self.proc.poll() is None:
            state = "running"
        else:
            state = "ready"
        return {"state": state, "model": self.model["name"], "size": self.model.get("size", ""),
                "download": dict(self.download.state),
                "upgrading": usable not in (None, self.model_path) and self.download.state["active"]}

    def ensure_running(self) -> None:
        with self._lock:
            self.last_used = time.time()
            wanted = self.usable_model()
            alive = self.proc is not None and self.proc.poll() is None
            if alive and self.ready and wanted is not None and wanted != self.loaded_model:
                logger.info("%s: the new model is ready, switching to %s", self.binary_name, wanted.name)
                self._terminate()
                alive = False
            if alive and self.ready:
                return
            if not alive:
                binary = self.binary()
                if wanted is None:
                    raise EngineUnavailable("missing")
                if not binary:
                    raise EngineUnavailable("no_engine")
                self.port = free_port()
                self.ready = False
                self.loaded_model = wanted
                out = open(data_dir() / f"{self.binary_name}.log", "ab")
                self.proc = subprocess.Popen(
                    self.command(binary), stdout=out, stderr=out, cwd=str(binary.parent), creationflags=NO_WINDOW | LOW_PRIORITY,
                )
                logger.info("%s starting on port %s", self.binary_name, self.port)
            proc, port = self.proc, self.port
        started = time.time()
        while time.time() - started < 180:
            if proc.poll() is not None:
                logger.error("%s exited with code %s while starting", self.binary_name, proc.returncode)
                raise EngineUnavailable("crashed")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{self.health_path}", timeout=2) as r:
                    if r.status == 200:
                        with self._lock:
                            self.ready = True
                            self.last_used = time.time()
                            if self.loaded_model == self.model_path:
                                self._drop_legacy()
                        logger.info("%s ready in %.1fs", self.binary_name, time.time() - started)
                        return
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                pass
            time.sleep(0.4)
        raise EngineUnavailable("timeout")

    def stop(self) -> None:
        with self._lock:
            self._terminate()

    def _terminate(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None
        self.ready = False

    def idle_expired(self) -> bool:
        """Only an engine that finished starting can be idle: never stop one that is still loading."""
        return (self.proc is not None and self.ready
                and time.time() - self.last_used > self.idle_shutdown)

    def _idle_watch(self) -> None:
        while True:
            time.sleep(30)
            if self.idle_expired():
                logger.info("%s idle, stopping it to free memory", self.binary_name)
                self.stop()

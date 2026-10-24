import hashlib
import json
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

from mingo.config import IS_WINDOWS, Settings, bundled_dir, data_dir

IDLE_SHUTDOWN = 600


class LLMUnavailable(Exception):
    pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def server_binary() -> Path | None:
    name = "llama-server.exe" if IS_WINDOWS else "llama-server"
    for candidate in (bundled_dir() / "bin" / name, data_dir() / "bin" / name):
        if candidate.exists():
            return candidate
    found = shutil.which("llama-server")
    return Path(found) if found else None


class LocalLLM:
    """Runs llama.cpp's llama-server on demand, only on 127.0.0.1, and stops it when idle to free RAM."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self.last_used = 0.0
        self._lock = threading.Lock()
        self.download = {"active": False, "done": 0, "total": 0, "error": None}
        threading.Thread(target=self._idle_watch, daemon=True).start()

    @property
    def model_path(self) -> Path:
        return data_dir() / "models" / self.settings.model["file"]

    def status(self) -> dict:
        if self.download["active"]:
            state = "download"
        elif not self.model_path.exists():
            state = "missing"
        elif not server_binary():
            state = "no_engine"
        elif self.proc and self.proc.poll() is None:
            state = "running"
        else:
            state = "ready"
        return {"state": state, "model": self.settings.model["name"], "download": dict(self.download)}

    def start_download(self) -> None:
        if self.download["active"] or self.model_path.exists():
            return
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self) -> None:
        url = self.settings.model["url"]
        expected = self.settings.model.get("sha256", "")
        dest = self.model_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + ".part")
        self.download = {"active": True, "done": 0, "total": 0, "error": None}
        try:
            for attempt in range(5):
                have = part.stat().st_size if part.exists() else 0
                req = urllib.request.Request(url, headers={"User-Agent": "Mingo/0.1"})
                if have:
                    req.add_header("Range", f"bytes={have}-")
                try:
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        if have and resp.status != 206:
                            have = 0
                        total = int(resp.headers.get("Content-Length", 0)) + have
                        self.download.update(total=total, done=have)
                        with open(part, "ab" if have else "wb") as f:
                            while chunk := resp.read(1 << 20):
                                f.write(chunk)
                                self.download["done"] += len(chunk)
                    break
                except (urllib.error.URLError, TimeoutError, ConnectionError):
                    if attempt == 4:
                        raise
                    time.sleep(2 ** (attempt + 1))
            if expected:
                h = hashlib.sha256()
                with open(part, "rb") as f:
                    for block in iter(lambda: f.read(1 << 20), b""):
                        h.update(block)
                if h.hexdigest().lower() != expected.lower():
                    part.unlink(missing_ok=True)
                    raise ValueError("Il file scaricato è danneggiato, riprova.")
            part.replace(dest)
        except Exception as exc:
            self.download["error"] = str(exc)
        finally:
            self.download["active"] = False

    def _threads(self) -> int:
        if self.settings.llm_threads:
            return self.settings.llm_threads
        physical = psutil.cpu_count(logical=False) or 2
        return max(1, min(physical, 8))

    def ensure_running(self) -> None:
        with self._lock:
            if self.proc and self.proc.poll() is None:
                return
            binary = server_binary()
            if not self.model_path.exists():
                raise LLMUnavailable("missing")
            if not binary:
                raise LLMUnavailable("no_engine")
            self.port = _free_port()
            cmd = [
                str(binary), "-m", str(self.model_path), "--host", "127.0.0.1", "--port", str(self.port),
                "-c", str(self.settings.llm_context), "-t", str(self._threads()), "--jinja",
                "-ctk", "q8_0", "-ctv", "q8_0", "-np", "1",
            ]
            log = open(data_dir() / "llm.log", "ab")
            self.proc = subprocess.Popen(
                cmd, stdout=log, stderr=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        deadline = time.time() + 120
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise LLMUnavailable("crashed")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                pass
            time.sleep(0.5)
        raise LLMUnavailable("timeout")

    def stop(self) -> None:
        with self._lock:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = None

    def _idle_watch(self) -> None:
        while True:
            time.sleep(30)
            if self.proc and time.time() - self.last_used > IDLE_SHUTDOWN:
                self.stop()

    def chat(self, system: str, user: str, max_tokens: int = 800, temperature: float = 0.2,
             schema: dict | None = None) -> str:
        self.ensure_running()
        self.last_used = time.time()
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema:
            body["response_format"] = {"type": "json_object", "schema": schema}
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read())
        self.last_used = time.time()
        text = data["choices"][0]["message"]["content"] or ""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def unavailable_message(reason: str) -> str:
    return {
        "missing": "Per questa funzione mi serve il mio «cervello» (il modello IA, circa 1 GB). Si scarica una volta sola e poi funziona senza internet.",
        "no_engine": "Manca il motore IA nell'installazione. Reinstalla Mingo dall'installer ufficiale.",
        "crashed": "Il motore IA si è fermato. Forse il PC ha poca memoria libera: chiudi qualche programma e riprova.",
        "timeout": "Il motore IA ci mette troppo ad avviarsi. Riprova tra poco.",
    }.get(reason, "Il motore IA non è disponibile in questo momento.")

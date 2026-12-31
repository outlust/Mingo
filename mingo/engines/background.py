import json
import logging
import threading
import time
from pathlib import Path

import psutil

from mingo import packages
from mingo.core.config import data_dir

log = logging.getLogger(__name__)

HOUR = 3600
DAY = 24 * HOUR

# the jobs are the packages' JOBS (index_refresh, tidy_downloads, duplicate_scan: files; drive_bridge: phone;
# health_watch: pc); they tell through core.notify


class News:
    """What Mingo did or noticed on its own, shown when the quick bar opens."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "news.json"
        self._lock = threading.Lock()
        try:
            self.items: list[dict] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def add(self, icon: str, text: str, buttons: list[dict] | None = None, key: str | None = None,
            private: bool = False) -> float:
        """The item's ts, to take it away (dismiss). private: never written on the disk (what was heard in the room)."""
        with self._lock:
            if key:
                self.items = [i for i in self.items if i.get("key") != key]
            ts = max(time.time(), self.items[0]["ts"] + 0.01 if self.items else 0)  # dismiss() tells them by it
            self.items.insert(0, {"ts": ts, "icon": icon, "text": text, "buttons": buttons or [], "key": key}
                              | ({"private": True} if private else {}))
            self.items = self.items[:15]
            self._save()
        return ts

    def recent(self, limit: int = 4) -> list[dict]:
        week_ago = time.time() - 7 * DAY
        with self._lock:
            return [i for i in self.items if i["ts"] > week_ago][:limit]

    def drop_action(self, action_id: int) -> None:
        def refers(item):
            return any(b.get("action") == "undo" and b.get("args", {}).get("id") == action_id for b in item.get("buttons", []))

        with self._lock:
            self.items = [i for i in self.items if not refers(i)]
            self._save()

    def dismiss(self, ts: float) -> None:
        with self._lock:
            self.items = [i for i in self.items if abs(i["ts"] - ts) > 0.001]
            self._save()

    def _save(self) -> None:
        try:
            kept = [i for i in self.items if not i.get("private")]
            self.path.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def pc_is_busy() -> bool:
    if time.time() - psutil.boot_time() < 600:
        return True  # Windows is still starting: on an old disk the CPU looks idle while the disk is full
    battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if battery and not battery.power_plugged and battery.percent < 30:
        return True
    return psutil.cpu_percent(interval=1.0) > 50


class Background:
    def __init__(self, assistant, start_delay: float = 120):
        self.assistant = assistant
        self.start_delay = start_delay
        self.state_path = data_dir() / "background.json"
        try:
            self.last_run: dict[str, float] = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.last_run = {}
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def jobs(self) -> dict:
        """The jobs of the packages that are on."""
        out = {}
        for p in packages.on(self.assistant):
            out.update(p.JOBS)
        return out

    def _loop(self) -> None:
        if self._stop.wait(self.start_delay):
            return
        while not self._stop.is_set():
            jobs = self.jobs()
            for name in self.due():
                if jobs[name]["heavy"] and pc_is_busy():
                    continue
                self.run(name)
            self._stop.wait(60)

    def due(self) -> list[str]:
        now = time.time()
        return [
            name for name, job in self.jobs().items()
            if (not job.get("setting") or self.assistant.settings.job(job["setting"]))
            and now - self.last_run.get(name, 0) >= job["every"]
        ]

    def run(self, name: str) -> None:
        started = time.time()
        try:
            job = packages.find(self.assistant, f"job_{name}")
            if job:  # None: its package was switched off
                job()
        except Exception:
            log.exception("background job %s failed", name)
        log.info("background job %s done in %.1fs", name, time.time() - started)
        self.last_run[name] = time.time()
        try:
            self.state_path.write_text(json.dumps(self.last_run), encoding="utf-8")
        except OSError:
            pass

    def throttled(self, key: str, every: float) -> bool:
        """True if `key` was already said less than `every` seconds ago (core.throttled, for the packages' jobs)."""
        stamp = self.last_run.get(f"notify:{key}", 0)
        if time.time() - stamp < every:
            return True
        self.last_run[f"notify:{key}"] = time.time()
        return False

import json
import logging
import threading
import time
from pathlib import Path

import psutil

from mingo.core.config import data_dir, user_folders
from mingo.tools import files, organize, system

log = logging.getLogger(__name__)

HOUR = 3600
DAY = 24 * HOUR

JOBS = {
    "index_refresh": {"every": 6 * HOUR, "heavy": True, "setting": None},
    "health_watch": {"every": 5 * 60, "heavy": False, "setting": "health_watch"},
    "tidy_downloads": {"every": DAY, "heavy": True, "setting": "tidy_downloads"},
    "duplicate_scan": {"every": 7 * DAY, "heavy": True, "setting": "duplicate_scan"},
    "drive_bridge": {"every": 60, "heavy": False, "setting": None},
}


class News:
    """What Mingo did or noticed on its own, shown when the quick bar opens."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "news.json"
        self._lock = threading.Lock()
        try:
            self.items: list[dict] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []

    def add(self, icon: str, text: str, buttons: list[dict] | None = None, key: str | None = None) -> None:
        with self._lock:
            if key:
                self.items = [i for i in self.items if i.get("key") != key]
            self.items.insert(0, {"ts": time.time(), "icon": icon, "text": text, "buttons": buttons or [], "key": key})
            self.items = self.items[:15]
            self._save()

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
            self.path.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def _pc_is_busy() -> bool:
    battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if battery and not battery.power_plugged and battery.percent < 30:
        return True
    return psutil.cpu_percent(interval=1.0) > 50


class Background:
    def __init__(self, assistant, notify, start_delay: float = 120):
        self.assistant = assistant
        self.notify = notify
        self.start_delay = start_delay
        self.state_path = data_dir() / "background.json"
        try:
            self.last_run: dict[str, float] = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.last_run = {}
        self._ram_high = 0
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        if self._stop.wait(self.start_delay):
            return
        while not self._stop.is_set():
            for name in self.due():
                if JOBS[name]["heavy"] and _pc_is_busy():
                    continue
                self.run(name)
            self._stop.wait(60)

    def due(self) -> list[str]:
        now = time.time()
        return [
            name for name, job in JOBS.items()
            if (not job["setting"] or self.assistant.settings.job(job["setting"]))
            and now - self.last_run.get(name, 0) >= job["every"]
        ]

    def run(self, name: str) -> None:
        started = time.time()
        try:
            getattr(self, f"job_{name}")()
        except Exception:
            log.exception("background job %s failed", name)
        log.info("background job %s done in %.1fs", name, time.time() - started)
        self.last_run[name] = time.time()
        try:
            self.state_path.write_text(json.dumps(self.last_run), encoding="utf-8")
        except OSError:
            pass

    def _throttled(self, key: str, every: float) -> bool:
        stamp = self.last_run.get(f"notify:{key}", 0)
        if time.time() - stamp < every:
            return True
        self.last_run[f"notify:{key}"] = time.time()
        return False

    # ---- jobs -----------------------------------------------------------------

    def job_drive_bridge(self) -> None:
        if not self.assistant.google.connected:
            return
        from mingo.cloud.google import NotConnected

        try:
            self.assistant.bridge.poll()
        except NotConnected:
            self.assistant.news.add("cloud", "Il collegamento con Google Drive è scaduto: ricollegalo dalle impostazioni.",
                                    [{"label": "Ricollega", "action": "google_connect", "args": {}, "style": "primary"}],
                                    key="drive_expired")

    def job_index_refresh(self) -> None:
        if self.assistant.index.is_stale(max_age=5 * HOUR):
            self.assistant.index.build()

    def job_tidy_downloads(self) -> None:
        folder = user_folders()["Download"]
        if not folder.exists():
            return
        days = self.assistant.settings.tidy_after_days
        plan = organize.plan_by_topic(folder, memory=self.assistant.memory, llm=self.assistant._llm_if_ready(),
                                      min_age_seconds=days * DAY, ai_budget=10, time_budget=60)
        roots = self.assistant.roots()
        items = [i for i in plan["items"] if files.is_allowed(Path(i["dest"]), roots)]
        if not items:
            return
        summary = f"Ho messo in ordine {len(items)} file vecchi di Download"
        action_id, moved = files.apply_plan(self.assistant.log, [folder], items, summary)
        if not moved:
            return
        self.assistant.reindex_moves(action_id)
        topics = ", ".join(r["label"] for r in organize.summarize({"items": items})[:4])
        self.assistant.news.add(
            "tidy", f"{summary} (più vecchi di {days} giorni), per argomento: {topics}.",
            [{"label": "Annulla", "action": "undo", "args": {"id": action_id}, "style": "ghost"},
             {"label": "Apri Download", "action": "open_location", "args": {"path": str(folder)}, "style": "ghost"}],
        )
        self.notify("Download in ordine", f"{summary}. Se vuoi, puoi annullare da Mingo.")

    def job_duplicate_scan(self) -> None:
        groups = files.find_duplicates(self.assistant.roots(), time_budget=120)
        copies = sum(len(g) - 1 for g in groups)
        wasted = sum(g[0]["bytes"] * (len(g) - 1) for g in groups)
        if copies < 3 and wasted < 50 * 1024**2:
            return
        text = f"Ho trovato {copies} copie di file identici: togliendole recuperi {files.human_size(wasted)}."
        self.assistant.news.add("copy", text, [{"label": "Vedi e sistema", "action": "chat", "args": {"text": "trova i file doppi"}, "style": "primary"}], key="duplicates")
        self.notify("File doppi", text)

    def job_health_watch(self) -> None:
        report = system.performance_report(include_temp=False)
        if report["disk_free_percent"] < 10 and not self._throttled("disk", DAY):
            text = f"Il disco è quasi pieno: restano {report['disk_free']}. Posso aiutarti a fare spazio."
            self.assistant.news.add("disk", text, [{"label": "Libera spazio", "action": "chat", "args": {"text": "libera spazio"}, "style": "primary"}], key="disk")
            self.notify("Disco quasi pieno", text)
        if report["ram_percent"] >= 90:
            self._ram_high += 1
        else:
            self._ram_high = 0
        if self._ram_high >= 2 and not self._throttled("ram", 2 * HOUR):
            top = system.heavy_processes(limit=1)
            who = f" {top[0]['label']} usa {top[0]['ram']}." if top else ""
            text = f"Il PC è in affanno: la memoria è piena al {report['ram_percent']}%.{who}"
            self.assistant.news.add("gauge", text, [{"label": "Vedi cosa pesa", "action": "chat", "args": {"text": "il pc è lento"}, "style": "primary"}], key="ram")
            self.notify("PC in affanno", text + " Apri Mingo per vedere cosa chiudere.")

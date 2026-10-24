import json
import logging
import os
import shutil
import sys
import time
import urllib.request
import webbrowser

import psutil

from mingo.assistant import Assistant
from mingo.config import data_dir
from mingo.server import MingoServer

INSTANCE_FILE = "instance.json"


def _existing_instance() -> str | None:
    path = data_dir() / INSTANCE_FILE
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        if not psutil.pid_exists(info["pid"]):
            return None
        with urllib.request.urlopen(f"http://127.0.0.1:{info['port']}/ui/style.css", timeout=1) as r:
            return info["url"] if r.status == 200 else None
    except (OSError, ValueError, KeyError):
        return None


def _write_instance(server: MingoServer) -> None:
    path = data_dir() / INSTANCE_FILE
    path.write_text(json.dumps({"pid": os.getpid(), "port": server.port, "url": server.url}), encoding="utf-8")
    if os.name != "nt":
        os.chmod(path, 0o600)


def _open_window(url: str, title: str = "Mingo") -> None:
    try:
        import webview
    except ImportError:
        webbrowser.open(url)
        while True:
            time.sleep(3600)
    webview.create_window(title, url, width=1120, height=780, min_size=(820, 600), background_color="#F6F4EF")
    webview.start()


def main() -> None:
    logging.basicConfig(
        filename=data_dir() / "mingo.log", level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    headless = "--server-only" in sys.argv

    existing = _existing_instance()
    if existing and not headless:
        _open_window(existing)
        return

    assistant = Assistant()
    assistant.start_background()
    first_run = not (data_dir() / "models").exists()
    if first_run and "--no-model" not in sys.argv:
        free = shutil.disk_usage(data_dir()).free
        if free > 5 * 1024**3:
            assistant.llm.start_download()

    server = MingoServer(assistant)
    server.start()
    _write_instance(server)
    logging.info("Mingo started on port %s", server.port)

    if headless:
        if sys.stdout:
            print(server.url, flush=True)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    else:
        _open_window(server.url)

    assistant.llm.stop()
    if assistant.guard:
        assistant.guard.stop()
    (data_dir() / INSTANCE_FILE).unlink(missing_ok=True)


if __name__ == "__main__":
    main()

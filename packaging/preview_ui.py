"""Preview the real Mingo UI on macOS, with isolated data and no background jobs/models.

Run from the repo: .venv/bin/python packaging/preview_ui.py
This is a development preview, not a macOS port of Windows integrations.
"""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="mingo-ui-preview-") as sandbox:
        root = Path(sandbox)
        home = root / "home"
        for folder in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
            (home / folder).mkdir(parents=True)
        os.environ["MINGO_HOME_OVERRIDE"] = str(home)
        os.environ["MINGO_DATA_DIR"] = str(root / "data")
        from mingo.core.assistant import Assistant
        from mingo.desktop.server import MingoServer
        assistant = Assistant()
        server = MingoServer(assistant, args.port)
        server.start()
        print("Anteprima UI — dati temporanei, nessun modello o lavoro automatico avviato.", flush=True)
        for title, url in (("Chat", server.url), ("Menu e personalizzazione", server.menu_url), ("Isola", server.island_url)):
            print(f"{title}: {url}", flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            server.stop()
            assistant.llm.stop()
            assistant.whisper.stop()


if __name__ == "__main__":
    main()

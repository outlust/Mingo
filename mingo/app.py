import json
import logging
import os
import shutil
import sys
import threading
import time
import urllib.request
import webbrowser

import psutil

from mingo import packages
from mingo.desktop import winsys
from mingo.core.assistant import Assistant
from mingo.engines.background import Background
from mingo.engines.engine import stop_leftovers
from mingo.core.config import HOTKEY_LABEL, data_dir
from mingo.desktop.server import MingoServer

INSTANCE_FILE = "instance.json"
log = logging.getLogger("mingo")


def _call_running_instance(payload: dict) -> bool:
    """If Mingo is already running, ask it to show the quick bar instead of starting twice."""
    path = data_dir() / INSTANCE_FILE
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        if not psutil.pid_exists(info["pid"]):
            return False
        req = urllib.request.Request(
            f"http://127.0.0.1:{info['port']}/api/bar", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "X-Mingo-Token": info["token"]},
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status == 200
    except (OSError, ValueError, KeyError):
        return False


def _write_instance(server: MingoServer) -> None:
    path = data_dir() / INSTANCE_FILE
    path.write_text(json.dumps({"pid": os.getpid(), "port": server.port, "token": server.token}), encoding="utf-8")
    if os.name != "nt":
        os.chmod(path, 0o600)


def _check_models(assistant: Assistant) -> None:
    """The models on disk, checked once each: a damaged one is downloaded again. A minute after the start, one at a
    time, not to slow Mingo down while it opens."""
    time.sleep(60)
    for download in (assistant.llm.download, assistant.whisper.download, *assistant.speaker.natural.downloads,
                     *assistant.speaker.natural.better.files.values(),
                     *assistant.ears.downloads):
        download.check()


def _maybe_download_models(assistant: Assistant) -> None:
    threading.Thread(target=_check_models, args=(assistant,), daemon=True).start()
    assistant.start_voice_upgrade()  # who used the old voice model gets the better one, in the background
    assistant.start_ears()  # and the microphone's new recogniser
    assistant.start_brain_upgrade()  # the same for the AI, on PCs strong enough for the big one
    assistant.start_natural_voice()  # replies read aloud with a natural Italian voice
    if (data_dir() / "models").exists() or assistant.settings.plan().tier == "leggero":
        return  # on a light PC the AI is downloaded only when asked (the «Scarica» button)
    if shutil.disk_usage(data_dir()).free > 5 * 1024**3:
        assistant.llm.download.start()


def main() -> None:
    logging.basicConfig(
        filename=data_dir() / "mingo.log", level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _install_crash_logging()
    args = set(sys.argv[1:])
    headless = "--server-only" in args
    background_start = "--background" in args

    if not headless and _call_running_instance({"op": "show"}):
        return
    if not headless:  # --server-only may run next to a desktop Mingo (tests, development): its engines stay
        stop_leftovers()

    assistant = Assistant()
    assistant.start_background()
    if not headless:
        assistant.recorder.warm()  # the first press of the microphone does not lose the first words
    if "--no-model" not in args:
        _maybe_download_models(assistant)

    server = MingoServer(assistant)
    server.start()
    _write_instance(server)
    log.info("Mingo started on port %s", server.port)

    try:
        if headless:
            _run_headless(server)
        else:
            _run_desktop(assistant, server, show_at_start=not background_start)
    finally:
        assistant.llm.stop()
        assistant.whisper.stop()
        for p in packages.on(assistant):  # the guards (Download watch, ClickFix)
            if hasattr(p, "stop"):
                p.stop(assistant)
        (data_dir() / INSTANCE_FILE).unlink(missing_ok=True)
    if not headless:
        # all of Mingo is closed: Python's exit would unload the .NET of the windows (pythonnet), which waits 40 s for
        # its finalizers (seen on the real PC: 44 s, the process still there). Not on an error: the crash log needs it
        logging.shutdown()
        os._exit(0)


def _run_headless(server: MingoServer) -> None:
    if sys.stdout:
        print(server.url, flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


def _ensure_webview2() -> bool:
    if winsys.webview2_installed():
        return True
    winsys.message_box("Sto preparando un componente di Windows che mi serve (WebView2).\nCi vuole circa un minuto, poi ti avviso.")
    if winsys.install_webview2():
        return True
    winsys.message_box(
        "Non sono riuscito a installare WebView2, un componente di Microsoft che mi serve per mostrarmi.\n"
        "Controlla la connessione a internet e riapri Mingo.", wait=True)
    return False


def _install_crash_logging() -> None:
    def thread_hook(args):
        log.error("uncaught error in thread %s", args.thread.name if args.thread else "?",
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    threading.excepthook = thread_hook
    sys.excepthook = lambda t, v, tb: log.critical("uncaught error", exc_info=(t, v, tb))


def _run_desktop(assistant: Assistant, server: MingoServer, show_at_start: bool) -> None:
    if sys.platform == "darwin":
        from mingo.desktop.macos_shell import run
        run(assistant, server, show_at_start)
        return
    try:
        import webview
    except ImportError:
        webbrowser.open(server.url)
        _run_headless(server)
        return
    if not _ensure_webview2():
        return

    from mingo.desktop.shell import Bar, Island, Menu
    from mingo.desktop.tray import Tray

    bar = Bar(server.url)
    server.shell = bar
    try:
        menu = Menu(server.menu_url)
        server.menu = menu
    except Exception:
        log.exception("custom tray menu unavailable, using the Windows menu")
        menu = None
    island = None
    try:  # drawn by Mingo itself with real transparency: an oval on every PC (mingo/desktop/island_native.py)
        from mingo.desktop.island_native import NativeIsland

        island = NativeIsland(bar, assistant.settings, view=assistant.visual_view, on_op=server.island_op)
    except Exception:
        log.exception("native island unavailable: the web one instead")
    if island is None:
        try:
            island = Island(server.island_url, bar, assistant.settings)
        except Exception:
            log.exception("island unavailable: Mingo stays in the tray")
    server.island = island
    glow = None
    try:
        from mingo.desktop.screen_glow import attach

        glow = attach(bar, assistant.settings)  # after the island: preserve its visibility listener
    except Exception:
        log.exception("screen glow unavailable")
    background = Background(assistant)
    assistant.throttled = background.throttled  # the packages' jobs say a thing once in a while (pc: health_watch)

    def quit_app():
        background.stop()
        if tray:
            tray.stop()
        if menu:
            menu.destroy()
        if glow:
            glow.destroy()
        if island:
            island.destroy()
        bar.destroy()

    # Mingo lives in the island: no icon next to the clock (only as a fallback if the island cannot be made)
    tray = None if island else Tray(assistant, bar, on_quit=quit_app, menu=menu)
    server.on_quit = quit_app
    if tray:
        assistant.notify = tray.notify
        tray.start()
        assistant.on_dictation = tray.set_recording
    else:
        def island_notify(title: str, text: str) -> None:
            assistant.island_say(f"{title}: {text}" if text else title, seconds=12)
        assistant.notify = island_notify
    background.start()
    assistant.foreground.start()
    keys = winsys.start_hotkeys({
        "M": bar.toggle,  # the chat
        "D": lambda: assistant.act("dictation_toggle", {}),  # dictation into the program in front
        "C": lambda: assistant.act("correct_selection", {}),  # correct the selected text
        # during a live transcription: mark what is being said, take the slide on screen
        "I": lambda: assistant.act("live_mark", {"kind": "important", "from_key": True}),
        "N": lambda: assistant.act("live_mark", {"kind": "unclear", "from_key": True}),
        "F": lambda: assistant.act("live_picture", {"from_key": True}),
    })
    hotkey_ok = keys.get("M", False)
    log.info("desktop ready: %s, hotkeys %s, show at start %s", "island" if island else "tray", keys, show_at_start)

    def on_ready():
        if island:
            island.start()  # Mingo starts small, in the island: the chat opens from it
        elif show_at_start:
            bar.show()
        settings = assistant.settings
        if not settings.welcomed:
            if tray:
                how = f"cliccami per il menu, premi {HOTKEY_LABEL} per la chat" if hotkey_ok else "cliccami per il menu"
                tray.notify("Ciao, sono Mingo!", f"Mi trovi qui, vicino all'orologio: {how}. Intanto lavoro io in silenzio.")
                threading.Timer(8, winsys.promote_tray_icon).start()
            else:
                assistant.island_say("Ciao, sono Mingo! Il microfono per parlarmi, la chat, il menu: sono qui in alto.",
                                     seconds=15)
            settings.welcomed = True
            settings.save()
        if island and not settings.tutorial_done:  # how it works, in four quick steps (once; then from the menu)
            threading.Timer(2.0, lambda: bar.show(tutorial=True)).start()

    try:
        webview.start(on_ready, private_mode=False, storage_path=str(data_dir() / "webview"))
    finally:
        if glow:
            glow.destroy()

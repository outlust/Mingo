"""The quick bar: a small frameless window at the top of the screen, hidden until Mingo is called."""
import json
import logging
import queue
import threading
import time

from mingo import winsys

log = logging.getLogger(__name__)

WIDTH = 640
MIN_HEIGHT = 150
MAX_HEIGHT = 620
TOP_MARGIN = 24


class Bar:
    """All window calls run on one worker thread, so the tray, the hotkey and the local server never wait on the GUI."""

    def __init__(self, url: str):
        import webview

        self.webview = webview
        self.visible = False
        self.quitting = False
        self.height = 420
        self.shown_at = 0.0
        self._prepared = False
        self._jobs: queue.Queue = queue.Queue()
        self.window = webview.create_window(
            "Mingo", url, width=WIDTH, height=self.height, frameless=True, easy_drag=False,
            on_top=True, hidden=True, resizable=False, text_select=True, background_color="#16171B",
        )
        self.window.events.closing += self._on_closing
        threading.Thread(target=self._worker, name="bar-worker", daemon=True).start()

    def _worker(self) -> None:
        while True:
            name, func = self._jobs.get()
            started = time.time()
            try:
                func()
            except Exception:
                log.exception("bar %s failed", name)
            took = time.time() - started
            if took > 2:
                log.warning("bar %s took %.1fs", name, took)

    def _do(self, name: str, func) -> None:
        if not self.quitting:
            self._jobs.put((name, func))

    def _on_closing(self):
        # Runs on the GUI thread: never block here, just ask the worker to hide.
        if self.quitting:
            return True
        self._do("hide", self._hide)
        return False

    def _hwnd(self) -> int:
        # The native form exists only once pywebview has created the window (startup race).
        if not self.window.events.shown.wait(20) or self.window.native is None:
            raise RuntimeError("bar window not created yet")
        return int(self.window.native.Handle.ToInt64())

    def _prepare(self) -> None:
        if self._prepared:
            return
        try:
            winsys.prepare_bar_window(self._hwnd())
            self._prepared = True
        except Exception:
            log.exception("cannot prepare the bar window")

    def _place(self) -> None:
        try:
            placed = winsys.place_top_center(self._hwnd(), TOP_MARGIN)
            if placed:
                log.info("bar placed at %s", placed)
        except Exception:
            log.exception("cannot place the bar")

    def _show(self, command: str | None, listen: bool) -> None:
        if not self.visible:
            self._prepare()
            self._place()
            self.window.show()
            self.visible = True
            self.shown_at = time.time()
        payload = json.dumps({"command": command, "listen": listen})
        self.window.run_js(f"window.mingo && window.mingo.onShow({payload});")

    def _hide(self) -> None:
        if self.visible:
            self.window.hide()
            self.visible = False

    def show(self, command: str | None = None, listen: bool = False) -> None:
        self._do("show", lambda: self._show(command, listen))

    def hide(self) -> None:
        self._do("hide", self._hide)

    def toggle(self) -> None:
        self._do("toggle", lambda: self._hide() if self.visible else self._show(None, False))

    def blur_hide(self) -> None:
        if time.time() - self.shown_at > 0.8:
            self.hide()

    def resize(self, height: int) -> None:
        height = max(MIN_HEIGHT, min(MAX_HEIGHT, int(height)))
        if abs(height - self.height) < 2:
            return
        self.height = height
        self._do("resize", lambda: self.window.resize(WIDTH, height))

    def destroy(self) -> None:
        self.quitting = True
        try:
            self.window.destroy()
        except Exception:
            log.exception("cannot destroy the bar")

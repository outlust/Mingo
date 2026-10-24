"""Mingo's two small windows: the chat bar (top centre) and the tray menu (next to the clock).

Both are frameless tool windows (no taskbar button), hidden until needed. Every window call runs on
one worker thread per window, so the tray icon, the hotkey and the local server never wait on the GUI.
"""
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
MENU_WIDTH = 300


class Panel:
    def __init__(self, title: str, url: str, width: int, height: int):
        import webview

        self.width = width
        self.height = height
        self.visible = False
        self.quitting = False
        self.shown_at = 0.0
        self._prepared = False
        self._jobs: queue.Queue = queue.Queue()
        self.window = webview.create_window(
            title, url, width=width, height=height, frameless=True, easy_drag=False,
            on_top=True, hidden=True, resizable=False, text_select=True, background_color="#16171B",
        )
        self.window.events.closing += self._on_closing
        threading.Thread(target=self._worker, name=f"{title}-worker", daemon=True).start()

    def _worker(self) -> None:
        while True:
            name, func = self._jobs.get()
            started = time.time()
            try:
                func()
            except Exception:
                log.exception("%s %s failed", self.window.title, name)
            took = time.time() - started
            if took > 2:
                log.warning("%s %s took %.1fs", self.window.title, name, took)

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
            raise RuntimeError("window not created yet")
        return int(self.window.native.Handle.ToInt64())

    def _prepare(self) -> None:
        if self._prepared:
            return
        try:
            winsys.prepare_bar_window(self._hwnd())
            self._prepared = True
        except Exception:
            log.exception("cannot prepare %s", self.window.title)

    def _place(self) -> None:
        raise NotImplementedError

    def _open(self) -> None:
        if not self.visible:
            self._prepare()
            try:
                self._place()
            except Exception:
                log.exception("cannot place %s", self.window.title)
            self.window.show()
            self.visible = True
            self.shown_at = time.time()

    def _hide(self) -> None:
        if self.visible:
            self.window.hide()
            self.visible = False

    def _js(self, payload: dict) -> None:
        self.window.run_js(f"window.mingo && window.mingo.onShow({json.dumps(payload)});")

    def hide(self) -> None:
        self._do("hide", self._hide)

    def blur_hide(self) -> None:
        if time.time() - self.shown_at > 0.8:
            self.hide()

    def resize(self, height: int) -> None:
        height = max(MIN_HEIGHT if isinstance(self, Bar) else 120, min(MAX_HEIGHT, int(height)))
        if abs(height - self.height) < 2:
            return
        self.height = height
        self._do("resize", lambda: self._resize(height))

    def _resize(self, height: int) -> None:
        self.window.resize(self.width, height)

    def destroy(self) -> None:
        self.quitting = True
        try:
            self.window.destroy()
        except Exception:
            log.exception("cannot destroy %s", self.window.title)


class Bar(Panel):
    def __init__(self, url: str):
        super().__init__("Mingo", url, WIDTH, 420)

    def _place(self) -> None:
        placed = winsys.place_top_center(self._hwnd(), TOP_MARGIN)
        if placed:
            log.info("bar placed at %s", placed)

    def _show(self, command: str | None, listen: bool, run: dict | None) -> None:
        self._open()
        self._js({"command": command, "listen": listen, "run": run})

    def show(self, command: str | None = None, listen: bool = False, run: dict | None = None) -> None:
        """run: an action picked in the tray menu, answered in the chat ({action, args, confirm})."""
        self._do("show", lambda: self._show(command, listen, run))

    def toggle(self) -> None:
        self._do("toggle", lambda: self._hide() if self.visible else self._show(None, False, None))


class Menu(Panel):
    """The dark menu on the tray icon (left or right click): Mingo is managed from here."""

    def __init__(self, url: str):
        super().__init__("Mingo menu", url, MENU_WIDTH, 440)
        self._anchor: tuple[int, int] | None = None

    def _place(self) -> None:
        self._anchor = winsys.cursor_position()
        winsys.place_near_point(self._hwnd(), *self._anchor)

    def _show(self) -> None:
        self._hide()
        self._open()
        self._js({})

    def show(self) -> None:
        self._do("show", self._show)

    def _resize(self, height: int) -> None:
        self.window.resize(self.width, height)
        if self.visible and self._anchor:
            winsys.place_near_point(self._hwnd(), *self._anchor)

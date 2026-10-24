"""The quick bar: a small frameless window at the top of the screen, hidden until Mingo is called."""
import json
import threading
import time

WIDTH = 700
MIN_HEIGHT = 76
MAX_HEIGHT = 640
TOP_MARGIN = 56


class Bar:
    def __init__(self, url: str):
        import webview

        self.webview = webview
        self.visible = False
        self.quitting = False
        self.height = 420
        self.shown_at = 0.0
        self._lock = threading.Lock()
        self.window = webview.create_window(
            "Mingo", url, width=WIDTH, height=self.height, frameless=True, easy_drag=False,
            on_top=True, hidden=True, resizable=False, text_select=True, background_color="#FBF8F3",
        )
        self.window.events.closing += self._on_closing

    def _on_closing(self):
        if self.quitting:
            return True
        self.hide()
        return False

    def _place(self) -> None:
        try:
            screen = self.webview.screens[0]
            x = screen.x + (screen.width - WIDTH) // 2
            self.window.move(x, screen.y + TOP_MARGIN)
        except Exception:
            pass

    def show(self, command: str | None = None, listen: bool = False) -> None:
        with self._lock:
            if not self.visible:
                self._place()
                self.window.show()
                self.visible = True
                self.shown_at = time.time()
            payload = json.dumps({"command": command, "listen": listen})
        self.window.evaluate_js(f"window.mingo && window.mingo.onShow({payload})")

    def hide(self) -> None:
        with self._lock:
            if self.visible:
                self.window.hide()
                self.visible = False

    def toggle(self) -> None:
        if self.visible:
            self.hide()
        else:
            self.show()

    def blur_hide(self) -> None:
        if time.time() - self.shown_at > 0.8:
            self.hide()

    def resize(self, height: int) -> None:
        height = max(MIN_HEIGHT, min(MAX_HEIGHT, int(height)))
        if abs(height - self.height) < 2:
            return
        self.height = height
        self.window.resize(WIDTH, height)

    def destroy(self) -> None:
        self.quitting = True
        self.window.destroy()

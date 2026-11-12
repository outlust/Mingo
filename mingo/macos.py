"""A normal, resizable Cocoa window for macOS 12 Monterey and later.

No Win32 handles, transparent Windows islands, or automatic blur-to-hide behaviour.
Cocoa's event loop must run on the main thread.
"""
import json
from mingo.config import data_dir
from mingo.background import Background


class MacWindow:
    def __init__(self, window):
        self.window = window

    def show(self, command=None, listen=False, run=None, tutorial=False):
        payload = json.dumps(dict(command=command, listen=listen, run=run, tutorial=tutorial))
        self.window.show()
        self.window.restore()
        self.window.run_js(
            "(() => { const opts = " + payload + ";"
            "if (location.pathname !== '/') {"
            "sessionStorage.setItem('mingo-pending', JSON.stringify(opts));"
            "location.href = '/?t=' + encodeURIComponent(new URLSearchParams(location.search).get('t') || '');"
            "} else if (window.mingo) window.mingo.onShow(opts); })();")

    def hide(self):
        self.window.minimize()

    def blur_hide(self):
        pass  # Switching apps must not make the Mac window disappear.

    def resize(self, height):
        pass  # The user controls a regular resizable window.


def run_desktop(assistant, server):
    import webview

    window = webview.create_window("Mingo", server.url, width=1140, height=780,
                                   min_size=(380, 480), background_color="#FFF8FA",
                                   text_select=True, resizable=True)
    server.shell = MacWindow(window)
    server.on_quit = window.destroy
    background = Background(assistant, notify=lambda title, message:
        assistant.events.push({"type": "doc_info", "text": title + ": " + message}))
    background.start()
    try:
        webview.start(gui="cocoa", private_mode=False, storage_path=str(data_dir() / "webview"))
    finally:
        background.stop()
        server.shell = None
        server.on_quit = None

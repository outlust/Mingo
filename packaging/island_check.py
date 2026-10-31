"""The island on a real Windows (run in CI): is it an oval with nothing around it, over a white page?

A white full-screen window goes behind; the real island page is shown by the real Island class; the screen is
captured and the pixels are read: the four corners of the island's rectangle must be the white behind it, the
middle must be the island's dark. Each way of cutting the window to an oval is tried in its own process, and
a picture of the island is printed as text (W white, # dark, . anything else) so it can be read from the log.
Also checks that the chat, hidden at start, stays hidden when its page resizes it.

Usage: python packaging/island_check.py            (all the ways, a summary at the end)
       python packaging/island_check.py <way>      (one way; exit code 0 if it is an oval)
"""
import ctypes
import http.server
import json
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")

WAYS = ["app", "transparent_only", "region_only", "win32_region", "transparent_win32"]
UI = os.path.join(ROOT, "mingo", "ui")


class Handler(http.server.BaseHTTPRequestHandler):
    wide = False

    def log_message(self, *args):
        pass

    def _send(self, body: bytes, kind: str):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/island":
            return self._send(open(os.path.join(UI, "island.html"), "rb").read(), "text/html; charset=utf-8")
        if path.startswith("/ui/"):
            name = os.path.join(UI, *path[4:].split("/"))
            kind = {".css": "text/css", ".js": "text/javascript", ".png": "image/png"}.get(os.path.splitext(name)[1],
                                                                                          "application/octet-stream")
            return self._send(open(name, "rb").read(), kind)
        if path == "/api/island":
            view = {"text": "Ciao, sono Mingo! Questa è una prova", "kind": "say"} if Handler.wide else {"text": ""}
            return self._send(json.dumps(view).encode(), "application/json")
        if path == "/api/gaze":
            return self._send(b'{"x": 0, "y": 0}', "application/json")
        if path == "/blank":
            return self._send(b"<html><body style='background:#16171B'></body></html>", "text/html")
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(length) or b"{}")
        if data.get("op") == "size" and SERVER_ISLAND:
            SERVER_ISLAND.set_wide(bool(data.get("wide")))
        self._send(b"{}", "application/json")


SERVER_ISLAND = None


def white_screen() -> subprocess.Popen:
    code = ("import tkinter as tk; r=tk.Tk(); r.configure(bg='white'); r.attributes('-fullscreen', True); "
            "r.after(60000, r.destroy); r.mainloop()")
    return subprocess.Popen([sys.executable, "-c", code])


def picture(img, rect) -> tuple[str, dict]:
    left, top, w, h = rect
    rows, cols = 10, 40
    lines = []
    for r in range(rows):
        y = top + int((r + 0.5) * h / rows)
        line = ""
        for c in range(cols):
            x = left + int((c + 0.5) * w / cols)
            p = img.getpixel((x, y))[:3]
            line += "W" if min(p) > 225 else "#" if max(p) < 60 else "."
        lines.append(line)
    def px(x, y):
        return img.getpixel((left + x, top + y))[:3]
    probes = {"top-left": px(1, 1), "top-right": px(w - 2, 1), "bottom-left": px(1, h - 2),
              "bottom-right": px(w - 2, h - 2), "middle": px(w // 2, h // 2)}
    return "\n".join(lines), probes


def is_oval(probes: dict) -> bool:
    corners_white = all(min(probes[k]) > 225 for k in ("top-left", "top-right", "bottom-left", "bottom-right"))
    return corners_white and max(probes["middle"]) < 90


def run_way(way: str) -> int:
    global SERVER_ISLAND
    import webview
    from PIL import ImageGrab

    from mingo import shell, winsys

    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    island_kwargs = {"transparent": way in ("app", "transparent_only", "transparent_win32")}

    class TestIsland(shell.Island):
        def __init__(self, url, bar):
            self.settings = None
            shell.Panel.__init__(self, "Mingo island", url, shell.ISLAND_WIDTH, shell.ISLAND_HEIGHT,
                                 min_size=(60, 20), background_color="#0B0B0E", **island_kwargs)
            self.bar = bar
            self.wide = False
            self.wanted = True
            bar.on_visible = lambda open_: None

        def _follow(self):  # the white test page fills the screen: the real island would step aside for it
            if not self.visible:
                self._open()

        def _shape(self):
            if way in ("app", "region_only"):
                return super()._shape()
            if way in ("win32_region", "transparent_win32"):
                winsys.pill_shape(self._hwnd())
            # transparent_only: no region at all

    bar = shell.Bar(base + "/blank")
    island = TestIsland(base + "/island", bar)
    SERVER_ISLAND = island
    result = {}

    def check():
        try:
            time.sleep(4)
            island.start()
            bar.resize(300)  # what the chat page does when it loads: it must stay hidden
            time.sleep(5)
            result["bar_hidden"] = not user32.IsWindowVisible(bar._hwnd())
            for wide in (False, True):
                Handler.wide = wide
                time.sleep(4)
                rect = winsys.window_rect(island._hwnd())
                img = ImageGrab.grab(all_screens=True)
                pic, probes = picture(img, rect)
                name = "wide" if wide else "small"
                img.crop((rect[0] - 10, rect[1] - 10, rect[0] + rect[2] + 10, rect[1] + rect[3] + 10)).save(
                    f"island-{way}-{name}.png")
                result[name] = is_oval(probes)
                print(f"\n[{way}] {name} {rect[2]}x{rect[3]}  oval={result[name]}  {probes}\n{pic}")
        except Exception as exc:
            import traceback
            traceback.print_exc()
            result["error"] = str(exc)
        finally:
            print(f"[{way}] chat hidden at start: {result.get('bar_hidden')}")
            sys.stdout.flush()
            os._exit(0 if result.get("small") and result.get("wide") and result.get("bar_hidden") else 1)

    webview.start(check, private_mode=True)
    return 1


def main() -> None:
    if len(sys.argv) > 1:
        sys.exit(run_way(sys.argv[1]))
    back = white_screen()
    time.sleep(3)
    summary = {}
    try:
        for way in WAYS:
            try:
                code = subprocess.run([sys.executable, __file__, way], timeout=120).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
            summary[way] = "OVALE" if code == 0 else f"NO ({code})"
    finally:
        back.kill()
    print("\n== risultato")
    for way, verdict in summary.items():
        print(f"{way:<20} {verdict}")
    sys.exit(0 if summary.get("app") == "OVALE" else 1)


if __name__ == "__main__":
    main()

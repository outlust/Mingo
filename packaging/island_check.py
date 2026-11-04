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
import ctypes.wintypes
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

WAYS = ["native"]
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
            "r.after(120000, r.destroy); r.mainloop()")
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
            line += "W" if min(p) > 250 else "#" if max(p) < 60 else "."
        lines.append(line)
    def px(x, y):
        return img.getpixel((left + x, top + y))[:3]
    probes = {"top-left": px(1, 1), "top-right": px(w - 2, 1), "bottom-left": px(1, h - 2),
              "bottom-right": px(w - 2, h - 2), "inside-top": px(w // 2, 2), "inside-left": px(2, h // 2),
              "behind": px(-8, h // 2)}  # what is on screen next to the island: the corners must show the same
    return "\n".join(lines), probes


def is_oval(probes: dict) -> bool:
    """The four corners show what is behind the island (the white page, or the desktop if the page is not up
    yet), the island's dark is inside."""
    behind = probes["behind"]
    if max(behind) < 40:  # behind as dark as the island: this picture proves nothing
        return False
    see_through = all(max(abs(a - b) for a, b in zip(probes[k], behind)) <= 12
                      for k in ("top-left", "top-right", "bottom-left", "bottom-right"))
    return see_through and max(probes["inside-top"]) < 90 and max(probes["inside-left"]) < 90


def run_way(way: str) -> int:
    """The native island (mingo/island_native.py), as the app makes it, over a white page."""
    from PIL import ImageGrab

    from mingo import island_native, winsys

    ctypes.windll.user32.SetProcessDPIAware()  # as Mingo (pywebview does it): the screen in real pixels
    winsys.fullscreen_in_front = lambda: False  # the white test page fills the screen: the island stays anyway
    user32 = ctypes.windll.user32
    back = white_screen()
    time.sleep(3)

    class Bar:
        visible = False
        on_visible = None

        def show(self, **kw):
            pass

    view = {"text": ""}
    ops = []
    island = island_native.NativeIsland(Bar(), None, view=lambda: dict(view), on_op=ops.append)
    result = {}

    def look(name):
        r = ctypes.wintypes.RECT()
        user32.GetWindowRect(island.hwnd, ctypes.byref(r))
        rect = (r.left, r.top, r.right - r.left, r.bottom - r.top)
        img = ImageGrab.grab(all_screens=True)
        pic, probes = picture(img, rect)
        img.crop((rect[0] - 10, rect[1] - 10, rect[0] + rect[2] + 10, rect[1] + rect[3] + 10)).save(
            f"island-{way}-{name}.png")
        result[name] = is_oval(probes)
        print(f"\n[{way}] {name} {rect[2]}x{rect[3]} scale {island._scale}  oval={result[name]}  {probes}\n{pic}")
        return rect

    def shown() -> bool:
        return bool(user32.IsWindowVisible(island.hwnd))

    try:
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        user32.SetCursorPos(sw // 2, sh // 2)  # the mouse far from the top
        island.start()
        time.sleep(2)
        result["hidden at start"] = not shown()
        print(f"[{way}] hidden at start: {result['hidden at start']}")
        user32.SetCursorPos(sw // 2, 0)  # to the top of the screen, in the middle: it zips open
        time.sleep(1.0)
        result["opens at the top"] = shown() and island.opened == 1.0
        print(f"[{way}] opens with the mouse at the top: {result['opens at the top']}")
        rect = look("small")
        view.update(text="Ciao, sono Mingo! Il microfono per parlarmi, la chat, il menu: sono qui in alto.", more=True)
        time.sleep(2)
        look("wide")
        view.update(text="", more=False)
        time.sleep(2)
        rect = look("small-again")
        # a real click on the chat button
        box = island_native.layout({"text": ""})["chat"]
        x = rect[0] + round((box[0] + box[2]) / 2 * island._scale)
        y = rect[1] + round((box[1] + box[3]) / 2 * island._scale)
        user32.SetCursorPos(x, y)
        time.sleep(0.5)
        user32.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.1)
        user32.mouse_event(0x0004, 0, 0, 0, 0)
        time.sleep(1.5)
        result["click"] = "chat" in ops
        print(f"[{way}] click on chat -> {ops}")
        user32.SetCursorPos(sw // 2, sh // 2)  # away: it lingers a moment, then zips closed
        time.sleep(0.3)
        lingers = shown()
        time.sleep(1.5)
        result["closes when the mouse goes away"] = lingers and not shown()
        print(f"[{way}] closes when the mouse goes away: {result['closes when the mouse goes away']}")
        view.update(text="Ho creato «spesa.txt» sul desktop.")
        time.sleep(1.2)
        result["opens to say something"] = shown()
        print(f"[{way}] opens by itself to say something: {result['opens to say something']}")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        result["error"] = str(exc)
    finally:
        back.kill()
        island.destroy()
    sys.stdout.flush()
    ok = all(result.get(k) for k in ("hidden at start", "opens at the top", "small", "wide", "small-again", "click",
                                     "closes when the mouse goes away", "opens to say something"))
    return 0 if ok else 1


def set_scaling(steps: int) -> None:
    """The display scaling of the user's PC (150% = 2 steps above 100%), without signing out (the setting
    Windows' own Settings app uses)."""
    spi = ctypes.windll.user32.SystemParametersInfoW
    print("scaling steps", steps, "->", spi(0x009F, steps, None, 1))  # SPI_SETLOGICALDPIOVERRIDE


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "scale":
        return set_scaling(int(sys.argv[2]))
    if len(sys.argv) > 1:
        sys.exit(run_way(sys.argv[1]))
    summary = {}
    for way in WAYS:
        try:
            code = subprocess.run([sys.executable, __file__, way], timeout=150).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
        summary[way] = "OVALE" if code == 0 else f"NO ({code})"
    print("\n== risultato")
    for way, verdict in summary.items():
        print(f"{way:<20} {verdict}")
    sys.exit(0 if summary.get("native") == "OVALE" else 1)


if __name__ == "__main__":
    main()

"""Exercise the packaged app's real Windows glow, outside pytest's mocked Windows APIs."""
import argparse
import ctypes
from ctypes import wintypes as w
import json
from pathlib import Path
import time
import urllib.request

from PIL import ImageChops, ImageGrab, ImageStat


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    info = json.loads(args.instance.read_text())
    u = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    u.EnumWindows.argtypes = [callback_type, w.LPARAM]
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    u.GetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    u.SendMessageW.restype = ctypes.c_ssize_t
    u.IsWindowVisible.argtypes = [w.HWND]
    u.GetForegroundWindow.restype = w.HWND
    u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))

    def windows():
        result = []

        @callback_type
        def visit(hwnd, _):
            pid = w.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == args.pid:
                title = ctypes.create_unicode_buffer(256)
                u.GetWindowTextW(hwnd, title, len(title))
                if title.value.startswith("Mingo screen glow "):
                    rect = w.RECT()
                    u.GetWindowRect(hwnd, ctypes.byref(rect))
                    result.append({"hwnd": hwnd, "name": title.value, "visible": bool(u.IsWindowVisible(hwnd)),
                                   "style": u.GetWindowLongPtrW(hwnd, -20),
                                   "rect": [rect.left, rect.top, rect.right, rect.bottom]})
            return True

        u.EnumWindows(visit, 0)
        return result

    def bar(op):
        request = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/bar",
            data=json.dumps({"op": op}).encode(), headers={"X-Mingo-Token": info["token"],
                                                        "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=5) as response:
            assert json.load(response)["shell"], "packaged chat not attached"

    def wait_visible(expected):
        deadline = time.monotonic()+10
        latest = []
        while time.monotonic() < deadline:
            latest = windows()
            if len(latest) == 4 and all(x["visible"] == expected for x in latest):
                return latest
            time.sleep(.1)
        raise AssertionError(f"glow visibility should be {expected}: {latest}")

    bar("show")
    edges = wait_visible(True)
    for edge in edges:
        # Layered, transparent to mouse, no activation, toolwindow, topmost.
        required = 0x80000 | 0x20 | 0x08000000 | 0x80 | 0x8
        assert edge["style"] & required == required, edge
        assert u.SendMessageW(edge["hwnd"], 0x0084, 0, 0) == -1, "glow intercepts hit testing"
    assert u.GetForegroundWindow() not in [edge["hwnd"] for edge in edges], "glow stole the keyboard"
    left = min(x["rect"][0] for x in edges)
    top = min(x["rect"][1] for x in edges)
    right = max(x["rect"][2] for x in edges)
    bottom = max(x["rect"][3] for x in edges)
    for edge in edges:
        l, t, r, b = edge["rect"]
        assert min(r-l, b-t) < min(right-left, bottom-top)*.15, "overlay is not a thin edge"
        assert not (l <= (left+right)//2 < r and t <= (top+bottom)//2 < b), "overlay covers center"

    # A real screen capture catches an alpha/rendering failure that visible HWNDs cannot catch.
    sample = (left+60, top+1, min(right-60, left+660), top+6)
    bar("hide")
    wait_visible(False)
    dark = ImageGrab.grab(bbox=sample, include_layered_windows=True, all_screens=True).convert("RGB")
    bar("show")
    wait_visible(True)
    time.sleep(.8)  # allow the specified 560 ms fade to finish
    lit = ImageGrab.grab(bbox=sample, include_layered_windows=True, all_screens=True).convert("RGB")
    difference = sum(ImageStat.Stat(ImageChops.difference(dark, lit)).mean)/3
    assert difference > 2, f"the screen edge did not change: {difference}"
    lit.save(args.output.with_suffix(".png"))
    # A rapid close/open must not let a stale fade hide the new open state.
    bar("hide")
    bar("show")
    wait_visible(True)
    time.sleep(.5)
    wait_visible(True)
    bar("hide")
    wait_visible(False)
    result = {"passed": True, "edges": edges, "pixel_difference": difference,
              "checks": ["visible native edges", "perimeter only", "click-through flags", "no focus theft",
                         "screen pixels change", "rapid reopen", "hide on island"]}
    args.output.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

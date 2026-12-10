"""The island drawn by Mingo itself, pixel by pixel, as a Windows layered window with real transparency.

Why not a web page: the page is drawn by WebView2, and on PCs whose graphics card composes it on its own Windows
does not cut it to an oval (seen on a Windows 11 PC at 150%: the corners stayed whatever was tried). A layered
window is a picture with transparency that Windows puts on screen as it is: outside the oval there is nothing,
on every PC, graphics card and display scaling. The same technique as widgets and game overlays.

Rendering (render, layout) is plain Pillow, tested on any system; the window is Win32 through ctypes, with its
own thread and message loop next to pywebview's.
"""
import ctypes
import logging
import math
import queue
import sys
import threading
import time
from pathlib import Path
from functools import lru_cache

from mingo.desktop.appearance import normalize, PALETTES, SKINS

from PIL import Image, ImageChops, ImageDraw, ImageFont

log = logging.getLogger(__name__)

UI = Path(__file__).parents[1] / "ui"
HEIGHT = 30
SMALL = 140
WIDE = 470
TOP = 6
SS = 4  # drawn 4 times bigger, then reduced: smooth edges

BG = (11, 11, 14, 255)
INK = (237, 237, 242, 255)
INK_2 = (163, 163, 173, 255)
ACCENT = (240, 111, 148, 255)
BAD = (248, 113, 113, 255)
OK = (74, 222, 128, 255)
WARN = (245, 184, 61, 255)
HOVER = (34, 35, 42, 255)
MORE_BG = (34, 35, 42, 255)
MORE_HOVER = (44, 45, 52, 255)
GAZE_STEPS = 5
SKIN_CHANGE_SECONDS = 0.8  # 0.2s to leave the old costume, 0.6s to reveal the next.

_FONTS: dict = {}
_SPRITE = None


def _font(size: float):
    """Segoe UI Semibold on Windows (as the page used), another sans font elsewhere."""
    key = round(size * 4)
    if key not in _FONTS:
        font = None
        for name in ("seguisb.ttf", "segoeuisb.ttf", "segoeui.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf",
                     "arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"):
            try:
                font = ImageFont.truetype(name, max(1, round(size)))
                break
            except OSError:
                continue
        _FONTS[key] = font or ImageFont.load_default(size=max(1, round(size)))
    return _FONTS[key]


def _sprite():
    global _SPRITE
    if _SPRITE is None:
        try:
            path = UI / "costumes" / "gaze.png"
            _SPRITE = Image.open(path if path.exists() else UI / "mingo-gaze.png").convert("RGBA")
        except OSError:
            _SPRITE = Image.new("RGBA", (GAZE_STEPS * 64, GAZE_STEPS * 64), (0, 0, 0, 0))
    return _SPRITE


@lru_cache(maxsize=192)
def _face(skin, col, row, color):
    """Cached artwork for the native renderer; palette changes never touch source assets."""
    if skin in SKINS:
        try:
            path = UI / "costumes" / (skin + ".webp")
            face = Image.open(path if path.exists() else UI / "skins" / (SKINS[skin] + "_mingo.webp")).convert("RGBA")
        except OSError:
            face = None
    else:
        face = None
    if face is None:
        sprite = _sprite()
        cell = sprite.width // GAZE_STEPS
        face = sprite.crop((col * cell, row * cell, (col + 1) * cell, (row + 1) * cell))
    face.thumbnail((192, 192), Image.Resampling.LANCZOS)
    return _tint(face, color)


def _tint(face, color):
    angle = math.radians(PALETTES.get(color, PALETTES["rose"])[2])
    if angle:
        c, t = math.cos(angle), math.sin(angle)
        # The CSS hue-rotate matrix, matching the WebView appearance.
        matrix = (.213+.787*c-.213*t, .715-.715*c-.715*t, .072-.072*c+.928*t, 0,
                  .213-.213*c+.143*t, .715+.285*c+.140*t, .072-.072*c-.283*t, 0,
                  .213-.213*c-.787*t, .715-.715*c+.715*t, .072+.928*c+.072*t, 0)
        tinted = face.convert("RGB").convert("RGB", matrix).convert("RGBA")
        tinted.putalpha(face.getchannel("A"))
        face = tinted
    return face


@lru_cache(maxsize=96)
def _costume_frame(role, index, color):
    from mingo.desktop import costume_frames
    face = costume_frames.frame(role, index)
    if face is not None:
        face.thumbnail((192, 192), Image.Resampling.LANCZOS)
        return _tint(face, color)


def mascot_frame(state: dict) -> Image.Image:
    """A gentle costume change, independent of the window's opening animation."""
    prefs = normalize(state.get("appearance"))
    col, row = state.get("gaze", (2, 2)) if prefs["animations"] else (2, 2)
    face = _face(state.get("skin", "idle"), col, row, prefs["color"])
    progress = state.get("skin_progress", 1.0)
    previous = state.get("skin_from")
    if not prefs["animations"] or previous is None or progress >= 1:
        return face
    change = state.get("costume_change")
    if change:
        from mingo.desktop import costume_frames
        role, index = costume_frames.pose(change, progress)
        tracked = _costume_frame(role, round(index), prefs["color"])
        if tracked is not None:
            # Preserve the exact visible frame across an interruption, including gaze.
            blend = min(1., progress * change["duration"] / .12)
            if blend == 0:
                return previous
            if blend < 1:
                return Image.blend(previous.resize(tracked.size, Image.Resampling.LANCZOS), tracked, blend)
            return tracked
    if progress < 0.25:
        face, opacity = previous, 1 - progress / 0.25
    else:
        opacity = (progress - 0.25) / 0.75
    opacity = max(0.0, min(1.0, opacity))
    opacity = opacity * opacity * (3 - 2 * opacity)
    if opacity == 1:
        return face
    frame = face.copy()
    frame.putalpha(frame.getchannel("A").point(lambda alpha: round(alpha * opacity)))
    return frame


def layout(state: dict) -> dict:
    """Where everything is, in logical pixels: {"size": (w, h), "logo": box, "talk": box, ...}. Boxes are
    (left, top, right, bottom)."""
    wide = bool(state.get("text"))
    w, h = (WIDE if wide else SMALL), HEIGHT
    boxes = {"size": (w, h)}
    right = w - 4
    for name in ("menu", "chat", "talk"):
        boxes[name] = (right - 30, 3, right, 27)
        right -= 32
    boxes["logo"] = (6, 3, 30, 27)
    if wide and state.get("more"):
        label_w = _text_width("Leggi tutto ›", 11.5)
        boxes["more"] = (right - 4 - (label_w + 18), 5, right - 4, 25)
        right = boxes["more"][0]
    boxes["text"] = (38, 0, max(38, right - 6), h)
    return boxes


def _text_width(text: str, size: float) -> float:
    font = _font(size * SS)
    return font.getlength(text) / SS


def _fit(text: str, size: float, room: float) -> str:
    """The text, cut with … so it fits in `room` logical pixels."""
    if _text_width(text, size) <= room:
        return text
    while text and _text_width(text + "…", size) > room:
        text = text[:-1]
    return text.rstrip() + "…" if text else ""


def _icon(draw: ImageDraw.ImageDraw, name: str, box: tuple, color: tuple, k: float) -> None:
    """The icons of icons.js (24 x 24 lines), drawn 15 px wide in the middle of the button."""
    left, top, right, bottom = box
    size = 15 * k
    ox = (left + right) * k / 2 - size / 2
    oy = (top + bottom) * k / 2 - size / 2
    u = size / 24
    width = max(1, round(1.9 * u))

    def p(x, y):
        return ox + x * u, oy + y * u

    if name == "mic":
        draw.rounded_rectangle((*p(9, 3), *p(15, 14)), radius=3 * u, outline=color, width=width)
        draw.arc((*p(5, 4), *p(19, 18)), start=0, end=180, fill=color, width=width)
        draw.line((*p(12, 18), *p(12, 21)), fill=color, width=width)
    elif name == "stop":
        draw.rounded_rectangle((*p(7, 7), *p(17, 17)), radius=2 * u, fill=color)
    elif name == "chat":
        draw.rounded_rectangle((*p(3, 5), *p(21, 17)), radius=2 * u, outline=color, width=width)
        draw.polygon((*p(6, 16), *p(10, 16.8), *p(5, 21)), fill=color)
    elif name == "menu":
        for y in (7, 12, 17):
            draw.line((*p(4, y), *p(20, y)), fill=color, width=width)


def render(state: dict, scale: float = 1.0) -> Image.Image:
    """The island as a picture with transparency, at the screen's scale (1.5 on a 150% display)."""
    prefs = normalize(state.get("appearance"))
    light = prefs["theme"] == "light"
    bg = (246, 247, 250, 255) if light else (18, 19, 24, 255)
    ink = (36, 38, 50, 255) if light else (245, 244, 250, 255)
    ink_2 = (83, 91, 108, 255) if light else (185, 189, 202, 255)
    hover_bg = (227, 230, 239, 255) if light else (41, 45, 56, 255)
    accent_hex = PALETTES[prefs["color"]][1]
    accent = tuple(int(accent_hex[i:i+2], 16) for i in (1, 3, 5)) + (255,)
    if light:
        color = {"rose": "A82D63", "violet": "7047B5", "blue": "2566A8", "mint": "267358", "amber": "8A580D", "coral": "AA4434"}[prefs["color"]]
        accent = tuple(int(color[i:i+2], 16) for i in (0, 2, 4)) + (255,)
    box = layout(state)
    w, h = box["size"]
    k = scale * SS
    img = Image.new("RGBA", (round(w * k), round(h * k)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=img.height / 2, fill=bg)
    hover, kind, pulse = state.get("hover"), state.get("kind", ""), state.get("pulse", 1.0)

    # Mingo, looking where the mouse is
    face = mascot_frame(state)
    size = {"small": 20, "medium": 24, "large": 28}[prefs["size"]]
    lx0, ly0, lx1, ly1 = box["logo"]
    x, y = round(((lx0 + lx1 - size) / 2) * k), round(((ly0 + ly1 - size) / 2) * k)
    face = face.resize((round(size * k), round(size * k)), Image.Resampling.LANCZOS)
    img.alpha_composite(face, (x, y))

    # the three buttons
    for name in ("talk", "chat", "menu"):
        bx = tuple(v * k for v in box[name])
        color = ink if hover == name else ink_2
        if name == "talk":
            color = accent
            if kind == "mic":
                alpha = round(255 * (0.55 + 0.45 * pulse))
                draw.rounded_rectangle(bx, radius=(bx[3] - bx[1]) / 2, fill=BAD[:3] + (alpha,))
                color = (255, 255, 255, 255)
            elif kind == "think":
                alpha = round(41 * (0.55 + 0.45 * pulse))
                draw.rounded_rectangle(bx, radius=(bx[3] - bx[1]) / 2, fill=accent[:3] + (alpha,))
            elif hover == name:
                draw.rounded_rectangle(bx, radius=(bx[3] - bx[1]) / 2, fill=hover_bg)
        elif hover == name:
            draw.rounded_rectangle(bx, radius=(bx[3] - bx[1]) / 2, fill=hover_bg)
        icon = "stop" if (name == "talk" and kind == "mic") else ("mic" if name == "talk" else name)
        _icon(draw, icon, box[name], color, k)

    good = (39, 116, 68, 255) if light else OK
    warning = (133, 86, 0, 255) if light else WARN
    # what Mingo says
    text = state.get("text") or ""
    if text:
        tx0, _, tx1, _ = box["text"]
        size = 12.5
        x = tx0
        if state.get("busy"):
            dot = 6
            alpha = round(255 * (0.55 + 0.45 * pulse))
            cy = h / 2
            draw.ellipse((x * k, (cy - dot / 2) * k, (x + dot) * k, (cy + dot / 2) * k), fill=accent[:3] + (alpha,))
            x += dot + 7
        level = state.get("level") or ""
        color = good if level == "ok" else warning if level in ("warn", "error") or kind == "download" else ink
        shown = _fit(text, size, tx1 - x)
        font = _font(size * k)
        draw.text((x * k, h * k / 2), shown, font=font, fill=color, anchor="lm")
        if "more" in box:
            mx = tuple(v * k for v in box["more"])
            draw.rounded_rectangle(mx, radius=(mx[3] - mx[1]) / 2, fill=hover_bg)
            draw.text(((mx[0] + mx[2]) / 2, (mx[1] + mx[3]) / 2), "Leggi tutto ›", font=_font(11.5 * k),
                      fill=ink, anchor="mm")
    return img.resize((round(w * scale), round(h * scale)), Image.LANCZOS)


OPEN_SECONDS = 0.24  # the zip: from a dot in the middle to the whole island
LINGER = 0.7  # seconds the island stays after the mouse goes away
HOT_EDGE = 2  # px from the top of the screen: the mouse there shows the island


def ease(p: float) -> float:
    """Fast, then gently into place (cubic out)."""
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


def zip_frame(img: Image.Image, p: float) -> Image.Image:
    """The island p of the way open (0 closed, 1 open), like a zip: a dot in the middle that opens to both sides,
    showing what is under it. Same size as the island, transparent where it is still closed."""
    if p >= 1:
        return img
    w, h = img.size
    e = ease(p)
    if e <= 0:
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pw = max(2, round(h + (w - h) * e))
    ph = max(2, round(h * (0.55 + 0.45 * e)))
    mask = Image.new("L", (w * SS, h * SS), 0)
    x0, y0 = (w - pw) * SS // 2, (h - ph) * SS // 2
    ImageDraw.Draw(mask).rounded_rectangle((x0, y0, x0 + pw * SS - 1, y0 + ph * SS - 1), radius=ph * SS / 2,
                                           fill=round(255 * min(1.0, e * 2.2)))
    mask = mask.resize((w, h), Image.LANCZOS)
    out = img.copy()
    out.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return out


def hit(state: dict, x: float, y: float) -> str | None:
    """What is under the point (logical pixels inside the island): a button, the logo, or None."""
    box = layout(state)
    for name in ("logo", "talk", "chat", "menu", "more"):
        if name in box:
            left, top, right, bottom = box[name]
            if left <= x < right and top <= y < bottom:
                return name
    return None


def gaze_cell(dx: float, dy: float, reach: float = 300.0) -> tuple[int, int]:
    """Which of the 5 x 5 poses looks towards (dx, dy) pixels from the eyes."""
    gx, gy = max(-1.0, min(1.0, dx / reach)), max(-1.0, min(1.0, dy / reach))
    return round((gx + 1) / 2 * (GAZE_STEPS - 1)), round((gy + 1) / 2 * (GAZE_STEPS - 1))


# ---- the Windows window -------------------------------------------------------------------------------------

if sys.platform == "win32":
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
                    ("hIconSm", wintypes.HICON)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                    ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class TRACKMOUSEEVENT(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("hwndTrack", wintypes.HWND),
                    ("dwHoverTime", wintypes.DWORD)]

    user32.DefWindowProcW.restype = LRESULT
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                       wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                           ctypes.POINTER(wintypes.SIZE), wintypes.HDC,
                                           ctypes.POINTER(wintypes.POINT), wintypes.DWORD,
                                           ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, wintypes.LPVOID]
    user32.SetTimer.restype = ctypes.c_size_t
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT
    user32.LoadCursorW.restype = wintypes.HANDLE
    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
    user32.SetCursor.argtypes = [wintypes.HANDLE]
    user32.SetCapture.argtypes = [wintypes.HWND]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]

WS_POPUP = 0x80000000
WS_EX_LAYERED, WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_EX_NOACTIVATE = 0x80000, 0x80, 0x8, 0x08000000
WM_DESTROY, WM_TIMER, WM_SETCURSOR, WM_MOUSEMOVE = 0x0002, 0x0113, 0x0020, 0x0200
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_MOUSELEAVE = 0x0201, 0x0202, 0x0203, 0x02A3
WM_MOUSEACTIVATE, WM_DPICHANGED, WM_APP, WM_CLOSE = 0x0021, 0x02E0, 0x8000, 0x0010
MA_NOACTIVATE, CS_DBLCLKS, TME_LEAVE = 3, 0x0008, 0x2
IDC_ARROW, IDC_HAND, IDC_SIZEALL = 32512, 32649, 32646
ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 2, 0, 1
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
TICK = 120  # ms: the eyes, the pulse, what Mingo says


def _signed(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


class NativeIsland:
    """The island at the top of the screen. Same use as shell.Island: start(), home(), expand(), destroy(),
    gaze(); `view()` says what to show (assistant.island_view), `on_op(op)` runs a button (server.island_op)."""

    def __init__(self, bar, settings, view, on_op):
        if sys.platform != "win32":
            raise RuntimeError("the native island needs Windows")
        self.bar, self.settings, self.view, self.on_op = bar, settings, view, on_op
        self.state = {"text": "", "kind": "", "gaze": (2, 2), "hover": None, "pulse": 1.0}
        self.visible = False
        self.wanted = True
        self.quitting = False
        self.hwnd = None
        self._jobs: queue.Queue = queue.Queue()
        self._drawn = None
        self._press = None  # (what, cursor x, y, window x, y) while the button is down
        self._moved = False
        self._ticks = 0
        self._hold = 0.0
        self._scale = 1.0
        self.allowed = False  # not hidden by the chat or a full-screen app
        self.opened = 0.0  # 0 closed … 1 open (the zip)
        self._target = 0.0
        self._wanted_at = 0.0  # last moment something wanted it open (it lingers a moment after)
        self._animating = False
        self._ready = threading.Event()
        bar.on_visible = lambda open_: self._post(self._follow)
        threading.Thread(target=self._run, name="island-native", daemon=True).start()
        if not self._ready.wait(10) or not self.hwnd:
            raise RuntimeError("native island window not created")

    # ---- from other threads -----------------------------------------------------------------------------------

    def _post(self, job) -> None:
        if self.hwnd and not self.quitting:
            self._jobs.put(job)
            user32.PostMessageW(self.hwnd, WM_APP, 0, 0)

    def start(self) -> None:
        self._post(self._follow)

    def home(self) -> None:
        if self.settings is not None:
            self.settings.island_pos = None
            self.settings.save()
        self._post(lambda: self._place(force=True))

    def expand(self) -> None:
        self.bar.show()

    def set_wide(self, wide: bool) -> None:
        pass  # the island widens by itself when it has something to say

    def drag(self) -> None:
        pass  # dragging is handled by the window itself

    def gaze(self) -> tuple[float, float]:
        rect = self._rect()
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        reach = 300.0
        dx = pt.x - (rect[0] + (rect[3] - rect[1]) // 2)
        dy = pt.y - (rect[1] + (rect[3] - rect[1]) // 2)
        return max(-1.0, min(1.0, dx / reach)), max(-1.0, min(1.0, dy / reach))

    def destroy(self) -> None:
        self.quitting = True
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    # ---- the window thread ------------------------------------------------------------------------------------

    def _run(self) -> None:
        try:
            self._create()
        except Exception:
            log.exception("native island not created")
            self._ready.set()
            return
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _create(self) -> None:
        # This thread sees the screen in real pixels, monitor by monitor: the island is drawn sharp at the scaling of
        # the screen it is on (not stretched by Windows), and its position is where it is seen.
        try:
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            if not user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)):  # per monitor v2
                user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-2))  # system aware
        except AttributeError:  # Windows before 10 1607
            pass
        self._proc = WNDPROC(self._wndproc)  # kept alive: Windows calls it
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = CS_DBLCLKS
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
        wc.lpszClassName = "MingoIsland"
        user32.RegisterClassExW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE, "MingoIsland", "Mingo",
            WS_POPUP, 0, 0, SMALL, HEIGHT, None, None, hinst, None)
        if not self.hwnd:
            raise OSError(ctypes.get_last_error(), "CreateWindowExW")
        user32.SetTimer(self.hwnd, 1, TICK, None)
        log.info("native island ready")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_APP:
                while not self._jobs.empty():
                    self._jobs.get_nowait()()
                return 0
            if msg == WM_TIMER:
                if wparam == 2:
                    self._animate()
                elif wparam == 3:
                    self._animate_skin()
                else:
                    self._tick()
                return 0
            if msg == WM_MOUSEACTIVATE:
                return MA_NOACTIVATE  # clicking does not take the keyboard from the program you write in
            if msg == WM_MOUSEMOVE:
                self._mouse_move(_signed(lparam & 0xFFFF), _signed((lparam >> 16) & 0xFFFF))
                return 0
            if msg == WM_MOUSELEAVE:
                self._set(hover=None)
                return 0
            if msg == WM_LBUTTONDOWN:
                self._down(_signed(lparam & 0xFFFF), _signed((lparam >> 16) & 0xFFFF))
                return 0
            if msg == WM_LBUTTONUP:
                self._up(_signed(lparam & 0xFFFF), _signed((lparam >> 16) & 0xFFFF))
                return 0
            if msg == WM_LBUTTONDBLCLK:
                if self._what(_signed(lparam & 0xFFFF), _signed((lparam >> 16) & 0xFFFF)) == "logo":
                    self.home()
                return 0
            if msg == WM_SETCURSOR:
                what = self.state.get("hover")
                cursor = IDC_SIZEALL if what == "logo" else IDC_HAND if what else IDC_ARROW
                user32.SetCursor(user32.LoadCursorW(None, ctypes.c_void_p(cursor)))
                return 1
            if msg == WM_DPICHANGED:
                self._draw(force=True)
                return 0
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("native island message %s", msg)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # ---- what it shows ----------------------------------------------------------------------------------------

    def _tick(self) -> None:
        self._ticks += 1
        if self._ticks % 5 == 1:  # what Mingo says, about 2 times a second
            try:
                v = self.view() or {}
            except Exception:
                log.exception("island view")
                v = {}
            if not (v.get("kind") == "mic" and time.time() < self._hold):
                self.state.update(text=v.get("text") or "", kind=v.get("kind") or "", level=v.get("level") or "",
                                  busy=bool(v.get("busy")), more=bool(v.get("more")),
                                  appearance=v.get("appearance", {}))
                self._show_skin(v.get("skin", "idle"))
        if self._ticks % 17 == 0:  # a game or a video in full screen, the chat open: step aside
            self._follow()
        gx, gy = self.gaze()
        cell = (round((gx + 1) / 2 * (GAZE_STEPS - 1)), round((gy + 1) / 2 * (GAZE_STEPS - 1)))
        motion = normalize(self.state.get("appearance"))["animations"]
        if not motion:
            cell = (2, 2)
            if "skin_from" in self.state:
                self._animate_skin()
        # only listening and thinking pulse: a download or a correction can last hours, redrawn 8 times a second
        animated = motion and self.state.get("kind") in ("mic", "think")
        pulse = 0.5 + 0.5 * math.cos(time.time() * 2 * math.pi / 1.2) if animated else 1.0
        self.state.update(gaze=cell, pulse=round(pulse, 1))
        self._decide()
        if self.visible and not self._animating:
            self._draw()

    def _show_skin(self, skin: str) -> None:
        skin = skin if skin in SKINS else "idle"
        if skin == self.state.get("skin", "idle"):
            return
        from mingo.desktop import costume_frames
        previous = mascot_frame(self.state)
        active = self.state.get("costume_change")
        source, source_frame = costume_frames.pose(active, self.state.get("skin_progress", 1)) if active else (
            self.state.get("skin", "idle"), costume_frames.manifest()["frames"] - 1)
        self.state["skin"] = skin
        if normalize(self.state.get("appearance"))["animations"] and self.allowed:
            self.state.update(skin_from=previous, skin_progress=0.0)
            self.state["costume_change"] = costume_frames.plan(source, source_frame, skin)
            self._skin_at = time.monotonic()
            user32.SetTimer(self.hwnd, 3, 33, None)
        else:
            self.state.pop("skin_from", None)
            self.state.pop("skin_progress", None)
            self.state.pop("costume_change", None)
            user32.KillTimer(self.hwnd, 3)

    def _animate_skin(self) -> None:
        motion = normalize(self.state.get("appearance"))["animations"]
        duration = self.state.get("costume_change", {}).get("duration", SKIN_CHANGE_SECONDS)
        progress = min(1.0, (time.monotonic() - self._skin_at) / max(.001, duration)) if motion else 1.0
        self.state["skin_progress"] = progress
        if progress >= 1:
            self.state.pop("skin_from", None)
            self.state.pop("skin_progress", None)
            self.state.pop("costume_change", None)
            user32.KillTimer(self.hwnd, 3)
        if self.visible and not self._animating:
            self._draw()

    def _set(self, **changes) -> None:
        self.state.update(changes)
        if self.visible:
            self._draw()

    def _dpi_scale(self) -> float:
        try:
            return (user32.GetDpiForWindow(self.hwnd) or 96) / 96
        except AttributeError:
            return 1.0

    def _draw(self, force: bool = False) -> None:
        scale = self._dpi_scale()
        key = (repr(sorted(self.state.items())), scale, round(self.opened, 3))
        if key == self._drawn and not force:
            return
        self._drawn, self._scale = key, scale
        img = zip_frame(render(self.state, scale), self.opened)
        if self._anchor is None:  # where it lives: where you left it, else the top centre of the screen
            pos = getattr(self.settings, "island_pos", None)
            self._anchor = tuple(pos) if pos else self._top_centre()
        cx, top = self._anchor
        self._blit(img, cx - img.width // 2, top)  # widening keeps the middle where it was

    _anchor = None  # (middle x, top y) in screen pixels

    def _top_centre(self) -> tuple[int, int]:
        from mingo.desktop import winsys

        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        area = winsys.monitor_work_area(pt.x, pt.y) or (0, 0, user32.GetSystemMetrics(0), 0)
        return (area[0] + area[2]) // 2, area[1] + round(TOP * self._dpi_scale())

    def _rect(self) -> tuple[int, int, int, int]:
        r = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def _blit(self, img: Image.Image, x: int, y: int) -> None:
        """Puts the picture on screen as it is, transparency included (per-pixel alpha)."""
        w, h = img.size
        data = img.convert("RGBa").tobytes("raw", "BGRa")  # Windows wants premultiplied BGRA
        screen = user32.GetDC(None)
        mem = gdi32.CreateCompatibleDC(screen)
        bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        try:
            ctypes.memmove(bits, data, len(data))
            old = gdi32.SelectObject(mem, bitmap)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            ok = user32.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(wintypes.POINT(x, y)),
                                            ctypes.byref(wintypes.SIZE(w, h)), mem,
                                            ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA)
            if not ok:
                log.warning("island picture not shown: %s", ctypes.get_last_error())
            gdi32.SelectObject(mem, old)
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(mem)
            user32.ReleaseDC(None, screen)

    def _place(self, force: bool = False) -> None:
        if force:
            self._anchor = None
        self._draw(force=True)

    def _follow(self) -> None:
        from mingo.desktop import winsys

        self.allowed = self.wanted and not getattr(self.bar, "visible", False) and not winsys.fullscreen_in_front()
        self._decide()

    def _autohide(self) -> bool:
        """Hidden until the mouse goes to the top of the screen: only when it lives at the top (dragged lower
        down, it stays in sight) and unless turned off in the settings."""
        if not getattr(self.settings, "island_autohide", True):
            return False
        if self._anchor is None:
            return True
        from mingo.desktop import winsys

        area = winsys.monitor_area(*self._anchor)
        return area is None or self._anchor[1] - area[1] <= round(40 * self._dpi_scale())

    def _mouse_wants_it(self) -> bool:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        if self.visible and self.opened > 0:  # on it (or right next to it): it stays
            left, top, right, bottom = self._rect()
            pad = round(10 * self._scale)
            if left - pad <= pt.x <= right + pad and top - pad <= pt.y <= bottom + pad:
                return True
        if self._anchor is None:
            return False
        from mingo.desktop import winsys

        area = winsys.monitor_area(*self._anchor)
        if not area or not (area[0] <= pt.x < area[2]):
            return False
        reach = max(layout(self.state)["size"][0] * self._scale / 2 + 80 * self._scale, 250 * self._scale)
        # the top edge, above the island (not the corners: the X of a maximized window is up there)
        return pt.y <= area[1] + HOT_EDGE and abs(pt.x - self._anchor[0]) <= reach

    def _decide(self) -> None:
        """Open or closed: open while the mouse is at the top or on it, while Mingo listens, thinks or says
        something, while a costume is on display, or while dragging it."""
        if self._anchor is None:
            pos = getattr(self.settings, "island_pos", None)
            self._anchor = tuple(pos) if pos else self._top_centre()
        now = time.time()
        busy = self.state.get("kind") in ("mic", "think") or bool(self.state.get("text"))
        busy = busy or self.state.get("skin") in SKINS or "skin_from" in self.state
        wants = self.allowed and (not self._autohide() or busy or self._press is not None or self._mouse_wants_it())
        if wants:
            self._wanted_at = now
        target = 1.0 if self.allowed and (wants or now - self._wanted_at < LINGER) else 0.0
        if target != self._target:
            self._target = target
            if target and not self.visible:
                self.opened = 0.0
                self._draw(force=True)
                user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
                self.visible = True
            if not self._animating:
                self._animating = True
                self._anim_at = now
                user32.SetTimer(self.hwnd, 2, 15, None)

    def _animate(self) -> None:
        now = time.time()
        step = (now - self._anim_at) / OPEN_SECONDS if normalize(self.state.get("appearance"))["animations"] else 1.0
        self._anim_at = now
        if self._target > self.opened:
            self.opened = min(self._target, self.opened + step)
        else:
            self.opened = max(self._target, self.opened - step)
        self._draw()
        if self.opened == self._target:
            self._animating = False
            user32.KillTimer(self.hwnd, 2)
            if self.opened == 0 and self.visible:
                user32.ShowWindow(self.hwnd, SW_HIDE)
                self.visible = False

    # ---- the mouse --------------------------------------------------------------------------------------------

    def _what(self, px: int, py: int) -> str | None:
        if self.opened < 1:  # still opening or closing: nothing to click yet
            return None
        return hit(self.state, px / self._scale, py / self._scale)

    def _mouse_move(self, px: int, py: int) -> None:
        tme = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), TME_LEAVE, self.hwnd, 0)
        user32.TrackMouseEvent(ctypes.byref(tme))
        if self._press and self._press[0] == "logo":
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            _, cx, cy, wx, wy = self._press
            if self._moved or abs(pt.x - cx) + abs(pt.y - cy) > 4:
                self._moved = True
                left, top, right, _ = self._rect()
                x, y = wx + pt.x - cx, max(0, wy + pt.y - cy)
                self._anchor = (x + (right - left) // 2, y)
                self._draw(force=True)
            return
        what = self._what(px, py)
        if what != self.state.get("hover"):
            self._set(hover=what)

    def _down(self, px: int, py: int) -> None:
        what = self._what(px, py)
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        left, top, _, _ = self._rect()
        self._press = (what, pt.x, pt.y, left, top)
        self._moved = False
        user32.SetCapture(self.hwnd)

    def _up(self, px: int, py: int) -> None:
        press, self._press = self._press, None
        user32.ReleaseCapture()
        if not press:
            return
        what = press[0]
        if what == "logo":
            if self._moved and self.settings is not None and self._anchor:
                self.settings.island_pos = list(self._anchor)
                self.settings.save()
            return
        if what and what == self._what(px, py):
            op = {"talk": "talk", "chat": "chat", "menu": "menu", "more": "more"}[what]
            if op == "talk" and self.state.get("kind") == "mic":  # ■: done talking, Mingo works on it now
                self._set(kind="think", text="Ci penso…", busy=True)
                self._hold = time.time() + 1.5  # the next look at Mingo may still say "listening": not for a moment
            elif op == "talk" and self.state.get("kind") != "think":
                self._set(kind="mic", text="Ti ascolto… premi ■ quando hai finito")  # at once, not at the next look
            threading.Thread(target=self._run_op, args=(op,), name=f"island-{op}", daemon=True).start()

    def _run_op(self, op: str) -> None:
        try:
            self.on_op(op)
        except Exception:
            log.exception("island button %s", op)

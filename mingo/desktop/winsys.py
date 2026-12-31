"""Small Windows integrations: global hotkeys, typing into other programs, start with Windows, tray icon."""
import ctypes
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
from ctypes import wintypes

from mingo.core.config import IS_WINDOWS, data_dir

WEBVIEW2_KEY = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_BOOTSTRAPPER = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "Mingo"
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY = 0x0312

_DLLS: dict[str, "ctypes.WinDLL"] = {}


def _dll(name: str):
    """Private copies of user32/dwmapi: setting argtypes on ctypes.windll would change them for pywebview and pystray too."""
    if name not in _DLLS:
        _DLLS[name] = ctypes.WinDLL(name, use_last_error=True)
    return _DLLS[name]


def webview2_installed() -> bool:
    """Same registry check pywebview uses; without WebView2 it silently falls back to Internet Explorer."""
    if not IS_WINDOWS:
        return True
    import winreg

    places = [
        (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_KEY}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_KEY}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_KEY}"),
    ]
    for hive, path in places:
        try:
            with winreg.OpenKey(hive, path) as key:
                version, _ = winreg.QueryValueEx(key, "pv")
                if version and str(version) != "0.0.0.0":
                    return True
        except OSError:
            continue
    return False


def message_box(text: str, title: str = "Mingo", wait: bool = False) -> None:
    if not IS_WINDOWS:
        return

    def show():
        _dll("user32").MessageBoxW(None, text, title, 0x40 | 0x10000)  # MB_ICONINFORMATION | MB_SETFOREGROUND

    if wait:
        show()
    else:
        threading.Thread(target=show, daemon=True).start()


def install_webview2() -> bool:
    """Downloads Microsoft's small WebView2 bootstrapper and installs silently (per user, no admin needed)."""
    if not IS_WINDOWS:
        return True
    target = data_dir() / "MicrosoftEdgeWebview2Setup.exe"
    try:
        log.info("WebView2 missing: downloading the bootstrapper")
        with urllib.request.urlopen(WEBVIEW2_BOOTSTRAPPER, timeout=60) as resp, open(target, "wb") as f:
            f.write(resp.read())
        subprocess.run([str(target), "/silent", "/install"], timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        log.exception("WebView2 install failed")
    finally:
        target.unlink(missing_ok=True)
    ok = webview2_installed()
    log.info("WebView2 installed: %s", ok)
    return ok


GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0004, 0x0010


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _user32():
    user32 = _dll("user32")
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT]
    return user32


def prepare_bar_window(hwnd: int) -> None:
    """No taskbar button / Alt+Tab entry; on Windows 11 also rounded corners and a dark border."""
    if not IS_WINDOWS:
        return
    user32 = _user32()
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)

    dwm = _dll("dwmapi")

    def set_attr(attr: int, value: int) -> None:
        v = ctypes.c_int(value)
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))

    set_attr(20, 1)            # DWMWA_USE_IMMERSIVE_DARK_MODE
    set_attr(33, 2)            # DWMWA_WINDOW_CORNER_PREFERENCE = round
    set_attr(34, 0x002E2A27)   # DWMWA_BORDER_COLOR (COLORREF 0x00BBGGRR)


def _region_api():
    user32, gdi32 = _user32(), _dll("gdi32")
    gdi32.CreateRoundRectRgn.restype = wintypes.HRGN
    gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
    gdi32.CreateRectRgn.restype = wintypes.HRGN
    gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    user32.SetWindowRgn.restype = ctypes.c_int
    user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    user32.GetWindowRgn.restype = ctypes.c_int
    user32.GetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN]
    return user32, gdi32


def pill_shape(hwnd: int) -> dict:
    """The island's shape: a pill (fully round ends), on Windows 10 too. Returns what happened (for the log)."""
    if not IS_WINDOWS:
        return {}
    user32, gdi32 = _region_api()
    rect = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    region = gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, h, h)
    ok = user32.SetWindowRgn(wintypes.HWND(hwnd), region, True)  # Windows owns the region from now on
    error = ctypes.get_last_error() if not ok else 0
    if not ok and region:
        gdi32.DeleteObject(region)
    return {"size": (w, h), "region": bool(region), "set": bool(ok), "win32_code": error, "has": has_region(hwnd)}


def has_region(hwnd: int) -> bool:
    """Is the window still cut to a shape (something may have taken the region away)?"""
    if not IS_WINDOWS:
        return False
    user32, gdi32 = _region_api()
    probe = gdi32.CreateRectRgn(0, 0, 0, 0)
    try:
        return user32.GetWindowRgn(wintypes.HWND(hwnd), probe) not in (0, 1)  # ERROR, NULLREGION
    finally:
        gdi32.DeleteObject(probe)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    """(left, top, width, height) in screen pixels."""
    rect = wintypes.RECT()
    _user32().GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def resize_window(hwnd: int, width: int, height: int) -> None:
    """A new size (in logical pixels, as pywebview takes them) without showing the window: pywebview's own resize
    passes SWP_SHOWWINDOW, so a hidden chat came up empty at start when its page measured itself."""
    user32 = _user32()
    try:
        scale = user32.GetDpiForWindow(wintypes.HWND(hwnd)) / 96 or 1.0
    except AttributeError:  # before Windows 10 1607
        scale = 1.0
    user32.SetWindowPos(hwnd, None, 0, 0, round(width * scale), round(height * scale),
                        SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE)


def move_window(hwnd: int, x: int, y: int) -> None:
    _user32().SetWindowPos(hwnd, None, int(x), int(y), 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def left_button_down() -> bool:
    return bool(_dll("user32").GetAsyncKeyState(0x01) & 0x8000)  # VK_LBUTTON


def plain_frame(hwnd: int) -> None:
    """No rounded corners and no border from Windows 11: the island's own pill shape is the only edge."""
    if not IS_WINDOWS:
        return
    dwm = _dll("dwmapi")
    # DWMWA_NCRENDERING_POLICY = disabled (no shadow around the rectangle), WINDOW_CORNER_PREFERENCE = DONOTROUND,
    # BORDER_COLOR = none
    for attr, value in ((2, 1), (33, 1), (34, 0xFFFFFFFE)):
        v = ctypes.c_uint(value)
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))


def no_activate(hwnd: int) -> None:
    """Clicking the island does not take the keyboard from the program you write in (Word keeps its cursor)."""
    if not IS_WINDOWS:
        return
    user32 = _user32()
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | 0x08000000)  # WS_EX_NOACTIVATE


def _notification_state() -> int:
    """What Windows says the person is doing (its QUNS_ numbers), 0 when it does not say."""
    if not IS_WINDOWS:
        return 0
    state = ctypes.c_int(0)
    try:
        if _dll("shell32").SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return 0
    except (AttributeError, OSError):
        return 0
    return state.value


def away() -> bool:
    """Nobody can see the screen: the PC is locked, the screen saver is on, another user is in front."""
    return _notification_state() == 1  # QUNS_NOT_PRESENT


def fullscreen_in_front() -> bool:
    """A game or a full-screen video is in front: the island steps aside. Not for PowerPoint's own presentation: «Hey Mingo,
    avanti» changes the slide."""
    front = _user32().GetForegroundWindow()
    if front and front == _user32().FindWindowW("screenClass", None):
        return False
    state = _notification_state()
    if state in (3, 4):  # QUNS_RUNNING_D3D_FULL_SCREEN (a game), QUNS_PRESENTATION_MODE
        return True
    if state != 2:
        return False
    # QUNS_BUSY is also what Windows says for a plain maximized window when the taskbar hides itself: it fills the
    # screen too. Full screen for real is a window without a title bar (a video, F11, a slideshow) over the monitor.
    return _borderless_over_monitor()


def _borderless_over_monitor() -> bool:
    user32 = _user32()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):  # the desktop itself
        return False
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.GetWindowLongW.restype = ctypes.c_long
    style = user32.GetWindowLongW(hwnd, -16)  # GWL_STYLE
    if style & 0x00C00000 == 0x00C00000:  # WS_CAPTION: a normal window with its title bar (maximized or not)
        return False
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    m = info.rcMonitor
    return rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom


def cursor_position() -> tuple[int, int]:
    if not IS_WINDOWS:
        return 0, 0
    point = wintypes.POINT()
    _user32().GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def place_near_point(hwnd: int, x: int, y: int, gap_dip: int = 8) -> None:
    """Open a popup next to the tray icon: above a bottom taskbar, below a top one, beside a side one."""
    if not IS_WINDOWS:
        return
    user32 = _user32()
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromPoint(wintypes.POINT(x, y), 2), ctypes.byref(info))
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    try:
        dpi = user32.GetDpiForWindow(wintypes.HWND(hwnd)) or 96
    except AttributeError:
        dpi = 96
    gap = gap_dip * dpi // 96
    w, h = rect.right - rect.left, rect.bottom - rect.top
    work = info.rcWork
    left = max(work.left + gap, min(x - w // 2, work.right - w - gap))
    if y >= work.bottom:            # taskbar at the bottom (the usual case)
        top = work.bottom - h - gap
    elif y < work.top:              # taskbar at the top
        top = work.top + gap
    else:                           # taskbar on a side: open beside the cursor
        top = max(work.top + gap, min(y - h // 2, work.bottom - h - gap))
        left = work.right - w - gap if x >= work.right else work.left + gap
    user32.SetWindowPos(hwnd, None, left, top, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def monitor_area(x: int, y: int) -> tuple[int, int, int, int] | None:
    """The whole monitor at (x, y), in physical pixels (its top edge is where the mouse stops)."""
    if not IS_WINDOWS:
        return None
    user32 = _user32()
    monitor = user32.MonitorFromPoint(wintypes.POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    r = info.rcMonitor
    return r.left, r.top, r.right, r.bottom


def monitor_work_area(x: int, y: int) -> tuple[int, int, int, int] | None:
    """The usable part (without the taskbar) of the monitor at (x, y), in physical pixels."""
    if not IS_WINDOWS:
        return None
    user32 = _user32()
    monitor = user32.MonitorFromPoint(wintypes.POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    work = info.rcWork
    return work.left, work.top, work.right, work.bottom


def place_top_center(hwnd: int, margin_dip: int = 24) -> dict | None:
    """Centre the bar at the top of the monitor under the mouse, all in physical pixels (any DPI scaling)."""
    if not IS_WINDOWS:
        return None
    user32 = _user32()
    cursor = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(cursor))
    monitor = user32.MonitorFromPoint(cursor, 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(monitor, ctypes.byref(info))
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    try:
        dpi = user32.GetDpiForWindow(wintypes.HWND(hwnd)) or 96
    except AttributeError:
        dpi = 96
    work = info.rcWork
    width = rect.right - rect.left
    x = work.left + (work.right - work.left - width) // 2
    y = work.top + margin_dip * dpi // 96
    user32.SetWindowPos(hwnd, None, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
    ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    return {
        "x": x, "y": y, "width": width, "dpi": dpi,
        "work_area": [work.left, work.top, work.right, work.bottom],
        "taskbar_hidden": bool(ex_style & WS_EX_TOOLWINDOW) and not ex_style & WS_EX_APPWINDOW,
    }


def start_hotkeys(bindings: dict[str, "callable"]) -> dict[str, bool]:
    """Ctrl+Alt+<key> from anywhere in Windows, one callback per key. Returns which keys could be taken."""
    if not IS_WINDOWS:
        return {key: False for key in bindings}
    ready = threading.Event()
    taken: dict[str, bool] = {}
    keys = list(bindings)

    def loop():
        user32 = _dll("user32")
        for i, key in enumerate(keys, 1):
            taken[key] = bool(user32.RegisterHotKey(None, i, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord(key)))
            if not taken[key]:
                log.warning("hotkey Ctrl+Alt+%s already taken", key)
        ready.set()
        if not any(taken.values()):
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and 1 <= msg.wParam <= len(keys):
                # the callback may take seconds (dictation, correction): never block the other hotkeys
                threading.Thread(target=_safe, args=(bindings[keys[msg.wParam - 1]],), daemon=True).start()

    threading.Thread(target=loop, name="hotkeys", daemon=True).start()
    ready.wait(2)
    return taken


def _safe(callback) -> None:
    try:
        callback()
    except Exception:
        log.exception("hotkey callback failed")


# ---- typing into the program in front -----------------------------------------------------------

INPUT_KEYBOARD, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 1, 0x0002, 0x0004
VK_BACK, VK_RETURN, VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x08, 0x0D, 0x10, 0x11, 0x12, 0x5B, 0x5C


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]  # the mouse member gives INPUT its real size


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    return INPUT(INPUT_KEYBOARD, _INPUTUNION(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))


def _send(events: list[INPUT]) -> bool:
    if not events:
        return True
    user32 = _dll("user32")
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    array = (INPUT * len(events))(*events)
    return user32.SendInput(len(events), array, ctypes.sizeof(INPUT)) == len(events)


def wait_keys_released(timeout: float = 2.0) -> None:
    """After Ctrl+Alt+D the user may still hold Ctrl and Alt: typed letters would become shortcuts."""
    user32 = _dll("user32")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)):
            return
        time.sleep(0.03)


def type_text(text: str) -> bool:
    """Types text into the program in front, as if from the keyboard (any language, accents, emoji)."""
    if not IS_WINDOWS:
        return False
    wait_keys_released()
    events: list[INPUT] = []
    for ch in text.replace("\r\n", "\n"):
        if ch == "\n":
            events += [_key(VK_RETURN), _key(VK_RETURN, flags=KEYEVENTF_KEYUP)]
            continue
        data = ch.encode("utf-16-le")
        for i in range(0, len(data), 2):
            unit = int.from_bytes(data[i:i + 2], "little")
            events += [_key(scan=unit, flags=KEYEVENTF_UNICODE), _key(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    ok = True
    for i in range(0, len(events), 200):  # in small groups, so slow programs keep up
        ok = _send(events[i:i + 200]) and ok
        time.sleep(0.01)
    return ok


def backspace(count: int) -> bool:
    if not IS_WINDOWS or count <= 0:
        return False
    wait_keys_released()
    return _send([e for _ in range(count) for e in (_key(VK_BACK), _key(VK_BACK, flags=KEYEVENTF_KEYUP))])


def press_ctrl(letter: str) -> bool:
    """Ctrl+C, Ctrl+V, Ctrl+Home... in the program in front."""
    if not IS_WINDOWS:
        return False
    wait_keys_released()
    vk = {"home": 0x24, "end": 0x23}.get(letter) or ord(letter.upper())
    ext = 0x0001 if letter in ("home", "end") else 0  # KEYEVENTF_EXTENDEDKEY: the real Home/End, not the keypad's
    return _send([_key(VK_CONTROL), _key(vk, flags=ext), _key(vk, flags=ext | KEYEVENTF_KEYUP),
                  _key(VK_CONTROL, flags=KEYEVENTF_KEYUP)])


class ForegroundTracker:
    """Remembers the last program the user was working in (not Mingo, not the taskbar): actions started from
    Mingo's menu (dictation, correction) go back to it."""

    SHELL = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland",
             "Progman", "WorkerW"}

    def __init__(self):
        self.last: int | None = None
        self.history: list[int] = []  # most recent first: to find the document you were working on
        self.on: dict[int, float] = {}  # window -> the last moment you were on it

    def start(self) -> None:
        if IS_WINDOWS:
            threading.Thread(target=self._loop, name="foreground", daemon=True).start()

    def _loop(self) -> None:
        user32 = _dll("user32")
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        me = os.getpid()
        name = ctypes.create_unicode_buffer(256)
        while True:
            time.sleep(0.4)
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                continue
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            user32.GetClassNameW(hwnd, name, 256)
            if pid.value != me and name.value not in self.SHELL:
                self.last = hwnd
                self.on[hwnd] = time.time()
                if not self.history or self.history[0] != hwnd:
                    self.history = [hwnd] + [h for h in self.history if h != hwnd][:11]
                    self.on = {h: self.on[h] for h in self.history if h in self.on}

    def focus_last(self) -> bool:
        return focus(self.last) if IS_WINDOWS and self.last else False


def focus(hwnd: int) -> bool:
    """Gives a window the keyboard back (Mingo was in front)."""
    user32 = _dll("user32")
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    ok = bool(user32.SetForegroundWindow(hwnd))
    time.sleep(0.25)  # let the window take the keyboard before typing
    return ok


def program_windows(pids: set[int]) -> list[int]:
    """The visible top-level windows of these processes: what has an X to click."""
    if not IS_WINDOWS:
        return []
    user32 = _user32()
    found: list[int] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):  # GW_OWNER: no dialogs
            found.append(int(hwnd) if hwnd else 0)
        return True

    user32.EnumWindows(proc(each), 0)
    return found


def close_windows(hwnds: list[int]) -> None:
    """Like clicking their X: the program closes itself, and asks to save what is not saved."""
    if not IS_WINDOWS:
        return
    user32 = _user32()
    for hwnd in hwnds:
        user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)  # WM_CLOSE


def window_program(hwnd: int) -> str:
    """The program of a window, e.g. "obsidian.exe" ("" if unknown)."""
    import psutil

    user32 = _dll("user32")
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except (psutil.Error, ValueError):
        return ""


def window_info(hwnd: int) -> tuple[str, str] | None:
    """(class name, title) of a window that still exists and can be seen, else None."""
    user32 = _dll("user32")
    for fn in (user32.IsWindow, user32.IsWindowVisible):
        fn.argtypes = [wintypes.HWND]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    if not (user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd)):
        return None
    cls, title = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(512)
    user32.GetClassNameW(hwnd, cls, 256)
    user32.GetWindowTextW(hwnd, title, 512)
    return cls.value, title.value


def open_windows() -> list[int]:
    """The visible top-level windows with a title (not Mingo's, not dialogs), front to back: also those not used
    since Mingo started, which the foreground history does not know."""
    if not IS_WINDOWS:
        return []
    user32 = _user32()
    me = os.getpid()
    found: list[int] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if (pid.value != me and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4)
                and user32.GetWindowTextLengthW(hwnd) > 0):
            found.append(int(hwnd))
        return True

    user32.EnumWindows(proc(each), 0)
    return found


# ---- the text box of Notepad: written without taking the keyboard -----------------------------------------
# Notepad's box takes the standard edit messages from another program (Windows carries their text across): Mingo
# appends at the end and puts your cursor and selection back where they were, so you can keep typing.

EDIT_CLASSES = ("RichEditD2DPT", "Edit")  # Notepad of Windows 11 (one box per tab: the visible one), the old one
WM_GETTEXT, WM_GETTEXTLENGTH, EM_GETSEL, EM_SETSEL, EM_REPLACESEL = 0x0D, 0x0E, 0xB0, 0xB1, 0xC2


def _send_message():  # not _send: that name types the keys (SendInput), and the later one replaced it
    user32 = _dll("user32")
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    return user32.SendMessageW


def editor_box(hwnd: int) -> int | None:
    """The text box of a Notepad window: of its tab in front."""
    user32 = _dll("user32")
    found: list[int] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    cls = ctypes.create_unicode_buffer(64)

    def each(child, _):
        user32.GetClassNameW(child, cls, 64)
        if cls.value in EDIT_CLASSES and user32.IsWindowVisible(child):
            found.append(int(child))
        return True

    user32.EnumChildWindows(wintypes.HWND(hwnd), proc(each), 0)
    return found[0] if found else None


def box_text(box: int) -> str:
    send = _send_message()
    n = send(box, WM_GETTEXTLENGTH, 0, 0)
    buf = ctypes.create_unicode_buffer(n + 1)
    send(box, WM_GETTEXT, n + 1, ctypes.addressof(buf))
    return buf.value


def box_append(box: int, text: str) -> None:
    """Adds `text` at the end of the box; your cursor and selection stay where they were."""
    send = _send_message()
    start, end = wintypes.DWORD(), wintypes.DWORD()
    send(box, EM_GETSEL, ctypes.addressof(start), ctypes.addressof(end))
    size = send(box, WM_GETTEXTLENGTH, 0, 0)
    send(box, EM_SETSEL, size, size)
    buf = ctypes.create_unicode_buffer(text)
    send(box, EM_REPLACESEL, 1, ctypes.addressof(buf))  # 1: Ctrl+Z in Notepad takes it away
    send(box, EM_SETSEL, start.value, end.value)


def window_title(hwnd: int) -> str | None:
    """The title of a window, None if it is closed."""
    user32 = _dll("user32")
    user32.IsWindow.argtypes = [wintypes.HWND]
    if not user32.IsWindow(hwnd):
        return None
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 512)
    return buf.value


def window_picture(hwnd: int):
    """A picture (PIL) of one window as it looks, even when another window covers it (Windows draws it for us,
    browsers and PowerPoint too); None if it is minimised or cannot be drawn. In real pixels, at any scaling."""
    from PIL import Image

    user32, gdi32 = _dll("user32"), _dll("gdi32")
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    before = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # per monitor v2: the window's real size
    try:
        user32.IsIconic.argtypes = [wintypes.HWND]
        if user32.IsIconic(hwnd):
            return None
        rect = wintypes.RECT()
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w, h = rect.right - rect.left, rect.bottom - rect.top
        if w < 50 or h < 50:
            return None
        user32.GetDC.restype = wintypes.HDC
        user32.GetDC.argtypes = [wintypes.HWND]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                    ctypes.c_void_p, wintypes.UINT]
        gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi32.DeleteDC.argtypes = [wintypes.HDC]
        user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        screen = user32.GetDC(None)
        dc = gdi32.CreateCompatibleDC(screen)
        bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
        old = gdi32.SelectObject(dc, bitmap)
        try:
            if not user32.PrintWindow(hwnd, dc, 2):  # PW_RENDERFULLCONTENT: what the GPU draws too
                return None

            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                            ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                            ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                            ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                            ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]
            info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)  # top-down
            buf = ctypes.create_string_buffer(w * h * 4)
            if not gdi32.GetDIBits(dc, bitmap, 0, h, buf, ctypes.byref(info), 0):
                return None
            picture = Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1)
            if picture.convert("L").getextrema()[1] < 8:
                return None  # all black: a window that cannot be drawn this way
            return picture
        finally:
            gdi32.SelectObject(dc, old)
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(dc)
            user32.ReleaseDC(None, screen)
    finally:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(before))


def exe_command() -> str | None:
    if not getattr(sys, "frozen", False):
        return None
    return f'"{sys.executable}" --background'


def autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> bool:
    command = exe_command()
    if not IS_WINDOWS or not command:
        return False
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except OSError:
                pass
    return True


def promote_tray_icon() -> bool:
    """Windows 11 hides new tray icons behind the ^ arrow; this pins Mingo next to the clock (first run only)."""
    if not IS_WINDOWS or not getattr(sys, "frozen", False):
        return False
    import winreg

    exe = sys.executable.lower()
    base = r"Control Panel\NotifyIconSettings"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    return False
                i += 1
                try:
                    with winreg.OpenKey(root, sub, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
                        path, _ = winreg.QueryValueEx(key, "ExecutablePath")
                        if str(path).lower() == exe:
                            winreg.SetValueEx(key, "IsPromoted", 0, winreg.REG_DWORD, 1)
                            return True
                except OSError:
                    continue
    except OSError:
        return False


# ---- clipboard (Windows) -------------------------------------------------------------------

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _dlls():
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.GetClipboardOwner.restype = wintypes.HWND
    user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    return user32, kernel32


def _open(user32) -> bool:
    for _ in range(10):  # another program may hold the clipboard for a moment
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.03)
    return False


def read_clipboard(user32, kernel32) -> str | None:
    if not _open(user32):
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_clipboard(user32, kernel32, text: str) -> bool:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    if not _open(user32):
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        ptr = kernel32.GlobalLock(handle)
        ctypes.memmove(ptr, data, size)
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()

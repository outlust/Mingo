"""Small Windows integrations: global hotkey, start with Windows, keep the tray icon visible."""
import ctypes
import logging
import subprocess
import sys
import threading
import urllib.request
from ctypes import wintypes

from mingo.config import IS_WINDOWS, data_dir

WEBVIEW2_KEY = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_BOOTSTRAPPER = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "Mingo"
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY = 0x0312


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
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40 | 0x10000)  # MB_ICONINFORMATION | MB_SETFOREGROUND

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


def style_window(hwnd: int) -> None:
    """Windows 11: native rounded corners, dark frame and a subtle dark border for the frameless bar."""
    if not IS_WINDOWS:
        return
    dwm = ctypes.windll.dwmapi

    def set_attr(attr: int, value: int) -> None:
        v = ctypes.c_int(value)
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))

    set_attr(20, 1)            # DWMWA_USE_IMMERSIVE_DARK_MODE
    set_attr(33, 2)            # DWMWA_WINDOW_CORNER_PREFERENCE = round
    set_attr(34, 0x002E2A27)   # DWMWA_BORDER_COLOR (COLORREF 0x00BBGGRR)


def start_hotkey(callback, key: str = "M") -> bool:
    """Ctrl+Alt+<key> from anywhere in Windows."""
    if not IS_WINDOWS:
        return False
    ready = threading.Event()
    ok = {"value": False}

    def loop():
        user32 = ctypes.windll.user32
        ok["value"] = bool(user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord(key)))
        ready.set()
        if not ok["value"]:
            log.warning("hotkey Ctrl+Alt+%s already taken", key)
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                try:
                    callback()
                except Exception:
                    log.exception("hotkey callback failed")

    threading.Thread(target=loop, daemon=True).start()
    ready.wait(2)
    return ok["value"]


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

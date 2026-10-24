"""Small Windows integrations: global hotkey, start with Windows, keep the tray icon visible."""
import ctypes
import logging
import sys
import threading
from ctypes import wintypes

from mingo.config import IS_WINDOWS

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "Mingo"
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY = 0x0312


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

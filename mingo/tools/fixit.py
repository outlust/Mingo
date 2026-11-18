"""Mingo as an IT helper: the everyday PC problems people have, recognised however they are said («non mi va
internet», «le cuffie non si sentono anche se sono collegate», «lo schermo è girato»), checked on the PC itself,
fixed when it is safe to do it without asking, explained in a few plain steps otherwise.

match() finds the problem in a request (tested on many thousands of sentences: packaging/fixit_corpus.py).
The checks and fixes are Windows calls without administrator rights; elsewhere they say they cannot look.
"""
import ctypes
import logging
import re
import subprocess
import time
import sys

from mingo.tools import pcguide

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# the shared matching is in the core now; the old names stay here for the tests and the corpora
from mingo.understanding.problems import ORDER, _BROKEN, _NOT_A_PROBLEM, _SIMPLE_BY_NOUN, VOCAB, _fix_typos, _plain, _simple, match  # noqa: E402,F401


# ---- what the problem is ---------------------------------------------------------------------------------

_RULES = [
    # second_monitor, display_rotated, display_resolution, brightness: in the screen package (mingo/packages/screen)
    ("updates", r"\b(?:aggiornament\w*|windows\s+update|update|aggiorn\w*\s+(?:il\s+)?(?:windows|pc|computer|sistema))\b|"
                r"\bwindows\b.*\baggiorn\w*|\b(?:pc|computer|portatile)\b.*\bnon\s+si\s+aggiorn\w*",
     _BROKEN + r"|bloccat\w*|fallit\w*|infinit\w*|non\s+finisce|si\s+ferma|ferm\w*|percentuale|riavvi\w*|come\s+si|"
     r"come\s+aggiorn\w*|aggiorn\w*"),
    ("battery", r"\b(?:batteria|caricabatteri\w*|alimentatore|portatile|laptop|pc|computer|in\s+carica)\b",
     r"\b(?:si\s+scarica\w*|scarica\s+subito|dura\s+(?:solo\s+)?(?:poco|pochissimo|un\s+ora|mezz\s+ora|\d+\s+(?:minuti|ore))|"
     r"non\s+(?:si\s+)?carica(?:re|no)?\b(?!\s+(?:le|i|nessun\w*|il|la|niente|siti|pagin\w*|video|youtube))|non\s+tiene|"
     r"finisce\s+subito|si\s+consuma\w*|consuma\s+(?:troppo|tanto|subito)|non\s+sale|ferma\s+al|resta\s+al|in\s+carica\s+ma|non\s+arriva\s+(?:mai\s+)?(?:al|a)\b)"),
    ("time", r"\b(?:ora|ore|orario|orologio|data|giorno)\b",
     r"\b(?:sbagliat\w*|indietro|avanti|non\s+e\s+giust\w*|errat\w*|non\s+torna|sballat\w*|diversa|vecchi[ao]|"
     r"(?:di|del)\s+(?:ieri|domani|l\s+altro\s+ieri|un\s+altro\s+giorno))\b"),
    ("frozen_app", r"\b(?:programma|programmi|app|applicazione|applicazioni|finestra|chrome|word|excel|powerpoint|"
                   r"edge|firefox|outlook|teams|team|spotify|gioco|zoom|discord|photoshop|esplora\s+file|steam|whatsapp|"
                   r"telegram|vlc|acrobat|paint|blocco\s+note|notepad|browser)\b|"
                   r"\bbloccat\w*\s+e\s+non\s+rispond\w*",  # «Prome si è bloccato e non risponde»: an app, even misheard
     r"\b(?:si\s+e\s+bloccat\w*|bloccat\w*|impallat\w*|piantat\w*|impiantat\w*|inchiodat\w*|incantat\w*|non\s+risponde|non\s+rispondono|congelat\w*|freezat\w*|"
     r"fermo|non\s+si\s+chiude|non\s+si\s+chiudono|appes\w*)\b"),
    # mic, webcam, audio: in the audio_video package (mingo/packages/audio_video)
    # internet: in the internet package (mingo/packages/internet)
]
_COMPILED = [(pid, re.compile(subj), re.compile(sym) if sym else None) for pid, subj, sym in _RULES]


# every problem the AI can name, the packages' too; not the ones answered as another (pcguide.SAME_AS)
PROBLEMS = [pid for pid in ORDER if pid not in pcguide.SAME_AS]


# ---- the Windows settings pages, by problem ---------------------------------------------------------------

SETTINGS = {
    "wifi": "ms-settings:network-wifi", "network": "ms-settings:network-status", "airplane": "ms-settings:network-airplanemode",
    "sound": "ms-settings:sound", "sound_devices": "ms-settings:sound-devices", "mic_privacy": "ms-settings:privacy-microphone",
    "cam_privacy": "ms-settings:privacy-webcam", "display": "ms-settings:display", "night_light": "ms-settings:nightlight",
    "bluetooth": "ms-settings:bluetooth", "printers": "ms-settings:printers", "language": "ms-settings:regionlanguage",
    "touchpad": "ms-settings:devices-touchpad", "mouse": "ms-settings:mousetouchpad", "update": "ms-settings:windowsupdate",
    "battery": "ms-settings:batterysaver", "power": "ms-settings:powersleep", "time": "ms-settings:dateandtime",
    "troubleshoot": "ms-settings:troubleshoot", "default_apps": "ms-settings:defaultapps", "apps": "ms-settings:appsfeatures",
    "startup": "ms-settings:startupapps", "spatial_sound": "ms-settings:sound", "adapters": "ms-settings:network-advancedsettings",
}


def open_settings(page: str) -> bool:
    uri = SETTINGS.get(page, page)
    if not IS_WINDOWS or not re.fullmatch(r"ms-settings:[a-z\-]+", uri):
        return False
    subprocess.Popen(["explorer.exe", uri], creationflags=NO_WINDOW)
    return True


def _run(cmd: list[str], timeout: float = 15) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return out.stdout.decode("utf-8", "replace") if out.stdout else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _ps(script: str, timeout: float = 20) -> str:
    return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script], timeout)


# ---- the Wi-Fi and Bluetooth radios (the internet and devices packages use them) ---------------------

def _radios(kind: str = "wifi", turn: bool | None = None) -> dict:
    """The Wi-Fi or Bluetooth radio through Windows' own switch (as the buttons in the quick settings).
    turn: True/False to switch it on/off, None only to look. {"on": bool} when the PC has that radio, else {}."""
    import asyncio
    import threading

    result = {}

    async def work():
        from winrt.windows.devices.radios import Radio, RadioKind, RadioState

        want = RadioKind.WI_FI if kind == "wifi" else RadioKind.BLUETOOTH
        await Radio.request_access_async()
        for r in await Radio.get_radios_async():
            if r.kind == want:
                if turn is not None and (r.state == RadioState.ON) != turn:
                    await r.set_state_async(RadioState.ON if turn else RadioState.OFF)
                result["on"] = r.state == RadioState.ON

    def run():
        try:
            asyncio.run(work())
        except Exception as exc:
            log.info("radios: %s", exc)

    t = threading.Thread(target=run, daemon=True)  # its own event loop and COM apartment
    t.start()
    t.join(10)
    return result


def set_radio(kind: str, on: bool) -> bool | None:
    """Switch the Wi-Fi or the Bluetooth on or off: True if it is now as asked, None if the PC has no such radio."""
    if not IS_WINDOWS:
        return None
    got = _radios(kind, on)
    return None if not got else got["on"] == on


# ---- frozen programs ----------------------------------------------------------------------------------------


def frozen_programs() -> list[str]:
    """Programs whose window does not answer (Windows says «Non risponde»): their executable names."""
    if not IS_WINDOWS:
        return []
    import psutil
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: set[str] = set()
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.IsHungAppWindow(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                found.add(psutil.Process(pid.value).name())
            except psutil.Error:
                pass
        return True

    user32.EnumWindows(proc(each), 0)
    return sorted(found)


# ---- what Mingo can fix by itself, from the team's list ----------------------------------------------------

def restart_explorer() -> bool:
    """Restarts Esplora risorse (the taskbar, the Start menu, the desktop): open folders close, programs do not."""
    if not IS_WINDOWS:
        return False
    _run(["taskkill", "/f", "/im", "explorer.exe"])
    time.sleep(1.5)
    if not any(p.info["name"] and p.info["name"].lower() == "explorer.exe" for p in __import__("psutil").process_iter(["name"])):
        subprocess.Popen(["explorer.exe"], creationflags=NO_WINDOW)  # Windows restarts it by itself; if not, we do
    return True


def show_desktop_icons() -> bool:
    """«Mostra icone del desktop» back on (it is a setting of Explorer): applied by restarting Explorer."""
    if not IS_WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", 0,
                            winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                hidden = int(winreg.QueryValueEx(k, "HideIcons")[0])
            except OSError:
                hidden = 0
            if hidden:
                winreg.SetValueEx(k, "HideIcons", 0, winreg.REG_DWORD, 0)
    except OSError:
        return False
    return restart_explorer() if hidden else True

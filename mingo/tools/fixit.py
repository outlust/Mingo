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
    # the most specific first
    ("second_monitor", r"\b(?:secondo\s+(?:schermo|monitor|display)|altro\s+(?:schermo|monitor)|monitor\s+esterno|"
                       r"schermo\s+esterno|proiettore|televisore|tv|hdmi|doppio\s+schermo|(?:due|2)\s+schermi|(?:due|2)\s+monitor)\b",
     _BROKEN + r"|nero|segnale|vede|rilev|riconosc|collego|attacco|duplic|estend|mandar\w*|proiett\w*|trasmett\w*"),
    # «il monitor che ho attaccato resta nero»: the other screen, said by what was done to it
    ("second_monitor", r"\b(?:monitor|schermo|display)\s+che\s+ho\s+(?:attaccato|collegato|messo|aggiunto)\b",
     r"\b(?:nero|non\s+\w+|niente|spento|segnale|resta)\b"),
    ("display_rotated", r"\b(?:schermo|monitor|display|desktop|immagine|video|pc|computer|portatile|tutto)\b",
     r"\b(?:girat\w*|capovolt\w*|ruotat\w*|al\s+contrario|sottosopra|sotto\s+sopra|storto|in\s+verticale|di\s+lato|"
     r"a\s+testa\s+in\s+giu|ribaltat\w*|rovesciat\w*|di\s+traverso|in\s+orizzontale\s+storto|girato\s+di\s+lato)\b"),
    ("display_resolution", r"\b(?:schermo|monitor|display|desktop|tutto|scritte|testo|testi|icone|immagine|immagini|"
                           r"risoluzione|caratteri|finestre)\b",
     r"\b(?:sgranat\w*|sfocat\w*|pixelat\w*|a\s+quadretti|enorm\w*|gigant\w*|troppo\s+(?:grand\w*|piccol\w*)|"
     r"piccolissim\w*|minuscol\w*|sfuocat\w*|ingrandit\w*|zoomat\w*|tagliat\w*|non\s+entra|esce\s+fuori|sborda\w*|risoluzione|"
     r"stirat\w*|allungat\w*|schiacciat\w*|deformat\w*|non\s+(?:si\s+)?legg\w*|illeggibil\w*|"
     r"tutto\s+(?:grand\w*|piccol\w*|ingrandit\w*)|grandissim\w*|esc\w*\s+fuori|fuori\s+dallo\s+schermo)\b"),
    ("brightness", r"\b(?:luminosita|schermo|monitor|display|luce\s+dello\s+schermo)\b",
     r"\b(?:troppo\s+)?(?:scuro|scurissimo|buio|chiar\w*|luminos\w*|accecante|abbagliante|luminosita|giall\w*|"
     r"arancion\w*|caldo|scurit\w*)\b"),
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


# ---- screens -----------------------------------------------------------------------------------------------

class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", ctypes.c_ushort), ("dmDriverVersion", ctypes.c_ushort),
        ("dmSize", ctypes.c_ushort), ("dmDriverExtra", ctypes.c_ushort), ("dmFields", ctypes.c_uint32),
        ("dmPositionX", ctypes.c_long), ("dmPositionY", ctypes.c_long), ("dmDisplayOrientation", ctypes.c_uint32),
        ("dmDisplayFixedOutput", ctypes.c_uint32), ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short),
        ("dmFormName", ctypes.c_wchar * 32), ("dmLogPixels", ctypes.c_ushort), ("dmBitsPerPel", ctypes.c_uint32),
        ("dmPelsWidth", ctypes.c_uint32), ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
        ("dmDisplayFrequency", ctypes.c_uint32), ("dmICMMethod", ctypes.c_uint32), ("dmICMIntent", ctypes.c_uint32),
        ("dmMediaType", ctypes.c_uint32), ("dmDitherType", ctypes.c_uint32), ("dmReserved1", ctypes.c_uint32),
        ("dmReserved2", ctypes.c_uint32), ("dmPanningWidth", ctypes.c_uint32), ("dmPanningHeight", ctypes.c_uint32)]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("DeviceName", ctypes.c_wchar * 32), ("DeviceString", ctypes.c_wchar * 128),
                ("StateFlags", ctypes.c_uint32), ("DeviceID", ctypes.c_wchar * 128), ("DeviceKey", ctypes.c_wchar * 128)]


DM_ORIENTATION, DM_WIDTH, DM_HEIGHT, DM_FREQ = 0x80, 0x80000, 0x100000, 0x400000
ANGLES = {0: 0, 1: 90, 2: 180, 3: 270}


def screens() -> list[dict]:
    """The screens in use: [{"device", "name", "width", "height", "hz", "angle", "best": (w, h)}]."""
    if not IS_WINDOWS:
        return []
    user32 = ctypes.windll.user32
    out, i = [], 0
    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        i += 1
        if not dd.StateFlags & 1:  # DISPLAY_DEVICE_ATTACHED_TO_DESKTOP
            continue
        cur = DEVMODEW()
        cur.dmSize = ctypes.sizeof(cur)
        if not user32.EnumDisplaySettingsW(dd.DeviceName, -1, ctypes.byref(cur)):
            continue
        best, k = (0, 0), 0
        while True:
            m = DEVMODEW()
            m.dmSize = ctypes.sizeof(m)
            if not user32.EnumDisplaySettingsW(dd.DeviceName, k, ctypes.byref(m)):
                break
            k += 1
            if m.dmPelsWidth * m.dmPelsHeight > best[0] * best[1]:
                best = (m.dmPelsWidth, m.dmPelsHeight)
        w, h = cur.dmPelsWidth, cur.dmPelsHeight
        if cur.dmDisplayOrientation in (1, 3):
            w, h = h, w  # the modes are listed upright
        out.append({"device": dd.DeviceName, "name": dd.DeviceString, "width": w, "height": h,
                    "hz": cur.dmDisplayFrequency, "angle": ANGLES.get(cur.dmDisplayOrientation, 0), "best": best})
    return out


def _apply(device: str, mode: DEVMODEW) -> bool:
    return ctypes.windll.user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 1, None) == 0  # update registry


def straighten(device: str) -> bool:
    """The screen back upright (as Ctrl+Alt+↑ on many PCs)."""
    cur = DEVMODEW()
    cur.dmSize = ctypes.sizeof(cur)
    if not ctypes.windll.user32.EnumDisplaySettingsW(device, -1, ctypes.byref(cur)):
        return False
    if cur.dmDisplayOrientation == 0:
        return True
    if cur.dmDisplayOrientation in (1, 3):
        cur.dmPelsWidth, cur.dmPelsHeight = cur.dmPelsHeight, cur.dmPelsWidth
    cur.dmDisplayOrientation = 0
    cur.dmFields = DM_ORIENTATION | DM_WIDTH | DM_HEIGHT
    return _apply(device, cur)


def rotate(device: str, angle: int) -> bool:
    """For the checks: turn a screen (0, 90, 180, 270)."""
    cur = DEVMODEW()
    cur.dmSize = ctypes.sizeof(cur)
    ctypes.windll.user32.EnumDisplaySettingsW(device, -1, ctypes.byref(cur))
    new = {0: 0, 90: 1, 180: 2, 270: 3}[angle]
    if (cur.dmDisplayOrientation in (1, 3)) != (new in (1, 3)):
        cur.dmPelsWidth, cur.dmPelsHeight = cur.dmPelsHeight, cur.dmPelsWidth
    cur.dmDisplayOrientation = new
    cur.dmFields = DM_ORIENTATION | DM_WIDTH | DM_HEIGHT
    return _apply(device, cur)


def best_resolution(device: str) -> bool:
    """The screen's own resolution (the sharpest), keeping how it is turned."""
    cur = DEVMODEW()
    cur.dmSize = ctypes.sizeof(cur)
    user32 = ctypes.windll.user32
    if not user32.EnumDisplaySettingsW(device, -1, ctypes.byref(cur)):
        return False
    best, k = None, 0
    while True:
        m = DEVMODEW()
        m.dmSize = ctypes.sizeof(m)
        if not user32.EnumDisplaySettingsW(device, k, ctypes.byref(m)):
            break
        k += 1
        if best is None or (m.dmPelsWidth * m.dmPelsHeight, m.dmDisplayFrequency) > (best.dmPelsWidth * best.dmPelsHeight,
                                                                                    best.dmDisplayFrequency):
            best = m
    if best is None:
        return False
    w, h = best.dmPelsWidth, best.dmPelsHeight
    if cur.dmDisplayOrientation in (1, 3):
        w, h = h, w
    cur.dmPelsWidth, cur.dmPelsHeight, cur.dmDisplayFrequency = w, h, best.dmDisplayFrequency
    cur.dmFields = DM_WIDTH | DM_HEIGHT | DM_FREQ
    return _apply(device, cur)


def extend_screens() -> bool:
    """Use the second screen too (as Win+P → Estendi)."""
    if not IS_WINDOWS:
        return False
    try:
        subprocess.Popen(["DisplaySwitch.exe", "/extend"], creationflags=NO_WINDOW)
        return True
    except OSError:
        return False


def monitor_count() -> int:
    return ctypes.windll.user32.GetSystemMetrics(80) if IS_WINDOWS else 1  # SM_CMONITORS


def set_brightness(percent: int) -> bool:
    """Laptop screens (an external monitor has its own buttons)."""
    if not IS_WINDOWS:
        return False
    out = _ps("$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; "
              f"Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={int(percent)}}} "
              "| Out-Null; 'ok'")
    return "ok" in out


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

def windows_off_screen() -> int:
    """Brings back to the main screen the windows that are on no screen (left where a second monitor was)."""
    if not IS_WINDOWS:
        return 0
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    moved = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        if user32.GetWindow(hwnd, 4):  # owned windows (dialogs) follow their owner
            return True
        if not user32.MonitorFromWindow(hwnd, 0):  # MONITOR_DEFAULTTONULL: on no screen at all
            moved.append(hwnd)
        return True

    user32.EnumWindows(proc_type(each), 0)
    for i, hwnd in enumerate(moved):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetWindowPos(hwnd, 0, 80 + 30 * i, 80 + 30 * i, 0, 0, 0x0001 | 0x0004)  # NOSIZE | NOZORDER
        user32.SetForegroundWindow(hwnd)
    return len(moved)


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

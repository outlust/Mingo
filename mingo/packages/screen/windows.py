"""The screen on Windows: turned, blurred, the second monitor, brightness, windows left off screen. Each
fix_<id>(core) looks at the PC, fixes what is safe and answers; brightness(core, level) and the act_ buttons do
«alza la luminosità», «Rimetti la risoluzione», «Luminosità 80%», «Riporta le finestre». Below, the Windows calls
they use (user32 through ctypes, no extra library)."""
import ctypes
import re
import subprocess
import threading
import time

from mingo.core.answer import btn, checks, reply, settings_btn
from mingo.tools import fixit

BLUE_SCREEN = ("La schermata blu vuol dire che Windows si è fermato per un errore e poi riparte da solo. Se è successo "
               "una volta, non preoccuparti. Se capita spesso: stacca le chiavette e gli apparecchi attaccati da poco, fai "
               "gli aggiornamenti di Windows e, se continua, portalo da un tecnico con una foto della schermata.")


def fix_blue_screen(core) -> dict:
    """What Windows wrote about its last stops, with their codes (the pc package's crash_report); the advice alone
    when that package is switched off."""
    report = core.tool("crash_report")
    return report() if report else reply(BLUE_SCREEN)


# ---- looking and fixing, one problem each (they were the Assistant's _fix_<id>) ---------------------------

def fix_display_rotated(core) -> dict:
    turned = [s for s in screens() if s["angle"]]
    if not turned:
        return reply("Lo schermo risulta già dritto. Se lo vedi storto, prova Ctrl+Alt+Freccia su.",
                     {"type": "buttons", "buttons": [settings_btn("Impostazioni schermo", "display")]})
    fixed = [s for s in turned if straighten(s["device"])]
    if fixed:
        return reply("Fatto: ho raddrizzato lo schermo." + ("" if len(fixed) == len(turned) else
                     " Uno schermo non si è lasciato girare: usa Ctrl+Alt+Freccia su."), kind="ok")
    return reply("Non sono riuscito a girarlo: premi Ctrl+Alt+Freccia su, oppure scegli «Orizzontale» nella pagina "
                 "che ti apro.", {"type": "buttons", "buttons": [settings_btn("Impostazioni schermo", "display")]},
                 kind="warn")


def fix_display_resolution(core) -> dict:
    rows, buttons = [], []
    for s in screens():
        best = s["best"]
        ok = (s["width"], s["height"]) == best or (s["height"], s["width"]) == best
        rows.append((ok, f"{s['name']}: {s['width']}×{s['height']}" + ("" if ok else f" (consigliata {best[0]}×{best[1]})")))
        if not ok:
            buttons.append(btn(f"Rimetti {best[0]}×{best[1]}", "fix_resolution", {"device": s["device"]}, style="primary"))
    buttons.append(settings_btn("Ridimensiona testo e icone", "display"))
    if len(buttons) > 1:
        return reply("Lo schermo non è alla sua risoluzione: per questo è sgranato o sproporzionato. Rimetto quella "
                     "giusta?", checks(rows), {"type": "buttons", "buttons": buttons}, kind="warn")
    return reply("La risoluzione è già quella giusta. Se testo e icone sono troppo grandi o piccoli, cambia "
                 "«Ridimensionamento» (di solito 100%, 125% o 150%) nella pagina che ti apro.", checks(rows),
                 {"type": "buttons", "buttons": buttons})


def fix_second_monitor(core) -> dict:
    before = monitor_count()
    extend_screens()
    time.sleep(3)
    after = monitor_count()
    if after > 1:
        return reply(f"Fatto: ora uso {after} schermi, estesi uno accanto all'altro. Per duplicare l'immagine "
                     "premi Win+P e scegli «Duplica».", kind="ok")
    return reply("Windows non vede il secondo schermo. Controlla che sia acceso e sull'ingresso giusto (HDMI 1, "
                 "HDMI 2…), stacca e riattacca il cavo, poi premi Win+P e scegli «Estendi».",
                 {"type": "buttons", "buttons": [settings_btn("Impostazioni schermo", "display")]},
                 kind="warn" if before <= 1 else "info")


def fix_brightness(core) -> dict:
    return reply("Per la luminosità: sul portatile usa i tasti col sole (spesso con Fn), oppure il cursore nella "
                 "pagina che ti apro; un monitor esterno ha i suoi pulsanti. Se lo schermo è giallo la sera è la "
                 "«Luce notturna»: la puoi spegnere.",
                 {"type": "buttons", "buttons": [btn("Luminosità 80%", "fix_brightness", {"percent": 80}, style="primary"),
                                                 btn("Luminosità 40%", "fix_brightness", {"percent": 40}),
                                                 settings_btn("Luce notturna", "night_light")]})


# ---- the buttons: «Rimetti la risoluzione», «Luminosità 80%», «Riporta le finestre» (they were the Assistant's) ----

def act_fix_resolution(core, device: str) -> dict:
    if best_resolution(device):
        return reply(f"Ho cambiato la risoluzione. Si vede bene? Premi «Tieni»: se no, tra {TRY_SECONDS} secondi torno "
                     "a quella di prima.", {"type": "buttons", "buttons": [btn("Tieni", "keep_resolution",
                                                                              {"device": device}, style="primary")]})
    return reply("Non sono riuscito a cambiarla: sceglila nella pagina dello schermo.", kind="warn")


def act_keep_resolution(core, device: str) -> dict:
    if keep_resolution(device):
        return reply("Fatto: tengo la nuova risoluzione.", kind="ok")
    return reply("Era già tornata quella di prima: se vuoi riprova.", kind="info")


def act_fix_brightness(core, percent: int) -> dict:
    if set_brightness(int(percent)):
        return reply(f"Luminosità al {int(percent)}%.", kind="ok")
    return reply("Questo schermo non si regola da qui (un monitor esterno ha i suoi pulsanti).",
                 {"type": "buttons", "buttons": [settings_btn("Impostazioni schermo", "display")]}, kind="warn")


def act_fix_offscreen(core) -> dict:
    moved = windows_off_screen()
    if moved:
        return reply(f"Fatto: ho riportato {'una finestra' if moved == 1 else f'{moved} finestre'} nello schermo.", kind="ok")
    return reply("Non trovo finestre fuori dallo schermo. Se una non si vede, cliccala nella barra in basso e premi "
                 "Alt+Spazio, poi M, e muovila con le frecce.", kind="info")


# ---- «alza la luminosità» (it was the Assistant's _brightness) ------------------------------------------

def brightness(core, level: int | None = None, change: int = 0) -> dict:
    done = set_brightness(level, change)
    if done:
        return reply(f"Luminosità al {done[1]}%.", kind="ok") | {"back": {"action": "brightness_set", "args": {"level": done[0]}}}
    return reply("Questo schermo non si regola da qui: usa i tasti col sole (o i pulsanti del monitor).",
                 {"type": "buttons", "buttons": [settings_btn("Impostazioni schermo", "display")]}, kind="warn")


# ---- screens (they were in fixit.py) -------------------------------------------------------------------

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
    if not fixit.IS_WINDOWS:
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


def _apply(device: str, mode: DEVMODEW, flags: int = 1) -> bool:
    # flags: 1 = change and save it in the registry, 0 = change until restart, 2 = only test that it is possible
    return ctypes.windll.user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, flags, None) == 0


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
    cur.dmFields = DM_WIDTH | DM_HEIGHT | DM_FREQ
    old = DEVMODEW.from_buffer_copy(cur)
    cur.dmPelsWidth, cur.dmPelsHeight, cur.dmDisplayFrequency = w, h, best.dmDisplayFrequency
    # Not saved yet: an old monitor may not show a mode its driver lists, and stay black. As Windows does, it
    # goes back by itself unless «Tieni» is pressed (keep_resolution).
    if not _apply(device, cur, 2) or not _apply(device, cur, 0):
        return False
    _trying[device] = (old, cur)
    threading.Timer(TRY_SECONDS, _go_back, (device,)).start()
    return True


TRY_SECONDS = 15
_trying: dict[str, tuple[DEVMODEW, DEVMODEW]] = {}  # device -> (mode before, mode tried), until «Tieni» or the timer


def _go_back(device: str) -> None:
    tried = _trying.pop(device, None)
    if tried:
        _apply(device, tried[0], 0)


def keep_resolution(device: str) -> bool:
    tried = _trying.pop(device, None)
    return bool(tried) and _apply(device, tried[1])


def extend_screens() -> bool:
    """Use the second screen too (as Win+P → Estendi)."""
    if not fixit.IS_WINDOWS:
        return False
    try:
        subprocess.Popen(["DisplaySwitch.exe", "/extend"], creationflags=fixit.NO_WINDOW)
        return True
    except OSError:
        return False


def monitor_count() -> int:
    return ctypes.windll.user32.GetSystemMetrics(80) if fixit.IS_WINDOWS else 1  # SM_CMONITORS


def set_brightness(percent: int | None, change: int = 0) -> tuple[int, int] | None:
    """Laptop screens (an external monitor has its own buttons): to a level or, with none, a change from where it is. Before and now."""
    if not fixit.IS_WINDOWS:
        return None
    to = int(percent) if percent is not None else f"[Math]::Max(10, [Math]::Min(100, $b + {int(change)}))"
    out = fixit.ps("$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop | Select-Object -First 1; "
                   "$b = [int](Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness; "
                   f"$to = {to}; Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness=$to}} "
                   "| Out-Null; \"ok $b $to\"")
    done = re.search(r"ok (\d+) (\d+)", out)
    return (int(done[1]), int(done[2])) if done else None


def windows_off_screen() -> int:
    """Brings back to the main screen the windows that are on no screen (left where a second monitor was)."""
    if not fixit.IS_WINDOWS:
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

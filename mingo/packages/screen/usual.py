"""How the person keeps Windows (the user's idea, 2026-12-31): a picture of the settings at the first start, so that when «lo
schermo è strano» Mingo sees what is no longer as it was and puts back theirs, not those of a new Windows. Only settings that
are read and written in an instant and can be put back the same way; kept on this PC only (data_dir()/impostazioni.json)."""
import ctypes
import json
import logging
import re
import time
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

from mingo.core.config import data_dir, write_safely
from mingo.tools import fixit, pcdo

log = logging.getLogger(__name__)
FILE = "impostazioni.json"
WANTED = "volute"
KEPT = 0x01 | 0x02  # written for the next start too, and said to the open programs


# ---- reading and writing Windows ------------------------------------------------------------------------------------

def _spi(action: int, number: int = 0, value=None, flags: int = 0) -> bool:
    return bool(ctypes.windll.user32.SystemParametersInfoW(action, number, value, flags))


def _number(action: int) -> int:
    out = ctypes.c_int()
    if not _spi(action, 0, ctypes.byref(out)):
        raise OSError("SystemParametersInfo")
    return out.value


def _reg(path: str, name: str, default=0):
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except FileNotFoundError:
        return default


def _set_reg(path: str, name: str, value: int | None) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
        if value is None:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, value)


def _keys(*codes: int) -> None:
    for up in (0, 2):
        for code in codes if not up else reversed(codes):
            ctypes.windll.user32.keybd_event(code, 0, up, 0)
        time.sleep(0.08)


WIN, CTRL, ENTER, ESC = 0x5B, 0x11, 0x0D, 0x1B
_FILTER = r"Software\Microsoft\ColorFiltering"


def _set_filter(value: int) -> None:
    """0: off; otherwise the kind of filter + 1. Windows applies it only through its own keys, Win+Ctrl+C."""
    if value:
        _set_reg(_FILTER, "FilterType", value - 1)
    if bool(_reg(_FILTER, "Active")) == bool(value):
        return
    allowed = _reg(_FILTER, "HotkeyEnabled", None)
    _set_reg(_FILTER, "HotkeyEnabled", 1)
    time.sleep(0.3)
    _keys(WIN, CTRL, ord("C"))
    until = time.monotonic() + 3
    while bool(_reg(_FILTER, "Active")) != bool(value) and time.monotonic() < until:
        time.sleep(0.1)
    _set_reg(_FILTER, "HotkeyEnabled", allowed)


class _Flags(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("flags", wintypes.DWORD), ("rest", ctypes.c_byte * 32)]


def _flag(read: int, size: int) -> int:
    """Is it on? (sticky keys, filter keys, high contrast: the first bit of their flags)"""
    now = _Flags(size=size)
    if not _spi(read, size, ctypes.byref(now)):
        raise OSError("SystemParametersInfo")
    return now.flags & 1


def _set_flag(read: int, size: int, on: int) -> None:
    now = _Flags(size=size)
    _spi(read, size, ctypes.byref(now))
    now.flags = now.flags & ~1 | int(bool(on))
    _spi(read + 1, size, ctypes.byref(now), KEPT)


def _running(exe: str) -> int:
    import psutil

    return int(any((p.info["name"] or "").lower() == exe for p in psutil.process_iter(["name"])))


def _wallpaper() -> str:
    out = ctypes.create_unicode_buffer(520)
    _spi(0x73, 520, out)
    return out.value


def _bar_hidden(on: int | None = None) -> int:
    class Bar(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("hwnd", wintypes.HWND), ("msg", wintypes.UINT), ("edge", wintypes.UINT),
                    ("rect", wintypes.RECT), ("param", wintypes.LPARAM)]
    bar = Bar(size=ctypes.sizeof(Bar))
    call = ctypes.windll.shell32.SHAppBarMessage
    state = call(4, ctypes.byref(bar))  # ABM_GETSTATE
    if on is not None:
        bar.param = state & ~1 | on
        call(10, ctypes.byref(bar))  # ABM_SETSTATE
    return state & 1


# ---- the settings ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Setting:
    id: str
    name: str  # after «ho rimesso come prima: …»
    said: str  # what the person says of it, on the plain words
    read: Callable
    write: Callable
    usual: object = 0  # of a new Windows: to say when it is odd even though it was like this at the first look
    area: str = "schermo"  # «lo schermo è strano», «il mouse è strano»: looked at together
    quiet: bool = False  # Windows may change it by itself: only when named
    live: bool = False  # a key pressed just now, not a habit: never in the picture, only in WISHES
    odd: bool = False  # nearly always switched on by mistake: proposed also when it was already so at the first look


_THEME = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
SETTINGS = [
    Setting("colors", "i colori dello schermo", r"color[ei]|bianco\s+e\s+nero|grigi\w*|invertit\w*|negativo", lambda: _reg(_FILTER, "Active") and _reg(_FILTER, "FilterType") + 1,
            _set_filter, odd=True),
    Setting("contrast", "il contrasto elevato", r"contrast\w*|color[ei]|scritte|ner[oa]", lambda: _flag(0x42, 16),
            lambda on: _set_flag(0x42, 16, on), odd=True),
    Setting("magnifier", "la lente d'ingrandimento", r"lente|ingrandit\w*|ingrandisc\w*|enorm\w*|gigant\w*|zoom\w*|grand\w*", lambda: _running("magnify.exe"),
            lambda on: None if on else _keys(WIN, ESC), odd=True),
    Setting("narrator", "la voce di Windows che legge lo schermo", r"voce|legge|parla\w*|narrator|assistente\s+vocale", lambda: _running("narrator.exe"),
            lambda on: None if on else _keys(WIN, CTRL, ENTER), odd=True),
    Setting("theme", "il tema chiaro o scuro", r"tema|scur\w*|chiar\w*|color[ei]|ner[oa]|bianc[oa]", lambda: _reg(_THEME, "AppsUseLightTheme", 1),
            lambda light: pcdo.set_theme(not light), usual=1),
    Setting("wallpaper", "lo sfondo", r"sfondo", _wallpaper, lambda path: _spi(0x14, 0, path, KEPT), usual=None, quiet=True),
    Setting("taskbar", "la barra in basso", r"barra", _bar_hidden, _bar_hidden),
    Setting("buttons", "i tasti del mouse, che erano scambiati", r"tast[oi]|scambiat\w*|invertit\w*|contrario|destro|sinistro", lambda: ctypes.windll.user32.GetSystemMetrics(23),
            lambda on: _spi(0x21, on, None, KEPT), area="mouse", odd=True),
    Setting("speed", "la velocità del mouse", r"veloc\w*|lent\w*|scatta\w*|scappa|schizza", lambda: _number(0x70),
            lambda v: _spi(0x71, 0, ctypes.c_void_p(v), KEPT), usual=10, area="mouse"),
    Setting("trails", "la scia del puntatore", r"scia|scie|strisci\w*", lambda: max(0, _number(0x5E) - 1), lambda v: _spi(0x5D, v + 1 if v else 0, None, KEPT),
            area="mouse", odd=True),
    Setting("double_click", "la velocità del doppio clic", r"doppio\s+clic\w*", lambda: ctypes.windll.user32.GetDoubleClickTime(),
            lambda v: _spi(0x20, v, None, KEPT), usual=500, area="mouse"),
    Setting("wheel", "la rotellina del mouse", r"rotell\w*|scorr\w*|scroll\w*", lambda: _number(0x68), lambda v: _spi(0x69, v, None, KEPT), usual=3, area="mouse"),
    Setting("sticky", "i tasti permanenti", r"tast[oi]|maiuscol\w*|ctrl|incastrat\w*|permanenti|premut\w*", lambda: _flag(0x3A, 8), lambda on: _set_flag(0x3A, 8, on), area="tastiera", odd=True),
    Setting("slow_keys", "il filtro dei tasti, che li rendeva lenti", r"tast[oi]|lent\w*|ritardo|subito|rispond\w*|scriv\w*", lambda: _flag(0x32, 24),
            lambda on: _set_flag(0x32, 24, on), area="tastiera", odd=True),
]


def _screen_changed() -> None:
    out = ctypes.c_ulong()
    for what in ("TraySettings", "ImmersiveColorSet"):  # the open programs look again
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, what, 2, 1000, ctypes.byref(out))
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x1000, None, None)  # the desktop too


def _power(group: str, item: str, values: list | None = None) -> list:
    """[plugged in, on battery] of the power plan in use, in seconds or as Windows numbers them; `values` writes them."""
    import uuid

    dll, scheme = ctypes.windll.powrprof, ctypes.c_void_p()
    ids = [(ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(g).bytes_le) for g in (group, item)]
    if dll.PowerGetActiveScheme(None, ctypes.byref(scheme)):
        raise OSError("PowerGetActiveScheme")
    try:
        out = []
        for n, kind in enumerate(("AC", "DC")):
            if values is not None and getattr(dll, f"PowerWrite{kind}ValueIndex")(None, scheme, ctypes.byref(ids[0]), ctypes.byref(ids[1]), values[n]):
                raise OSError("PowerWriteValueIndex")
            v = wintypes.DWORD()
            if getattr(dll, f"PowerRead{kind}ValueIndex")(None, scheme, ctypes.byref(ids[0]), ctypes.byref(ids[1]), ctypes.byref(v)):
                raise OSError("PowerReadValueIndex")
            out.append(v.value)
        if values is not None:
            dll.PowerSetActiveScheme(None, scheme)
        return out
    finally:
        ctypes.windll.kernel32.LocalFree(scheme)


def _power_setting(group: str, item: str) -> dict:
    return {"read": lambda: _power(group, item), "write": lambda v: _power(group, item, v)}


def _printer() -> str:
    size = wintypes.DWORD(520)
    out = ctypes.create_unicode_buffer(520)
    return out.value if ctypes.WinDLL("winspool.drv").GetDefaultPrinterW(out, ctypes.byref(size)) else ""


def _one_click(on: int | None = None) -> int:
    state = (ctypes.c_uint32 * 16)()  # SHELLSTATE: the sixth bit is «two clicks to open»
    call = ctypes.windll.shell32.SHGetSetSettings
    call(ctypes.byref(state), 0x80, False)
    if on is not None:
        state[0] = state[0] & ~0x20 | (0 if on else 0x20)
        call(ctypes.byref(state), 0x80, True)
    return int(not state[0] & 0x20)


def _set_proxy(on: int) -> None:
    _set_reg(_NET, "ProxyEnable", on)
    for option in (39, 37):  # changed, and read it again: the open browsers too
        ctypes.windll.wininet.InternetSetOptionW(None, option, None, 0)


def _set_pointer(size: int) -> None:
    _spi(0x2029, 0, ctypes.c_void_p(size), KEPT)
    _set_reg(r"Control Panel\Cursors", "CursorBaseSize", size)
    _set_reg(r"Software\Microsoft\Accessibility", "CursorSize", max(1, (size - 16) // 16))


def _lock(code: int) -> dict:
    def on() -> int:
        return ctypes.windll.user32.GetKeyState(code) & 1

    return {"read": on, "write": lambda v: None if on() == v else _keys(code)}


_NET = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
_CONTENT = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
_ADS = [(_CONTENT, n) for n in ("SystemPaneSuggestionsEnabled", "SoftLandingEnabled", "SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled", "SubscribedContent-338393Enabled",
                                "SubscribedContent-353694Enabled", "SubscribedContent-353696Enabled", "RotatingLockScreenOverlayEnabled")] + [
    (r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", n) for n in ("Start_IrisRecommendations", "ShowSyncProviderNotifications")]
_VIDEO, _SLEEP, _LID = (("7516b95f-f776-4464-8c53-06167f40cc99", "3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e"), ("238c9fa8-0aad-41ed-83f4-97be242c8f20", "29f6c1db-86da-48c5-9fdb-f2b67b1f44da"),
                        ("4f971e89-eebd-4455-a8de-9e59040e7347", "5ca83367-6e45-459f-a27b-476b1d01c936"))
_NEVER = r"(?!)"  # said only in WISHES
_POINTER = r"(?=.*\b(?:mouse|puntatore|freccia|freccina|cursore|clic\w*)\b)"

SETTINGS += [
    Setting("screen_off", "dopo quanto si spegne lo schermo", r"^(?=.*\b(?:schermo|monitor)\b)(?=.*\bspegn\w*\b)(?=.*\b(?:presto|subito|sol[oa]|sempre|continu\w*|mai|minut\w*)\b)", **_power_setting(*_VIDEO), usual=None),
    Setting("sleep", "dopo quanto il PC va in sospensione", r"standby|stand\s+by|sospen\w*|addorment\w*", **_power_setting(*_SLEEP), usual=None),
    Setting("lid", "cosa fa il PC quando chiudi il coperchio", r"coperchio|(?:chiudo|abbasso)\s+(?:lo\s+schermo|il\s+portatile)", **_power_setting(*_LID), usual=None),
    Setting("printer", "la stampante predefinita", r"^(?=.*\bstampa\w*\b)(?=.*\b(?:predefinit\w*|sbagliat\w*|altr[ao]|cambiat\w*)\b)", _printer,
            lambda name: ctypes.WinDLL("winspool.drv").SetDefaultPrinterW(name), usual=None, quiet=True),
    Setting("proxy", "il proxy di internet", r"proxy", lambda: _reg(_NET, "ProxyEnable"), _set_proxy),
    Setting("one_click", "l'apertura con un clic solo", r"^(?=.*\bclic\w*\b)(?=.*\b(?:un|uno|solo|singolo|due|doppio)\b)(?=.*\b(?:apr\w*|file|cartell\w*|icon\w*)\b)", _one_click, _one_click),
    Setting("pointer_size", "la grandezza del puntatore", rf"^{_POINTER}(?=.*\b(?:grand\w*|enorm\w*|gigant\w*|piccol\w*|minuscol\w*|grandezza|dimension\w*)\b)",
            lambda: _reg(r"Control Panel\Cursors", "CursorBaseSize", 32), _set_pointer, usual=32, area="mouse"),
    Setting("sonar", "i cerchi attorno al puntatore", rf"^{_POINTER}(?=.*\bcerch\w*\b)", lambda: _number(0x101C), lambda v: _spi(0x101D, 0, ctypes.c_void_p(v), KEPT), area="mouse"),
    Setting("click_lock", "il blocco del clic", rf"^{_POINTER}(?=.*\b(?:trascina\w*|selezion\w*|attacca\w*|incollat\w*|premut\w*|bloccat\w*)\b)", lambda: _number(0x101E),
            lambda v: _spi(0x101F, 0, ctypes.c_void_p(v), KEPT), area="mouse", odd=True),
    Setting("mouse_keys", "il mouse mosso coi numeri della tastiera", r"^(?=.*\b(?:tastierino|numeri|numerico)\b)", lambda: _flag(0x36, 28), lambda on: _set_flag(0x36, 28, on), area="tastiera", odd=True),
    Setting("lock_beeps", "i bip dei tasti di blocco", r"bip|beep|fischi\w*", lambda: _flag(0x34, 8), lambda on: _set_flag(0x34, 8, on), area="tastiera", odd=True),
    Setting("key_delay", "l'attesa prima che un tasto si ripeta", r"^(?=.*\b(?:tast\w*|letter\w*)\b)(?=.*\b(?:ripet\w*|doppi\w*|due\s+volte)\b)", lambda: _number(0x16),
            lambda v: _spi(0x17, v, None, KEPT), usual=1, area="tastiera"),
    Setting("key_speed", "la velocità con cui un tasto si ripete", r"^(?=.*\b(?:tast\w*|letter\w*)\b)(?=.*\bripet\w*\b)", lambda: _number(0x0A), lambda v: _spi(0x0B, v, None, KEPT), usual=31, area="tastiera"),
    Setting("animations", "le animazioni delle finestre", r"animazion\w*", lambda: _number(0x1042), lambda v: _spi(0x1043, 0, ctypes.c_void_p(v), KEPT), usual=1),
    Setting("screensaver", "il salvaschermo", r"screen\s*saver|salvaschermo", lambda: _number(0x10), lambda v: _spi(0x11, v, None, KEPT), usual=1),
    Setting("captions", "i sottotitoli in diretta", r"sottotitol\w*|scritte\s+(?:che\s+)?(?:compaiono|appaiono|escono)\s+(?:mentre|quando)", lambda: _running("livecaptions.exe"), lambda on: None if on else _keys(WIN, CTRL, ord("L")), odd=True),
    Setting("screen_keyboard", "la tastiera sullo schermo", r"^(?=.*\btastiera\b)(?=.*\b(?:sullo|nello|dallo|a)\s+schermo\b|.*\bvirtuale\b)", lambda: _running("osk.exe"),
            lambda on: None if on else _keys(WIN, CTRL, ord("O")), odd=True),
    Setting("ads", "i consigli e le pubblicità di Windows", r"^(?=.*\b(?:pubblicita|consigli|suggerimenti)\b)(?=.*\b(?:windows|start|menu|pc|computer)\b)(?!.*\b(?:dammi|dimmi|crea\w*|scriv\w*|per)\b)", lambda: [_reg(p, n, 1) for p, n in _ADS],
            lambda values: [_set_reg(p, n, v) for (p, n), v in zip(_ADS, values)], usual=[1] * len(_ADS), quiet=True),
    Setting("caps", "il blocco delle maiuscole", _NEVER, **_lock(0x14), area="tastiera", live=True),
    Setting("num", "il blocco dei numeri", _NEVER, **_lock(0x90), area="tastiera", live=True),
]

# The settings of Windows that are one number in the registry, one line each: id, name, what is said of it, key, value, of a new
# Windows. A new line is all it takes to add one.
_ADVANCED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
_TOUCH = r"Software\Microsoft\Windows\CurrentVersion\PrecisionTouchPad"
_DESKTOP = r"Software\Microsoft\Windows\CurrentVersion\Explorer\HideDesktopIcons\NewStartPanel"
_BAR = r"(?=.*\b(?:barra|start|icon\w*|app|programmi|basso|sotto|windows)\b)"
_MOVED = r"(?=.*\b(?:centro|central\w*|centrat\w*|sinistra|destra|spostat\w*|lato|angolo|posizione|posto|cambiat\w*|divers\w*)\b)"
_FILES = r"(?=.*\b(?:file|nomi|nome|estension\w*|cartell\w*)\b)"
_GONE = r"(?=.*\b(?:sparit\w*|scompars\w*|non|manca\w*|nascost\w*|rimetti\w*|dov\s+e|dove|perso|persa|tolt\w)\b)"
IN_THE_REGISTRY = [
    ("bar_side", "la posizione delle icone nella barra in basso", rf"^{_BAR}{_MOVED}", _ADVANCED, "TaskbarAl", 1),
    ("bar_search", "la ricerca nella barra in basso", rf"^(?=.*\b(?:lente|ricerca|cerca)\b)(?=.*\b(?:barra|basso|start)\b){_GONE}", r"Software\Microsoft\Windows\CurrentVersion\Search", "SearchboxTaskbarMode", 2),
    ("bar_views", "il pulsante delle finestre aperte nella barra", rf"^(?=.*\b(?:pulsante|tasto|visualizzazione)\b)(?=.*\b(?:finestre|attivita)\b){_GONE}", _ADVANCED, "ShowTaskViewButton", 1),
    ("bar_groups", "i programmi raggruppati nella barra", r"^(?=.*\b(?:barra|programmi|finestre|icone)\b)(?=.*\b(?:raggruppat\w*|separat\w*|unit\w|etichett\w*|scritt[ae])\b)", _ADVANCED, "TaskbarGlomLevel", 0),
    ("bin_icon", "il cestino sul desktop", rf"^(?=.*\bcestino\b){_GONE}", _DESKTOP, "{645FF040-5081-101B-9F08-00AA002F954E}", 0),
    ("pc_icon", "l'icona «Questo PC» sul desktop", rf"^(?=.*\b(?:questo|mio|risorse\s+del)\s+(?:pc|computer)\b)(?=.*\b(?:desktop|icona)\b){_GONE}", _DESKTOP, "{20D04FE0-3AEA-1069-A2D8-08002B30309D}", 1),
    ("explorer_page", "la pagina con cui si apre Esplora file", r"^(?=.*\b(?:esplora|cartelle)\b)(?=.*\b(?:si\s+apr\w*|parte)\b)(?=.*\b(?:su|home|questo\s+pc|accesso\s+rapido|onedrive)\b)", _ADVANCED, "LaunchTo", 2),
    ("print_key", "il tasto Stamp", r"^(?=.*\btast\w*\b)(?=.*\b(?:stamp|print|cattura)\b)", r"Control Panel\Keyboard", "PrintScreenKeyForSnippingEnabled", 1),
    ("clock_seconds", "i secondi nell'orologio", r"^(?=.*\b(?:orologio|ora)\b)(?=.*\bsecondi\b)", _ADVANCED, "ShowSecondsInSystemClock", 0),
    ("desktop_icons", "le icone del desktop", rf"^(?=.*\b(?:icon\w*|desktop)\b)(?=.*\b(?:desktop|scrivania)\b){_GONE}", _ADVANCED, "HideIcons", 0),
    ("extensions", "la fine dei nomi dei file (.pdf, .docx)", rf"^{_FILES}(?=.*\b(?:estension\w*|fine\s+(?:dei|del)\s+nom\w+)\b)", _ADVANCED, "HideFileExt", 1),
    ("hidden_files", "i file nascosti, che ora si vedono", rf"^{_FILES}(?=.*\b(?:nascost\w*|trasparent\w*|stran\w*|sbiadit\w*|chiari)\b)", _ADVANCED, "Hidden", 2),
    ("see_through", "la trasparenza delle finestre", r"trasparen\w*", _THEME, "EnableTransparency", 1),
    ("bar_colour", "il colore della barra e di Start", r"^(?=.*\b(?:barra|start)\b)(?=.*\bcolor\w*\b)", _THEME, "ColorPrevalence", 0),
    ("touchpad", "il touchpad", r"^(?=.*\b(?:touchpad|tappetino)\b)", _TOUCH, "AADisabled", 0),
    ("touch_scroll", "il verso dello scorrimento del touchpad", r"^(?=.*\b(?:touchpad|tappetino|dita|pagina|scorr\w*)\b)(?=.*\b(?:contrario|rovesci\w*|invertit\w*|sbagliat\w*)\b)", _TOUCH, "ScrollDirection", 0),
    ("snap", "le finestre che si agganciano ai lati", r"^(?=.*\bfinestr\w*\b)(?=.*\b(?:lat[oi]|agganci\w*|affianc\w*|meta)\b)", _ADVANCED, "SnapAssist", 1),
]


def _write_reg(path: str, name: str, value) -> None:
    _set_reg(path, name, value)
    if name == "HideIcons":  # Explorer reads it only when it starts
        fixit.restart_explorer()
        return
    _screen_changed()


SETTINGS += [Setting(i, name, said, lambda p=path, v=value, d=new: _reg(p, v, d), lambda x, p=path, v=value: _write_reg(p, v, x), usual=new,
                     area="mouse" if path == _TOUCH else "schermo") for i, name, said, path, value, new in IN_THE_REGISTRY]
BY_ID = {s.id: s for s in SETTINGS}


# What is wanted, whatever the picture says: (setting, the words, the new value from the one of now, what Mingo says after).
# Nothing to change (it is already so): the request goes on, to the guides and the AI.
_OFF = r"\b(?:togli\w*|leva\w*|disattiva\w*|spegni\w*|elimina\w*|nascondi\w*|basta|non\s+(?:voglio|vorrei)|voglio\s+(?:togliere|levare)|senza|troppe?)\b"
_ON = r"\b(?:mostra\w*|fammi\s+vedere|fai\s+vedere|metti\w*|rimetti\w*|attiva\w*|accendi\w*|riattiva\w*|voglio(?:\s+vedere)?|vorrei(?:\s+vedere)?)\b"
_LONGER = 30 * 60
WISHES = [
    ("screen_off", r"\b(?:schermo|monitor)\b.*\b(?:si\s+spegne|spegnersi)\b.*\b(?:troppo\s+(?:presto|in\s+fretta|spesso)|subito|dopo\s+(?:poco|un\s+minuto|pochi\s+minuti)|continuamente|di\s+continuo)\b",
     lambda v: [x and max(x, _LONGER) for x in v], "Fatto: adesso lo schermo si spegne solo se non tocchi il PC per almeno mezz'ora."),
    ("sleep", r"\b(?:pc|computer|portatile)\s+(?:si\s+(?:sospende|addormenta)|(?:va|entra|si\s+mette)\s+in\s+(?:standby|stand\s+by|sospensione))\s+(?:da\s+sol\w|troppo\s+presto|subito|sempre|continuamente|di\s+continuo)\b",
     lambda v: [0, v[1] and max(v[1], _LONGER)], "Fatto: attaccato alla corrente il PC non va più in sospensione da solo; a batteria aspetta almeno mezz'ora."),
    ("lid", r"\bnon\s+(?:voglio\s+che\s+)?(?:si\s+)?(?:spenga|spegnere|spegnerti|sospenda|sospendere)\b.*\b(?:quando|se)\s+(?:chiudo|abbasso)\b", lambda v: [0, v[1]],
     "Fatto: attaccato alla corrente, il PC resta acceso anche col coperchio chiuso. A batteria fa come prima, per non scaldarsi in borsa."),
    ("lid", r"\bnon\s+si\s+(?:spegne|sospende)\b.*\b(?:quando|se)\s+(?:chiudo|abbasso)\b", lambda v: [x or 1 for x in v], "Fatto: adesso quando chiudi il coperchio il PC va in sospensione."),
    ("proxy", r"\bproxy\b.*\b(?:blocca|non\s+(?:va|funziona|risponde))\b|" + _OFF + r".*\bproxy\b", lambda v: 0, "Fatto: ho spento il proxy. Se è il PC del lavoro e qualcosa non va più, premi «Annulla»."),
    ("one_click", r"\bsi\s+apr\w*\b.*\bcon\s+un\s+(?:solo\s+|singolo\s+)?clic\w*\b", lambda v: 0, "Fatto: adesso file e cartelle si aprono con due clic."),
    ("pointer_size", _POINTER + r".*\b(?:(?:troppo\s+)?piccol\w*|minuscol\w*|piu\s+grand\w*|non\s+(?:lo|la)\s+vedo)\b", lambda v: 64 if v == 32 else v, "Fatto: il puntatore è più grande."),
    ("pointer_size", _POINTER + r".*\b(?:enorm\w*|gigant\w*|troppo\s+grand\w*|piu\s+piccol\w*)\b", lambda v: 32, "Fatto: il puntatore è tornato della misura normale."),
    ("screensaver", _OFF + r".*\b(?:screen\s*saver|salvaschermo)\b|\b(?:screen\s*saver|salvaschermo)\b.*\b(?:parte|sempre|continuamente)\b", lambda v: 0, "Fatto: il salvaschermo non parte più."),
    ("animations", _OFF + r".*\banimazion\w*\b", lambda v: 0, "Fatto: ho tolto le animazioni delle finestre."),
    ("animations", _ON + r".*\banimazion\w*\b(?!.*\b(?:diapositiv\w*|slide|presentazion\w*)\b)|\banimazion\w*\b.*\bsparit\w*\b", lambda v: 1, "Fatto: ho rimesso le animazioni delle finestre."),
    ("ads", rf"(?:{_OFF}).*\bpubblicita\b.*\b(?:windows|start|menu|pc|computer)\b", lambda v: [0] * len(v), "Fatto: ho spento i consigli e le pubblicità di Windows. Quelle dei siti internet restano."),
    ("caps", r"\bscriv\w*\s+(?:solo\s+|sempre\s+|tutto\s+)*(?:in\s+)?maiuscol\w*$|\b(?:bloc\w+|tasto)\s+(?:delle\s+)?maiuscol\w*\b.*\b(?:attiv\w|acces\w|inserit\w|bloccat\w)\b", lambda v: 0,
     "Fatto: ho tolto il blocco delle maiuscole."),
    ("num", r"\b(?:tastierino|numeri\s+(?:a\s+destra|della\s+tastiera))\b.*\bnon\b", lambda v: 1, "Fatto: ho riacceso il tastierino dei numeri (tasto Bloc Num)."),
    ("bin_icon", r"\bcestino\b.*\b(?:sparit\w|scompars\w|non\s+(?:c\s+e|si\s+vede))\b|\bnon\s+(?:trovo|vedo|ho)\s+piu\s+il\s+cestino\b|" + _ON + r"\s+(?:di\s+nuovo\s+)?il\s+cestino\b.*\bdesktop\b", lambda v: 0,
     "Fatto: il cestino è di nuovo sul desktop."),
    ("pc_icon", rf"(?:{_ON}|\bmanca|\bnon\s+(?:trovo|vedo)|\bsparit\w).*\b(?:questo\s+(?:pc|computer)|(?:mio|risorse\s+del)\s+computer)\b.*\bdesktop\b|\b(?:manca|sparit\w)\s+l?\s*(?:icona\s+)?(?:di\s+)?questo\s+pc\b", lambda v: 0,
     "Fatto: «Questo PC» è sul desktop."),
    ("explorer_page", r"\besplora\s+(?:file|risorse)\b.*\b(?:si\s+apr\w*|parte)\b.*\b(?:onedrive|home|accesso\s+rapido)\b", lambda v: 1, "Fatto: Esplora file adesso si apre su «Questo PC»."),
    ("print_key", r"\b(?:stamp|print)\b.*\b(?:apre|parte)\b.*\b(?:ritagli\w*|cattura)\b", lambda v: 0, "Fatto: il tasto Stamp copia tutto lo schermo, senza aprire il ritaglio. Se non cambia subito, riavvia il PC."),
    ("clock_seconds", rf"(?:{_ON}).*\bsecondi\b.*\borologio\b", lambda v: 1, "Fatto: l'orologio mostra anche i secondi."),
    ("clock_seconds", rf"(?:{_OFF}).*\bsecondi\b.*\borologio\b", lambda v: 0, "Fatto: l'orologio non mostra più i secondi."),
    ("extensions", rf"(?:{_ON}).*\bestension\w*\b.*\b(?:file|nomi)\b", lambda v: 0, "Fatto: adesso vedi come finisce il nome dei file (.pdf, .docx)."),
    ("extensions", rf"(?:{_OFF}).*\bestension\w*\b.*\b(?:file|nomi)\b", lambda v: 1, "Fatto: la fine dei nomi dei file non si vede più."),
    ("hidden_files", rf"(?:{_ON}).*\b(?:file|cartelle)\s+nascost\w\b", lambda v: 1, "Fatto: adesso si vedono anche i file nascosti. Sono quelli più chiari: meglio non cancellarli."),
    ("hidden_files", r"\b(?:nascondi|non\s+(?:voglio|mostrare|far\s+vedere))\b.*\bfile\s+nascosti\b", lambda v: 2, "Fatto: i file nascosti non si vedono più."),
    ("see_through", rf"(?:{_OFF}).*\btrasparen\w*\b.*\b(?:finestre|windows|barra|menu)\b", lambda v: 0, "Fatto: ho tolto la trasparenza."),
]


# clear enough by name to be asked about when the words say which one but not what is wanted
ASKED = {"screen_off", "sleep", "lid", "proxy", "one_click", "pointer_size", "screensaver", "ads", "bin_icon", "pc_icon", "explorer_page", "extensions", "clock_seconds"}
_ELSE = r"\b(?:slide|diapositiv\w*|presentazion\w*|rinomina\w*|cerca\w*|trova\w*|apri\w*|crea\w*|scriv\w*|svuota\w*|sposta\w*|converti\w*|ricorda\w*|sospendi\w*)\b"


def wish(text: str) -> tuple | None:
    """(setting, value to write, what to say) of a complaint or an order that wants one, only when it is not so already.
    What to say None: the words name the setting and no more, to be asked."""
    if re.match(r"(?:come\s+(?:si|posso|faccio|mai)|cosa|cos|che\s+cos|a\s+(?:cosa|che)|quando\s+(?:devo|serve|conviene)|conviene|e\s+meglio)\b", text):
        return None
    for i, words, new, say in WISHES:
        if re.search(words, text):
            try:
                value = BY_ID[i].read()
            except Exception:
                log.warning("setting %s not read", i, exc_info=True)
                return None
            if new(value) != value:
                return i, new(value), say
    if re.search(_ELSE, text):
        return None
    for i, _, new, _ in WISHES:
        if i in ASKED and re.search(rf"\b(?:{BY_ID[i].said})\b", text):
            try:
                value = BY_ID[i].read()
            except Exception:
                continue
            if new(value) != value:
                return i, new(value), None
    return None


def spoken_of(text: str) -> dict:
    """The settings really changed that these words are about: what is different on the PC says what the person means, however
    they say it. The words first: the PC is looked at only when one is named."""
    named = [s.id for s in SETTINGS if re.search(rf"\b(?:{s.said})\b", text)]
    return {i: was for i, was in changed().items() if i in named} if named else {}


def now() -> dict:
    found = {}
    for s in SETTINGS:
        if s.live:
            continue
        try:
            found[s.id] = s.read()
        except Exception:  # one that this Windows does not have: the others all the same
            log.warning("setting %s not read", s.id, exc_info=True)
    return found


def saved() -> dict:
    try:
        return json.loads((data_dir() / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(only: list[str] | None = None, wanted: bool = False) -> None:
    """The picture of now; `only`: just these (Mingo changed them because the person asked: «metti il tema scuro»).
    wanted: the person said they are fine so, also those nearly always on by mistake (the mouse of who is left-handed)."""
    if not fixit.IS_WINDOWS:
        return
    seen = now()
    kept = saved() | {k: v for k, v in seen.items() if only is None or k in only}
    if wanted:
        kept[WANTED] = sorted({s.id for s in SETTINGS if s.id in seen and (only is None or s.id in only)} | set(kept.get(WANTED, [])))
    write_safely(data_dir() / FILE, json.dumps(kept, ensure_ascii=False))


def first_look() -> None:
    """At the start: what is not known yet (all, the first time)."""
    if fixit.IS_WINDOWS:
        kept = saved()
        missing = [s.id for s in SETTINGS if s.id not in kept and not s.live]
        if missing:
            save(missing)


def changed() -> dict:
    """{id: how it was} of what is not as the person keeps it, or is on by mistake since before Mingo."""
    kept, seen = saved(), now()
    out = {}
    for s in SETTINGS:
        if s.id not in seen:
            continue
        was = kept.get(s.id, seen[s.id])
        if seen[s.id] != was:
            out[s.id] = was
        elif s.odd and seen[s.id] != s.usual and s.id not in kept.get(WANTED, []):
            out[s.id] = s.usual
    return out


def about(text: str, ids: dict) -> list[str]:
    """Those of `ids` the words speak of; none by name: those of the thing said to be strange, or all."""
    named = [i for i in ids if re.search(rf"\b(?:{BY_ID[i].said})\b", text)]
    if named:
        return named
    areas = [a for a, rx in (("mouse", r"mouse|puntatore|freccia"), ("tastiera", r"tastiera|tast[oi]"), ("schermo", r"schermo|monitor|desktop"))
             if re.search(rf"\b(?:{rx})\b", text)]
    # not the wallpaper, that Windows may change by itself every day: only when named
    return [i for i in ids if not BY_ID[i].quiet and (not areas or BY_ID[i].area in areas)]


def put_back(values: dict) -> list[str]:
    """Writes them, and says which ones Windows really took."""
    done = []
    for i, value in values.items():
        if i in BY_ID:
            try:
                BY_ID[i].write(value)
                until = time.monotonic() + 2
                while (ok := BY_ID[i].read() == value) is False and time.monotonic() < until:
                    time.sleep(0.1)
                if ok:
                    done.append(i)
            except Exception:
                log.exception("setting %s not put back", i)
    if done:
        save(done)
    return done

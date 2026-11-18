"""The PC and Windows: updates, battery, the clock, programs that froze, the desktop icons. Each fix_<id>(core)
looks at the PC or says the steps; act_show_desktop_icons is the «Mostra le icone» button. Below, the Windows calls
they use (user32 through ctypes, the registry)."""
import ctypes

from mingo.core.answer import btn, reply, settings_btn
from mingo.tools import fixit


# ---- looking and fixing, one problem each (they were the Assistant's _fix_<id>) ---------------------------

def fix_updates(core) -> dict:
    return reply("Gli aggiornamenti bloccati di solito ripartono così: 1) riavvia il PC; 2) nella pagina che ti apro "
                 "premi «Verifica disponibilità aggiornamenti»; 3) lascia il PC acceso e collegato alla corrente. Se è "
                 "fermo da ore sulla stessa percentuale, spegnilo tenendo premuto il tasto e riaccendilo.",
                 {"type": "buttons", "buttons": [settings_btn("Windows Update", "update")]})


def fix_battery(core) -> dict:
    return reply("Per la batteria: controlla che il caricabatterie sia quello giusto e ben inserito (la spia si "
                 "accende?), poi attiva «Risparmio batteria» e abbassa la luminosità. Se resta ferma a una percentuale, "
                 "a volte è voluto: alcuni PC si fermano all'80% per proteggerla.",
                 {"type": "buttons", "buttons": [settings_btn("Batteria", "battery")]})


def fix_time(core) -> dict:
    return reply("Nella pagina che ti apro attiva «Imposta ora automaticamente» e «Fuso orario automaticamente», "
                 "poi premi «Sincronizza ora». Se i siti dicono «La connessione non è privata», è spesso proprio "
                 "l'ora sbagliata: i certificati dei siti dipendono dalla data del PC.",
                 {"type": "buttons", "buttons": [settings_btn("Data e ora", "time")]})


def fix_frozen_app(core) -> dict:
    stuck = frozen_programs()
    if not stuck:
        return reply("Al momento nessun programma risulta bloccato. Se uno non risponde, aspetta qualche secondo: "
                     "a volte sta lavorando. Altrimenti dimmi «chiudi» e il suo nome.")
    from mingo.tools import system  # psutil: only when a program is stuck, so the router loads without it

    names = [system._friendly(n) for n in stuck]
    return reply("Questi programmi non rispondono: " + ", ".join(names) + ". Li chiudo? Quello che non era salvato "
                 "potrebbe andare perso.",
                 {"type": "buttons", "buttons": [btn(f"Chiudi {nm}", "close_program", {"name": exe}, style="danger")
                                                 for exe, nm in zip(stuck, names)]}, kind="warn")


# ---- the «Mostra le icone» button of the desktop_icons guide (it was the Assistant's) ---------------------

def act_show_desktop_icons(core) -> dict:
    if show_desktop_icons():
        return reply("Fatto: le icone del desktop sono di nuovo visibili.", kind="ok")
    return reply("Non ci sono riuscito: tasto destro sul desktop › Visualizza › «Mostra icone del desktop».", kind="warn")


# ---- Windows (they were in fixit.py) ---------------------------------------------------------------------

def frozen_programs() -> list[str]:
    """Programs whose window does not answer (Windows says «Non risponde»): their executable names."""
    if not fixit.IS_WINDOWS:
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


def show_desktop_icons() -> bool:
    """«Mostra icone del desktop» back on (it is a setting of Explorer): applied by restarting Explorer."""
    if not fixit.IS_WINDOWS:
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
    return fixit.restart_explorer() if hidden else True

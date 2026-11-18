"""The desktop: act_show_desktop_icons is the «Mostra le icone» button; show_desktop_icons turns the Explorer
setting back on (the registry)."""
from mingo.core.answer import reply
from mingo.tools import fixit


# ---- the «Mostra le icone» button of the desktop_icons guide (it was the Assistant's, then in the pc package) ----

def act_show_desktop_icons(core) -> dict:
    if show_desktop_icons():
        return reply("Fatto: le icone del desktop sono di nuovo visibili.", kind="ok")
    return reply("Non ci sono riuscito: tasto destro sul desktop › Visualizza › «Mostra icone del desktop».", kind="warn")


# ---- Windows (it was in fixit.py) -------------------------------------------------------------------------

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

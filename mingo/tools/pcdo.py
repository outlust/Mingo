"""Things to do on the PC, said in plain words: «alza il volume», «fammi uno screenshot», «metti la modalità scura»,
«blocca il PC», «spegni il PC tra un'ora», «svuota il cestino», «apri la calcolatrice», «metti in pausa la musica»,
«quanta batteria ho». match() finds the action and its detail; run() does it (Windows, no administrator rights).

What cannot be undone (switching off, emptying the bin) is only proposed, with a button to confirm.
"""
import ctypes
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    text = re.sub(r"[’'`´]", " ", text)
    return re.sub(r"[^a-z0-9%]+", " ", text).strip()


# programs people ask to open, and how Windows starts them
APPS = {
    "calcolatrice": "calc.exe", "blocco note": "notepad.exe", "notepad": "notepad.exe", "paint": "mspaint.exe",
    "impostazioni": "ms-settings:", "esplora file": "explorer.exe", "esplora risorse": "explorer.exe",
    "gestione attivita": "taskmgr.exe", "task manager": "taskmgr.exe", "pannello di controllo": "control.exe",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "outlook": "outlook", "chrome": "chrome",
    "google chrome": "chrome", "edge": "msedge", "firefox": "firefox", "brave": "brave", "spotify": "spotify:",
    "strumento di cattura": "ms-screenclip:", "cattura": "ms-screenclip:", "orologio": "ms-clock:",
    "sveglia": "ms-clock:", "calendario": "outlookcal:", "posta": "outlookmail:", "foto": "ms-photos:",
    "microsoft store": "ms-windows-store:", "store": "ms-windows-store:", "mappe": "bingmaps:", "fotocamera": "microsoft.windows.camera:",
    "prompt dei comandi": "cmd.exe", "terminale": "wt.exe", "visual studio code": "code", "vs code": "code",
    "teams": "msteams:", "whatsapp": "whatsapp:", "telegram": "tg:", "discord": "discord:", "steam": "steam:",
    "registratore di suoni": "ms-callrecording:", "registratore": "ms-callrecording:", "lente di ingrandimento": "magnify.exe",
    "tastiera virtuale": "osk.exe", "mappa caratteri": "charmap.exe",
}
FOLDERS = {"download": "Download", "downloads": "Download", "scaricati": "Download", "documenti": "Documenti",
           "desktop": "Desktop", "scrivania": "Desktop", "immagini": "Immagini", "foto": "Immagini", "musica": "Musica",
           "video": "Video"}

_START = r"^(?:(?:ehi|ok|allora|senti|mingo|per\s+favore|perfavore|dai|puoi|potresti|riesci\s+a|mi)\s+)*"
_NUM_WORDS = {"dieci": 10, "venti": 20, "trenta": 30, "quaranta": 40, "cinquanta": 50, "sessanta": 60,
              "settanta": 70, "ottanta": 80, "novanta": 90, "cento": 100, "massimo": 100, "meta": 50, "zero": 0,
              "un quarto": 25, "tre quarti": 75}

RULES = [
    ("brightness_set", r"\bluminosita\b.*?\b(?:a|al|allo|sul)\s+(\d{1,3}|dieci|venti|trenta|quaranta|cinquanta|sessanta|settanta|"
                       r"ottanta|novanta|cento|massimo|meta)\b"),
    ("brightness_up", r"\b(?:alza|aumenta|piu)\b.*\bluminosita\b|^luminosita\s+(?:su|piu\s+alta|alta|al\s+massimo)$|\bschermo\s+piu\s+(?:luminoso|chiaro)\b"),
    ("brightness_down", r"\b(?:abbassa|diminuisci|riduci|meno)\b.*\bluminosita\b|^luminosita\s+(?:giu|piu\s+bassa|bassa)$|\bschermo\s+(?:piu|meno)\s+(?:scuro|luminoso)\b"),
    ("volume_set", r"\b(?:volume|audio|suono)\b.*?\b(?:a|al|allo|sul|fino\s+a)\s+"
                   r"(\d{1,3}|dieci|venti|trenta|quaranta|cinquanta|sessanta|settanta|ottanta|novanta|cento|massimo|meta)\b"),
    ("volume_up", r"^(?:piu|ancora)\s+(?:volume|audio|forte)$|\b(?:alza(?:mi)?|aumenta|sali|piu\s+alto|piu\s+forte|volume\s+su|alzare)\b.*\b(?:volume|audio|suono|musica)\b|"
                  r"\b(?:volume|audio)\s+(?:piu\s+)?(?:alto|su|forte)\b|^alza\b.*\b(?:troppo\s+(?:basso|piano)|non\s+sento)\b|"
                  r"^(?:piu\s+forte|alza(?:lo)?|volume\s+piu\s+alto)$|^alza(?:lo)?\s+(?:un\s+(?:po|pochino|pochettino|attimo)|di\s+piu|ancora)$"),
    ("volume_down", r"^meno\s+(?:volume|audio|forte)$|\b(?:abbassa(?:mi)?|diminuisci|riduci|piu\s+basso|piu\s+piano|volume\s+giu|abbassare)\b.*\b(?:volume|audio|suono|musica)\b|"
                    r"\b(?:volume|audio)\s+(?:piu\s+)?(?:basso|giu|piano)\b|^abbassa\b.*\btroppo\s+(?:forte|alto)\b|"
                    r"^(?:piu\s+piano|abbassa(?:lo)?|volume\s+piu\s+basso)$|^abbassa(?:lo)?\s+(?:un\s+(?:po|pochino|pochettino|attimo)|di\s+piu|ancora)$"),
    ("unmute", r"\b(?:riattiva|rimetti|ridammi|accendi|togli\s+(?:il\s+)?muto)\b.*\b(?:audio|suono|volume)\b|\btogli\s+(?:il\s+)?muto\b"),
    ("mute", r"^muto$|^(?:zitto|zitta|zitti|basta\s+audio|stai\s+zitto)$|\bazzera\s+(?:l\s+|il\s+)?(?:audio|volume|suono)\b|\btogli\s+(?:tutto\s+)?(?:il\s+)?volume\b|\b(?:metti\w*\s+(?:in\s+|il\s+)?muto|silenzia\w*|^silenzio|ammutolisci|togli\s+(?:l\s+)?audio|togli\s+(?:il\s+)?suono|spegni\s+(?:l\s+)?audio|"
             r"azzera\s+il\s+volume)\b"),
    ("media_pause", r"\b(?:metti\s+in\s+pausa|pausa)\b.*\b(?:musica|canzone|video|brano|spotify|youtube|film|podcast)\b|"
                    r"\b(?:ferma|stoppa|fermami)\b.*\b(?:musica|canzone|video|brano|film|podcast)\b|"
                    r"^(?:pausa|metti\s+(?:in\s+)?pausa|stop\s+musica)$"),
    ("media_play", r"\b(?:riprendi|fai\s+ripartire|riparti|play|continua|rimetti|fai\s+partire)\b.*\b(?:musica|canzone|video|brano|spotify|film|podcast)\b|"
                   r"^(?:play|riprendi)$"),
    ("media_next", r"\b(?:prossima|successiva|salta|avanti|next|cambia)\b.*\b(?:canzone|brano|traccia|pezzo)\b|"
                   r"\b(?:canzone|brano|traccia)\s+(?:successiv\w*|dopo|seguente)\b|^(?:salta|prossima)$"),
    ("media_prev", r"\b(?:precedente|indietro|torna)\b.*\b(?:canzone|brano|traccia|pezzo)\b|\b(?:canzone|brano|traccia)\s+(?:precedente|prima)\b"),
    ("screenshot", r"^foto\s+(?:allo\s+|dello\s+)?schermo$|\b(?:screenshot|screen\s+shot|screen|cattura\s+(?:lo\s+|dello\s+)?schermo|foto\s+(?:allo|dello)\s+schermo|"
                   r"istantanea\s+dello\s+schermo|schermata)\b"),
    ("light_mode", r"\b(?:modalita|tema)\s+chiar[ao]\b|\blight\s+mode\b|\btogli\s+(?:la\s+)?modalita\s+scura\b"),
    ("dark_mode", r"\b(?:modalita|tema|sfondo\s+delle\s+finestre)\s+scur[ao]\b|\bdark\s+mode\b|\b(?:metti|attiva)\s+(?:il\s+)?nero\b"),
    ("wifi_off", r"^(?:il\s+)?(?:wifi|wi\s+fi)\s+(?:off|no)$|\b(?:spegni|spegnimi|disattiva|disabilita|togli)\s+(?:il\s+|l\s+|la\s+rete\s+|la\s+connessione\s+)?(?:wifi|wi\s+fi|wireless)\b"),
    ("wifi_on", r"^(?:il\s+)?(?:wifi|wi\s+fi)\s+(?:on|si|acceso)$|\b(?:accendi|accendimi|attiva|riaccendi|riattiva|abilita|rimetti)\s+(?:il\s+|l\s+|la\s+rete\s+|la\s+connessione\s+)?(?:wifi|wi\s+fi|wireless)\b|"
                r"\b(?:collegati|connettiti|ricollegati|riconnettiti|collegami|connettimi|ricollegami)\s+(?:a\s+|al\s+|alla\s+)?"
                r"(?:wifi|wi\s+fi|rete|internet)\b"),
    ("bluetooth_off", r"^(?:il\s+)?bluetooth\s+(?:off|no|spento)$|\b(?:spegni|spegnimi|disattiva|disabilita)\s+(?:il\s+)?bluetooth\b"),
    ("bluetooth_on", r"^(?:il\s+)?bluetooth\s+(?:on|si|acceso)$|\b(?:accendi|accendimi|attiva|riaccendi|riattiva|abilita)\s+(?:il\s+)?bluetooth\b"),
    ("lock", r"\b(?:blocca|bloccami)\s+(?:il\s+|lo\s+)?(?:pc|computer|schermo|portatile)\b|\bblocco\s+schermo\b"),
    ("shutdown_cancel", r"\b(?:annulla|ferma|stoppa|togli|cancella)\b.*\b(?:spegnimento|riavvio|spegnere)\b"),
    ("shutdown", r"\b(?:spegni|spegnimi|chiudi|arresta)\s+(?:il\s+)?(?:pc|computer|portatile)\b|\bspegni\s+tutto\b|\barresta\s+il\s+sistema\b"),
    ("restart", r"\b(?:riavvia|riavviami|fai\s+ripartire|resetta)\s+(?:il\s+)?(?:pc|computer|portatile)\b"),
    ("sleep", r"\b(?:metti|mandami|manda)\s+(?:il\s+)?(?:pc|computer|portatile)?\s*(?:in\s+)?(?:sospensione|standby|stand\s+by)\b|"
              # «a dormire» only with the PC named, or alone: «metti a dormire il bambino» is not the PC
              r"\b(?:metti|manda)\s+(?:il\s+)?(?:pc|computer|portatile)\s+a\s+dormire\b|"
              r"\b(?:metti|manda)\s+a\s+dormire(?:\s+(?:il\s+)?(?:pc|computer|portatile))?$|"
              r"\bsospendi\s+(?:il\s+)?(?:pc|computer)\b"),
    ("empty_bin", r"\b(?:svuota|svuotami|pulisci|vuota)\s+(?:il\s+)?cestino\b"),
    ("show_desktop", r"^desktop$|\b(?:mostra|fammi\s+vedere|vai\s+al|vai\s+sul|torna\s+al)\s+(?:il\s+)?desktop\b|\b(?:riduci|minimizza)\s+tutt[eio]\b"),
    ("open_folder", r"(?:\b(?:apri|aprimi|mostrami|vai\s+(?:nei|nella|in))\s+|^(?=(?:la\s+)?cartella\s))(?:(?:la\s+)?cartella\s+(?:dei\s+|delle\s+)?|i\s+|le\s+|la\s+|gli\s+)?"
                    r"(download|downloads|scaricati|documenti|desktop|scrivania|immagini|foto|musica|video)\b(?!\s+\w+\s+\w+)"),
    ("open_app", r"\b(?:apri|aprimi|avvia|lancia|fai\s+partire|accendi)\s+(?:il\s+|la\s+|lo\s+|l\s+|le\s+|gli\s+|i\s+|un\s+|una\s+)?"
                 r"(" + "|".join(sorted(map(re.escape, APPS), key=len, reverse=True)) + r")\b"
                 r"(?!\s+(?:del|della|dello|dei|delle|degli|di|che|chiamat\w*|con|sul|sulla|nel|nella|per|in|da)\b)"),
    ("battery_level", r"^(?:la\s+)?batteria$|\b(?:quanta|che|quanto)\b.*\bbatteria\b|\bbatteria\b.*\b(?:quanto|percentuale|livello|carica\s+e)\b|"
                      r"\b(?:percentuale|livello)\s+(?:della\s+)?batteria\b"),
    ("ip_address", r"^(?:il\s+)?(?:mio\s+)?ip$|\b(?:indirizzo\s+ip|il\s+mio\s+ip|qual\s+e\s+(?:il\s+)?(?:mio\s+)?ip)\b"),
    ("pc_info", r"\b(?:che|quale|quanta|quanto|quali)\b.*\b(?:ram|memoria|processore|cpu|scheda\s+video|windows|sistema\s+operativo|"
                r"versione\s+di\s+windows|modello\s+del\s+pc)\b.*\b(?:ho|ha|c\s+e|monta|il\s+(?:mio\s+)?pc)\b|"
                r"\b(?:che|quale)\s+(?:pc|computer|portatile)\s+ho\b|\bcaratteristiche\s+del\s+(?:mio\s+)?(?:pc|computer)\b"),
]
_COMPILED = [(a, re.compile(rx)) for a, rx in RULES]


def _minutes(n: str) -> int | None:
    """«tra un'ora», «fra 30 minuti», «tra mezz'ora», «alle 23» → minutes from now."""
    m = re.search(r"\b(?:tra|fra|dopo|entro)\s+(?:(\d+)\s*(minut\w*|min|ore|ora)|un\s+ora|mezz\s*ora|mezza\s+ora|"
                  r"un\s+quarto\s+d\s+ora|(\w+)\s+(minut\w*|ore))\b", n)
    if m:
        if m.group(1):
            v = int(m.group(1))
            return v * 60 if m.group(2).startswith("or") else v
        text = m.group(0)
        if "mezz" in text:
            return 30
        if "quarto" in text:
            return 15
        if "un ora" in text:
            return 60
        word = _NUM_WORDS.get(m.group(3) or "", None) or {"due": 2, "tre": 3, "cinque": 5, "quindici": 15}.get(m.group(3) or "")
        if word:
            return word * 60 if (m.group(4) or "").startswith("or") else word
    m = re.search(r"\balle\s+(\d{1,2})(?:[:.\s](\d{2}))?\b", n)
    if m:
        now = datetime.now()
        target = now.replace(hour=int(m.group(1)) % 24, minute=int(m.group(2) or 0), second=0, microsecond=0)
        delta = (target - now).total_seconds() / 60
        return int(delta if delta > 0 else delta + 24 * 60)
    return None


def match(text: str) -> dict | None:
    """{"action": ..., and its detail} for a PC action, None if the request is something else."""
    n = _plain(text)
    n = re.sub(_START, "", n)
    n = re.sub(r"(?:\s+(?:per\s+favore|perfavore|grazie|subito|adesso|ti\s+prego|dai))+$", "", n)
    # «non spegnere il PC», «non alzare il volume», «lascia stare»: never the action. Only «non spegnere/riavviare
    # più» asks for something: to cancel a shutdown already set.
    if re.match(r"(?:no\s+)?non\s+(?:(?:mi|ci|lo|la|li|le|ti)\s+)?(?:spegnere|riavviare)\b"
                r"(?!.*\b(?:wifi|wi\s+fi|bluetooth|luce|schermo|monitor|tv|televisione)\b)", n):
        return {"action": "shutdown_cancel"}
    if re.match(r"(?:no\s+)?non\s+(?:(?:mi|ci|lo|la|li|le|ti|piu)\s+)*\w+(?:are|ere|ire)(?:lo|la|li|le|mi|ci)?\b|"
                r"(?:lascia|lasciamo)\s+(?:stare|perdere)|non\s+serve|non\s+c\s+e\s+bisogno", n):
        return None
    # «la televisione ha detto spegni il computer», «dove si svuota il cestino», «quale tasto blocca il PC»:
    # someone else's words or a question, never the action
    if not n or re.search(r"^come\b|^dove\b|\b(?:quale|che|qual\s+e\s+il)\s+tasto\b|\b(?:ha|hanno|aveva)\s+detto\b|\b(?:dice|diceva)\b|"
                          r"\bin\s+(?:che|quale)\s+modo\b|\b(?:come\s+(?:si|faccio|posso|fare)|perche|cos\s+e|non\s+(?:va|funziona|sento|riesco)|"
                          r"insegn\w*|spieg\w*|c\s+e\s+un\s+modo|non\s+so\s+come|vorrei\s+sapere|scorciatoia|aiutami\s+a)\b", n):
        return None  # a question or a problem: not a command
    for action, rx in _COMPILED:
        m = rx.search(n)
        if not m:
            continue
        out = {"action": action}
        if action == "brightness_set":
            v = m.group(1)
            out["level"] = min(100, int(v) if v.isdigit() else _NUM_WORDS[v])
        elif action == "volume_set":
            v = m.group(1)
            out["level"] = int(v) if v.isdigit() else _NUM_WORDS[v]
            if out["level"] > 100:
                continue
        elif action in ("shutdown", "restart", "sleep"):
            out["minutes"] = _minutes(n)
        elif action == "open_app":
            out["app"] = m.group(1)
        elif action == "open_folder":
            out["folder"] = FOLDERS[m.group(1)]
        return out
    return None


# ---- doing it ---------------------------------------------------------------------------------------------

def _keys(*vks: int) -> bool:
    """Presses keys together (as a person would), then lets them go."""
    if not IS_WINDOWS:
        return False
    user32 = ctypes.windll.user32
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)
    return True


VK_MEDIA_NEXT, VK_MEDIA_PREV, VK_MEDIA_PLAY_PAUSE = 0xB0, 0xB1, 0xB3
VK_LWIN, VK_D = 0x5B, 0x44


def media(key: str) -> bool:
    return _keys({"next": VK_MEDIA_NEXT, "prev": VK_MEDIA_PREV, "play_pause": VK_MEDIA_PLAY_PAUSE}[key])


def screenshot(folder: Path) -> Path | None:
    """The whole screen (all monitors) as a picture in Immagini\\Screenshot."""
    from PIL import ImageGrab

    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"Screenshot {datetime.now():%Y-%m-%d %H.%M.%S}.png"
    ImageGrab.grab(all_screens=True).save(path)
    return path


def set_theme(dark: bool) -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0 if dark else 1)
    result = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 3000, ctypes.byref(result))
    return True


def lock() -> bool:
    return IS_WINDOWS and bool(ctypes.windll.user32.LockWorkStation())


def power(what: str, minutes: int | None) -> bool:
    """«shutdown» or «restart» in so many minutes (0: now); «cancel» stops a planned one."""
    if not IS_WINDOWS:
        return False
    if what == "cancel":
        return subprocess.run(["shutdown", "/a"], creationflags=NO_WINDOW).returncode == 0
    flag = {"shutdown": "/s", "restart": "/r"}[what]
    seconds = max(0, int((minutes or 0) * 60))
    return subprocess.run(["shutdown", flag, "/t", str(seconds)], creationflags=NO_WINDOW).returncode == 0


def sleep_now() -> bool:
    if not IS_WINDOWS:
        return False
    return bool(ctypes.WinDLL("powrprof").SetSuspendState(False, False, False))


def empty_bin() -> bool:
    if not IS_WINDOWS:
        return False
    # SHERB_NOCONFIRMATION | NOPROGRESSUI | NOSOUND: Mingo already asked
    hr = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    return hr in (0, -2147418113)  # S_OK, or E_UNEXPECTED when it was already empty


def show_desktop() -> bool:
    return _keys(VK_LWIN, VK_D)


def open_app(name: str) -> bool:
    if not IS_WINDOWS:
        return False
    target = APPS.get(name, name)
    try:
        if target.endswith(":") or ":" in target and not target.endswith(".exe"):
            os.startfile(target)
        else:
            subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=NO_WINDOW)
        return True
    except OSError:
        return False


def battery() -> dict | None:
    import psutil

    b = psutil.sensors_battery()
    if b is None:
        return None
    return {"percent": round(b.percent), "plugged": bool(b.power_plugged),
            "minutes": None if b.secsleft in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) else int(b.secsleft / 60)}


def local_ip() -> str | None:
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet leaves: it only picks the interface
            return s.getsockname()[0]
    except OSError:
        return None


def pc_info() -> dict:
    import platform

    import psutil

    info = {"windows": f"{platform.system()} {platform.release()}", "ram_gb": round(psutil.virtual_memory().total / 1024 ** 3),
            "cores": psutil.cpu_count(logical=False) or psutil.cpu_count(), "cpu": platform.processor() or "?"}
    if IS_WINDOWS:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                info["cpu"] = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
                build = int(winreg.QueryValueEx(k, "CurrentBuildNumber")[0])
                display = winreg.QueryValueEx(k, "DisplayVersion")[0]
                info["windows"] = f"Windows {'11' if build >= 22000 else '10'} {display}"
        except OSError:
            pass
    return info


def wait(seconds: float) -> None:
    time.sleep(seconds)

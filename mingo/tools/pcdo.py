"""Things to do on the PC, said in plain words: «alza il volume», «fammi uno screenshot», «metti la modalità scura»,
«blocca il PC», «spegni il PC tra un'ora», «svuota il cestino», «apri la calcolatrice», «metti in pausa la musica»,
«quanta batteria ho». match() finds the action and its detail; run() does it (Windows, no administrator rights).

What cannot be undone (switching off, emptying the bin) is only proposed, with a button to confirm.
"""
import ctypes
import functools
import json
import os
import re
import shutil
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
    "internet": "https://www.google.it",  # «apri internet»: the default browser
    "mail": "outlookmail:", "email": "outlookmail:",  # «apri il programma per le mail»: Windows' Mail
}
FOLDERS = {"download": "Download", "downloads": "Download", "scaricati": "Download", "documenti": "Documenti",
           "desktop": "Desktop", "scrivania": "Desktop", "immagini": "Immagini", "foto": "Immagini", "musica": "Musica",
           "video": "Video"}

_START = r"^(?:(?:ehi|ok|allora|senti|mingo|per\s+favore|perfavore|dai|puoi|potresti|riesci\s+a|mi)\s+)*"
_NUM_WORDS = {"minimo": 0, "dieci": 10, "venti": 20, "trenta": 30, "quaranta": 40, "cinquanta": 50, "sessanta": 60,
              "settanta": 70, "ottanta": 80, "novanta": 90, "cento": 100, "massimo": 100, "meta": 50, "zero": 0,
              "un quarto": 25, "tre quarti": 75}

# The order the actions are tried in: the first that fits wins. The actions themselves are the packages' ACTIONS:
# (action, the regex), done by act_<action> of the same package.
ORDER = [
    "brightness_set", "brightness_up", "brightness_down", "volume_set", "volume_up", "volume_down", "unmute", "mute",
    "media_pause", "media_play", "media_next", "media_prev", "screenshot", "light_mode", "dark_mode", "wifi_off",
    "wifi_on", "bluetooth_off", "bluetooth_on", "lock", "shutdown_cancel", "shutdown", "restart", "sleep",
    "empty_bin",
    # the system administrator's upkeep (the list of 1002 problems, 2026-12-10): Windows Update before Windows
    "update_reset", "repair_system", "restore_point", "memory_test", "disk_health", "crash_report", "hibernation_off",
    "hibernation_on", "update_apps", "store_reset", "network_reset", "battery_health",
    "show_desktop", "open_folder", "open_app", "battery_level", "ip_address", "pc_info",
]


# every action, compiled, in ORDER
@functools.cache
def _compiled() -> list[tuple]:
    from mingo import packages

    every = {a: rx for p in packages.ALL for a, rx in getattr(p, "ACTIONS", [])}
    return [(a, re.compile(every[a])) for a in ORDER]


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
    found = _match_once(text)
    plain = re.sub(_START, "", _plain(text))
    # «attivami il bluetooth», «riavviami il pc»: the order with «mi» is the same order (tried after: the packages'
    # regexes know some «mi» of their own, «mostrami le immagini»)
    bare = re.sub(r"^(attiva|disattiva|accendi|spegni|riavvia|blocca|svuota|chiudi|alza|abbassa|aumenta|diminuisci|"
                  r"riduci|togli|metti|cattura|riattiva|silenzia)mi\b", r"\1", plain)
    if found is None and bare != plain:
        found = _match_once(bare)
    if found is None:  # «alsa il volume», «blocca il compiuter»: a typo in a command word
        fixed = _typo_fixed(bare)
        if fixed != bare:
            found = _match_once(fixed)
    return found


def _match_once(text: str) -> dict | None:
    n = _plain(text)
    n = re.sub(_START, "", n)
    # words that do not change the order: «togli completamente l'audio», «aprimi il programma della calcolatrice»,
    # «apri la cartella con le cose scaricate»
    n = re.sub(r"\b(?:completamente|del\s+tutto|immediatamente|velocemente)\s+", "", n)
    n = re.sub(r"^((?:apri|aprimi|avvia|lancia|fai\s+partire)\s+)(?:il\s+programma|l\s+app|l\s+applicazione)\s+"
               r"(?:della|del|dello|di)\s+", r"\1", n)
    # (plain.translate has already made «le cose scaricate» into «i download»)
    n = re.sub(r"\bcartella\s+(?:con\s+(?:le\s+cose|i\s+file|i)|dei\s+file|delle\s+cose)\s+(?:che\s+ho\s+)?"
               r"(?:scaricat\w*|download)\b", "cartella download", n)
    n = re.sub(r"(?:\s+(?:per\s+favore|perfavore|grazie|subito|adesso|ti\s+prego|dai))+$", "", n)
    # «non spegnere il PC», «non alzare il volume», «lascia stare»: never the action. Only «non spegnere/riavviare
    # più» asks for something: to cancel a shutdown already set.
    if re.match(r"(?:no\s+)?non\s+(?:(?:mi|ci|lo|la|li|le|ti)\s+)?(?:spegnere|riavviare)\b"
                r"(?!.*\b(?:wifi|wi\s+fi|bluetooth|luce|schermo|monitor|tv|televisione)\b)", n):
        return {"action": "shutdown_cancel"}
    if re.match(r"(?:no\s+)?non\s+(?:(?:mi|ci|lo|la|li|le|ti|piu)\s+)*\w+(?:are|ere|ire|(?:ar|er|ir)(?:lo|la|li|le|mi|ci|ne))\b|"
                r"(?:lascia|lasciamo)\s+(?:stare|perdere)|non\s+serve|non\s+c\s+e\s+bisogno", n):
        return None
    # «dove si svuota il cestino», «quale tasto blocca il PC»: a question, never the action
    if not n or re.search(r"^come\b(?!\s+sta\s+(?:la\s+)?(?:mia\s+)?batteria$)|^dove\b|\b(?:quale|che|qual\s+e\s+il)\s+tasto\b|"
                          r"\bin\s+(?:che|quale)\s+modo\b|\b(?:come\s+(?:si|faccio|posso|fare)|perche|cos\s+e|"
                          r"insegn\w*|spieg\w*|c\s+e\s+un\s+modo|non\s+so\s+come|vorrei\s+sapere|scorciatoia|aiutami\s+a)\b", n):
        return None
    # «mi piace la modalità scura», «la modalità scura fa bene agli occhi?»: an opinion or a question, not an order;
    # «metti in pausa il film in tv», «alza il volume della radio»: an order for another device, not for the PC
    if _NOT_AN_ORDER.search(n) or _OTHER_DEVICE.search(n):
        return None
    # «la televisione ha detto spegni il computer», «il volume non va»: someone else's words or a problem, not a
    # command, unless the request starts with it («alza il volume che non sento», «riavvia, me l'ha detto il tecnico»)
    if re.search(r"\b(?:ha|hanno|aveva)\s+detto\b|\b(?:dice|diceva)\b|\bnon\s+(?:va|funziona|sento|riesco)\b", n) and not \
            re.match(r"(?:alza|abbassa|riavvia|spegni|fai|fammi|metti|accendi|apri|aprimi|chiudi|blocca|togli|svuota)\b", n) \
            and not _ORDER_AFTER.search(n):
        return None
    # «il vicino alza sempre la musica», «mio marito blocca il computer»: someone does it, not an order to Mingo
    # (only the -are verbs: their «he does» is written as the order; «spegne», «apre» are not orders anyway).
    # «la musica è troppo alta, abbassa»: the order at the end is still one.
    if _SOMEONE_DOES.match(n) and not re.search(r"\b(?:alza|abbassa|aumenta|diminuisci|riduci)(?:lo|la)?" + _TAIL, n):
        return None
    # «cancella gli screenshot», «svuota la cartella degli screenshot»: the pictures, never a new one
    removing = re.search(r"\b(?:cancell|elimin|svuot|butt|rimuov|togli|pulisc|sbarazz)\w*", n)
    for action, rx in _compiled():
        m = rx.search(n)
        if not m or (action == "screenshot" and removing):
            continue
        out = {"action": action}
        if action == "brightness_set":
            v = next(g for g in m.groups() if g)
            out["level"] = min(100, int(v) if v.isdigit() else _NUM_WORDS[v])
        elif action == "volume_set":
            v = next(g for g in m.groups() if g)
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
    return _frame(n) or _table(n)


_SOMEONE_DOES = re.compile(
    r"(?:il|lo|la|l|i|gli|le|un|una|uno|mio|mia|miei|mie|tuo|tua|suo|sua|nostro|nostra|lui|lei|loro|qualcuno|nessuno|"
    r"chi|tutti|ognuno)\s+(?:\w+\s+){0,2}?(?:sempre\s+|spesso\s+|ogni\s+tanto\s+|mai\s+|gia\s+|ancora\s+)?"
    r"(?:alza|abbassa|aumenta|blocca|svuota|attiva|disattiva|cattura|mostra)\b")

# what may follow an order at the end of the request: «alzalo un po'», «abbassa ancora»
_TAIL = r"(?:\s+(?:un\s+(?:po|pochino|attimo)|di\s+piu|ancora|per\s+favore|grazie))*$"

_NOT_AN_ORDER = re.compile(r"^(?:non\s+)?(?:mi\s+)?(?:piace|piacciono|preferisco|odio|adoro|amo)\b|"  # «mi» is gone (_START)
                           r"\bfa\s+(?:bene|male)\b|\bconviene\b|\be\s+meglio\b|\be\s+vero\s+che\b")
_OTHER_DEVICE = re.compile(r"\b(?:tv|televisione|televisore|radio|stereo|telefono|telefonino|cellulare|smartphone|"
                           r"tablet|ipad|macchina|auto|autoradio|decoder)\b")

# «non sento niente, alza»: the order comes after the complaint (not someone else's words: «ha detto alza»)
_ORDER_AFTER = re.compile(r"^(?!.*\b(?:ha|hanno|aveva)\s+detto\b)(?!.*\b(?:dice|diceva)\b)"
                          r"\bnon\s+(?:sento|si\s+sente|vedo|si\s+vede)\b.*\b(?:alza|abbassa|aumenta)(?:lo|la)?" + _TAIL)

# ---- the same orders said in other words: a verb and what it acts on --------------------------------------------
# The packages' regexes know the usual ways («alza il volume»). These know the pieces, so also the ways nobody wrote
# down: «aumenta la luce dello schermo», «puoi alzare la voce del computer», «è troppo forte, abbassa», «più luce».
_VERB_UP = r"(?:alza|aumenta)(?:mi|lo|la)?|alzare|aumentare|sali"
_VERB_DOWN = r"(?:abbassa|diminuisci|riduci)(?:mi|lo|la)?|abbassare|diminuire|ridurre"
_VOLUME = r"volume|audio|suono|musica|casse|voce\s+del\s+(?:pc|computer|portatile)"
_BRIGHT = r"luminosita|luce|schermo\s+(?:piu\s+)?(?:luminoso|chiaro|scuro)|(?:lo\s+)?(?:schermo|monitor)$"
# the word that says which one when the thing is not named, and which way: «troppo forte», «più scuro»
_HINT = {"forte": ("volume", 1), "alto": ("volume", 1), "piano": ("volume", -1), "basso": ("volume", -1),
         "volume": ("volume", 1), "audio": ("volume", 1), "luce": ("brightness", 1), "luminoso": ("brightness", 1),
         "chiaro": ("brightness", 1), "scuro": ("brightness", -1)}
# the light or the sound of something else: «riduci la bolletta della luce», «abbassa la luce in salotto»,
# «alza il volume della tv»; «la luce del/in/nel…» is of the screen only if it says so
_ELSEWHERE = re.compile(r"\b(?:bollett\w*|lampad\w*|stanza|camera|salotto|cucina|bagno|casa|ufficio|corrente|"
                        r"tapparell\w*|prezz\w*|tv|televisione|radio|telefono|cellulare|stereo|macchina|auto)\b|"
                        r"\bluce\s+(?:in|nel|nella|del|della|dell|di|al|alla|sul|sulla)\s+(?!(?:lo\s+)?(?:schermo|monitor|computer|pc|portatile)\b)")


def _frame(n: str) -> dict | None:
    if len(n.split()) > 10 or _ELSEWHERE.search(n):
        return None
    up, down = re.search(rf"\b(?:{_VERB_UP})\b", n), re.search(rf"\b(?:{_VERB_DOWN})\b", n)
    if up and down:
        return None
    if up or down:
        topics = {t for t, rx in (("volume", _VOLUME), ("brightness", _BRIGHT)) if re.search(rf"\b(?:{rx})\b", n)}
        if not topics:  # «è troppo forte, abbassa», «non sento niente, alza», «lo schermo è troppo luminoso, abbassalo»
            m = re.search(r"\btroppo\s+(forte|alto|piano|basso|luminoso|chiaro|scuro)\b", n)
            topics = {_HINT[m.group(1)][0]} if m else {"volume"} if re.search(r"\bnon\s+(?:si\s+)?sent\w*", n) else set()
        if len(topics) != 1:
            return None
        topic, sign = topics.pop(), 1 if up else -1
    else:  # «più luce», «metti più forte», «un po' meno scuro»: only when that is the whole request
        m = re.fullmatch(r"(?:(?:metti|mettimi|fai|dammi|un|po|ancora|lo|il|l|schermo|volume|audio)\s+)*(piu|meno)\s+"
                         r"(forte|alto|piano|basso|luminoso|chiaro|scuro|luce|volume|audio)"
                         r"(?:\s+(?:lo|il|l|schermo|volume|audio|ancora|grazie|per\s+favore))*", n)
        if not m:
            return None
        topic, sign = _HINT[m.group(2)]
        sign = sign if m.group(1) == "piu" else -sign
        if re.search(r"\b(?:schermo|luce)\b" if topic == "volume" else r"\b(?:volume|audio)\b", n):
            return None  # «schermo più alto»: not a sound, and its size is never guessed
    return {"action": f"{topic}_{'up' if sign > 0 else 'down'}"}


# ---- the table: every PC order as its pieces --------------------------------------------------------------------
# A verb at the start, the thing it acts on right after it (only empty words between), and nothing after but a
# harmless tail. The packages' regexes (ACTIONS) are tried first: they are checked on the 2000 sentences of the
# router's snapshot. The table understands the rest: «disabilita il wireless», «riaccendi il computer», «salta questa
# canzone», «fammi partire spotify». A new way of saying it is one more word here.
#
# The kinds of verb, and their words (the longest that fits is tried first: «chiudi a chiave» before «chiudi»)
_VERBS = {
    "on": r"accendi|attiva|abilita|riattiva|riaccendi|rimetti|metti|collega|collegati|connetti|connettiti|ricollega|"
          r"ricollegati|passa\s+(?:a|al|alla|allo)",
    "off": r"spegni|disattiva|disabilita|stacca|togli|leva|scollega|scollegati|disconnetti|disconnettiti",
    "shut": r"spegni|arresta|chiudi",  # the PC: only these («stacca il computer» is unplugging it)
    "restart": r"riavvia|riaccendi|fai\s+ripartire|resetta",
    "sleep": r"sospendi|iberna|(?:metti|manda)\s+(?:in\s+(?:sospensione|standby|stand\s+by|pausa)|a\s+(?:dormire|nanna|riposo))|"
             r"addormenta|fai\s+(?:dormire|riposare)",
    "lock": r"blocca|chiudi\s+a\s+chiave",
    "empty": r"svuota|pulisci|ripulisci|vuota",
    "cancel": r"annulla|ferma|blocca|cancella|togli|disattiva|stoppa",
    "shoot": r"fai|fammi|scatta|scattami|prendi|cattura|fotografa",
    "photo": r"fotografa|cattura|salva",
    "hide": r"nascondi|riduci\s+a\s+icona|minimizza|abbassa|riduci",
    "minimize": r"riduci\s+a\s+icona|minimizza|nascondi",  # «tutto» only with these: «abbassa tutto» is not the windows
    "show": r"mostra|mostrami|fammi\s+vedere|vai\s+(?:al|sul|alla|sulla|nella|nei|nelle|in)|torna\s+(?:al|alla|sul|sulla)",
    "open": r"apri|aprimi|avvia|avviami|lancia|fai\s+partire|fammi\s+partire|esegui",
    "pause": r"ferma|fermami|stoppa|interrompi|metti\s+in\s+pausa|blocca",
    "play": r"riprendi|fai\s+partire|fai\s+ripartire|continua|metti|rimetti|avvia",
    "skip": r"salta|passa\s+(?:a|al|alla)|vai\s+avanti|avanti|cambia|metti",
    "back": r"torna\s+indietro|vai\s+indietro|torna\s+(?:a|al|alla)|rimetti|metti",
}
_PC = r"(?:pc|computer|portatile|notebook|sistema|computer\s+portatile)"
_FOLDER_WORDS = r"download|downloads|scaricati|documenti|desktop|scrivania|immagini|foto|musica|video"
# the things, in the order they are tried, and what each kind of verb does to them
_THINGS = [
    ("timer", r"(?:spegnimento|riavvio)(?:\s+(?:programmato|automatico))?", {"cancel": "shutdown_cancel"}),
    ("song_prev", r"(?:(?:la|il)\s+)?(?:canzone|brano|traccia|pezzo)\s+(?:precedente|di\s+prima|prima)", {"back": "media_prev", "play": "media_prev", "on": "media_prev"}),
    ("song_next", r"(?:(?:la|il)\s+)?(?:(?:prossim[ao]|successiv[ao])\s+(?:canzone|brano|traccia|pezzo)|(?:canzone|brano|traccia|pezzo)\s+(?:successiv[ao]|dopo|seguente))|"
                  r"(?:questa|questo)\s+(?:canzone|brano|traccia|pezzo)", {"skip": "media_next", "play": "media_next", "on": "media_next"}),
    ("song", r"(?:di\s+)?(?:una|un)\s+(?:canzone|brano|traccia|pezzo)", {"skip": "media_next", "back": "media_prev"}),
    ("dark", r"(?:(?:il|la|l|lo)\s+)?(?:(?:tema|modalita|aspetto)\s+(?:scur[ao]|notte|ner[ao])|sfondo\s+nero(?:\s+(?:alle|delle|nelle|per\s+le)\s+finestre)?)", {"on": "dark_mode", "off": "light_mode"}),
    ("light", r"(?:(?:il|la|l|lo)\s+)?(?:tema|modalita|aspetto)\s+(?:chiar[ao]|giorno|bianc[ao])", {"on": "light_mode", "off": "dark_mode"}),
    ("wifi", r"(?:(?:il|l|la|dal|dalla|al|alla)\s+)?(?:(?:rete|connessione)\s+)?(?:wifi|wi\s+fi|wireless|senza\s+fili)", {"on": "wifi_on", "off": "wifi_off"}),
    ("bluetooth", r"(?:il\s+)?bluetooth", {"on": "bluetooth_on", "off": "bluetooth_off"}),
    ("sound", r"(?:(?:l|il|le|gli)\s+)?(?:audio|suono|casse|altoparlanti|volume)", {"on": "unmute", "off": "mute"}),
    ("bin", r"(?:il\s+|la\s+cartella\s+(?:del\s+)?)?cestino", {"empty": "empty_bin"}),
    ("pc", rf"(?:(?:il|lo|l)\s+)?(?:mio\s+)?{_PC}", {"restart": "restart", "sleep": "sleep", "lock": "lock", "shut": "shutdown"}),
    ("lock_screen", r"(?:lo\s+)?schermo", {"lock": "lock", "photo": "screenshot"}),
    ("shot", r"(?:uno\s+|lo\s+|una\s+|la\s+)?(?:screenshot|screen\s+shot|schermata|istantanea|cattura\s+(?:dello|di\s+tutto\s+lo)\s+schermo|"
             r"foto\s+(?:dello|allo|dell)\s+schermo)(?:\s+(?:dello|allo)\s+schermo)?", {"shoot": "screenshot"}),
    ("windows", r"(?:tutte\s+le\s+finestre|le\s+finestre)", {"hide": "show_desktop"}),
    ("everything", r"tutto", {"minimize": "show_desktop"}),
    ("desktop", r"(?:il\s+|la\s+)?(?:desktop|scrivania)", {"show": "show_desktop"}),
    # not «spegni il video» (in a call it is the webcam), nor «togli la canzone» (maybe the file)
    ("music", r"(?:la|questa|quella|sta|un\s+po\s+di)\s+musica", {"off": "media_pause", "on": "media_play"}),
    # not «spotify»: «ferma spotify» closes it (pc.rule_close_program); the regexes know «metti in pausa spotify»
    ("media", r"(?:(?:la|il|lo|l|un|una)\s+)?(?:musica|canzone|canzoni|video|brano|film|podcast|audiolibro)",
     {"pause": "media_pause", "play": "media_play"}),
    ("folder", rf"(?:(?:la\s+)?cartella\s+(?:dei\s+|delle\s+|del\s+|di\s+|degli\s+)?|i\s+|le\s+|la\s+|il\s+|gli\s+)?({_FOLDER_WORDS})",
     {"open": "open_folder", "show": "open_folder"}),
    ("app", r"(?:(?:il|lo|la|l)\s+)?(?:(?:programma|app|applicazione)\s+(?:di\s+|del\s+|della\s+|dello\s+|per\s+)?(?:(?:il|lo|la|l|le|i)\s+)?)?(" +
     "|".join(sorted(map(re.escape, APPS), key=len, reverse=True)) + r")", {"open": "open_app"}),
]
# the empty words that may stand between the verb and the thing
_BETWEEN = r"(?:(?:subito|adesso|ora|pure|anche|di\s+nuovo|per\s+favore|un\s+attimo|completamente|del\s+tutto|un\s+po|tutto|mio|mia)\s+)*"
# what may follow the thing: «per favore», «tra dieci minuti», «quando hai finito», «che mi allontano»
_AFTER = (r"(?:\s+(?:per\s+favore|grazie|subito|adesso|ora|pure|dai|un\s+attimo|di\s+nuovo|ancora|definitivamente|"
          r"per\s+sempre|completamente|(?:tra|fra|entro|dopo)\s+(?:\d+|\w+)(?:\s+(?:minuti|minuto|ore|ora|secondi|d\s+ora|ora))?|"
          r"(?:tra|fra)\s+mezz\s*ora|alle\s+\d{1,2}(?:\s+\d{2})?|quando\s+(?:hai\s+finito|finisci|ha\s+finito)|"
          r"che\s+(?:devo|dobbiamo|voglio|vorrei|mi\s+serve|ho\s+bisogno|vado|esco|mi\s+allontano|sto\s+uscendo|ho\s+finito|"
          r"non\s+mi\s+serve)\b.*|e\s+basta))*$")
# alone: the order and its thing in one word
_ALONE = {"spegniti": "shutdown", "riavviati": "restart", "sospenditi": "sleep", "aumentalo": "volume_up",
          "aumentala": "volume_up", "diminuiscilo": "volume_down", "riducilo": "volume_down", "schiarisci": "brightness_up",
          "scurisci": "brightness_down"}


# no verb: the thing says it all («prossimo brano»), or a short question about the PC («quanta carica ho?»)
_SAID_ALONE = [
    ("media_next", r"(?:la\s+|il\s+)?(?:prossim[ao]|successiv[ao])\s+(?:canzone|brano|traccia|pezzo)"),
    ("media_prev", r"(?:la\s+|il\s+)?(?:canzone|brano|traccia|pezzo)\s+(?:precedente|di\s+prima)"),
    ("battery_level", r"(?:quanta|quanto|che|a\s+che\s+punto\s+e|come\s+sta|com\s+e|dimmi|mi\s+dici|qual\s+e)\s+(?:la\s+|di\s+)?(?:mia\s+)?"
                      r"(?:batteria|carica)(?:\s+(?:ho|c\s+e|resta|rimane|mi\s+resta|mi\s+rimane|ha\s+il\s+(?:pc|computer|portatile)))?"),
    ("ip_address", r"(?:che|qual\s+e|quale|dimmi|mi\s+dici|dammi)\s+(?:il\s+)?(?:mio\s+)?(?:indirizzo\s+)?ip"
                   r"(?:\s+(?:ho|del\s+(?:pc|computer)|ha\s+il\s+(?:pc|computer)))?"),
]


@functools.cache
def _table_compiled() -> tuple:
    return ([(kind, re.compile(rf"^(?:{words})\b\s*")) for kind, words in _VERBS.items()],
            [(name, re.compile(rf"{_BETWEEN}(?:{rx}){_AFTER}"), does) for name, rx, does in _THINGS])


def _table(n: str) -> dict | None:
    # «metti il pc in pausa», «manda il computer a dormire»: the verb back together («metti in pausa il pc»)
    n = re.sub(rf"^(metti|manda)\s+((?:il\s+|lo\s+|l\s+)?(?:mio\s+)?{_PC})\s+(in\s+(?:pausa|sospensione|standby|stand\s+by)|a\s+(?:dormire|nanna|riposo))\b",
               r"\1 \3 \2", n)
    # «cancella tutto quello che c'è nel cestino»: emptying it
    n = re.sub(r"^(?:cancella|elimina|butta(?:\s+via)?)\s+(?:definitivamente\s+|per\s+sempre\s+)?(?:tutto\s+(?:quello|cio)\s+che\s+c\s+e|"
               r"tutti\s+i\s+file|i\s+file|le\s+cose|tutto)\s+(?:che\s+c\s+e\s+)?(?:nel|dal|del)\s+cestino\b", "svuota il cestino", n)
    n = re.sub(r"^metti\s+il\s+blocco(?:\s+(?:dello\s+)?schermo)?$", "blocca lo schermo", n)
    if n in _ALONE:
        return {"action": _ALONE[n]}
    for action, rx in _SAID_ALONE:
        if re.fullmatch(rx, n):
            return {"action": action}
    if len(n.split()) > 12 or _ELSEWHERE.search(n):
        return None
    verbs, things = _table_compiled()
    # every kind of verb the request starts with, the longest first: «chiudi a chiave» (lock) before «chiudi» (shut)
    found = sorted(((m.end(), i, kind) for i, (kind, verb) in enumerate(verbs) if (m := verb.match(n))), key=lambda f: (-f[0], f[1]))
    for end, _i, kind in found:
        rest = n[end:]
        for name, rx, does in things:
            if kind not in does:
                continue
            t = rx.fullmatch(rest)
            if not t:
                continue
            out = {"action": does[kind]}
            if out["action"] in ("shutdown", "restart", "sleep"):
                out["minutes"] = _minutes(n)
            elif name == "app":
                out["app"] = t.group(1)
            elif name == "folder":
                out["folder"] = FOLDERS[t.group(1)]
            return out
    return None


# ---- a typo in a command word: «alsa il volume», «blocca il compiuter», «apri la calcolatrcie» ---------------------
# Never a true Italian word (tools/italian: «porta» is not «posta», «alla» not «alza»), only into these words, only
# when the other half of the order is written right (the verb fixes the thing, the thing fixes the verb) and only if
# what comes out is an order match() knows.
_ORDER_VERBS = ("alza", "abbassa", "aumenta", "diminuisci", "riduci", "spegni", "accendi", "attiva", "disattiva",
                "riavvia", "blocca", "apri", "aprimi", "chiudi", "svuota", "mostra", "mostrami", "cattura", "togli",
                "riattiva")
# only long words: a typo of a short one is often another true word («porta» is not «posta», «causa» not «pausa»)
_ORDER_THINGS = ("volume", "luminosita", "schermo", "computer", "portatile", "cestino", "bluetooth", "wifi", "desktop",
                 "scrivania", "download", "documenti", "immagini", "musica", "canzone", "screenshot", "sospensione")
_LEVELS = {"alto", "basso", "su", "giu", "piu", "meno", "forte", "piano", "al", "a"}


def _distance(a: str, b: str) -> int:
    """Letters added, taken away, changed or swapped (two next to each other) from a to b."""
    d = [[i + j if i * j == 0 else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _closest(word: str, pool) -> str | None:
    """The one word of the pool this is a typo of; None if none, or two are as close."""
    limit = 2 if len(word) >= 5 and len(word) + 2 >= 7 else 1
    scored = sorted((_distance(word, w), w) for w in pool if abs(len(w) - len(word)) <= limit)
    if not scored or scored[0][0] > limit or scored[0][0] == 0 or len(scored) > 1 and scored[1][0] == scored[0][0]:
        return None
    return scored[0][1]


def _typo_fixed(n: str) -> str:
    from mingo.tools import italian

    words = n.split()
    if not 2 <= len(words) <= 6:
        return n
    apps = [a for a in APPS if " " not in a and len(a) >= 7]
    things = set(_ORDER_THINGS) | set(apps)
    verb_ok = any(w in _ORDER_VERBS or w in ("fai", "fammi", "metti", "mettimi") for w in words)
    thing_ok = any(w in things or w in ("audio", "suono", "pc", "wifi", "luce", "muto") for w in words)
    out = []
    for i, w in enumerate(words):
        fix = None
        if len(w) >= 3 and w not in things and w not in _ORDER_VERBS and not w.isdigit() and not italian.known(w):
            if i == 0 and thing_ok:
                fix = _closest(w, _ORDER_VERBS)
            if fix is None and (verb_ok or any(x in _LEVELS for x in words)):
                fix = _closest(w, things)
        out.append(fix or w)
    return " ".join(out)


def is_order(text: str) -> bool:
    """«alza il volume», «schermo più luminoso»: an order for the PC said plainly, by its verb or as a short request.
    Mingo does not doubt it (Assistant._doubt): «diminuisci l'audio» is never a broken sound."""
    n = re.sub(_START, "", _plain(text))
    if match(text) is None:
        return False
    return bool(re.match(r"(?:alza|abbassa|aumenta|diminuisci|riduci|spegni|accendi|attiva|disattiva|riavvia|blocca|"
                         r"apri|aprimi|chiudi|svuota|mostra|mostrami|metti|mettimi|togli|fai|fammi|cattura|riattiva|"
                         r"rimetti|silenzia|ammutolisci)\w*\b", n)) or len(n.split()) <= 4 or \
        bool(re.search(r"\b(?:alza|abbassa|aumenta|diminuisci|riduci)(?:lo|la)?" + _TAIL, n))  # «è troppo forte, abbassalo»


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


def _there(target: str) -> bool:
    """Is there a program behind it? Opening it does not tell: «Apro teams.» with no Teams on the PC (2026-12-26)."""
    if ":" in target:  # «spotify:»: who opens it, asked to Windows (ASSOCF_IS_PROTOCOL): a program, or an app of the Store
        who, said = ctypes.windll.shlwapi.AssocQueryStringW, ctypes.create_unicode_buffer(1024)
        return any(who(0x1000, kind, target.split(":")[0], None, said, ctypes.byref(ctypes.c_ulong(1024))) == 0
                   for kind in (2, 21))  # ASSOCSTR_EXECUTABLE, ASSOCSTR_APPID
    import winreg

    exe = target if target.endswith(".exe") else f"{target}.exe"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):  # where `start` looks after the PATH
        try:
            path = winreg.QueryValue(root, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}")
        except OSError:
            continue
        if Path(os.path.expandvars(path.strip('"'))).exists():
            return True
    return bool(shutil.which(target))


# Windows' Mail and its Calendar are inside Outlook now
_NOW_IN = {"posta": "outlook", "mail": "outlook", "email": "outlook", "calendario": "outlook", "registratore": "registratore di suoni"}


@functools.lru_cache(maxsize=1)
def _start_menu(ten_minutes: int) -> list[dict]:
    """The programs of the Start menu, the Store's too: [{"Name", "AppID"}]. Asked to PowerShell, about a second."""
    from .fixit import ps

    try:
        found = json.loads(ps("ConvertTo-Json @(Get-StartApps)") or "[]")
    except ValueError:
        return []
    return found if isinstance(found, list) else [found]


def _in_start(name: str) -> str | None:
    """«apri outlook», «apri zoom»: the program with these words in its name, the shortest one («Zoom Workplace»), and
    not its uninstaller nor its manual."""
    words = set(_plain(_NOW_IN.get(name, name)).split())
    found = [p for p in _start_menu(int(time.time() // 600)) if words and words <= set(_plain(p["Name"]).split())
             and not re.search(r"instal|\.(?:html?|chm|url|txt|pdf|rtf)$|https?:", f"{p['Name']} {p['AppID']}", re.I)]
    return "shell:AppsFolder\\" + min(found, key=lambda p: len(p["Name"]))["AppID"] if found else None


def similar_apps(name: str) -> list[str]:
    """The programs whose name sounds like the one said («fairfocs» → «Firefox»), by the names Windows shows."""
    if not IS_WINDOWS:
        return []
    from .finder import nearest

    return nearest(name, [p["Name"] for p in _start_menu(int(time.time() // 600))
                          if not re.search(r"instal|https?:", f"{p['Name']} {p['AppID']}", re.I)], limit=2)


def open_app(name: str) -> bool:
    if not IS_WINDOWS:
        return False
    target = APPS.get(name)
    target = target if target and _there(target) else _in_start(name)
    if not target:
        return False
    try:
        if target.startswith("shell:") or target.endswith(":") or ":" in target and not target.endswith(".exe"):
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

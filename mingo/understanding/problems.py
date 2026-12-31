"""The core's problem engine: finds which PC problem a request is about («non mi va internet», «audio rotto»)
and says how it is answered. See docs/architettura-pacchetti.md, sections 5 and 9.

Every problem is an entry with the same keys: id, about and broken (the two regexes), examples, and either
fix(core) (Mingo looks and fixes) or guide (the steps by hand) with button or settings. They come from the
problem packages (their PROBLEMS).
"""
import functools
import re
import unicodedata


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    text = re.sub(r"[’'`´]", " ", text)
    return re.sub(r"[^a-z0-9%]+", " ", text).strip()


# ---- what the problem is ---------------------------------------------------------------------------------

# something does not work, said in the ways people say it
BROKEN = (r"(?:non\s+(?:(?:mi|ci|si|me|gli|le|lo|la|ne|piu|proprio|riesco\s+a|riesco\s+ad|riesce\s+a|vuole|viene|vengono|"
           r"riesco\s+piu\s+a)\s+)*"
           r"(?:va|vanno|funzion\w*|parte|partono|sent\w*|vede|vedo|vedono|vedi|carica\w*|stamp\w*|rispond\w*|legge|"
           r"riconosc\w*|rilev\w*|trov\w*|colleg\w*|conn\w*|accend\w*|apr\w*|esc\w*|prend\w*|accoppi\w*|abbin\w*|"
           r"navig\w*|entr\w*|aggiorn\w*|muove|muov\w*|scriv\w*|clicc\w*|compar\w*|appar\w*|segnal\w*|c\s+e|e\s+piu|"
           r"and\w*|us\w*|attiv\w*|ricev\w*)"
           r"|(?:e|sono)(?:\s+(?:diventat\w*|rimast\w*))?\s+(?:rott\w*|mort\w*|bloccat\w*|impallat\w*|sparit\w*|spent\w*|"
           r"lent\w*|mut[oaie]|disattivat\w*)"
           r"|continua\s+a\s+\w+|e\s+impazzit\w*|e\s+fermo|si\s+ferma|va\s+e\s+viene"
           r"|si\s+(?:e\s+)?(?:bloccat\w*|blocca|impalla\w*|spent\w*|spegne|disconnett\w*|scollega\w*|stacca\w*|"
           r"interromp\w*|disattiva\w*)"
           r"|(?:ha|hanno)\s+smesso|smesso\s+di|va\s+male|funziona\s+male|da\s+errore|errore|problem\w*|guast\w*|"
           r"aiut\w*|come\s+(?:risolvo|sistemo)|cosa\s+(?:faccio|devo\s+fare)|sistema\w*|ripara\w*|"
           r"risolv\w*|muto|mutat\w*|zitto|niente|nulla|nessun\w*|senza|scollegat\w*|disconness\w*|offline|cade|cadono|"
           r"salta|saltano|sparisc\w*|scompar\w*|lent\w*|lentissim\w*|non\s+c\s+e|manca|assente|limitat\w*|instabile)")

# not a problem to fix: a search, a command, a question about something else
_NOT_A_PROBLEM = re.compile(r"^(?:cerca|cercami|cercare|trova|trovami|apri|aprimi|chiudi|chiudimi|crea|creami|scrivi|"
                            r"scrivimi|metti|mettimi|alza|abbassa|che\s+tempo|quanto\s+manca|ricordami|traduci|"
                            r"ricorda|ricordati|segnati|segna|memorizza|annota|annotati|tieni\s+a\s+mente|"
                            r"quanto\s+fa|quanto\s+fanno|calcola\w*|quant\s+e\s+il|quanto\s+e\s+il)\b"
                            r"|\bsu\s+internet\b.*\b(?:ricett\w*|come\s+si\s+fa|cerca|notizie|prezzo)\b")



# the sound, the battery, the screen of another device: not the PC's («il volume del telefono è basso»). Only
# these: «l'hotspot del telefono non va» (the PC's internet) and «il televisore col cavo HDMI resta nero» (a second
# screen) are PC problems.
_OTHER_DEVICE = re.compile(r"\b(?:volume|audio|suono|suoneria|batteria|luminosita|schermo|display|memoria)\s+"
                           r"(?:del|della|dello|dell|di)\s+(?:mio\s+|mia\s+)?(?:telefono|telefonino|cellulare|smartphone|"
                           r"iphone|tablet|ipad|televisione|televisore|tv|radio|macchina|auto|orologio)\b")
_THIS_PC = re.compile(r"\b(?:pc|computer|portatile|notebook|laptop|windows)\b")


# the words that tell the problem: one wrong letter in them is forgiven («schremo», «bluetotoh»)
VOCAB = sorted({
    "schermo", "tastiera", "bluetooth", "batteria", "stampante", "microfono", "telecamera", "fotocamera", "luminosita",
    "internet", "connessione", "cuffie", "auricolari", "altoparlanti", "chiavetta", "aggiornamento", "aggiornamenti",
    "orario", "orologio", "sbagliata", "indietro", "avanti", "girato", "capovolto", "ribaltato", "sottosopra",
    "risponde", "bloccato", "impallato", "carica", "scarica", "finisce", "subito", "funziona", "accende", "rilevato",
    "monitor", "proiettore", "touchpad", "cursore", "puntatore", "esterno", "volume", "suono", "audio", "musica",
    "sento", "sentono", "router", "modem", "pagine", "navigare", "collegato", "collegate", "webcam", "excel", "teams",
    "gioco", "scuro", "luminoso", "abbassare", "alzare", "risoluzione", "sgranato", "sfocato", "secondo", "riconosce",
    "trovo", "accoppia", "stampa", "chiavetta", "disco", "risponde", "funzionano", "sistemalo", "sentire", "schermi"})


def _fix_typos(n: str) -> str:
    from mingo.tools.finder import close

    try:
        from mingo.tools import italian

        real = italian.known if italian._hunspell() else (lambda w: False)
    except Exception:
        def real(word):
            return False
    out = []
    for tok in n.split():
        if len(tok) >= 4 and tok not in VOCAB and not real(tok):
            near = [v for v in VOCAB if close(tok, v)]
            if len(set(near)) == 1:
                tok = near[0]
        out.append(tok)
    return " ".join(out)


# ---- the simplest way of saying it: «non va internet», «audio rotto», «chiavetta ko» ---------------------------

# the thing named, by problem (as _plain writes it: no accents, no apostrophes)
_SIMPLE_THINGS = {
    "internet": ["internet", "wifi", "wi fi", "wi fy", "rete", "rete wifi", "connessione", "router", "modem", "linea",
                 "youtube", "google", "siti", "sito", "pagine", "wireless", "fibra", "adsl", "hotspot", "cavo di rete",
                 "ethernet", "navigazione", "rete internet", "connessione internet", "internet del pc"],
    "audio": ["audio", "suono", "suoni", "cuffie", "cuffiette", "auricolari", "casse", "cassa", "altoparlanti",
              "altoparlante", "volume", "musica", "airpods", "jack", "speaker", "headset", "audio del pc",
              "audio del computer", "sonoro"],
    "mic": ["microfono", "micro", "mic", "microfono delle cuffie"],
    "webcam": ["webcam", "telecamera", "fotocamera", "videocamera", "cam", "camera"],
    "printer": ["stampante", "stampa", "stampanti"],
    "keyboard": ["tastiera", "tasti", "tasto", "chiocciola", "accenti", "lettere"],
    "mouse": ["mouse", "touchpad", "trackpad", "freccina", "freccia", "cursore", "puntatore", "touch pad"],
    "usb": ["chiavetta", "usb", "pennetta", "disco esterno", "hard disk esterno", "hard disk", "scheda sd", "sd",
            "pen drive", "pendrive", "chiavetta usb", "porta usb", "porte usb"],
    "bluetooth": ["bluetooth"],
    "second_monitor": ["secondo schermo", "secondo monitor", "monitor esterno", "schermo esterno", "proiettore", "tv",
                       "hdmi", "televisore", "doppio schermo", "altro schermo"],
    "battery": ["batteria", "caricabatterie", "caricabatteria", "caricatore", "alimentatore", "ricarica"],
    "updates": ["aggiornamenti", "aggiornamento", "windows update", "update"],
    "brightness": ["luminosita"],
    "time": ["ora", "orologio", "data", "orario"],
    "start_menu": ["start", "menu start", "ricerca di windows", "barra di ricerca", "tasto start"],
    "taskbar": ["barra delle applicazioni", "taskbar", "barra in basso", "barra di windows"],
    "desktop_icons": ["icone del desktop", "icone sul desktop"],
    "frozen_app": ["google chrome", "chrome", "team", "word", "excel", "powerpoint", "teams", "zoom", "spotify", "programma", "app",
                   "applicazione", "esplora file", "browser", "edge", "firefox", "outlook", "discord", "whatsapp",
                   "gioco", "steam"],
}
_SIMPLE_BY_NOUN = {noun: pid for pid, nouns in _SIMPLE_THINGS.items() for noun in nouns}
_SIMPLE_NOUN = "|".join(sorted((re.escape(x).replace(r"\ ", r"\s+") for x in _SIMPLE_BY_NOUN), key=len, reverse=True))
_SIMPLE_ART = r"(?:(?:il|lo|la|l|i|gli|le|un|una|mio|mia|miei|mie|tuo|del|della|dello|dei|delle|con|col)\s+)*"
_SIMPLE_VERB = r"(?:va|vanno|funziona|funzionano|parte|partono|risponde|rispondono|si\s+accende|si\s+accendono|si\s+sente)"
_SIMPLE_AFTER = (rf"non\s+(?:mi\s+|ci\s+)?{_SIMPLE_VERB}(?:\s+piu)?(?:\s+bene)?|niente|zero|nada|"
                 r"(?:e\s+|sono\s+|si\s+e\s+|si\s+sono\s+)?(?:rott|sparit|mort|guast|andat|impazzit|saltat|partit|"
                 r"bloccat|in\s+tilt|fuori\s+uso)\w*|ko|k\s+o|kaputt|problem\w*|non\s+c\s+e(?:\s+piu)?|in\s+panne")
_SIMPLE_BEFORE = (rf"non\s+(?:mi\s+|ci\s+)?{_SIMPLE_VERB}(?:\s+piu)?(?:\s+bene)?|niente|zero|nessun\w*|"
                  r"(?:ho\s+)?(?:dei\s+|un\s+|qualche\s+|grossi\s+)?problem\w*(?:\s+(?:con|col|al|alla|allo|ai|alle|nel|nella|del|della))?|"
                  r"guasto|non\s+c\s+e(?:\s+piu)?|e\s+(?:rott|sparit|mort|guast)\w*")
_SIMPLE_RE = re.compile(rf"(?:(?:{_SIMPLE_BEFORE})\s+{_SIMPLE_ART}(?P<a>{_SIMPLE_NOUN})|"
                        rf"{_SIMPLE_ART}(?P<b>{_SIMPLE_NOUN})\s+(?:{_SIMPLE_AFTER}))")
_SIMPLE_END = re.compile(r"(?:\s+(?:aiutami|aiuto|ti\s+prego|per\s+favore|di\s+nuovo|ancora|da\s+ieri|da\s+stamattina|da\s+oggi|"
                         r"cosa\s+faccio|che\s+faccio|come\s+faccio|come\s+risolvo|puoi\s+sistemarlo|sistemalo(?:\s+tu)?|"
                         r"all\s+improvviso|non\s+so\s+perche|help|uffa|cavolo|accidenti|mingo|grazie|sul\s+pc|"
                         r"del\s+pc|del\s+computer|sul\s+computer|sul\s+portatile|nel\s+pc))+$")


# «internet c'è?», «ho internet?», «il wifi va?», «sono connesso?»: asked, and the check answers it
_SIMPLE_ASK_RE = re.compile(rf"(?:(?:ho|c\s+e|ce|va|funziona|ce\s+l\s+ho)\s+{_SIMPLE_ART}(?P<a>{_SIMPLE_NOUN})|"
                            rf"{_SIMPLE_ART}(?P<b>{_SIMPLE_NOUN})\s+(?:c\s+e|ce|va|funziona|ok|c\s+e\s+o\s+no|va\s+o\s+no|funziona\s+o\s+no)|"
                            r"(?P<c>sono\s+(?:connesso|connessa|collegato|collegata|online|in\s+rete)))")


def _simple(n: str) -> str | None:
    """«non va internet», «audio rotto», «problemi con la stampante», «aiuto chrome non va»: the whole request is
    a thing of the PC and a word for «it does not work». Longer sentences are for the rules below."""
    n = re.sub(r"^(?:(?:mi\s+aiuti|uffa|oddio|ciao|ciao\s+mingo|aiuto|aiutami|help|scusa|senti|allora|ehi|mingo|ho\s+un\s+problema)"
               r"\s+)+", "", n)
    n = _SIMPLE_END.sub("", n).strip()
    m = _SIMPLE_RE.fullmatch(n) or _SIMPLE_RE.fullmatch(re.sub(r"^(?:niente|zero)\s+", "", n))  # «niente, programma ko»
    if not m:
        ask = _SIMPLE_ASK_RE.fullmatch(n)
        if not ask:
            return None
        if ask.group("c"):
            return "internet"
        m = ask
    noun = re.sub(r"\s+", " ", m.group("a") or m.group("b"))
    return _SIMPLE_BY_NOUN.get(noun)


# The order the problems are tried in, after the simplest ways of saying them (_simple): the first one that fits
# wins. In it, first=True problems go before the others and first=False after them (the old pcguide «before» flag).
ORDER = [
    # the team's guides checked first: «la finestra è fuori dallo schermo» is not the resolution
    "colors", "windows_voice", "mouse_setting", "changed_settings",  # a setting of Windows changed by mistake: Mingo looks (screen/usual.py)
    "wireless_input", "keyboard_switch", "mouse_scroll", "offscreen_window", "small_text", "taskbar", "start_menu", "desktop_icons", "browser_zoom", "browser_cache",
    "browser_only", "audio_balance", "usb_eject", "long_path", "blank_window", "cert_error", "dns_error",
    "browser_popups", "graphics_glitch", "overwrite_mode",
    # the problems Mingo checks and fixes (fixit), the most specific first
    "mic", "webcam", "second_monitor", "display_rotated", "display_resolution", "brightness", "bluetooth", "printer",
    "keyboard", "mouse", "usb", "updates", "battery", "time", "frozen_app", "audio", "internet",
    # the other guides
    "black_screen", "uninstall_blocked", "browser_passwords", "wrong_app", "file_in_use",
    "boot_slow", "archive", "recycle_bin", "app_language", "login_password", "overheat", "adware",
    "attachment_open", "blue_screen", "sudden_restart", "wont_shutdown", "app_wont_open", "strange_noise", "windows_activation",
    "deleted_by_mistake", "clicked_link", "strange_mail", "stolen_password", "mail_login",
]


# heard.py reads the strings of this module as words people say: so comments instead of docstrings below, and
# dict(...) instead of {"key": ...}, keep the engine's own words out of it.

# every known problem: the packages' PROBLEMS
@functools.cache
def entries() -> list[dict]:
    from mingo import packages

    return [e for p in packages.ALL for e in getattr(p, "PROBLEMS", [])]


def entry(pid: str) -> dict | None:
    return next((e for e in entries() if e["id"] == pid), None)


# every problem the AI can name, in ORDER: not the ones answered as another (same_as)
@functools.cache
def for_ai() -> list[str]:
    return [pid for pid in ORDER if "same_as" not in entry(pid)]


# (id, first, the (about, broken) pairs compiled) in ORDER
@functools.cache
def _checks() -> list[tuple]:
    out = []
    for pid in ORDER:
        e = entry(pid)
        pairs = [(e["about"], e.get("broken"))] + e.get("also", [])
        out.append((pid, e.get("first"), [(re.compile(a), re.compile(b) if b else None) for a, b in pairs]))
    return out


def match(text: str) -> str | None:
    """The PC problem in the request, or None: "internet", "audio", "mic", "webcam", "display_rotated",
    "display_resolution", "second_monitor", "brightness", "bluetooth", "printer", "keyboard", "mouse", "usb",
    "updates", "battery", "time", "frozen_app"."""
    # its own id also when another answers it (same_as): do_fix_pc first checks that its package is on
    n = _plain(text)
    n = re.sub(r"^(?:ehi\s+|ok\s+|allora\s+|senti\s+|scusa\s+|mingo\s+|aiuto\s+|aiutami\s+|help\s+|dai\s+|per\s+favore\s+|"
               r"perfavore\s+|ti\s+prego\s+|puoi\s+|potresti\s+)+", "", n)
    # «non svuotare il cestino», «non abbassare la luminosità»: an order not to do something, not a problem
    if re.match(r"(?:no\s+)?non\s+(?:(?:mi|ci|lo|la|li|le|ti|piu)\s+)*\w+(?:are|ere|ire|(?:ar|er|ir)(?:lo|la|li|le|mi|ci|ne))\b", n):
        return None
    if not n or (_NOT_A_PROBLEM.search(n) and not re.search(r"\b(?:non|problema|aiut)\w*\b", n)):
        return None
    if _OTHER_DEVICE.search(n) and not _THIS_PC.search(n):
        return None  # «il volume del telefono è basso»: not the PC's, Mingo cannot fix it
    fixed = _fix_typos(n)
    attempts = (fixed, n) if fixed != n else (n,)
    for attempt in attempts:
        simple = _simple(attempt)
        if simple:
            return simple
    for group in (True, None, False):  # first=True first, then the ones without first, then first=False
        for attempt in attempts:
            for pid, first, pairs in _checks():
                if first is not group or not any(a.search(attempt) and (b is None or b.search(attempt)) for a, b in pairs):
                    continue
                if pid == "bluetooth" and re.search(r"\b(?:cuffi|auricolar|airpods|casse|cassa)\w*\b.*\bsent", attempt):
                    return "audio"  # «le cuffie bluetooth non si sentono»: the sound, not the pairing
                return pid
    return None

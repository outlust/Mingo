"""Mingo as an IT helper: the everyday PC problems people have, recognised however they are said («non mi va
internet», «le cuffie non si sentono anche se sono collegate», «lo schermo è girato»), checked on the PC itself,
fixed when it is safe to do it without asking, explained in a few plain steps otherwise.

match() finds the problem in a request (tested on many thousands of sentences: packaging/fixit_corpus.py).
The checks and fixes are Windows calls without administrator rights; elsewhere they say they cannot look.
"""
import ctypes
import logging
import re
import socket
import subprocess
import time
import sys
import unicodedata
import urllib.request

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    text = re.sub(r"[’'`´]", " ", text)
    return re.sub(r"[^a-z0-9%]+", " ", text).strip()


# ---- what the problem is ---------------------------------------------------------------------------------

# something does not work, said in the ways people say it
_BROKEN = (r"(?:non\s+(?:(?:mi|ci|si|me|gli|le|lo|la|ne|piu|proprio|riesco\s+a|riesco\s+ad|riesce\s+a|vuole|viene|vengono|"
           r"riesco\s+piu\s+a)\s+)*"
           r"(?:va|vanno|funzion\w*|parte|partono|sent\w*|vede|vedo|vedono|vedi|carica\w*|stamp\w*|rispond\w*|legge|"
           r"riconosc\w*|rilev\w*|trov\w*|colleg\w*|conn\w*|accend\w*|apr\w*|esc\w*|prend\w*|accoppi\w*|abbin\w*|"
           r"navig\w*|entr\w*|aggiorn\w*|muove|muov\w*|scriv\w*|clicc\w*|compar\w*|appar\w*|segnal\w*|c\s+e|e\s+piu|"
           r"and\w*|us\w*|attiv\w*|ricev\w*)"
           r"|e\s+(?:rott\w*|mort\w*|bloccat\w*|impallat\w*|sparit\w*|spent\w*|lent\w*|muto|disattivat\w*)"
           r"|continua\s+a\s+\w+|e\s+impazzit\w*|e\s+fermo|si\s+ferma|va\s+e\s+viene"
           r"|si\s+(?:e\s+)?(?:bloccat\w*|blocca|impalla\w*|spent\w*|spegne|disconnett\w*|scollega\w*|stacca\w*|"
           r"interromp\w*|disattiva\w*)"
           r"|(?:ha|hanno)\s+smesso|smesso\s+di|va\s+male|funziona\s+male|da\s+errore|errore|problem\w*|guast\w*|"
           r"aiut\w*|come\s+(?:risolvo|sistemo)|cosa\s+(?:faccio|devo\s+fare)|sistema\w*|ripara\w*|"
           r"risolv\w*|muto|mutat\w*|zitto|niente|nulla|nessun\w*|senza|scollegat\w*|disconness\w*|offline|cade|cadono|"
           r"salta|saltano|lent\w*|lentissim\w*|non\s+c\s+e|manca|assente|limitat\w*|instabile)")

_RULES = [
    # the most specific first
    ("mic", r"\b(?:microfono|microfon\w*|mic|micro)\b|non\s+(?:mi\s+)?sentono|non\s+mi\s+sente\b|nessuno\s+mi\s+sente|"
            r"non\s+sentono\s+(?:quello\s+che\s+dico|la\s+mia\s+voce|cosa\s+dico)|la\s+mia\s+voce\s+non", None),
    ("webcam", r"\b(?:webcam|web\s+cam|telecamera|fotocamera|videocamera|camera\s+del\s+(?:pc|portatile|computer))\b|"
               r"non\s+mi\s+vedono|non\s+mi\s+vede\s+nessuno", None),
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
    ("bluetooth", r"\b(?:bluetooth|blutooth|bluetoot|blue\s+tooth|bluethoot|bluetuth)\b", None),
    ("printer", r"\b(?:stampant\w*|stampa\w*|stampo|stamparl\w*|coda\s+di\s+stampa)\b",
     _BROKEN + r"|riesco\s+a\s+stampare|bloccat|inceppat|offline|errore"),
    ("keyboard", r"\b(?:tastiera|tasti|tasto|chiocciola|accenti|accentat\w*|lettere|caratteri|simboli|bloc\s+num|"
                 r"maiuscol\w*|cancelletto|euro|apostrofo)\b",
     _BROKEN + r"|sbagliat\w*|stran\w*|invertit\w*|al\s+posto|invece\s+di|diversi|numeri\s+invece|impazzit\w*|"
     r"in\s+inglese|in\s+americano|in\s+un\s+altra\s+lingua|layout|esce\s+(?:un\s+)?(?:altr\w*|sbagliat\w*)|"
     r"altro\s+simbolo|(?:tutto\s+)?in\s+maiuscolo|tutto\s+maiuscolo|riesco\s+a\s+(?:fare|scrivere|trovare)|come\s+(?:si\s+)?(?:fa|scrive)|dove\s+(?:e|si\s+trova)"),
    ("mouse", r"\b(?:mouse|touchpad|touch\s+pad|trackpad|cursore|puntatore|freccina|freccetta|tappetino)\b",
     _BROKEN + r"|scatt\w*|sparit\w*|impazzit\w*|fermo|non\s+si\s+muove|da\s+solo|trema"),
    ("usb", r"\b(?:chiavetta|chiavette|pennetta|pendrive|pen\s+drive|chiave\s+usb|usb|hard\s+disk\s+esterno|"
            r"disco\s+esterno|ssd\s+esterno|scheda\s+sd|micro\s+sd|sd\s+card|memoria\s+esterna)\b",
     _BROKEN + r"|vede|legge|compare|appare|non\s+viene\s+(?:vist|lett|rilevat|riconosciut|trovat)\w*"),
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
    ("audio", r"\b(?:voce\s+(?:dei|del|nei|nel)\s+(?:video|film)|cuffi\w*|auricolar\w*|airpods|airpod|headset|casse|cassa|cassette|altoparlant\w*|speaker|audio|"
              r"suono|suoni|volume|jack|musica|sonoro)\b|non\s+(?:si\s+)?sent\w*\s+(?:niente|nulla|piu|bene)|"
              r"\b(?:pc|computer|portatile)\s+e\s+muto\b|\bnon\s+(?:mi\s+)?suona\b|non\s+fa\s+(?:piu\s+)?(?:rumore|suoni)\b|"
              r"non\s+sento|non\s+si\s+sente",
     _BROKEN + r"|non\s+ha\b|basso|bassissimo|gracchi\w*|disturbat\w*|frusci\w*|dalle\s+casse|dal\s+pc\s+invece|non\s+sento|"
     r"collegat\w*|attaccat\w*|inserit\w*|suona|rumore"),
    ("internet", r"\b(?:internet|wifi|wi\s+fi|wi\s+fy|wireless|wlan|rete|connessione|connessioni|online|router|"
                 r"modem|hotspot|ethernet|cavo\s+di\s+rete|navigare|navigo|sito|siti|pagina|pagine|youtube|google|fibra|adsl|"
                 r"linea|wi)\b|non\s+(?:mi\s+)?(?:connette|collega|naviga)|sono\s+offline|senza\s+connessione|"
                 r"\b(?:mi|si|ti)\s+connett\w*|\bconnetter\w*|\bconnesso\b|\bsi\s+collega\b|\b(?:pc|computer|portatile)\s+e\s+offline|"
                 r"\bcampo\b|modalita\s+aereo|mappamondo",
     _BROKEN + r"|lent\w*|cade|caduta|caduto|salta\w*|scarso|debol\w*|pers[oa]\b|non\s+carica\w*|"
     r"non\s+ho\s+(?:piu\s+)?(?:internet|connessione|rete|campo)|spent\w*|spegn\w*|grigi\w*|croce|"
     r"\bno\b|offline|aereo|mappamondo|non\s+(?:mi\s+)?(?:riesco\s+a\s+)?conn\w*|a\s+scatti|aggancia\w*|"
     r"(?:funziona|va)\s+(?:sul|col|con\s+il)\s+(?:telefono|cellulare)\s+ma\s+non"),
]
_COMPILED = [(pid, re.compile(subj), re.compile(sym) if sym else None) for pid, subj, sym in _RULES]
# not a problem to fix: a search, a command, a question about something else
_NOT_A_PROBLEM = re.compile(r"^(?:cerca|cercami|cercare|trova|trovami|apri|aprimi|chiudi|chiudimi|crea|creami|scrivi|"
                            r"scrivimi|metti|mettimi|alza|abbassa|che\s+tempo|quanto\s+manca|ricordami|traduci|"
                            r"ricorda|ricordati|segnati|segna|memorizza|annota|annotati|tieni\s+a\s+mente)\b"
                            r"|\bsu\s+internet\b.*\b(?:ricett\w*|come\s+si\s+fa|cerca|notizie|prezzo)\b")


PROBLEMS = list(dict.fromkeys(pid for pid, _, _ in _RULES))  # the guides of pcguide are added below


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


def match(text: str) -> str | None:
    """The PC problem in the request, or None: "internet", "audio", "mic", "webcam", "display_rotated",
    "display_resolution", "second_monitor", "brightness", "bluetooth", "printer", "keyboard", "mouse", "usb",
    "updates", "battery", "time", "frozen_app"."""
    n = _plain(text)
    n = re.sub(r"^(?:ehi\s+|ok\s+|allora\s+|senti\s+|scusa\s+|mingo\s+|aiuto\s+|aiutami\s+|help\s+|dai\s+|per\s+favore\s+|"
               r"perfavore\s+|ti\s+prego\s+|puoi\s+|potresti\s+)+", "", n)
    if not n or (_NOT_A_PROBLEM.search(n) and not re.search(r"\b(?:non|problema|aiut)\w*\b", n)):
        return None
    fixed = _fix_typos(n)
    for attempt in ((fixed, n) if fixed != n else (n,)):
        simple = _simple(attempt)
        if simple:
            return simple
    from mingo.tools import pcguide

    for attempt in ((fixed, n) if fixed != n else (n,)):
        early = pcguide.match(attempt, before=True)  # «la finestra è fuori dallo schermo» is not the resolution
        if early:
            return early
    for attempt in ((fixed, n) if fixed != n else (n,)):
        for pid, subject, symptom in _COMPILED:
            if subject.search(attempt) and (symptom is None or symptom.search(attempt)):
                if pid == "bluetooth" and re.search(r"\b(?:cuffi|auricolar|airpods|casse|cassa)\w*\b.*\bsent", attempt):
                    return "audio"  # «le cuffie bluetooth non si sentono»: the sound, not the pairing
                return pid
    for attempt in ((fixed, n) if fixed != n else (n,)):
        late = pcguide.match(attempt, before=False)
        if late:
            return late
    return None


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


# ---- internet ---------------------------------------------------------------------------------------------

def network_state() -> dict:
    """What the PC knows about its connection: adapters with an address, Wi-Fi name and signal."""
    import psutil

    stats, addrs = psutil.net_if_stats(), psutil.net_if_addrs()
    up, apipa = [], []
    for name, st in stats.items():
        if not st.isup or re.search(r"loopback|vethernet|virtual|vmware|hyper-v|bluetooth|tap|vpn", name, re.I):
            continue
        for a in addrs.get(name, []):
            if a.family == socket.AF_INET and not a.address.startswith("127."):
                (apipa if a.address.startswith("169.254.") else up).append(name)
    wifi = {}
    if IS_WINDOWS:
        out = _run(["netsh", "wlan", "show", "interfaces"])
        ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
        signal = re.search(r"(\d{1,3})\s*%", out)
        if ssid:
            wifi = {"ssid": ssid.group(1).strip(), "signal": int(signal.group(1)) if signal else None}
    return {"up": sorted(set(up)), "apipa": sorted(set(apipa) - set(up)), "wifi": wifi}


def gateways() -> list[str]:
    """The routers the PC can send to (its default gateways): none means it is not on any network."""
    if not IS_WINDOWS:
        return []
    out, found = _run(["ipconfig"]).splitlines(), []
    for i, line in enumerate(out):
        if "gateway" not in line.lower():
            continue
        rest = [line] + [ln for ln in out[i + 1:i + 3] if ln.startswith(" " * 20) and ":" not in ln.split("%")[0][:30]]
        for chunk in rest:
            for ip in re.findall(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", chunk):
                if ip != "0.0.0.0":
                    found.append(ip)
    return sorted(set(found))


def wifi_details() -> dict:
    """What Windows says about the Wi-Fi: {"present", "radio_on", "hardware_off", "connected", "ssid", "signal"}."""
    if not IS_WINDOWS:
        return {"present": False}
    out = _run(["netsh", "wlan", "show", "interfaces"])
    if not re.search(r"^\s*(?:Name|Nome)\s*:", out, re.M):
        return {"present": False}  # no Wi-Fi card, or the WLAN service is off
    low = out.lower()
    software_off = bool(re.search(r"software\s*(?:off|disattivat\w*|spent\w*|disabilitat\w*)", low))
    hardware_off = bool(re.search(r"hardware\s*(?:off|disattivat\w*|spent\w*|disabilitat\w*)", low))
    ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
    signal = re.search(r"(\d{1,3})\s*%", out)
    return {"present": True, "radio_on": not (software_off or hardware_off), "hardware_off": hardware_off,
            "connected": bool(ssid), "ssid": ssid.group(1).strip() if ssid else "",
            "signal": int(signal.group(1)) if signal and ssid else None}


def airplane_mode() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\RadioManagement\SystemRadioState") as k:
            return int(winreg.QueryValueEx(k, "")[0]) == 1
    except OSError:
        return False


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


def turn_wifi_on() -> bool:
    return bool(set_radio("wifi", True))


def known_networks_in_range() -> list[str]:
    """Wi-Fi networks this PC has used before and can see now (it can join them without a password)."""
    if not IS_WINDOWS:
        return []
    profiles = set(re.findall(r"^\s+[^:\n]*(?:Profile|Profilo)[^:\n]*:\s*(.+?)\s*$", _run(["netsh", "wlan", "show", "profiles"]), re.M))
    visible = re.findall(r"^SSID\s+\d+\s*:\s*(.+?)\s*$", _run(["netsh", "wlan", "show", "networks"]), re.M)
    return [s for s in visible if s in profiles]


def connect_wifi(name: str) -> bool:
    return IS_WINDOWS and bool(_run(["netsh", "wlan", "connect", f"name={name}"]))


def wait_for_network(seconds: float = 12.0) -> bool:
    import time as _time

    end = _time.time() + seconds
    while _time.time() < end:
        if gateways():
            return True
        _time.sleep(1)
    return False


def adapters() -> list[dict]:
    """The real network cards (no virtual ones): [{"name", "status", "wifi", "wired"}]. Status is Windows' own
    word in English whatever the language: Up, Disconnected, Disabled, Not Present."""
    if not IS_WINDOWS:
        return []
    import json

    out = _ps("Get-NetAdapter -Physical | Select-Object Name,Status,PhysicalMediaType,InterfaceDescription | "
              "ConvertTo-Json -Compress")
    try:
        rows = json.loads(out) if out.strip() else []
    except ValueError:
        return []
    found = []
    for r in rows if isinstance(rows, list) else [rows]:
        kind = f"{r.get('PhysicalMediaType') or ''} {r.get('InterfaceDescription') or ''}"
        if re.search(r"bluetooth", kind, re.I):
            continue
        wifi = bool(re.search(r"802\.11|wireless|wi-?fi|wlan", kind, re.I))
        found.append({"name": r.get("Name") or "", "status": str(r.get("Status") or ""), "wifi": wifi,
                      "wired": not wifi and bool(re.search(r"802\.3|ethernet|gbe|lan", kind, re.I))})
    return found


def enable_adapter(name: str) -> bool:
    """Switch a disabled network card back on. It needs the administrator: Windows asks the person for it."""
    if not IS_WINDOWS or not re.fullmatch(r"[\w\- .()#]+", name):
        return False
    cmd = f"Enable-NetAdapter -Name '{name}' -Confirm:$false"
    _ps(cmd)
    if any(a["name"] == name and a["status"] != "Disabled" for a in adapters()):
        return True
    _ps(f"Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile','-Command',\"{cmd}\"",
        timeout=90)
    return any(a["name"] == name and a["status"] != "Disabled" for a in adapters())


def cable_plugged(cards: list[dict] | None = None) -> bool | None:
    """Is a network cable in? None when the PC has no cable port, or none of them is switched on."""
    wired = [a for a in (adapters() if cards is None else cards) if a["wired"] and a["status"] != "Disabled"]
    if not wired:
        return None
    return any(a["status"] == "Up" for a in wired)


def ping(host: str) -> bool:
    if not IS_WINDOWS or not re.fullmatch(r"[\d.]+", host):
        return False
    try:
        return subprocess.run(["ping", "-n", "2", "-w", "1000", host], capture_output=True, timeout=8,
                              creationflags=NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def can_reach(host: str = "1.1.1.1", port: int = 443, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def names_work() -> bool:
    """Do site names turn into addresses (DNS)?"""
    try:
        socket.getaddrinfo("www.msftconnecttest.com", 80)
        return True
    except OSError:
        return False


def internet_works(timeout: float = 4.0) -> bool:
    """The page Windows itself uses to know if it is online."""
    try:
        with urllib.request.urlopen("http://www.msftconnecttest.com/connecttest.txt", timeout=timeout) as r:
            return b"Microsoft Connect Test" in r.read(200)
    except Exception:
        return False


def flush_dns() -> bool:
    return IS_WINDOWS and bool(_run(["ipconfig", "/flushdns"]))


def renew_address() -> None:
    if IS_WINDOWS:
        _run(["ipconfig", "/renew"], timeout=30)


# ---- sound: Windows' Core Audio through COM (no extra library) --------------------------------------------

class _GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16), ("d3", ctypes.c_uint16), ("d4", ctypes.c_ubyte * 8)]

    def __init__(self, text: str):
        super().__init__()
        import uuid

        b = uuid.UUID(text).bytes_le
        ctypes.memmove(ctypes.byref(self), b, 16)


CLSID_MMDeviceEnumerator = "BCDE0395-E52F-467C-8E3D-C4579291692E"
IID_IMMDeviceEnumerator = "A95664D2-9614-4F35-A746-DE8DB63617E6"
IID_IAudioEndpointVolume = "5CDF2C82-841E-4546-9722-0CF74078229A"
CLSID_PolicyConfig = "870AF99C-171D-4F9E-AF0D-E63DF40C2BC9"
IID_IPolicyConfig = "F8679F50-850A-41CF-9C72-430F290290C8"
RENDER, CAPTURE = 0, 1
HEADPHONE_WORDS = re.compile(r"cuffi|headphone|headset|auricolar|airpods|buds|earbud|bluetooth|bt\b|hands-free|"
                             r"vivavoce|jabra|sony|bose|jbl|sennheiser|beats|logitech|hyperx|steelseries|razer|corsair",
                             re.I)


def _com(obj, index: int, *args, argtypes=(), restype=ctypes.c_long):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)


def _release(obj) -> None:
    if obj:
        _com(obj, 2, restype=ctypes.c_ulong)


class Audio:
    """The PC's sound outputs and microphones: which is used, muted or not, how loud; and changing them."""

    def __init__(self):
        if not IS_WINDOWS:
            raise OSError("not Windows")
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitializeEx(None, 2)  # this thread may already be in COM: fine
        self._ole32 = ole32
        self.enum = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(ctypes.byref(_GUID(CLSID_MMDeviceEnumerator)), None, 23,
                                    ctypes.byref(_GUID(IID_IMMDeviceEnumerator)), ctypes.byref(self.enum))
        if hr != 0:
            raise OSError(f"audio devices not available ({hr & 0xFFFFFFFF:#x})")

    def _name(self, device) -> str:
        store = ctypes.c_void_p()
        if _com(device, 4, 0, ctypes.byref(store), argtypes=(ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))) != 0:
            return ""
        key = (ctypes.c_ubyte * 20)()
        ctypes.memmove(key, ctypes.byref(_GUID("A45C254E-DF1C-4EFD-8020-67D146A850E0")), 16)
        ctypes.cast(ctypes.byref(key, 16), ctypes.POINTER(ctypes.c_uint32))[0] = 14  # PKEY_Device_FriendlyName
        var = (ctypes.c_ubyte * 24)()
        name = ""
        if _com(store, 5, ctypes.byref(key), ctypes.byref(var), argtypes=(ctypes.c_void_p, ctypes.c_void_p)) == 0:
            if ctypes.cast(var, ctypes.POINTER(ctypes.c_ushort))[0] == 31:  # VT_LPWSTR
                ptr = ctypes.cast(ctypes.byref(var, 8), ctypes.POINTER(ctypes.c_wchar_p))[0]
                name = ptr or ""
            self._ole32.PropVariantClear(ctypes.byref(var))
        _release(store)
        return name

    def _id(self, device) -> str:
        p = ctypes.c_wchar_p()
        if _com(device, 5, ctypes.byref(p), argtypes=(ctypes.POINTER(ctypes.c_wchar_p),)) != 0:
            return ""
        value = p.value or ""
        self._ole32.CoTaskMemFree(p)
        return value

    def devices(self, flow: int = RENDER) -> list[dict]:
        """The active ones: [{"id", "name", "default"}]."""
        coll = ctypes.c_void_p()
        if _com(self.enum, 3, flow, 1, ctypes.byref(coll), argtypes=(ctypes.c_int, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))):
            return []
        default = self.default(flow)
        count = ctypes.c_uint()
        _com(coll, 3, ctypes.byref(count), argtypes=(ctypes.POINTER(ctypes.c_uint),))
        out = []
        for i in range(count.value):
            dev = ctypes.c_void_p()
            if _com(coll, 4, i, ctypes.byref(dev), argtypes=(ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))) == 0:
                did = self._id(dev)
                out.append({"id": did, "name": self._name(dev), "default": bool(default and did == default["id"])})
                _release(dev)
        _release(coll)
        return out

    def _default_device(self, flow: int):
        dev = ctypes.c_void_p()
        if _com(self.enum, 4, flow, 0, ctypes.byref(dev), argtypes=(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))):
            return None
        return dev

    def default(self, flow: int = RENDER) -> dict | None:
        dev = self._default_device(flow)
        if not dev:
            return None
        out = {"id": self._id(dev), "name": self._name(dev)}
        _release(dev)
        return out

    def _volume(self, flow: int):
        dev = self._default_device(flow)
        if not dev:
            return None
        vol = ctypes.c_void_p()
        hr = _com(dev, 3, ctypes.byref(_GUID(IID_IAudioEndpointVolume)), 23, None, ctypes.byref(vol),
                  argtypes=(ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
        _release(dev)
        return vol if hr == 0 else None

    def level(self, flow: int = RENDER) -> tuple[bool, float] | None:
        """(muted, volume 0..1) of the device in use."""
        vol = self._volume(flow)
        if not vol:
            return None
        muted, level = ctypes.c_int(), ctypes.c_float()
        _com(vol, 15, ctypes.byref(muted), argtypes=(ctypes.POINTER(ctypes.c_int),))
        _com(vol, 9, ctypes.byref(level), argtypes=(ctypes.POINTER(ctypes.c_float),))
        _release(vol)
        return bool(muted.value), float(level.value)

    def set_level(self, flow: int = RENDER, muted: bool | None = None, volume: float | None = None) -> None:
        vol = self._volume(flow)
        if not vol:
            return
        if muted is not None:
            _com(vol, 14, int(muted), None, argtypes=(ctypes.c_int, ctypes.c_void_p))
        if volume is not None:
            _com(vol, 7, ctypes.c_float(volume), None, argtypes=(ctypes.c_float, ctypes.c_void_p))
        _release(vol)

    def set_default(self, device_id: str) -> bool:
        """Sound goes there from now on, for everything (as choosing it in the Windows sound menu)."""
        policy = ctypes.c_void_p()
        hr = self._ole32.CoCreateInstance(ctypes.byref(_GUID(CLSID_PolicyConfig)), None, 23,
                                          ctypes.byref(_GUID(IID_IPolicyConfig)), ctypes.byref(policy))
        if hr != 0:
            return False
        ok = True
        for role in (0, 1, 2):  # console, multimedia, communications
            ok &= _com(policy, 13, device_id, role, argtypes=(ctypes.c_wchar_p, ctypes.c_int)) == 0
        _release(policy)
        return ok

    def close(self) -> None:
        _release(self.enum)
        self.enum = None


def privacy_blocked(what: str) -> bool:
    """Has Windows' privacy switched off the microphone ("microphone") or the camera ("webcam") for apps?"""
    if not IS_WINDOWS:
        return False
    import winreg

    path = rf"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\{what}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, path) as key:
                if str(winreg.QueryValueEx(key, "Value")[0]).lower() == "deny":
                    return True
        except OSError:
            continue
    return False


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


# ---- printers, drives, frozen programs, services ------------------------------------------------------------

def printers() -> list[dict]:
    """[{"name", "default", "offline", "jobs", "errors"}]."""
    if not IS_WINDOWS:
        return []
    import json

    out = _ps("Get-CimInstance Win32_Printer | ForEach-Object { $j = @(Get-PrintJob -PrinterName $_.Name -ErrorAction "
              "SilentlyContinue); [pscustomobject]@{name=$_.Name; default=$_.Default; offline=$_.WorkOffline; "
              "jobs=$j.Count; errors=@($j | Where-Object { $_.JobStatus -match 'Error|Blocked|Paused' }).Count} } "
              "| ConvertTo-Json -Compress")
    try:
        data = json.loads(out or "[]")
    except ValueError:
        return []
    data = data if isinstance(data, list) else [data]
    skip = re.compile(r"microsoft print to pdf|xps|onenote|fax", re.I)
    return [p for p in data if isinstance(p, dict) and not skip.search(p.get("name", ""))]


def clear_print_queue(name: str) -> bool:
    if not IS_WINDOWS:
        return False
    safe = name.replace("'", "''")
    return "ok" in _ps(f"Get-PrintJob -PrinterName '{safe}' | Remove-PrintJob; 'ok'")


def service_running(name: str) -> bool | None:
    if not IS_WINDOWS:
        return None
    out = _run(["sc", "query", name])
    if not out:
        return None
    return "RUNNING" in out


def removable_drives() -> list[str]:
    import psutil

    try:
        return [p.mountpoint for p in psutil.disk_partitions(all=False) if "removable" in (p.opts or "")]
    except OSError:
        return []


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


def _guides() -> None:
    from mingo.tools import pcguide

    PROBLEMS.extend(g for g in pcguide.IDS if g not in PROBLEMS)


_guides()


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


def center_balance() -> bool | None:
    """The sound back in the middle: every channel of the output in use at the same level. None: no sound device."""
    if not IS_WINDOWS:
        return None
    try:
        audio = Audio()
    except OSError:
        return None
    try:
        vol = audio._volume(RENDER)
        if not vol:
            return None
        count, level = ctypes.c_uint(), ctypes.c_float()
        _com(vol, 5, ctypes.byref(count), argtypes=(ctypes.POINTER(ctypes.c_uint),))  # GetChannelCount
        _com(vol, 9, ctypes.byref(level), argtypes=(ctypes.POINTER(ctypes.c_float),))  # GetMasterVolumeLevelScalar
        ok = True
        for ch in range(count.value):
            ok &= _com(vol, 11, ch, ctypes.c_float(level.value), None,  # SetChannelVolumeLevelScalar
                       argtypes=(ctypes.c_uint, ctypes.c_float, ctypes.c_void_p)) == 0
        _release(vol)
        return ok and count.value > 0
    finally:
        audio.close()

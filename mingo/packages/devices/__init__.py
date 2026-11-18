"""Periferiche: stampante, tastiera, mouse, chiavetta USB e Bluetooth. Leggi README.md."""
from mingo.core.answer import btn, reply
from mingo.understanding.problems import _BROKEN

from . import windows
from .windows import act_fix_print_queue  # noqa: F401  the «Svuota la coda» button of the printer check

NAME = "devices"
TITLE = "Periferiche"
EXAMPLES = ["la stampante non stampa", "il mouse non si muove", "la chiavetta non si vede",
            "il Bluetooth non trova le cuffie", "accendi il Bluetooth"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes are the ones of
# fixit._RULES and pcguide.GUIDES, moved as they were.
PROBLEMS = [
    {"id": "bluetooth", "group": "Bluetooth",
     "about": r"\b(?:bluetooth|blutooth|bluetoot|blue\s+tooth|bluethoot|bluetuth)\b",
     "broken": None,
     "examples": ["le cuffie bluetooth non si accoppiano", "il bluetooth non funziona", "il bluetotoh non trova niente"],
     "fix": windows.fix_bluetooth,
     "related": ["audio"]},  # headphones that «do not connect» may be paired but muted
    {"id": "printer", "group": "Stampante",
     "about": r"\b(?:stampant\w*|stampa\w*|stampo|stamparl\w*|coda\s+di\s+stampa)\b",
     "broken": _BROKEN + r"|riesco\s+a\s+stampare|bloccat|inceppat|offline|errore",
     "examples": ["la stampante non stampa", "la stampante è collegata ma non stampa niente", "problema stampante"],
     "fix": windows.fix_printer,
     "related": ["internet"]},  # a network printer needs the network
    {"id": "keyboard", "group": "Tastiera e mouse",
     "about": r"\b(?:tastiera|tasti|tasto|chiocciola|accenti|accentat\w*|lettere|caratteri|simboli|bloc\s+num|"
                r"maiuscol\w*|cancelletto|euro|apostrofo)\b",
     "broken": _BROKEN + r"|sbagliat\w*|stran\w*|invertit\w*|al\s+posto|invece\s+di|diversi|numeri\s+invece|"
                    r"impazzit\w*|in\s+inglese|in\s+americano|in\s+un\s+altra\s+lingua|layout|"
                    r"esce\s+(?:un\s+)?(?:altr\w*|sbagliat\w*)|altro\s+simbolo|(?:tutto\s+)?in\s+maiuscolo|"
                    r"tutto\s+maiuscolo|riesco\s+a\s+(?:fare|scrivere|trovare)|come\s+(?:si\s+)?(?:fa|scrive)|"
                    r"dove\s+(?:e|si\s+trova)",
     "examples": ["non riesco a fare la chiocciola", "tastiera rotta", "la tastiera scrive lettere sbagliate"],
     "fix": windows.fix_keyboard,
     "related": ["bluetooth"]},
    {"id": "mouse", "group": "Tastiera e mouse",
     "about": r"\b(?:mouse|touchpad|touch\s+pad|trackpad|cursore|puntatore|freccina|freccetta|tappetino)\b",
     "broken": _BROKEN + r"|scatt\w*|sparit\w*|impazzit\w*|fermo|non\s+si\s+muove|da\s+solo|trema",
     "examples": ["la freccia del mouse è sparita", "mouse morto", "il touchpad non funziona"],
     "fix": windows.fix_mouse,
     "related": ["bluetooth"]},
    {"id": "usb", "group": "Chiavetta USB",
     "about": r"\b(?:chiavetta|chiavette|pennetta|pendrive|pen\s+drive|chiave\s+usb|usb|hard\s+disk\s+esterno|"
                r"disco\s+esterno|ssd\s+esterno|scheda\s+sd|micro\s+sd|sd\s+card|memoria\s+esterna)\b",
     "broken": _BROKEN + r"|vede|legge|compare|appare|non\s+viene\s+(?:vist|lett|rilevat|riconosciut|trovat)\w*",
     "examples": ["il pc non vede l'hard disk esterno", "chiavetta ko", "la chiavetta non si vede"],
     "fix": windows.fix_usb},
    # the keyboard only: «il mouse wireless non va» is answered by the mouse check, the pairing by the Bluetooth one
    {"id": "wireless_input", "group": "Tastiera e mouse",
     "about": r"\btastiera\s+(?:wireless|senza\s+fili|bluetooth|bt)\b",
     "broken": r"^(?!.*\b(?:abbin|accoppi|colleg|connett)\w*).*(?:\bnon\s+\w+|mort\w*|spent\w*|impazzit\w*|rott\w*|"
                    r"niente|ko\b)",
     "examples": ["la tastiera wireless non va", "la tastiera senza fili è morta", "tastiera bluetooth non funziona"],
     "guide": "Per un mouse o una tastiera senza fili: 1) controlla l'interruttore ON/OFF sotto; 2) cambia le pile (o "
              "mettilo in carica); 3) stacca e riattacca la chiavetta USB del ricevitore, meglio in un'altra porta. Se "
              "è Bluetooth, controlla che il Bluetooth del PC sia acceso.",
     "button": ("Accendi il Bluetooth", "pc_do", None, {"action": "bluetooth_on"}),
     "first": True},
    {"id": "usb_eject", "group": "Chiavetta USB",
     "about": r"\b(?:chiavetta|usb|pennetta|disco\s+esterno|hard\s+disk|scheda\s+sd)\b",
     "broken": r"espell\w*|rimuov\w*\s+in\s+sicurezza|rimozione\s+sicura|dispositivo\s+in\s+uso",
     "examples": ["non riesco a espellere la chiavetta", "la chiavetta non si espelle",
                "dice dispositivo in uso quando tolgo la chiavetta"],
     "guide": "Windows non la espelle se qualcosa la sta usando: chiudi le finestre di Esplora file aperte sulla "
              "chiavetta e i file aperti da lì, aspetta che l'antivirus finisca, poi riprova. Se nessuna copia è in "
              "corso, staccarla una volta non fa danni, ma non farlo sempre.",
     "first": True},
    {"id": "overwrite_mode", "group": "Tastiera e mouse",
     "about": r"\b(?:scrivo|scrivendo|scrive|lettere|testo|cursore|parole)\b",
     "broken": r"cancell\w*\s+(?:le\s+)?(?:lettere|parole)\s+(?:dopo|avanti|successiv\w*)|mangia\w*|sovrascri\w*|"
                    r"si\s+mangia|sostitui\w*\s+(?:le\s+)?lettere|si\s+cancellano\s+(?:le\s+)?(?:lettere|parole)|"
                    r"(?:lettere|parole)\s+(?:dopo\s+)?si\s+cancell\w*",
     "examples": ["quando scrivo si cancellano le lettere dopo", "scrivo e mi mangia le lettere",
                "il testo si sovrascrive"],
     "guide": "È la «sovrascrittura»: premi una volta il tasto Ins (su alcuni portatili Fn+Ins). Le lettere nuove "
              "torneranno a spingere avanti quelle dopo invece di cancellarle.",
     "first": False},
]


# «accendi il Bluetooth», «spegni il Bluetooth»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>)
def act_bluetooth_on(core) -> dict:
    return windows.bluetooth(core, True)


def act_bluetooth_off(core) -> dict:
    # only asks: with a Bluetooth mouse and keyboard there would be no way to switch it back on
    return reply("Spengo il Bluetooth? Se il mouse o la tastiera sono senza fili, smetteranno di funzionare.",
                 {"type": "buttons", "buttons": [btn("Spegni il Bluetooth", "bluetooth_off_now", style="danger")]},
                 kind="warn")


def act_bluetooth_off_now(core) -> dict:
    return windows.bluetooth(core, False)


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("usb_copy", r"(?:copiare|mettere|salvare|spostare)\s+.*\b(?:chiavetta|pennetta|usb|disco\s+esterno)\b",
     "Apri Esplora file, seleziona i file, Ctrl+C, poi apri la chiavetta (sotto «Questo PC») e Ctrl+V. Prima di "
     "staccarla: icona USB vicino all'orologio › «Espelli».", None),
    ("print", r"stampar\w*|stampa\s+(?:un|il|la|questo)|come\s+stampo",
     "Ctrl+P nel programma aperto, scegli la stampante e premi «Stampa». Se la stampante non va, dimmi «la stampante non stampa».", None),
    ("eject", r"espell\w*|(?:stacc|togl|rimuov)\w*\s+(?:la\s+)?(?:chiavetta|pennetta|usb)|rimozione\s+sicura|in\s+modo\s+sicuro",
     "Clicca l'icona USB vicino all'orologio (o in Esplora file tasto destro sulla chiavetta) › «Espelli», poi staccala.", None),
    ("pair_bluetooth", r"(?:collegar\w*|connett\w*|accoppi\w*|abbin\w*)\s+.*\b(?:bluetooth|cuffie|auricolari|airpods|cassa|mouse|tastiera)\b",
     "Metti il dispositivo in accoppiamento (tieni premuto il tasto finché la luce lampeggia), poi Impostazioni › "
     "Bluetooth e dispositivi › «Aggiungi dispositivo» › Bluetooth.", {"settings": "ms-settings:bluetooth"}),
    ("add_printer", r"(?:aggiung\w*|install\w*|collegar\w*|configur\w*)\s+.*\bstampant\w*",
     "Accendi la stampante e collegala (cavo o stesso Wi-Fi), poi Impostazioni › Bluetooth e dispositivi › "
     "«Stampanti e scanner» › «Aggiungi dispositivo».", {"settings": "ms-settings:printers"}),
    ("scan", r"scannerizz\w*|scansion\w*|scanner",
     "Metti il foglio nello scanner, poi apri l'app «Scanner Windows» (o Stampanti e scanner › la tua › «Apri "
     "scanner») e premi «Analizza».", {"settings": "ms-settings:printers"}),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("bluetooth_off", r"^(?:il\s+)?bluetooth\s+(?:off|no|spento)$|\b(?:spegni|spegnimi|disattiva|disabilita)\s+(?:il\s+)?bluetooth\b"),
    ("bluetooth_on", r"^(?:il\s+)?bluetooth\s+(?:on|si|acceso)$|\b(?:accendi|accendimi|attiva|riaccendi|riattiva|abilita)\s+(?:il\s+)?bluetooth\b"),
]

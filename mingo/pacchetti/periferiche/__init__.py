"""Periferiche: stampante, tastiera, mouse, chiavetta USB e Bluetooth. Leggi README.md."""
from mingo.understanding.problemi import _BROKEN

from . import windows
from .windows import act_fix_print_queue  # noqa: F401  the «Svuota la coda» button of the printer check

NAME = "periferiche"
TITLE = "Periferiche"
EXAMPLES = ["la stampante non stampa", "il mouse non si muove", "la chiavetta non si vede",
            "il Bluetooth non trova le cuffie", "accendi il Bluetooth"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

# The known problems, tried by the core's engine (mingo/understanding/problemi.py) in its ORDER. The regexes are the ones of
# fixit._RULES and pcguide.GUIDES, moved as they were.
PROBLEMS = [
    {"id": "bluetooth",
     "di_cosa": r"\b(?:bluetooth|blutooth|bluetoot|blue\s+tooth|bluethoot|bluetuth)\b",
     "cosa_non_va": None,
     "esempi": ["le cuffie bluetooth non si accoppiano", "il bluetooth non funziona", "il bluetotoh non trova niente"],
     "risolvi": windows.risolvi_bluetooth},
    {"id": "printer",
     "di_cosa": r"\b(?:stampant\w*|stampa\w*|stampo|stamparl\w*|coda\s+di\s+stampa)\b",
     "cosa_non_va": _BROKEN + r"|riesco\s+a\s+stampare|bloccat|inceppat|offline|errore",
     "esempi": ["la stampante non stampa", "la stampante è collegata ma non stampa niente", "problema stampante"],
     "risolvi": windows.risolvi_printer},
    {"id": "keyboard",
     "di_cosa": r"\b(?:tastiera|tasti|tasto|chiocciola|accenti|accentat\w*|lettere|caratteri|simboli|bloc\s+num|"
                r"maiuscol\w*|cancelletto|euro|apostrofo)\b",
     "cosa_non_va": _BROKEN + r"|sbagliat\w*|stran\w*|invertit\w*|al\s+posto|invece\s+di|diversi|numeri\s+invece|"
                    r"impazzit\w*|in\s+inglese|in\s+americano|in\s+un\s+altra\s+lingua|layout|"
                    r"esce\s+(?:un\s+)?(?:altr\w*|sbagliat\w*)|altro\s+simbolo|(?:tutto\s+)?in\s+maiuscolo|"
                    r"tutto\s+maiuscolo|riesco\s+a\s+(?:fare|scrivere|trovare)|come\s+(?:si\s+)?(?:fa|scrive)|"
                    r"dove\s+(?:e|si\s+trova)",
     "esempi": ["non riesco a fare la chiocciola", "tastiera rotta", "la tastiera scrive lettere sbagliate"],
     "risolvi": windows.risolvi_keyboard},
    {"id": "mouse",
     "di_cosa": r"\b(?:mouse|touchpad|touch\s+pad|trackpad|cursore|puntatore|freccina|freccetta|tappetino)\b",
     "cosa_non_va": _BROKEN + r"|scatt\w*|sparit\w*|impazzit\w*|fermo|non\s+si\s+muove|da\s+solo|trema",
     "esempi": ["la freccia del mouse è sparita", "mouse morto", "il touchpad non funziona"],
     "risolvi": windows.risolvi_mouse},
    {"id": "usb",
     "di_cosa": r"\b(?:chiavetta|chiavette|pennetta|pendrive|pen\s+drive|chiave\s+usb|usb|hard\s+disk\s+esterno|"
                r"disco\s+esterno|ssd\s+esterno|scheda\s+sd|micro\s+sd|sd\s+card|memoria\s+esterna)\b",
     "cosa_non_va": _BROKEN + r"|vede|legge|compare|appare|non\s+viene\s+(?:vist|lett|rilevat|riconosciut|trovat)\w*",
     "esempi": ["il pc non vede l'hard disk esterno", "chiavetta ko", "la chiavetta non si vede"],
     "risolvi": windows.risolvi_usb},
    # the keyboard only: «il mouse wireless non va» is answered by the mouse check, the pairing by the Bluetooth one
    {"id": "wireless_input",
     "di_cosa": r"\btastiera\s+(?:wireless|senza\s+fili|bluetooth|bt)\b",
     "cosa_non_va": r"^(?!.*\b(?:abbin|accoppi|colleg|connett)\w*).*(?:\bnon\s+\w+|mort\w*|spent\w*|impazzit\w*|rott\w*|"
                    r"niente|ko\b)",
     "esempi": ["la tastiera wireless non va", "la tastiera senza fili è morta", "tastiera bluetooth non funziona"],
     "guida": "Per un mouse o una tastiera senza fili: 1) controlla l'interruttore ON/OFF sotto; 2) cambia le pile (o "
              "mettilo in carica); 3) stacca e riattacca la chiavetta USB del ricevitore, meglio in un'altra porta. Se "
              "è Bluetooth, controlla che il Bluetooth del PC sia acceso.",
     "pulsante": ("Accendi il Bluetooth", "pc_do", None, {"action": "bluetooth_on"}),
     "prima": True},
    {"id": "usb_eject",
     "di_cosa": r"\b(?:chiavetta|usb|pennetta|disco\s+esterno|hard\s+disk|scheda\s+sd)\b",
     "cosa_non_va": r"espell\w*|rimuov\w*\s+in\s+sicurezza|rimozione\s+sicura|dispositivo\s+in\s+uso",
     "esempi": ["non riesco a espellere la chiavetta", "la chiavetta non si espelle",
                "dice dispositivo in uso quando tolgo la chiavetta"],
     "guida": "Windows non la espelle se qualcosa la sta usando: chiudi le finestre di Esplora file aperte sulla "
              "chiavetta e i file aperti da lì, aspetta che l'antivirus finisca, poi riprova. Se nessuna copia è in "
              "corso, staccarla una volta non fa danni, ma non farlo sempre.",
     "prima": True},
    {"id": "overwrite_mode",
     "di_cosa": r"\b(?:scrivo|scrivendo|scrive|lettere|testo|cursore|parole)\b",
     "cosa_non_va": r"cancell\w*\s+(?:le\s+)?(?:lettere|parole)\s+(?:dopo|avanti|successiv\w*)|mangia\w*|sovrascri\w*|"
                    r"si\s+mangia|sostitui\w*\s+(?:le\s+)?lettere|si\s+cancellano\s+(?:le\s+)?(?:lettere|parole)|"
                    r"(?:lettere|parole)\s+(?:dopo\s+)?si\s+cancell\w*",
     "esempi": ["quando scrivo si cancellano le lettere dopo", "scrivo e mi mangia le lettere",
                "il testo si sovrascrive"],
     "guida": "È la «sovrascrittura»: premi una volta il tasto Ins (su alcuni portatili Fn+Ins). Le lettere nuove "
              "torneranno a spingere avanti quelle dopo invece di cancellarle.",
     "prima": False},
]


# «accendi il Bluetooth», «spegni il Bluetooth»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>)
def act_bluetooth_on(core) -> dict:
    return windows.bluetooth(core, True)


def act_bluetooth_off(core) -> dict:
    return windows.bluetooth(core, False)

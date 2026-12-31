"""Periferiche: stampante, tastiera, mouse, chiavetta USB e Bluetooth. Leggi README.md."""
import re

from mingo.core.answer import btn, reply
from mingo.understanding.problems import BROKEN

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

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes moved
# as they were from the old fixit and pcguide.
PROBLEMS = [
    {"id": "bluetooth", "group": "Bluetooth",
     "about": r"\b(?:bluetooth|blutooth|bluetoot|blue\s+tooth|bluethoot|bluetuth)\b",
     "broken": None,
     "examples": ["le cuffie bluetooth non si accoppiano", "il bluetooth non funziona", "il bluetotoh non trova niente"],
     "fix": windows.fix_bluetooth},  # not "related": ["audio"]: «il bluetooth non va» turned the muted speakers on
    # (seen on the real PC). Headphones are the audio's problem, and the audio checks the Bluetooth
    {"id": "printer", "group": "Stampante",
     "about": r"\b(?:stampant\w*|stampa\w*|stampo|stamparl\w*|coda\s+di\s+stampa)\b",
     "broken": BROKEN + r"|riesco\s+a\s+stampare|bloccat|inceppat|offline|errore",
     "examples": ["la stampante non stampa", "la stampante è collegata ma non stampa niente", "problema stampante"],
     "fix": windows.fix_printer,
     "related": ["internet"]},  # a network printer needs the network
    {"id": "keyboard", "group": "Tastiera e mouse",
     "about": r"\b(?:tastiera|tasti|tasto|chiocciola|accenti|accentat\w*|lettere|caratteri|simboli|bloc\s+num|"
                r"maiuscol\w*|cancelletto|(?:del)?l\W?euro|apostrofo)\b",
     "broken": BROKEN + r"|sbagliat\w*|stran\w*|invertit\w*|al\s+posto|invece\s+di|divers[ie]|numeri\s+invece|"
                    r"impazzit\w*|in\s+inglese|in\s+americano|in\s+un\s+altra\s+lingua|layout|"
                    r"esce\s+(?:un\s+)?(?:altr\w*|sbagliat\w*)|altro\s+simbolo|(?:tutto\s+)?in\s+maiuscolo|"
                    r"tutto\s+maiuscolo|riesco\s+a\s+(?:fare|scrivere|trovare)|come\s+(?:si\s+)?(?:fa|scrive)|"
                    r"dove\s+(?:e|si\s+trova)",
     "examples": ["non riesco a fare la chiocciola", "tastiera rotta", "la tastiera scrive lettere sbagliate"],
     "fix": windows.fix_keyboard,
     "related": ["bluetooth"]},
    {"id": "mouse", "group": "Tastiera e mouse",
     "about": r"\b(?:mouse|touchpad|touch\s+pad|trackpad|cursore|puntatore|freccina|freccetta|tappetino)\b",
     "broken": BROKEN + r"|scatt\w*|sparit\w*|impazzit\w*|fermo|non\s+si\s+muove|da\s+solo|trema",
     "examples": ["la freccia del mouse è sparita", "mouse morto", "il touchpad non funziona"],
     "fix": windows.fix_mouse,
     "related": ["bluetooth"]},
    {"id": "usb", "group": "Chiavetta USB",
     "about": r"\b(?:chiavetta|chiavette|pennetta|pendrive|pen\s+drive|chiave\s+usb|usb|hard\s+disk\s+esterno|"
                r"disco\s+esterno|ssd\s+esterno|scheda\s+sd|micro\s+sd|sd\s+card|memoria\s+esterna)\b",
     "broken": BROKEN + r"|vede|legge|compare|appare|non\s+viene\s+(?:vist|lett|rilevat|riconosciut|trovat)\w*",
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
    # «se premo Win+Spazio mi cambia la tastiera, non lo voglio»: the keyboard languages, not the disk space
    {"id": "keyboard_switch", "group": "Tastiera e mouse",
     "about": r"\b(?:win|windows|tasto\s+windows|alt|maiusc|shift)\s+(?:e\s+|piu\s+|con\s+)?(?:spazio|maiusc|shift)\b|"
              r"\b(?:lingua\s+(?:della\s+|di\s+)?tastiera|layout\s+(?:della\s+)?tastiera|tastiera\s+(?:in\s+)?"
              r"(?:inglese|americana|us|eng|italiana))\b|\btastier\w*\b",
     "broken": r"\bcambi\w*\s+(?:la\s+|le\s+)?(?:tastier\w*|lingua|layout)|\b(?:tastier\w*|lingua|layout)\s+(?:mi\s+|si\s+)?"
               r"cambi\w*|\bpass\w*\s+(?:a|all|alla)\s+(?:tastiera|lingua|inglese)|\bswitch\w*",
     "examples": ["se premo windows e spazio cambia tastiera non voglio", "win+spazio mi cambia la tastiera",
                  "la tastiera si cambia da sola in inglese", "come tolgo windows spazio che cambia la lingua della tastiera",
                  "alt shift mi cambia la tastiera"],
     "guide": "Win+Spazio (e Alt+Maiusc) passano da una tastiera all'altra. Win+Spazio non si può spegnere, ma se resta "
              "una sola tastiera non cambia più niente: Impostazioni › Ora e lingua › Lingua e area geografica, accanto a "
              "«Italiano» premi «…» › «Opzioni lingua» e in «Tastiere» rimuovi tutte tranne «Italiano». Se nell'elenco "
              "c'è un'altra lingua che non usi (es. English), rimuovi anche quella. Per spegnere Alt+Maiusc: Impostazioni "
              "› Ora e lingua › Digitazione › Impostazioni avanzate tastiera › «Tasti di scelta rapida della lingua di "
              "input» › «Cambia sequenza tasti» › «Non assegnato».",
     "settings": "language",
     "first": True},
    {"id": "mouse_scroll", "group": "Tastiera e mouse",
     # «la rotellina va troppo veloce»: a setting, not a broken mouse
     "about": r"\brotell\w*|\bscorr\w*",
     "broken": r"\btroppo\s+(?:veloce|velocemente|in\s+fretta|lent\w*|piano)|\bvelocissim\w*",
     "examples": ["la rotellina del mouse, se la giro la pagina va troppo veloce", "la rotellina scorre troppo veloce",
                  "la pagina scorre velocissima con la rotellina"],
     "guide": "Impostazioni › Bluetooth e dispositivi › Mouse › «Righe da scorrere alla volta»: abbassa il numero (per "
              "esempio 1 o 2) se la pagina corre troppo, alzalo se va troppo piano.",
     "settings": "mouse",
     "first": True},
    {"id": "usb_eject", "group": "Chiavetta USB",
     "about": r"\b(?:chiavetta|usb|pennetta|disco\s+esterno|hard\s+disk|scheda\s+sd)\b",
     "broken": r"espell\w*|rimuov\w*\s+in\s+sicurezza|rimozione\s+sicura|dispositivo\s+in\s+uso|"
               # «non riesco a togliere la chiavetta», «come la stacco?»: taking it out, not a stick not seen
               r"non\s+(?:riesco|posso)\s+(?:a\s+)?(?:la\s+|lo\s+)?(?:togliere|toglierla|staccare|staccarla|rimuovere|"
               r"levare|tirare\s+fuori)|non\s+si\s+(?:toglie|stacca|rimuove)|come\s+(?:faccio\s+a\s+|si\s+)?"
               r"(?:la\s+|lo\s+)?(?:tolgo|stacco|rimuovo|toglie|stacca|togliere|staccare|rimuovere)",
     "examples": ["non riesco a espellere la chiavetta", "la chiavetta non si espelle",
                "dice dispositivo in uso quando tolgo la chiavetta"],
     "guide": "Windows non la espelle se qualcosa la sta usando: chiudi le finestre di Esplora file aperte sulla "
              "chiavetta e i file aperti da lì, aspetta che l'antivirus finisca, poi riprova. Se nessuna copia è in "
              "corso, staccarla una volta non fa danni, ma non farlo sempre.",
     "first": True},
    {"id": "overwrite_mode", "group": "Tastiera e mouse",
     "about": r"\b(?:scrivo|scrivendo|scrive|lettere|testo|cursore|parole)\b",
     "broken": r"cancell\w*\s+(?:le\s+)?(?:lettere|parole)\s+(?:dopo|avanti|davanti|a\s+destra|successiv\w*|che\s+seguono)|mangia\w*|sovrascri\w*|"
                    r"si\s+mangia|sostitui\w*\s+(?:le\s+)?lettere|si\s+cancellano\s+(?:le\s+)?(?:lettere|parole)|"
                    r"(?:lettere|parole)\s+(?:dopo\s+)?si\s+cancell\w*|"
                    # «le lettere a destra spariscono»: the ones after the cursor go, not wrong letters (the keyboard)
                    r"(?:lettere|parole)\s+(?:che\s+seguono|a\s+destra|dopo|davanti|avanti)\s+(?:sparisc\w*|si\s+cancell\w*|"
                    r"vanno\s+via|se\s+ne\s+vanno)",
     "examples": ["quando scrivo si cancellano le lettere dopo", "scrivo e mi mangia le lettere",
                "il testo si sovrascrive"],
     "guide": "È la «sovrascrittura»: premi una volta il tasto Ins (su alcuni portatili Fn+Ins). Le lettere nuove "
              "torneranno a spingere avanti quelle dopo invece di cancellarle.",
     "first": True},  # before the keyboard: its «lettere» + «spariscono» would take it
]


# «stampa la foto del nipotino»: Mingo does not print by itself, the guide says how (Ctrl+P). Its place is in router.RULES.
def rule_print(raw, n, said, original):
    from mingo.core.intent import Intent

    if re.match(r"(?:stampa|stampami)\s+(?:la|il|lo|l|le|i|gli|un|una|questo|questa)\b", n):
        return Intent("howto", {"topic": "print"})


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
    ("phone_photos", r"foto\b.*\bdal\s+(?:telefono|cellulare|telefonino|smartphone)\b|\b(?:telefono|cellulare)\s+al\s+(?:pc|computer)\b",
     "Collega il telefono al computer con il cavo del caricatore. Sul telefono tocca l'avviso USB e scegli "
     "«Trasferimento file». Sul computer apri l'app Foto › «Importa» › il tuo telefono, scegli le foto e premi "
     "«Importa». Le trovi poi in Immagini.", None),
    ("usb_copy", r"(?:copiare|mettere|salvare|spostare)\s+.*\b(?:chiavetta|pennetta|usb|disco\s+esterno)\b|"
                 r"\b(?:chiavetta|pennetta)\b.*\b(?:metto|mettere|copio|copiare|salvo|salvare)\b",
     "Apri Esplora file, seleziona i file, Ctrl+C, poi apri la chiavetta (sotto «Questo PC») e Ctrl+V. Prima di "
     "staccarla: icona USB vicino all'orologio › «Espelli».", None),
    ("print", r"stampar\w*|stampa\s+(?:un|il|la|questo)|come\s+stampo",
     "Apri la foto o il documento, premi Ctrl+P, scegli la stampante e premi «Stampa». Se la stampante non va, dimmi «la stampante non stampa».", None),
    ("eject", r"espell\w*|(?:stacc|togl|rimuov)\w*\s+(?:la\s+)?(?:chiavetta|pennetta|usb)|rimozione\s+sicura|in\s+modo\s+sicuro",
     "Clicca l'icona USB vicino all'orologio (o in Esplora file tasto destro sulla chiavetta) › «Espelli», poi staccala.", None),
    ("bluetooth_off", r"(?:spegn\w*|disattiv\w*|togli\w*)\s+(?:il\s+)?bluetooth",
     "Sì: Impostazioni › Bluetooth e dispositivi › Bluetooth su «Disattivato». Se il mouse o la tastiera sono senza "
     "fili smetteranno di funzionare. Se vuoi lo spengo io.", {"do": "spegni il bluetooth"}),
    ("pair_bluetooth", r"(?:collegar\w*|connett\w*|accoppi\w*|abbin\w*|attaccar\w*)\s+.*\b(?:bluetooth|cuffie|auricolari|airpods|cassa|mouse|tastiera)\b",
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
    ("bluetooth_off", r"^(?:il\s+)?bluetooth\s+(?:off|no|spento)$|\b(?:spegni|spegnimi|disattiva|disabilita|togli)\s+(?:il\s+)?bluetooth\b"),
    ("bluetooth_on", r"^(?:il\s+)?bluetooth\s+(?:on|si|acceso)$|\b(?:accendi|accendimi|attiva|riaccendi|riattiva|abilita)\s+(?:il\s+)?bluetooth\b"),
]

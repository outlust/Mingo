"""Schermo: schermo girato o sgranato, secondo monitor, luminosità, finestre sparite o bianche. Leggi README.md."""
from mingo.understanding.problems import BROKEN

from . import windows
# the buttons of the checks and guides
from .windows import act_fix_brightness, act_fix_offscreen, act_fix_resolution, act_keep_resolution  # noqa: F401

NAME = "screen"
TITLE = "Schermo"
EXAMPLES = ["lo schermo è girato", "lo schermo è sgranato", "il secondo monitor non si vede",
            "lo schermo è troppo scuro", "alza la luminosità"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes moved
# as they were from the old fixit and pcguide.
PROBLEMS = [
    {"id": "second_monitor", "group": "Secondo monitor",
     "about": r"\b(?:secondo\s+(?:schermo|monitor|display)|altro\s+(?:schermo|monitor)|monitor\s+esterno|"
              r"schermo\s+esterno|proiettore|hdmi|doppio\s+schermo|(?:due|2)\s+schermi|(?:due|2)\s+monitor)\b|"
              # «il televisore in cucina non si accende»: the TV of the house, unless the PC is in it too
              r"^(?=.*\b(?:pc|computer|portatile|hdmi|collegat\w*|collego|attacc\w*|cavo|segnale|schermo|monitor|vede)\b).*\b(?:televisore|tv)\b",
     "broken": BROKEN + r"|nero|segnale|vede|rilev|riconosc|collego|attacco|duplic|estend|mandar\w*|proiett\w*|trasmett\w*",
     # «il monitor che ho attaccato resta nero»: the other screen, said by what was done to it
     "also": [(r"\b(?:monitor|schermo|display)\s+che\s+ho\s+(?:attaccato|collegato|messo|aggiunto)\b",
               r"\b(?:nero|non\s+\w+|niente|spento|segnale|resta)\b")],
     "examples": ["il secondo monitor non si vede", "il proiettore non funziona", "il monitor che ho attaccato resta nero"],
     "fix": windows.fix_second_monitor},
    {"id": "display_rotated", "group": "Schermo",
     "about": r"\b(?:schermo|monitor|display|desktop|immagine|video|pc|computer|portatile|tutto)\b",
     "broken": r"\b(?:girat\w*|capovolt\w*|ruotat\w*|al\s+contrario|sottosopra|sotto\s+sopra|storto|in\s+verticale|di\s+lato|"
               r"a\s+testa\s+in\s+giu|ribaltat\w*|rovesciat\w*|di\s+traverso|in\s+orizzontale\s+storto|girato\s+di\s+lato)\b",
     "examples": ["lo schermo è girato", "il monitor è capovolto", "lo schermo è sottosopra"],
     "fix": windows.fix_display_rotated},
    {"id": "display_resolution", "group": "Schermo",
     "about": r"\b(?:schermo|monitor|display|desktop|tutto|scritte|testo|testi|icone|immagine|immagini|"
              r"risoluzione|caratteri|finestre)\b",
     "broken": r"\b(?:sgranat\w*|sfocat\w*|pixelat\w*|a\s+quadretti|enorm\w*|gigant\w*|troppo\s+(?:grand\w*|piccol\w*)|"
               r"piccolissim\w*|minuscol\w*|sfuocat\w*|ingrandit\w*|zoomat\w*|tagliat\w*|non\s+entra|esce\s+fuori|sborda\w*|risoluzione|"
               r"stirat\w*|allungat\w*|schiacciat\w*|deformat\w*|non\s+(?:si\s+)?legg\w*|illeggibil\w*|"
               r"tutto\s+(?:grand\w*|piccol\w*|ingrandit\w*)|grandissim\w*|esc\w*\s+fuori|fuori\s+dallo\s+schermo)\b",
     "examples": ["lo schermo è sgranato", "le icone sono enormi", "le scritte sono troppo piccole"],
     "fix": windows.fix_display_resolution},
    {"id": "brightness", "group": "Schermo",
     "about": r"\b(?:luminosita|schermo|monitor|display|luce\s+dello\s+schermo)\b",
     "broken": r"\b(?:troppo\s+)?(?:scuro|scurissimo|buio|chiar\w*|luminos\w*|accecante|abbagliante|luminosita|giall\w*|"
               r"arancion\w*|caldo|scurit\w*)\b",
     "examples": ["lo schermo è troppo scuro", "lo schermo è giallo", "il monitor è accecante"],
     "fix": windows.fix_brightness},
    {"id": "offscreen_window", "group": "Finestre",
     "about": r"\b(?:finestr\w*|programma|programmi|app|applicazione|word|excel|chrome|edge|firefox|spotify|"
              r"teams|team|outlook|zoom|discord|whatsapp|powerpoint|esplora\s+file)\b",
     "broken": r"(?<!escono\s)(?<!esce\s)fuori\s+(?:dallo|dal|dello)?\s*schermo|fuori\s+dal\s+monitor|non\s+(?:si\s+)?vede\s+la\s+finestra|"
               r"non\s+vedo\s+(?:la\s+)?finestr\w*|finestr\w*\s+(?:invisibil\w*|sparit\w*|che\s+non\s+si\s+vede)|"
               r"apert\w*\s+ma\s+non\s+(?:lo\s+|la\s+)?vedo|apert\w*\s+ma\s+(?:la\s+finestra\s+)?non\s+si\s+vede|nell\s+altro\s+schermo|"
               r"finestra\s+non\s+si\s+vede|finit\w*\s+fuori\b|(?:staccat\w*|scollegat\w*|tolto)\s+(?:il\s+)?(?:secondo\s+|altro\s+)?(?:monitor|schermo)\b"
               r".*\bnon\s+(?:si\s+)?(?:vede|vedo|trovo|compare)",
     "examples": ["la finestra di word è fuori dallo schermo", "excel è aperto ma non lo vedo",
                  "ho staccato il secondo monitor e la finestra non si vede"],
     "guide": "Succede quando si stacca un secondo monitor: la finestra resta dove c'era lui. La riporto io qui sotto. "
              "A mano: clicca il programma nella barra in basso, premi Alt+Spazio, poi M, e muovila con le frecce.",
     "button": ("Riporta le finestre nello schermo", "fix_offscreen", None, {}),
     "first": True},
    {"id": "blank_window", "group": "Finestre",
     "about": r"\b(?:programma|app|applicazione|discord|spotify|teams|team|outlook|posta|finestra|whatsapp|steam)\b",
     "broken": r"tutt[oa]\s+bianc\w*|schermata\s+bianca|finestra\s+bianca|resta\s+bianc\w*|e\s+bianc[oa]\b|"
               r"bianc[oa]\s+e\s+vuot\w*|tutt[oa]\s+ner[oa]\b.*\bapr|si\s+apre\s+ma\s+(?:e\s+)?(?:bianc|ner|vuot)\w*",
     "examples": ["spotify si apre ma è bianco", "la finestra di teams resta bianca", "outlook è tutto bianco"],
     "guide": "Chiudi del tutto il programma (anche dall'icona vicino all'orologio, o da Ctrl+Maiusc+Esc › Termina attività) "
              "e riaprilo. Se resta bianco, nelle sue impostazioni spegni «Accelerazione hardware».",
     "first": True},
    {"id": "graphics_glitch", "group": "Schermo",
     "about": r"\b(?:schermo|finestre|finestra|menu|grafica|immagine|monitor|display)\b",
     "broken": r"sfarfall\w*|lampegg\w*|\bscie\b|tremol\w*|glitch\w*|artefatt\w*|pezzi\s+neri|trasparent\w*|righe\s+colorate",
     "examples": ["lo schermo sfarfalla", "le finestre lasciano le scie", "il monitor lampeggia"],
     "guide": "Di solito è il driver della scheda video: aggiorna Windows (e il programma della scheda video: NVIDIA, AMD o "
              "Intel), poi riavvia il PC.",
     "settings": "update",
     "first": True},
    {"id": "black_screen", "group": "Schermo",
     "about": r"\b(?:schermo|monitor|display)\b",
     "broken": r"nessun\s+segnale|no\s+signal|non\s+(?:da|ha|c\s+e)\s+segnale|"
               r"(?:si\s+accende|acces\w*|ventol\w*|spi[ae]|luci)\b.*\b(?:ner[oa]|spent[oa]|non\s+si\s+vede\s+niente|buio)|"
               r"^(?:lo\s+|il\s+)?(?:schermo|monitor)\s+(?:e|resta|rimane|diventa|e\s+diventat[oa])\s+(?:tutto\s+)?(?:ner[oa]|buio)\W*$",
     "examples": ["il monitor dice nessun segnale", "il pc si accende ma lo schermo resta nero", "lo schermo dice no signal"],
     "guide": "Se il PC è acceso ma lo schermo resta nero: 1) premi il tasto di accensione del monitor; 2) controlla il cavo "
              "di corrente; 3) stacca e riattacca il cavo video (HDMI o DisplayPort) da tutte e due le parti; 4) sul PC fisso "
              "con scheda video, il cavo va nella scheda video (in basso), non nell'uscita della scheda madre (in alto).",
     "first": False},
    {"id": "blue_screen", "group": "Schermo",
     "about": r"\b(?:schermo|schermata|monitor|computer|pc)\b",
     # the blue screen of an error, not «lo schermo meno blu la sera» (the night light)
     "broken": r"\bschermat\w*\s+blu\b|\b(?:e|diventat\w*)\s+(?:tutto\s+|tutta\s+)?blu\b|faccina\s+triste",
     "examples": ["lo schermo è tutto blu", "è uscita la schermata blu", "il computer si è fermato con la schermata blu"],
     "guide": "La schermata blu vuol dire che Windows si è fermato per un errore e poi riparte da solo. Se è successo una "
              "volta, non preoccuparti. Se capita spesso: stacca le chiavette e gli apparecchi attaccati da poco, fai gli "
              "aggiornamenti di Windows e, se continua, portalo da un tecnico con una foto della schermata.",
     "first": False},
]


# «alza la luminosità», «luminosità al 50»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>).
# They were the Assistant's _do_<action>.
def act_brightness_up(core) -> dict:
    return windows.brightness(core, 90)


def act_brightness_down(core) -> dict:
    return windows.brightness(core, 40)


def act_brightness_set(core, level: int) -> dict:
    return windows.brightness(core, level)


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("record_screen", r"registr\w*\s+(?:lo\s+)?schermo|video\s+dello\s+schermo|registrazione\s+(?:dello\s+)?schermo",
     "Apri lo Strumento di cattura, scegli la videocamera (Registra), seleziona la zona e premi Avvia. Con Win+Alt+R "
     "registri il gioco o il programma aperto (Xbox Game Bar).", {"do": "apri lo strumento di cattura"}),
    ("split_screen", r"due\s+finestre\s+(?:affiancate|vicine|insieme)|affianc\w*|divid\w*\s+lo\s+schermo|schermo\s+diviso|meta\s+schermo|"
                     r"accanto\s+all\s+altra|una\s+accanto",
     "Clicca sulla finestra e premi Win+Freccia sinistra: va a metà schermo; poi scegli l'altra finestra per la metà "
     "destra. Su Windows 11 puoi anche passare sul quadratino in alto a destra della finestra.", None),
    ("second_screen", r"(?:colleg\w*|us\w*|duplic\w*|estend\w*|attacc\w*)\s+.*\b(?:secondo\s+schermo|monitor|proiettore|tv|televisore)\b|win\s*\+?\s*p",
     "Collega il cavo (HDMI), poi Win+P: «Duplica» per vedere lo stesso, «Estendi» per due schermi diversi.", None),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("brightness_set", r"\bluminosita\b.*?\b(?:a|al|allo|sul)\s+(\d{1,3}|dieci|venti|trenta|quaranta|cinquanta|sessanta|settanta|"
                       r"ottanta|novanta|cento|massimo|meta)\b|\bschermo\s+al\s+(massimo)\s+(?:della\s+)?luminosita\b"),
    ("brightness_up", r"\b(?:alza|aumenta|piu)\b.*\bluminosita\b|^luminosita\s+(?:su|piu\s+alta|alta|al\s+massimo)$|\bschermo\s+piu\s+(?:luminoso|chiaro)\b"),
    ("brightness_down", r"\b(?:abbassa|diminuisci|riduci|meno)\b.*\bluminosita\b|^luminosita\s+(?:giu|piu\s+bassa|bassa)$|\bschermo\s+(?:piu|meno)\s+(?:scuro|luminoso)\b"),
]

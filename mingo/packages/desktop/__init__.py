"""Personalizzazione: barra delle applicazioni, menu Start e icone del desktop. Leggi README.md."""
import re

from mingo.core.answer import btn, reply
from mingo.core.config import screenshots_dir
from mingo.core.memory import normalize
from mingo.tools import pcdo

from .windows import act_show_desktop_icons  # noqa: F401  the «Mostra le icone» button of the desktop_icons guide

NAME = "desktop"
TITLE = "Personalizzazione"
EXAMPLES = ["la barra delle applicazioni è bloccata", "il menu start non si apre", "le icone del desktop sono sparite"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

_RESTART = "Riavvio Esplora risorse: le cartelle aperte si chiudono."

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER (moved from the pc
# package). They are guides: the buttons are the core's restart_explorer and this package's act_show_desktop_icons.
PROBLEMS = [
    {"id": "taskbar", "group": "Barra delle applicazioni",
     "about": r"\bbarra\s+(?:delle\s+applicazioni|di\s+windows|in\s+basso|degli\s+strumenti\s+in\s+basso|(?:di\s+)?sotto)\b|\btaskbar\b|"
              r"\bicone\s+(?:fantasma|vicino\s+all\s+orologio)\b|\borologio\b.*\bicone\b|\barea\s+di\s+notifica\b",
     "broken": r"bloccat\w*|congelat\w*|non\s+(?:risponde|funziona|va|si\s+apre|si\s+clicca)|fantasma|residu\w*|"
               r"non\s+spariscono|impallat\w*|freez\w*|sparit\w*|non\s+c\s+e\s+piu|non\s+la\s+vedo|non\s+(?:la\s+)?(?:trovo|vedo)\s+piu",
     "examples": ["la barra delle applicazioni è bloccata", "la taskbar non risponde", "la barra in basso non funziona",
                  "è sparita la barra sotto, quella con le iconcine, non c'è più"],
     "guide": "Se la barra è sparita, porta il mouse in fondo allo schermo: se ricompare è solo nascosta (tasto destro "
              "sulla barra › Impostazioni › togli «Nascondi automaticamente la barra delle applicazioni»). Se è bloccata "
              "o non torna, riavvio io Esplora risorse qui sotto (le finestre di Esplora file aperte si chiudono, i programmi no).",
     "button": ("Riavvia la barra", "restart_explorer", _RESTART, {}),
     "first": True},
    {"id": "small_text", "group": "Scritte piccole",
     # «le scritte sono piccole, non ci vedo», «non riesco a leggere», «falle più grandi»: the eyes, not the screen's
     # resolution (that is «le scritte sono troppo piccole» alone, or «non si leggono», which can be blurred too)
     "about": r"\b(?:scritte|scritta|testo|caratteri|lettere|cose)\b",
     "broken": r"\bpiu\s+grand\w*|\bnon\s+(?:ci\s+vedo|(?:riesco\s+a\s+|le\s+|li\s+)?legg\w*)\b",
     "examples": ["le scritte sono troppo piccole non ci vedo", "scrivi le cose più grandi che non ci vedo bene",
                  "vorrei le lettere più grandi"],
     "guide": "Per avere le scritte più grandi: Impostazioni › Accessibilità › «Dimensioni testo», sposta il cursore a "
              "destra e premi «Applica». Per ingrandire tutto (anche le icone): Impostazioni › Schermo › "
              "«Ridimensionamento», 125% o 150%. In una pagina internet: Ctrl e + (Ctrl e − per tornare).",
     "settings": "ms-settings:easeofaccess-display",
     "first": True},
    {"id": "start_menu", "group": "Start",
     "about": r"\bstart\b|\bmenu\s+start\b|\bricerca\s+di\s+windows\b|\bbarra\s+di\s+ricerca\b|\bcerca\s+di\s+windows\b",
     "broken": r"non\s+(?:si\s+apre|risponde|funziona|va|trova\s+niente|esce|compare|succede\s+niente)|bloccat\w*|non\s+parte",
     "examples": ["il menu start non si apre", "la ricerca di windows non trova niente", "start non risponde"],
     "guide": "Il menu Start e la ricerca ripartono riavviando Esplora risorse: lo faccio io qui sotto. Se non basta, "
              "riavvia il PC.",
     "button": ("Riavvia Start e ricerca", "restart_explorer", _RESTART, {}),
     "first": True},
    {"id": "desktop_icons", "group": "Icone del desktop",
     "about": r"\b(?:icone|icona|collegamenti|collegamento)\b.*\b(?:desktop|scrivania)\b|"
              r"\b(?:desktop|scrivania)\b.*\b(?:icone|collegamenti)\b|\b(?:desktop|scrivania)\s+(?:e\s+)?(?:tutto\s+)?vuot\w*",
     "broken": r"sparit\w*|non\s+(?:si\s+)?ved\w*|vuot\w*|non\s+ci\s+sono|scompars\w*|non\s+(?:le\s+)?trovo",
     "examples": ["le icone del desktop sono sparite", "il desktop è vuoto", "non vedo più le icone sul desktop"],
     "guide": "Le icone del desktop si nascondono con un clic: tasto destro sul desktop › Visualizza › «Mostra icone del "
              "desktop». Le rimetto io qui sotto.",
     "button": ("Mostra le icone", "show_desktop_icons", None, {}),
     "first": True},
]


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("screenshot", r"screenshot|screen\s*shot|screen\b|cattur\w*\s+(?:lo\s+|lo\s+|dello\s+|una\s+parte\s+dello\s+)?schermo|foto\s+(?:allo|dello)\s+schermo|schermata(?!\s+(?:blu|nera|bianca|di\s+errore|di\s+blocco))|foto\s+(?:di\s+)?(?:quello|cio)\s+che\s+vedo",
     "Win+Maiusc+S: scegli la parte di schermo, poi incollala dove vuoi (Ctrl+V). Win+Stamp salva tutto lo schermo "
     "in Immagini › Screenshot. Oppure dimmi «fammi uno screenshot».", {"do": "fammi uno screenshot"}),
    ("copy_paste", r"copia\w*\s+e\s+incoll\w*|copiare|incollare|tagliare|copio|incollo",
     "Seleziona, poi Ctrl+C per copiare (Ctrl+X per tagliare) e Ctrl+V per incollare. Ctrl+Z annulla l'ultima cosa. "
     "Con Win+V vedi anche le cose copiate prima.", None),
    ("select_all", r"selezion\w*\s+tutto|selezionare\s+tutto",
     "Ctrl+A seleziona tutto (il testo di un documento, o tutti i file di una cartella).", None),
    ("undo", r"annull\w*\s+(?:l\s+)?ultim\w*|tornare\s+indietro|ctrl\s*\+?\s*z|ho\s+cancellato\s+per\s+sbaglio\s+del\s+testo",
     "Ctrl+Z annulla l'ultima cosa fatta (anche più volte); Ctrl+Y la rifà. Se hai cancellato un file, è nel Cestino: "
     "tasto destro › «Ripristina».", None),
    ("wallpaper", r"sfondo|wallpaper|immagine\s+del\s+desktop",
     "Tasto destro sul desktop › «Personalizza» › «Sfondo» e scegli l'immagine. Da una foto: tasto destro sulla foto "
     "› «Imposta come sfondo».", {"settings": "ms-settings:personalization-background"}),
    ("switch_windows", r"passare\s+(?:da\s+una\s+finestra|tra\s+(?:le\s+)?finestre)|cambiare\s+finestra|alt\s*\+?\s*tab|altra\s+finestra",
     "Alt+Tab per passare da una finestra all'altra (tieni Alt e premi Tab più volte). Win+Tab le mostra tutte.", None),
    ("emoji", r"emoji|faccin\w*|emoticon",
     "Win+. (punto) apre le emoji in qualsiasi programma: scegli e clicca.", None),
    ("clipboard", r"appunti|cronologia\s+(?:degli\s+)?appunti|cose\s+copiate",
     "Win+V mostra le ultime cose copiate (la prima volta premi «Attiva»).", None),
    ("keyboard_language", r"lingua\s+(?:della\s+)?tastiera|tastiera\s+(?:in\s+)?(?:italiano|inglese)|layout",
     "Win+Spazio cambia la lingua della tastiera: scegli «Italiano». Per toglierne una: Impostazioni › Ora e lingua › "
     "Lingua e area geografica.", {"settings": "ms-settings:regionlanguage"}),
    ("special_chars", r"chiocciola|cancelletto|parentesi\s+(?:quadr|graff)|tilde|accento\s+grave|e\s+maiuscol\w*\s+accentat\w*|"
                      r"simbolo\s+(?:dell\s+)?euro|segno\s+(?:dell\s+)?euro|\be\s+accentat\w*|\be\s+con\s+l\W?accento|lettere\s+accentat\w*",
     "Sulla tastiera italiana: @ = AltGr+ò, # = AltGr+à, € = AltGr+E, [ ] = AltGr+è e AltGr++, { } = AltGr+Maiusc+è "
     "e AltGr+Maiusc++. Con il tastierino: ~ = Alt+126, ` = Alt+96, È = Alt+0200.", None),
    ("night_light", r"luce\s+notturna|filtro\s+(?:della\s+)?luce\s+blu|luce\s+blu|meno\s+blu|luce\s+(?:gialla|calda|arancione)|schermo\s+(?:piu\s+)?giall\w*|"
     r"luce\s+(?:per\s+la\s+|di\s+)sera",
     "Impostazioni › Schermo › «Luce notturna»: la accendi o la programmi la sera.", {"settings": "ms-settings:nightlight"}),
    ("text_size", r"ingrandi\w*\s+(?:il\s+|le\s+|i\s+)?(?:testo|scritte|caratteri|lettere)|scritte\s+piu\s+grandi|testo\s+piu\s+grande|"
                  r"rimpicciol\w*|caratteri\s+piu\s+grandi|ingrandire\s+tutto",
     "Impostazioni › Schermo › «Ridimensionamento» (125% o 150% ingrandisce tutto). Solo il testo: Accessibilità › "
     "Dimensioni testo. In una pagina web: Ctrl e + / Ctrl e −.", {"settings": "ms-settings:display"}),
    ("dark_mode", r"modalita\s+scura|tema\s+scuro|dark\s+mode|metter\w*\s+(?:lo\s+schermo|tutto|windows|le\s+finestre)\s+(?:nero|nere|scuro|scure|in\s+nero)|"
     r"sfondo\s+nero\s+(?:e|con\s+le)\s+scritte\s+bianche",
     "Impostazioni › Personalizzazione › Colori › «Scegli la modalità» › Scuro. Oppure dimmi «metti la modalità scura».",
     {"do": "metti la modalità scura"}),
    ("do_not_disturb", r"non\s+disturbare|notifich\w*|togliere\s+le\s+notifiche|silenziare\s+le\s+notifiche",
     "Impostazioni › Sistema › Notifiche › «Non disturbare» (o clic sull'orologio › campanella). Lì spegni anche le "
     "notifiche di un'app.", {"settings": "ms-settings:notifications"}),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("screenshot", r"^foto\s+(?:allo\s+|dello\s+)?schermo$|\b(?:screenshot|screen\s+shot|screen|cattura\s+(?:lo\s+|dello\s+)?schermo|foto\s+(?:allo|dello)\s+schermo|"
                   r"istantanea\s+dello\s+schermo|schermata(?!\s+(?:blu|nera|bianca|di\s+errore|di\s+blocco))|salva\s+(?:quello|cio)\s+che\s+(?:vedo|c\s+e)\s+(?:sullo|nello)\s+schermo|fotografa\w*\s+(?:lo\s+)?schermo|"
                   r"(?:fai|fammi)\s+(?:(?:una|la)\s+)?(?:foto|fotografia|copia)\s+(?:di|a)\s+(?:quello|cio)\s+che\s+(?:vedo|si\s+vede|c\s+e\s+(?:adesso\s+|ora\s+)?sullo\s+schermo))\b"),
    ("light_mode", r"\b(?:modalita|tema)\s+chiar[ao]\b|\blight\s+mode\b|\b(?:togli|disattiva|leva)\s+(?:la\s+|il\s+)?(?:modalita\s+scura|tema\s+scuro)\b"),
    ("dark_mode", r"\b(?:modalita|tema|sfondo\s+delle\s+finestre)\s+scur[ao]\b|\bdark\s+mode\b|\b(?:metti|attiva)\s+(?:il\s+)?nero\b"),
    ("show_desktop", r"^desktop$|\b(?:mostra|fammi\s+vedere|vai\s+al|vai\s+sul|torna\s+al)\s+(?:il\s+)?desktop\b|"
                     r"^(?:mostrami|mostra|vai|torna)\s+(?:sulla|alla|la)\s+scrivania$|\b(?:riduci|minimizza)\s+tutt[eio]\b"),
    ("open_app", r"\b(?:apri|aprimi|avvia|lancia|fai\s+partire|accendi)\s+(?:il\s+|la\s+|lo\s+|l\s+|le\s+|gli\s+|i\s+|un\s+|una\s+)?"
                 r"(" + "|".join(sorted(map(re.escape, pcdo.APPS), key=len, reverse=True)) + r")\b"
                 r"(?!\s+(?:del|della|dello|dei|delle|degli|di|che(?!\s+(?:devo|dobbiamo|voglio|vorrei|mi\s+serve|ho\s+bisogno|"
                 r"mi\s+tocca))|chiamat\w*|con|sul|sulla|nel|nella|per|in|da)\b)"),
]


# ---- the actions (found by pcdo.match, done here: Assistant.do_pc_do asks for act_<action>) ----------------

def act_screenshot(core) -> dict:
    path = pcdo.screenshot(screenshots_dir())
    return reply("Fatto: ho salvato lo screenshot in Immagini › Screenshot.",
                 {"type": "buttons", "buttons": [btn("Apri", "open_file", {"path": str(path)}, style="primary"),
                                                 btn("Mostra", "open_location", {"path": str(path)}),
                                                 btn("Solo una parte", "pc_do", {"action": "open_app", "app": "cattura"})]},
                 kind="ok")


def act_dark_mode(core) -> dict:
    pcdo.set_theme(dark=True)
    return reply("Modalità scura attivata.", kind="ok")


def act_light_mode(core) -> dict:
    pcdo.set_theme(dark=False)
    return reply("Modalità chiara attivata.", kind="ok")


def act_show_desktop(core) -> dict:
    pcdo.show_desktop()
    return reply("Ecco il desktop.", kind="ok") | {"silent": True}


def act_open_app(core, app: str) -> dict:
    if pcdo.open_app(app):
        return reply(f"Apro {app}.", kind="ok") | {"silent": True}
    near = pcdo.similar_apps(app)
    if near:
        return reply(f"Non trovo «{app}». Intendevi {' o '.join(near)}?", {"type": "buttons", "buttons": [
            btn(name, "pc_do", {"action": "open_app", "app": normalize(name)}, style="primary") for name in near]})
    return reply(f"Non riesco ad aprire «{app}»: forse su questo PC non c'è.", kind="warn")

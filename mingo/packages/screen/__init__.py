"""Schermo: schermo girato o sgranato, secondo monitor, luminosità, finestre sparite o bianche. Leggi README.md."""
from mingo.understanding.problems import BROKEN

import re

from mingo.core.answer import btn, reply, settings_btn
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.tools import fixit

from . import usual, windows
# the buttons of the checks and guides
from .windows import act_fix_brightness, act_fix_offscreen, act_fix_resolution, act_keep_resolution  # noqa: F401

NAME = "screen"
TITLE = "Schermo"
EXAMPLES = ["lo schermo è girato", "lo schermo è sgranato", "il secondo monitor non si vede",
            "lo schermo è troppo scuro", "alza la luminosità"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = ["crash_report"]  # the pc package's: what Windows wrote about its blue screens

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes moved
# as they were from the old fixit and pcguide.
def start(core) -> None:
    usual.first_look()


SKILLS = [{"id": "put_back_settings", "does": "rimettere le impostazioni di Windows com'erano, quando la persona dice che schermo, colori, mouse o tastiera sono strani o cambiati", "arg": "text"},
          {"id": "keep_settings", "does": "tenere le impostazioni di Windows come sono adesso: alla persona vanno bene così"}]

_PLACE = r"(?:schermo|monitor|desktop|mouse|puntatore|tastiera|windows|computer|pc|portatile|impostazioni)"
_AS_BEFORE = re.compile(
    rf"\b(?:rimetti\w*|riporta\w*|sistema\w*|ripristina\w*|ridammi)\b.*\b(?:{_PLACE}|colori)\b.*\b(?:come\s+(?:prima|era\w*|le\s+avevo|li\s+avevo|al\s+solito)|di\s+prima|che\s+avevo)\b|"
    r"\bsistema(?:mi)?\s+i\s+colori(?:\s+(?:dello\s+schermo|del\s+(?:pc|computer|monitor)|di\s+windows))?$|"
    r"\b(?:rimetti\w*|ripristina\w*|ridammi)\s+(?:le\s+(?:mie\s+)?impostazioni|i\s+(?:miei\s+)?colori)\b(?!\s+(?:di|del|della|a)\s)")
_KEEP = re.compile(r"\b(?:tieni\w*|ricorda\w*|memorizza|salva\w*|impara)\s+(?:le\s+)?(?:mie\s+|queste\s+)?impostazioni\b(?!\s+(?:di|del|della)\s+(?!windows|pc|computer))|"
                   r"\b(?:le\s+)?impostazioni\s+(?:mi\s+)?vanno\s+bene\s+cosi\b")


def rule_settings(raw, n, said, original):
    n = " ".join(re.findall(r"\w+", n))
    if re.search(r"\b(?:telefono|cellulare|stampant\w*|stampa\w*|word|excel|foto|sito|chrome|televisore|tv)\b", n):
        return None
    if _KEEP.search(n):
        return Intent("keep_settings", {})
    m = re.fullmatch(r"(?:(?:puoi|mi|per\s+favore)\s+)*(?:metti\w*|sposta\w*|allinea\w*|porta\w*|rimetti\w*|voglio)\s+(?:la\s+barra|le\s+icone|i\s+programmi|le\s+app|(?:il\s+)?(?:menu\s+|tasto\s+|pulsante\s+)?start)"
                     r"(?:\s+(?:in\s+basso|sotto|della\s+barra|delle\s+applicazioni|nella\s+barra|di\s+windows))*\s+(?:di\s+nuovo\s+)?(?P<to>a\s+sinistra|al\s+centro|in\s+centro|in\s+mezzo)(?:\s+(?:come\s+prima|per\s+favore|grazie))*", n)
    if m:
        return Intent("bar_side", {"left": "sinistra" in m["to"]})
    if re.match(r"(?:mostra\w*|(?:fammi|fai)\s+vedere)\s+(?:anche\s+)?i\s+file\s+nascosti\b", n):  # Windows' setting, not a search
        return Intent("put_back_settings", {"text": original or raw})
    if _AS_BEFORE.search(n) and not re.match(r"(?:come|perche|cosa|quando)\b", n):
        return Intent("put_back_settings", {"text": original or raw})


def _undo(before: dict) -> dict:
    return btn("Annulla", "settings_to", {"values": before, "wanted": True})


def settings_answer(core, text: str, only: list[str] | None = None) -> dict | None:
    """Puts back what is not as the person keeps it. One thing, or the one named: at once, with «Annulla». More, and none of
    them named: they choose. None: all of this is as always."""
    changed = {i: was for i, was in usual.changed().items() if only is None or i in only}
    mine = usual.about(" ".join(re.findall(r"\w+", normalize(text))), changed)
    if not mine:
        return None
    names = [usual.BY_ID[i].name for i in mine]
    if len(mine) > 1:
        return reply("Queste cose non sono più come le tieni di solito. Quale rimetto?", {"type": "list", "items": [
            {"title": usual.BY_ID[i].name[:1].upper() + usual.BY_ID[i].name[1:], "subtitle": "", "buttons": [btn("Rimetti", "settings_to", {"values": {i: changed[i]}})]} for i in mine]},
            {"type": "buttons", "buttons": [btn("Rimetti tutto", "settings_to", {"values": {i: changed[i] for i in mine}}, style="primary"),
                                            btn("Vanno bene così", "keep_settings")]})
    before = {i: v for i, v in usual.now().items() if i in mine}
    if not usual.put_back({mine[0]: changed[mine[0]]}):
        return reply(f"È cambiato qualcosa: {names[0]}. Non sono riuscito a rimetterlo a posto da solo.", kind="warn")
    return reply(f"Fatto: ho rimesso a posto {names[0]}.", {"type": "buttons", "buttons": [_undo(before)]}, kind="ok")


def do_put_back_settings(core, text: str = "") -> dict:
    if not fixit.IS_WINDOWS:
        return reply("Questo lo posso fare solo su Windows.", kind="warn")
    return settings_answer(core, text) or reply(
        "Ho guardato schermo, colori, mouse e tastiera: sono come li tieni di solito. Dimmi cosa vedi di strano.")


def act_settings_to(core, values: dict, wanted: bool = False) -> dict:
    before = {i: usual.BY_ID[i].read() for i in values if i in usual.BY_ID}
    done = usual.put_back(values)
    if not done:
        return reply("Non ci sono riuscito questa volta.", kind="warn")
    if wanted:  # «Annulla»: they were fine as they were, not to be put right again
        usual.save(done, wanted=True)
        return reply("Va bene, è di nuovo com'era. Me lo ricordo.", kind="ok")
    return reply("Fatto: ho rimesso a posto " + ", ".join(usual.BY_ID[i].name for i in done) + ".", {"type": "buttons", "buttons": [_undo({i: before[i] for i in done})]}, kind="ok")


def do_bar_side(core, left: bool) -> dict:
    if not fixit.IS_WINDOWS:
        return reply("Questo lo posso fare solo su Windows.", kind="warn")
    before = {"bar_side": usual.BY_ID["bar_side"].read()}
    if not usual.put_back({"bar_side": 0 if left else 1}):
        return reply("Non ci sono riuscito questa volta.", kind="warn")
    return reply(f"Fatto: le icone della barra sono {'a sinistra' if left else 'al centro'}.", {"type": "buttons", "buttons": [_undo(before)]}, kind="ok")


def setting_said(core, text: str) -> dict | None:
    """«Le app in basso si sono spostate»: words about a setting that really is no longer as it was."""
    if not fixit.IS_WINDOWS:
        return None
    n = " ".join(re.findall(r"\w+", normalize(text)))
    if re.search(r"\b(?:telefono|cellulare|word|excel|televisore|tv)\b", n):
        return None
    found = settings_answer(core, text, list(usual.spoken_of(n)) or ["-"])
    wanted = None if found else usual.wish(n)
    if not wanted:
        return found
    setting, value, say = wanted
    if say is None:
        return reply(f"Parli di questa impostazione di Windows: {usual.BY_ID[setting].name}? Se vuoi la cambio io, e puoi tornare indietro.", {"type": "buttons", "buttons": [
            btn("Sì, cambiala", "settings_to", {"values": {setting: value}}, style="primary"), btn("No: rispondimi e basta", "answer", {"text": text})]})
    before = {setting: usual.BY_ID[setting].read()}
    if not usual.put_back({setting: value}):
        return None  # Windows did not take it: the guides
    return reply(say, {"type": "buttons", "buttons": [_undo(before)]}, kind="ok")


def do_keep_settings(core) -> dict:
    usual.save(wanted=True)
    return reply("Va bene: da adesso le tue impostazioni sono queste. Se cambiano, le rimetto così.", kind="ok")


act_keep_settings = do_keep_settings


def _fix_colors(core) -> dict:
    return settings_answer(core, core.request) or settings_answer(core, core.request, ["colors", "contrast", "theme"]) or reply(
        "I colori di Windows sono come li tieni di solito. Se li vedi strani, spegni e riaccendi lo schermo e controlla il suo cavo.")


# the other problems that may only be a setting changed by mistake: looked at first (Assistant.do_fix_pc)
MAYBE_A_SETTING = {"display_resolution": ["magnifier"], "brightness": ["colors", "contrast", "theme"], "mouse": ["buttons", "speed", "trails", "double_click"],
                   "mouse_scroll": ["wheel"], "keyboard": ["sticky", "slow_keys"], "keyboard_switch": ["sticky", "slow_keys"], "taskbar": ["taskbar"]}


def setting_behind(core, problem: str) -> dict | None:
    return settings_answer(core, core.request, MAYBE_A_SETTING[problem]) if problem in MAYBE_A_SETTING else None


TOOLS.update(setting_behind=setting_behind, setting_said=setting_said, keep_setting=usual.save)
PROBLEMS = [
    {"id": "colors", "group": "Colori",
     "about": r"\b(?:schermo|monitor|display|pc|computer|portatile|windows|desktop|tutto|colori|vedo|vede|vedono)\b(?!.*\b(?:stampa\w*|foto|word|excel|film|tv|televisore|telefono)\b)",
     "broken": r"\bbianco\s+e\s+nero\b|\b(?:senza|non\s+(?:si\s+)?(?:ved\w+|ci\s+sono)\s+(?:piu\s+)?i|spariti\s+i|persi?\s+i|perso\s+i)\s+colori\b|\bcolori\s+(?:\w+\s+){0,2}(?:invertit\w*|stran\w*|spariti|"
               r"sbagliat\w*|al\s+contrario|spenti|sballat\w*)\b|\b(?:e|diventat\w|tutto|vedo)\s+(?:tutto\s+)?(?:grigi[oa]|in\s+negativo|a\s+colori\s+invertiti)\b|\bcontrasto\s+(?:elevat\w|alt\w|stran\w)\b|\balto\s+contrasto\b|"
               r"\bwindows\s+e\s+(?:diventat\w\s+)?(?:tutto\s+)?(?:scur\w|ner\w|chiar\w|bianc\w)\b",
     "examples": ["lo schermo è tutto bianco e nero", "non si vedono più i colori", "i colori sono invertiti", "lo schermo è diventato grigio"],
     "fix": _fix_colors, "first": True},
    {"id": "changed_settings", "group": "Impostazioni cambiate",
     "about": rf"\b{_PLACE}\b(?!.*\b(?:telefono|cellulare|stampant\w*|stampa\w*|word|excel|foto|sito|chrome|televisore|tv|rumor\w*|messaggi\w*|odore)\b)",
     "broken": r"\b(?:e|sembra|diventat[oa]|vedo)\s+(?:\w+\s+)?(?:stran[oa]|divers[oa]|cambiat[oa])\b|\bnon\s+e\s+piu\s+(?:come\s+prima|lo\s+stesso|quello\s+di\s+prima)\b",
     "examples": ["lo schermo è strano", "il computer non è più come prima", "il mouse è diventato strano"],
     "fix": lambda core: do_put_back_settings(core, core.request), "first": True},
    {"id": "windows_voice", "group": "Lente e voce di Windows",
     "about": r"\bvoce\b(?!.*\b(?:tua|mingo|telefono)\b)",
     "broken": r"\blegge\s+(?:tutto|ogni|quello\s+che)\b|\bparla\s+(?:da\s+sol\w|sempre|quando\s+scrivo)\b",
     "examples": ["una voce legge tutto quello che faccio", "c'è una voce che parla da sola", "una voce legge ogni cosa che clicco"],
     "fix": lambda core: settings_answer(core, core.request, ["narrator"]) or reply("L'Assistente vocale di Windows è spento. Se senti ancora una voce, viene da un programma: chiudili uno alla volta."),
     "first": True},
    {"id": "mouse_setting", "group": "Mouse cambiato",
     "about": r"^(?!.*\b(?:rotell\w*|scorr\w*|pagin\w*)\b).*\b(?:mouse|puntatore|freccia|cursore|doppio\s+clic\w*)\b",
     "broken": r"\b(?:scambiat\w*|al\s+contrario|invertit\w*|scia|scie|troppo\s+(?:veloce|lent[oa])|velocissim\w*|lentissim\w*|scappa|schizza)\b|\bdoppio\s+clic\w*\s+non\b",
     "examples": ["il mouse ha i tasti scambiati", "il mouse va troppo veloce", "il puntatore lascia la scia"],
     "fix": lambda core: settings_answer(core, core.request, MAYBE_A_SETTING["mouse"]) or reply(
         "Il mouse è regolato come lo tieni di solito. La velocità e i tasti si cambiano in questa pagina.", {"type": "buttons", "buttons": [settings_btn("Impostazioni del mouse", "mouse")]}),
     "first": True},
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
     "fix": windows.fix_blue_screen,
     "first": False},
]


# «alza la luminosità», «luminosità al 50»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>).
# They were the Assistant's _do_<action>.
def act_brightness_up(core, bit: bool = False) -> dict:
    return windows.brightness(core, change=20) if bit else windows.brightness(core, 90)


def act_brightness_down(core, bit: bool = False) -> dict:
    return windows.brightness(core, change=-20) if bit else windows.brightness(core, 40)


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

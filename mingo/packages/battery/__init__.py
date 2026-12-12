"""Batteria: si scarica subito, non si carica, resta ferma a una percentuale. Leggi README.md."""
from mingo.core.answer import reply
from mingo.tools import pcdo

from . import windows

NAME = "battery"
TITLE = "Batteria"
EXAMPLES = ["la batteria si scarica subito", "il portatile non si carica", "la batteria resta al 80"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER (moved from the pc package).
PROBLEMS = [
    {"id": "battery",
     "about": r"\b(?:batteria|caricabatteri\w*|alimentatore|portatile|laptop|pc|computer|in\s+carica)\b",
     "broken": r"\b(?:si\s+scarica\w*|scarica\s+subito|dura\s+(?:solo\s+)?(?:poco|pochissimo|un\s+ora|mezz\s+ora|\d+\s+(?:minuti|ore))|"
               r"non\s+(?:si\s+)?carica(?:re|no)?\b(?!\s+(?:le|i|nessun\w*|il|la|niente|siti|pagin\w*|video|youtube))|non\s+tiene|"
               r"finisce\s+subito|si\s+consuma\w*|consuma\s+(?:troppo|tanto|subito)|non\s+sale|ferma\s+al|resta\s+al|in\s+carica\s+ma|non\s+arriva\s+(?:mai\s+)?(?:al|a)\b)",
     "examples": ["la batteria si scarica subito", "il portatile non si carica", "la batteria resta al 80"],
     "fix": windows.fix_battery},
]


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("sleep_settings", r"(?:non\s+(?:si\s+)?spenga|si\s+spegne\s+(?:lo\s+schermo|da\s+solo)|sospensione\s+automatica|"
                       r"tempo\s+(?:dello\s+)?schermo|schermo\s+si\s+spegne)",
     "Impostazioni › Sistema › Alimentazione › «Schermo e sospensione»: scegli dopo quanto si spegne lo schermo e "
     "quando va in sospensione.", {"settings": "ms-settings:powersleep"}),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("battery_health", r"\b(?:salute|stato|usura|condizion\w*|capacita|vita)\s+(?:e\s+)?(?:della\s+|la\s+)?(?:mia\s+)?batteria\b|\bbattery\s*report\b|"
                       r"\bbatteria\s+(?:e\s+)?(?:usurat\w*|consumat\w*|rovinat\w*|da\s+cambiare)\b"),
    ("battery_level", r"^(?:la\s+)?batteria$|\b(?:quanta|che|quanto)\b.*\bbatteria\b|\bbatteria\b.*\b(?:quanto|percentuale|livello|carica\s+e)\b|"
                      r"\b(?:percentuale|livello)\s+(?:della\s+)?batteria\b"),
]


def act_battery_health(core) -> dict:
    # «com'è la salute della batteria?» (item 784 of the list): Windows' battery report, read for the person
    h = windows.health()
    if not h:
        return reply("Questo PC non ha una batteria, o Windows non mi dice com'è messa.")
    return reply(windows.said(h), kind="warn" if windows.percent(h) < 60 else "ok")


def act_battery_level(core) -> dict:
    # «quanta batteria ho?»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>)
    b = pcdo.battery()
    if not b:
        return reply("Questo PC non ha una batteria (è collegato alla corrente).")
    text = f"Batteria al {b['percent']}%" + (", in carica." if b["plugged"] else ".")
    if b["minutes"] and not b["plugged"]:
        h, m = divmod(b["minutes"], 60)
        text += f" Dura ancora circa {f'{h} ore e ' if h else ''}{m} minuti."
    return reply(text, kind="warn" if b["percent"] < 20 and not b["plugged"] else "info")

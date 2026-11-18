"""Batteria: si scarica subito, non si carica, resta ferma a una percentuale. Leggi README.md."""
from . import windows

NAME = "battery"
TITLE = "Batteria"
EXAMPLES = ["la batteria si scarica subito", "il portatile non si carica", "la batteria resta al 80"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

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

"""Aggiornamenti: Windows Update bloccato o che non parte. Leggi README.md."""
from mingo.understanding.problems import _BROKEN

from . import windows

NAME = "updates"
TITLE = "Aggiornamenti"
EXAMPLES = ["gli aggiornamenti sono bloccati", "windows update non funziona", "il pc non si aggiorna"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER (moved from the pc package).
PROBLEMS = [
    {"id": "updates",
     "about": r"\b(?:aggiornament\w*|windows\s+update|update|aggiorn\w*\s+(?:il\s+)?(?:windows|pc|computer|sistema))\b|"
              r"\bwindows\b.*\baggiorn\w*|\b(?:pc|computer|portatile)\b.*\bnon\s+si\s+aggiorn\w*",
     "broken": _BROKEN + r"|bloccat\w*|fallit\w*|infinit\w*|non\s+finisce|si\s+ferma|ferm\w*|percentuale|riavvi\w*|come\s+si|"
               r"come\s+aggiorn\w*|aggiorn\w*",
     "examples": ["gli aggiornamenti sono bloccati", "windows update non funziona", "il pc non si aggiorna"],
     "fix": windows.fix_updates},
]


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("update", r"aggiorn\w*\s+(?:windows|il\s+pc|il\s+computer)|windows\s+update|aggiornament\w*\s+(?:di\s+)?windows",
     "Impostazioni › Windows Update › «Verifica disponibilità aggiornamenti», poi riavvia quando te lo chiede.",
     {"settings": "ms-settings:windowsupdate"}),
]

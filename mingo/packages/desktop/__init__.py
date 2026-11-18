"""Personalizzazione: barra delle applicazioni, menu Start e icone del desktop. Leggi README.md."""
from .windows import act_show_desktop_icons  # noqa: F401  the «Mostra le icone» button of the desktop_icons guide

NAME = "desktop"
TITLE = "Personalizzazione"
EXAMPLES = ["la barra delle applicazioni è bloccata", "il menu start non si apre", "le icone del desktop sono sparite"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

_RESTART = "Riavvio Esplora risorse: le cartelle aperte si chiudono."

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER (moved from the pc
# package). They are guides: the buttons are the core's restart_explorer and this package's act_show_desktop_icons.
PROBLEMS = [
    {"id": "taskbar", "group": "Barra delle applicazioni",
     "about": r"\bbarra\s+(?:delle\s+applicazioni|di\s+windows|in\s+basso|degli\s+strumenti\s+in\s+basso)\b|\btaskbar\b|"
              r"\bicone\s+(?:fantasma|vicino\s+all\s+orologio)\b|\borologio\b.*\bicone\b|\barea\s+di\s+notifica\b",
     "broken": r"bloccat\w*|congelat\w*|non\s+(?:risponde|funziona|va|si\s+apre|si\s+clicca)|fantasma|residu\w*|"
               r"non\s+spariscono|impallat\w*|freez\w*",
     "examples": ["la barra delle applicazioni è bloccata", "la taskbar non risponde", "la barra in basso non funziona"],
     "guide": "La barra delle applicazioni si sblocca riavviando Esplora risorse: lo faccio io qui sotto (le finestre di "
              "Esplora file aperte si chiudono, i programmi no). A mano: Ctrl+Maiusc+Esc › Esplora risorse › Riavvia.",
     "button": ("Riavvia la barra", "restart_explorer", _RESTART, {}),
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

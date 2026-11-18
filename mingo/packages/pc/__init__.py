"""PC e Windows: aggiornamenti, batteria, ora sbagliata, programmi bloccati, barra, Start, icone del desktop,
accensione lenta, password di Windows, programmi che non si disinstallano o in un'altra lingua. Leggi README.md."""
from mingo.understanding.problems import _BROKEN

from . import windows
from .windows import act_show_desktop_icons  # noqa: F401  the «Mostra le icone» button of the desktop_icons guide

NAME = "pc"
TITLE = "PC e Windows"
EXAMPLES = ["gli aggiornamenti sono bloccati", "la batteria si scarica subito", "l'ora del pc è sbagliata",
            "word si è bloccato", "la barra delle applicazioni è bloccata"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

_RESTART = "Riavvio Esplora risorse: le cartelle aperte si chiudono."

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes are the ones of
# fixit._RULES and pcguide.GUIDES, moved as they were.
PROBLEMS = [
    {"id": "updates",
     "about": r"\b(?:aggiornament\w*|windows\s+update|update|aggiorn\w*\s+(?:il\s+)?(?:windows|pc|computer|sistema))\b|"
              r"\bwindows\b.*\baggiorn\w*|\b(?:pc|computer|portatile)\b.*\bnon\s+si\s+aggiorn\w*",
     "broken": _BROKEN + r"|bloccat\w*|fallit\w*|infinit\w*|non\s+finisce|si\s+ferma|ferm\w*|percentuale|riavvi\w*|come\s+si|"
               r"come\s+aggiorn\w*|aggiorn\w*",
     "examples": ["gli aggiornamenti sono bloccati", "windows update non funziona", "il pc non si aggiorna"],
     "fix": windows.fix_updates},
    {"id": "battery",
     "about": r"\b(?:batteria|caricabatteri\w*|alimentatore|portatile|laptop|pc|computer|in\s+carica)\b",
     "broken": r"\b(?:si\s+scarica\w*|scarica\s+subito|dura\s+(?:solo\s+)?(?:poco|pochissimo|un\s+ora|mezz\s+ora|\d+\s+(?:minuti|ore))|"
               r"non\s+(?:si\s+)?carica(?:re|no)?\b(?!\s+(?:le|i|nessun\w*|il|la|niente|siti|pagin\w*|video|youtube))|non\s+tiene|"
               r"finisce\s+subito|si\s+consuma\w*|consuma\s+(?:troppo|tanto|subito)|non\s+sale|ferma\s+al|resta\s+al|in\s+carica\s+ma|non\s+arriva\s+(?:mai\s+)?(?:al|a)\b)",
     "examples": ["la batteria si scarica subito", "il portatile non si carica", "la batteria resta al 80"],
     "fix": windows.fix_battery},
    {"id": "time",
     "about": r"\b(?:ora|ore|orario|orologio|data|giorno)\b",
     "broken": r"\b(?:sbagliat\w*|indietro|avanti|non\s+e\s+giust\w*|errat\w*|non\s+torna|sballat\w*|diversa|vecchi[ao]|"
               r"(?:di|del)\s+(?:ieri|domani|l\s+altro\s+ieri|un\s+altro\s+giorno))\b",
     "examples": ["l'ora del pc è sbagliata", "l'orologio va indietro", "la data è sbagliata"],
     "fix": windows.fix_time},
    {"id": "frozen_app",
     "about": r"\b(?:programma|programmi|app|applicazione|applicazioni|finestra|chrome|word|excel|powerpoint|"
              r"edge|firefox|outlook|teams|team|spotify|gioco|zoom|discord|photoshop|esplora\s+file|steam|whatsapp|"
              r"telegram|vlc|acrobat|paint|blocco\s+note|notepad|browser)\b|"
              r"\bbloccat\w*\s+e\s+non\s+rispond\w*",  # «Prome si è bloccato e non risponde»: an app, even misheard
     "broken": r"\b(?:si\s+e\s+bloccat\w*|bloccat\w*|impallat\w*|piantat\w*|impiantat\w*|inchiodat\w*|incantat\w*|non\s+risponde|non\s+rispondono|congelat\w*|freezat\w*|"
               r"fermo|non\s+si\s+chiude|non\s+si\s+chiudono|appes\w*)\b",
     "examples": ["word si è bloccato", "chrome non risponde", "il programma è impallato"],
     "fix": windows.fix_frozen_app},
    {"id": "taskbar",
     "about": r"\bbarra\s+(?:delle\s+applicazioni|di\s+windows|in\s+basso|degli\s+strumenti\s+in\s+basso)\b|\btaskbar\b|"
              r"\bicone\s+(?:fantasma|vicino\s+all\s+orologio)\b|\borologio\b.*\bicone\b|\barea\s+di\s+notifica\b",
     "broken": r"bloccat\w*|congelat\w*|non\s+(?:risponde|funziona|va|si\s+apre|si\s+clicca)|fantasma|residu\w*|"
               r"non\s+spariscono|impallat\w*|freez\w*",
     "examples": ["la barra delle applicazioni è bloccata", "la taskbar non risponde", "la barra in basso non funziona"],
     "guide": "La barra delle applicazioni si sblocca riavviando Esplora risorse: lo faccio io qui sotto (le finestre di "
              "Esplora file aperte si chiudono, i programmi no). A mano: Ctrl+Maiusc+Esc › Esplora risorse › Riavvia.",
     "button": ("Riavvia la barra", "restart_explorer", _RESTART, {}),
     "first": True},
    {"id": "start_menu",
     "about": r"\bstart\b|\bmenu\s+start\b|\bricerca\s+di\s+windows\b|\bbarra\s+di\s+ricerca\b|\bcerca\s+di\s+windows\b",
     "broken": r"non\s+(?:si\s+apre|risponde|funziona|va|trova\s+niente|esce|compare|succede\s+niente)|bloccat\w*|non\s+parte",
     "examples": ["il menu start non si apre", "la ricerca di windows non trova niente", "start non risponde"],
     "guide": "Il menu Start e la ricerca ripartono riavviando Esplora risorse: lo faccio io qui sotto. Se non basta, "
              "riavvia il PC.",
     "button": ("Riavvia Start e ricerca", "restart_explorer", _RESTART, {}),
     "first": True},
    {"id": "desktop_icons",
     "about": r"\b(?:icone|icona|collegamenti|collegamento)\b.*\b(?:desktop|scrivania)\b|"
              r"\b(?:desktop|scrivania)\b.*\b(?:icone|collegamenti)\b|\b(?:desktop|scrivania)\s+(?:e\s+)?(?:tutto\s+)?vuot\w*",
     "broken": r"sparit\w*|non\s+(?:si\s+)?ved\w*|vuot\w*|non\s+ci\s+sono|scompars\w*|non\s+(?:le\s+)?trovo",
     "examples": ["le icone del desktop sono sparite", "il desktop è vuoto", "non vedo più le icone sul desktop"],
     "guide": "Le icone del desktop si nascondono con un clic: tasto destro sul desktop › Visualizza › «Mostra icone del "
              "desktop». Le rimetto io qui sotto.",
     "button": ("Mostra le icone", "show_desktop_icons", None, {}),
     "first": True},
    {"id": "uninstall_blocked",
     "about": r"\b(?:disinstall\w*|rimuover\w*\s+(?:un\s+|il\s+)?programma|togliere\s+(?:un\s+|il\s+)?programma|"
              r"cancellare\s+(?:un\s+|il\s+)?programma)\b",
     "broken": r"non\s+(?:riesco|si\s+puo|mi\s+fa|me\s+lo\s+fa|va|parte)|errore|in\s+uso|bloccat\w*|non\s+si\s+disinstall\w*",
     "examples": ["non riesco a disinstallare un programma", "il programma non si disinstalla", "disinstallare dà errore"],
     "guide": "Se un programma non si disinstalla perché «in uso»: chiudilo del tutto, anche dall'icona vicino all'orologio "
              "o da Ctrl+Maiusc+Esc › Termina attività, poi riprova da Impostazioni › App. Se ancora no, riavvia il PC e "
              "disinstallalo appena acceso.",
     "settings": "apps",
     "first": False},
    {"id": "boot_slow",
     "about": r"\b(?:pc|computer|portatile|windows|accension\w*|all\s+avvio)\b",
     "broken": r"(?:avvi|accend|accension|parte|partire)\w*\b.*\b(?:lent\w*|tanto|minuti|una\s+vita|un\s+sacco|un\s+eternita)|"
               r"ci\s+mette\s+(?:tanto|una\s+vita|minuti|un\s+sacco|un\s+eternita)\s+(?:ad?\s+)?(?:avviarsi|accendersi|partire)|"
               r"si\s+aprono\s+(?:tanti|troppi|un\s+sacco\s+di)\s+programmi",
     "examples": ["il pc ci mette tanto ad accendersi", "il computer si avvia lentissimo", "all'avvio si aprono troppi programmi"],
     "guide": "All'accensione partono da soli tanti programmi. Apri «App di avvio» qui sotto (o Ctrl+Maiusc+Esc › App di "
              "avvio) e disattiva quelli che non ti servono subito: non si disinstallano, smettono solo di partire da soli.",
     "settings": "startup",
     "first": False},
    {"id": "app_language",
     "about": r"\b(?:word|excel|powerpoint|office|chrome|edge|programma|app|applicazione|teams|team|spotify|outlook)\b",
     "broken": r"in\s+(?:inglese|tedesco|francese|spagnolo|un\s+altra\s+lingua|lingua\s+straniera)|lingua\s+sbagliata|"
               r"non\s+(?:e\s+)?in\s+italiano",
     "examples": ["word è in inglese", "chrome è in una lingua sbagliata", "il programma non è in italiano"],
     "guide": "Nelle impostazioni del programma cerca «Settings» o «Preferences» › «Language» e scegli Italiano. Se sono "
              "tanti programmi insieme, controlla la lingua di Windows.",
     "settings": "language",
     "first": False},
    {"id": "login_password",
     "about": r"\b(?:password|pin|accesso|login)\b.*\b(?:windows|pc|computer|blocco|accesso)\b|"
              r"\b(?:windows|pc|computer)\b.*\b(?:password|pin)\b",
     "broken": r"non\s+(?:la\s+|lo\s+|mi\s+)?accett\w*|sbagliat\w*|errat\w*|non\s+(?:e\s+)?corrett\w*|non\s+entr\w*|"
               r"non\s+riesco\s+ad?\s+(?:entrare|accedere)",
     "examples": ["windows non accetta la password", "il pin del pc è sbagliato", "non riesco ad entrare nel pc con la password"],
     "guide": "Controlla che Bloc Maiusc e Bloc Num siano spenti (la password distingue maiuscole e minuscole), e prova "
              "l'accesso con il PIN o l'impronta. Con un account Microsoft, il PC deve essere collegato a internet la prima "
              "volta dopo un cambio di password.",
     "first": False},
]

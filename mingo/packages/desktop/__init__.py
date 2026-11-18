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


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("screenshot", r"screenshot|screen\s*shot|screen\b|cattur\w*\s+(?:lo\s+|lo\s+|dello\s+|una\s+parte\s+dello\s+)?schermo|foto\s+(?:allo|dello)\s+schermo|schermata",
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
                      r"simbolo\s+(?:dell\s+)?euro|segno\s+(?:dell\s+)?euro",
     "Sulla tastiera italiana: @ = AltGr+ò, # = AltGr+à, € = AltGr+E, [ ] = AltGr+è e AltGr++, { } = AltGr+Maiusc+è "
     "e AltGr+Maiusc++. Con il tastierino: ~ = Alt+126, ` = Alt+96, È = Alt+0200.", None),
    ("night_light", r"luce\s+notturna|filtro\s+(?:della\s+)?luce\s+blu|luce\s+blu",
     "Impostazioni › Schermo › «Luce notturna»: la accendi o la programmi la sera.", {"settings": "ms-settings:nightlight"}),
    ("text_size", r"ingrandi\w*\s+(?:il\s+|le\s+|i\s+)?(?:testo|scritte|caratteri|lettere)|scritte\s+piu\s+grandi|testo\s+piu\s+grande|"
                  r"rimpicciol\w*|caratteri\s+piu\s+grandi|ingrandire\s+tutto",
     "Impostazioni › Schermo › «Ridimensionamento» (125% o 150% ingrandisce tutto). Solo il testo: Accessibilità › "
     "Dimensioni testo. In una pagina web: Ctrl e + / Ctrl e −.", {"settings": "ms-settings:display"}),
    ("dark_mode", r"modalita\s+scura|tema\s+scuro|dark\s+mode",
     "Impostazioni › Personalizzazione › Colori › «Scegli la modalità» › Scuro. Oppure dimmi «metti la modalità scura».",
     {"do": "metti la modalità scura"}),
    ("do_not_disturb", r"non\s+disturbare|notifich\w*|togliere\s+le\s+notifiche|silenziare\s+le\s+notifiche",
     "Impostazioni › Sistema › Notifiche › «Non disturbare» (o clic sull'orologio › campanella). Lì spegni anche le "
     "notifiche di un'app.", {"settings": "ms-settings:notifications"}),
]

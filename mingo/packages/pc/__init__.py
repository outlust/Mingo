"""PC e Windows: ora sbagliata, programmi bloccati, accensione lenta, password di Windows, programmi che non si
disinstallano o in un'altra lingua. Leggi README.md."""
from . import windows

NAME = "pc"
TITLE = "PC e Windows"
EXAMPLES = ["l'ora del pc è sbagliata", "word si è bloccato", "il pc ci mette tanto ad accendersi",
            "windows non accetta la password", "word è in inglese"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes are the ones of
# fixit._RULES and pcguide.GUIDES, moved as they were. Updates, battery and the desktop are packages of their own.
PROBLEMS = [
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


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("install", r"install\w*\s+(?:un\s+|una\s+|le\s+|i\s+|gli\s+|dei\s+|delle\s+|nuov[ei]\s+)?(?:programm\w*|app|applicazion\w*|software|gioc\w*)|scaricare\s+(?:un\s+)?(?:programma|app)",
     "Il modo più sicuro è il Microsoft Store: cerca l'app e premi «Installa». Altrimenti scaricala solo dal sito "
     "ufficiale, apri il file da Download e segui «Avanti». Prima di aprirlo posso controllarlo io.",
     {"settings": "ms-windows-store:"}),
    ("uninstall", r"disinstall\w*|rimuov\w*\s+(?:un\s+)?(?:programma|app|applicazione|gioco)|eliminare\s+(?:un\s+)?(?:programma|app)|togliere\s+(?:un\s+)?programma|"
                  r"(?:cancellar\w*|eliminar\w*|toglier\w*|rimuover\w*)\s+(?:un\s+|una\s+|i\s+|le\s+|gli\s+)?(?:programm\w*|app|applicazion\w*|gioc\w*)"
                  r"(?!.*\b(?:avvio|accensione|automatic\w*|esecuzione))",
     "Impostazioni › App › App installate › i tre puntini accanto al programma › «Disinstalla».",
     {"settings": "ms-settings:appsfeatures"}),
    ("task_manager", r"gestione\s+attivita|task\s+manager",
     "Ctrl+Maiusc+Esc apre Gestione attività. Da lì vedi cosa pesa e puoi chiudere un programma bloccato.", {"do": "apri il task manager"}),
    ("close_frozen", r"chiudere\s+un\s+programma\s+(?:bloccato|che\s+non\s+risponde)|programma\s+che\s+non\s+risponde|forzare\s+la\s+chiusura",
     "Alt+F4 sulla finestra; se non va, Ctrl+Maiusc+Esc › clic sul programma › «Termina attività». Oppure dimmi «chiudi» e il nome.", None),
    ("lock", r"blocc\w*\s+(?:lo\s+)?schermo|blocc\w*\s+il\s+(?:pc|computer)",
     "Win+L blocca il PC subito (per tornare serve la password o il PIN). Oppure dimmi «blocca il PC».", {"do": "blocca il pc"}),
    ("change_password", r"cambi\w*\s+(?:la\s+)?password|cambi\w*\s+(?:il\s+)?pin|password\s+del\s+pc",
     "Premi Ctrl+Alt+Canc › «Cambia password». Per il PIN: Impostazioni › Account › Opzioni di accesso.",
     {"settings": "ms-settings:signinoptions"}),
    ("new_user", r"(?:nuovo|altro|aggiung\w*\s+(?:un\s+)?)\s*(?:utente|account)",
     "Impostazioni › Account › «Altri utenti» › «Aggiungi account».", {"settings": "ms-settings:otherusers"}),
    ("startup_apps", r"(?:programmi|app)\s+(?:che\s+partono\s+)?all\s+avvio|avvio\s+automatico|partono\s+da\s+soli",
     "Ctrl+Maiusc+Esc › «App di avvio» › tasto destro › «Disabilita» su quello che non ti serve. Te lo apro?",
     {"settings": "ms-settings:startupapps"}),
    ("safe_mode", r"modalita\s+provvisoria|avvio\s+(?:in\s+)?sicuro|safe\s+mode",
     "Impostazioni › Sistema › Ripristino › Avvio avanzato › «Riavvia ora», poi Risoluzione dei problemi › Opzioni "
     "avanzate › Impostazioni di avvio › Riavvia › premi 4.", {"settings": "ms-settings:recovery"}),
    ("reset_pc", r"(?:reimpost\w*|ripristin\w*|resett\w*|formatt\w*)\s+(?:il\s+)?(?:pc|computer|windows)|riportare\s+il\s+pc",
     "Impostazioni › Sistema › Ripristino › «Reimposta il PC» › «Mantieni i miei file» (reinstalla Windows senza "
     "cancellare i tuoi documenti). Fai prima un backup.", {"settings": "ms-settings:recovery"}),
    ("windows_version", r"versione\s+di\s+windows|che\s+windows\s+ho|quale\s+windows",
     "Dimmi «che PC ho» e te lo dico io; oppure Win+R, scrivi winver e Invio.", {"do": "che pc ho"}),
    ("schedule_shutdown", r"spegn\w*\s+(?:da\s+solo|automaticamente|a\s+un\s+orario|tra|alle)|programmare\s+lo\s+spegnimento",
     "Dimmi «spegni il PC tra un'ora» (o «alle 23») e lo programmo io; «annulla lo spegnimento» per fermarlo.", None),
]

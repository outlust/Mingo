"""PC e Windows: ora sbagliata, programmi bloccati, accensione lenta, password di Windows, programmi che non si
disinstallano o in un'altra lingua; e la manutenzione da sistemista: riparare Windows, punto di ripristino, salute
dei dischi, spegnimenti improvvisi, aggiornare tutti i programmi. Leggi README.md."""
import re
import threading

from mingo.core.answer import btn, reply
from mingo.core.intent import Intent
from mingo.tools import pcdo, system

from . import maintenance, windows
from .maintenance import (act_crash_report, act_disk_health, act_hibernation_off, act_hibernation_on,  # noqa: F401
                          act_memory_test, act_repair_system, act_restore_point, act_store_reset, act_update_apps)

NAME = "pc"
TITLE = "PC e Windows"
EXAMPLES = ["l'ora del pc è sbagliata", "word si è bloccato", "il pc ci mette tanto ad accendersi",
            "windows non accetta la password", "ripara i file di sistema"]
SETTINGS = {"health_watch": "Avvisami se il PC è in difficoltà"}
JOBS = {"health_watch": {"every": 5 * 60, "heavy": False, "setting": "health_watch"}}
TOOLS = {"crash_report": maintenance.crash_report}  # the screen package's blue screen answers with it
USES = []

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes moved
# as they were from the old fixit and pcguide. Updates, battery and the desktop are packages of their own.
PROBLEMS = [
    {"id": "time",
     # «ci mette mezz'ora», «sposta la riunione avanti di un'ora», «d'ora in avanti» are not the clock; «il pc è avanti di un'ora» is
     "about": r"\b(?:(?<!mezz\s)(?<!\bun\s)(?<!\d\s)(?<!\bd\s)(?<!\bda\s)or[ae]|orario|orologio|data|giorno|(?:pc|computer)(?=.*\b(?:un|\d+)\s+or[ae]\b))\b",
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
               r"ci\s+mette\s+(?:tanto|una\s+vita|minuti|un\s+sacco|un\s+eternita|mezz\s+ora|ore)\s+(?:ad?\s+)?(?:avviarsi|accendersi|partire)|"
               r"si\s+aprono\s+(?:tanti|troppi|un\s+sacco\s+di)\s+programmi",
     "examples": ["il pc ci mette tanto ad accendersi", "il computer si avvia lentissimo", "all'avvio si aprono troppi programmi",
                  "il computer è lentissimo, ci mette mezz'ora ad accendersi"],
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
               r"non\s+riesco\s+ad?\s+(?:entrare|accedere)|non\s+(?:mi\s+)?ricordo|dimenticat\w*|scordat\w*",
     "examples": ["windows non accetta la password", "il pin del pc è sbagliato", "non riesco ad entrare nel pc con la password",
                  "non mi ricordo la password del computer", "ho dimenticato il pin del pc"],
     "guide": "Controlla che Bloc Maiusc e Bloc Num siano spenti (la password distingue maiuscole e minuscole), e prova "
              "l'accesso con il PIN o l'impronta. Con un account Microsoft, il PC deve essere collegato a internet la prima "
              "volta dopo un cambio di password. Se l'hai dimenticata: sotto la casella premi «Ho dimenticato la password» "
              "(o «Ho dimenticato il PIN») e segui i passi; ti arriva un codice sul telefono o sulla mail.",
     "first": False},
]


PROBLEMS += [
    {"id": "overheat",
     "about": r"\b(?:pc|computer|portatile|ventol\w*)\b",
     "broken": r"\b(?:scotta|scottano|bollente|caldissim\w*|surriscald\w*|(?:si\s+)?scalda\w*\s+(?:troppo|tanto|molto|parecchio)|"
               r"e\s+(?:troppo|molto|tanto)\s+cald[oa]|rumore\s+di\s+ventola|ventola\s+(?:fortissim\w*|rumoros\w*))\b",
     "examples": ["il computer fa un rumore di ventola fortissimo e scotta", "il portatile scotta", "il pc si surriscalda"],
     "guide": "Appoggia il portatile su un tavolo, non sul letto o sul divano, e lascia libere le fessure. Chiudi i "
              "programmi che non usi: con il pulsante qui sotto ti mostro quelli che pesano. Se è sempre così, serve una "
              "pulizia della polvere da un tecnico.",
     "button": ("Vedi cosa pesa", "chat", None, {"text": "il pc è lento"}),
     "first": False},
    {"id": "adware",
     "about": r"\bpubblicit\w*",
     "broken": r"\b(?:programm\w*|app)\b.*\b(?:si\s+apr\w*\s+da\s+sol\w*|parte\s+da\s+sol\w*)\b|\b(?:dappertutto|ovunque)\b",
     "examples": ["c'è un programma che si apre da solo e mi fa vedere pubblicità dappertutto",
                  "mi esce pubblicità dappertutto", "un programma parte da solo e mostra pubblicità"],
     "guide": "Di solito è un programma installato per sbaglio. Apri «App installate» qui sotto, ordina per data e "
              "disinstalla quello che non conosci; poi fai una scansione con Sicurezza di Windows (Windows Defender).",
     "settings": "apps",
     "first": False},
    {"id": "wont_shutdown",
     "about": r"\b(?:pc|computer|portatile|notebook)\b",
     "broken": r"non\s+si\s+(?:vuole\s+)?spegne\w*|non\s+riesco\s+a\s+(?:lo\s+)?spegner\w*|resta\s+acces\w*\s+.*spegn",
     "examples": ["il computer non si spegne", "non riesco a spegnere il pc", "il portatile non si vuole spegnere"],
     "guide": "Salva quello che stai facendo e chiudi i programmi: a volte uno di loro ferma lo spegnimento (se Windows "
              "scrive «Questa app impedisce l'arresto», premi «Arresta comunque»). Se sta installando gli aggiornamenti, "
              "aspetta che finisca. Se è proprio bloccato, tieni premuto il tasto di accensione per 10 secondi.",
     "first": False},
    {"id": "app_wont_open",
     "about": r"\b(?:chrome|edge|firefox|word|excel|powerpoint|outlook|programma|programmi|app|applicazione|whatsapp|zoom|"
              r"teams|skype|spotify|acrobat|reader)\b",
     "broken": r"non\s+si\s+(?:apre|aprono|avvia|avviano)|non\s+(?:mi\s+)?part\w+|non\s+(?:riesco\s+ad?\s+)?apr\w*",
     "examples": ["chrome non si apre", "word non si apre", "excel non si avvia"],
     "guide": "Prima prova la cosa più semplice: riavvia il PC, spesso basta. Se ancora non si apre: Impostazioni › App › "
              "App installate › i tre puntini accanto al programma › «Opzioni avanzate» › «Ripristina». Se non c'è, "
              "disinstallalo e rimettilo dal sito ufficiale o dal Microsoft Store.",
     "first": False},
    {"id": "strange_noise",
     "about": r"\b(?:pc|computer|portatile|notebook|disco)\b",
     "broken": r"rumor\w*\s+stran\w*|fa\s+(?:un\s+)?(?:gran\s+)?rumore|ronza\w*|fischi\w*|ticchett\w*|\bclic\s+clic\b",
     "examples": ["il computer fa un rumore strano", "il pc ronza", "il portatile fischia"],
     "guide": "Se soffia forte come un phon è la ventola: il PC lavora tanto o è pieno di polvere (tienilo su un piano "
              "rigido e libero). Se senti un ticchettio o dei clic ripetuti, può essere il disco che si sta rovinando: "
              "fai subito una copia dei file importanti su una chiavetta o un disco esterno e fallo vedere a un tecnico.",
     "first": False},
    {"id": "sudden_restart",
     "about": r"\b(?:pc|computer|portatile|notebook|windows)\b|^(?:mi\s+)?si\s+(?:e\s+)?(?:spent|spegne|riavvi)",
     "broken": r"\b(?:spent[oa]|spegne|riavviat[oa]|riavvia|riaccess[oa]|riacceso|ripartit[oa])\s+(?:da\s+sol[oa]|all\s+improvviso|"
               r"di\s+colpo|improvvisamente|senza\s+motivo)\b|\b(?:spegniment\w*|riavvi\w*)\s+improvvis\w*",
     "examples": ["il pc si spegne da solo", "il computer si è riavviato da solo stanotte",
                  "il portatile si spegne all'improvviso"],
     "fix": maintenance.fix_sudden_restart,
     "first": False},
    {"id": "windows_activation",
     "about": r"\b(?:windows|attivazion\w*)\b",
     "broken": r"\battiva(?:re|rlo)?\s+(?:di\s+)?windows\b|\bwindows\s+(?:non\s+)?(?:e\s+)?(?:attivat\w*|da\s+attivare)|"
               r"\battivazione\b|licenz\w*|product\s+key|codice\s+(?:prodotto|di\s+attivazione)",
     "examples": ["mi chiede di attivare windows", "è comparsa la scritta attiva windows",
                  "windows dice che la licenza è scaduta"],
     "guide": "Apri Impostazioni › Sistema › Attivazione: se il PC è stato comprato con Windows, di solito basta essere "
              "collegati a internet e si attiva da solo. Non pagare siti o persone che ti chiamano e non scaricare "
              "«attivatori»: sono truffe o virus. Nel dubbio chiedi al negozio dove l'hai comprato.",
     "first": False},
]


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("install", r"install\w*\s+(?:un\s+|una\s+|le\s+|i\s+|gli\s+|dei\s+|delle\s+|nuov[ei]\s+)?(?:programm\w*|app|applicazion\w*|software|gioc\w*)|scaricare\s+(?:un\s+)?(?:programma|app)|"
                r"metter\w*\s+(?:un\s+|una\s+|i\s+|le\s+|dei\s+|delle\s+)?(?:nuov[oaie]\s+)?(?:programm\w*|app|applicazion\w*|gioc\w*)",
     "Il modo più sicuro è il Microsoft Store: cerca l'app e premi «Installa». Altrimenti scaricala solo dal sito "
     "ufficiale, apri il file da Download e segui «Avanti». Prima di aprirlo posso controllarlo io.",
     {"settings": "ms-windows-store:"}),
    ("uninstall", r"disinstall\w*|rimuov\w*\s+(?:un\s+)?(?:programma|app|applicazione|gioco)|eliminare\s+(?:un\s+)?(?:programma|app)|togliere\s+(?:un\s+)?programma|"
                  r"(?:cancellar\w*|eliminar\w*|toglier\w*|rimuover\w*)\s+(?:un\s+|una\s+|i\s+|le\s+|gli\s+|il\s+|quel\s+|quell\s+|quella\s+|quei\s+|questo\s+)?(?:programm\w*|app|applicazion\w*|gioc\w*)"
                  r"(?!.*\b(?:avvio|accensione|automatic\w*|esecuzione))",
     "Impostazioni › App › App installate › i tre puntini accanto al programma › «Disinstalla».",
     {"settings": "ms-settings:appsfeatures"}),
    ("task_manager", r"gestione\s+attivita|task\s+manager",
     "Ctrl+Maiusc+Esc apre Gestione attività. Da lì vedi cosa pesa e puoi chiudere un programma bloccato.", {"do": "apri il task manager"}),
    ("close_frozen", r"chiudere\s+un\s+programma\s+(?:bloccato|che\s+non\s+risponde)|programma\s+che\s+non\s+risponde|forzare\s+la\s+chiusura",
     "Alt+F4 sulla finestra; se non va, Ctrl+Maiusc+Esc › clic sul programma › «Termina attività». Oppure dimmi «chiudi» e il nome.", None),
    ("lock", r"blocc\w*\s+(?:lo\s+)?schermo|blocc\w*\s+il\s+(?:pc|computer)",
     "Win+L blocca il PC subito (per tornare serve la password o il PIN). Oppure dimmi «blocca il PC».", {"do": "blocca il pc"}),
    ("change_password", r"cambi\w*\s+(?:la\s+)?password|cambi\w*\s+(?:il\s+)?pin|password\s+del\s+(?:pc|computer)",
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
    ("shutdown", r"spegn\w*\s+(?:il\s+|lo\s+)?(?:pc|computer|portatile)",
     "Premi il tasto Start (la finestrella in basso a sinistra o al centro), poi l'icona di accensione ⏻ › «Arresta il "
     "sistema». Aspetta che lo schermo diventi nero prima di chiudere il coperchio.", None),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("lock", r"\b(?:blocca|bloccami)\s+(?:il\s+|lo\s+)?(?:pc|computer|schermo|portatile)\b|\bblocco\s+schermo\b"),
    ("shutdown_cancel", r"\b(?:annulla|ferma|stoppa|togli|cancella)\b.*\b(?:spegnimento|riavvio|spegnere)\b"),
    ("shutdown", r"\b(?:spegni|spegnimi|chiudi|arresta)\s+(?:il\s+)?(?:pc|computer|portatile)\b|\bspegni\s+(?:pure\s+)?tutto\b|\barresta\s+il\s+sistema\b|"
                 r"\bchiudi\s+tutto\s+e\s+spegni\b|"
                 r"^(?:ho\s+finito\s+)?spegni(?:lo)?(?:\s+pure)?(?:\s+ho\s+finito)?(?:\s+(?:tra|fra)\s+(?:\w+\s+){0,4}(?:minut\w+|or[ae]))?$"),  # «spegni pure» alone: the PC, asked with the button
    ("restart", r"\b(?:riavvia|riavviami|fai\s+ripartire|resetta)\s+(?:il\s+)?(?:pc|computer|portatile)\b|^riavvia(?:lo)?(?:\s+pure)?$"),
    ("sleep", r"\b(?:metti|mandami|manda)\s+(?:il\s+)?(?:pc|computer|portatile)?\s*(?:in\s+)?(?:sospensione|standby|stand\s+by)\b|"
              # «a dormire» only with the PC named, or alone: «metti a dormire il bambino» is not the PC
              r"\b(?:metti|manda)\s+(?:il\s+)?(?:pc|computer|portatile)\s+(?:a\s+(?:dormire|nanna|riposo|riposare)|in\s+riposo)\b|"
              r"\b(?:metti|manda)\s+a\s+dormire(?:\s+(?:il\s+)?(?:pc|computer|portatile))?$|"
              r"\bsospendi\s+(?:il\s+)?(?:pc|computer)\b|\b(?:metti|manda)\s+in\s+pausa\s+(?:il\s+)?(?:pc|computer|portatile)\b"),
    ("empty_bin", r"\b(?:svuota|svuotami|pulisci|vuota)\s+(?:il\s+|la\s+cartella\s+(?:del\s+)?)?cestino\b"),
    # the system administrator's upkeep (maintenance.py): orders only, the problems behind them are PROBLEMS
    ("repair_system", r"\b(?:ripar\w*|controll\w*|verific\w*|sistem\w*|aggiust\w*)\s+(?:i\s+)?file\s+(?:di\s+)?(?:sistema|windows)\b|"
                      r"\bripar\w*\s+(?:il\s+)?(?:sistema(?:\s+operativo)?|windows)$|\b(?:sfc|scannow|dism)\b"),
    ("restore_point", r"\b(?:crea\w*|fa\w*|fammi|metti)\s+(?:un\s+|il\s+)?(?:nuovo\s+)?punto\s+di\s+ripristino\b"),
    ("memory_test", r"\btest\w*\s+(?:della\s+|la\s+)?(?:memoria|ram)\b|\b(?:controll\w*|verific\w*|prova)\s+(?:la\s+)?ram\b|"
                    r"\bdiagnostica\s+(?:della\s+)?memoria\b|\bmdsched\b"),
    ("disk_health", r"\b(?:salute|stato|smart)\s+(?:e\s+|sono\s+)?(?:del\s+|dei\s+|dell\s+|il\s+|i\s+|l\s+)?(?:disco|dischi|ssd|hard\s+disk)\b|"
                    r"\b(?:controll\w*|verific\w*)\s+(?:se\s+)?(?:il\s+|i\s+|l\s+)?(?:disco|dischi|ssd|hard\s+disk)\s+(?:sta|e|si\s+sta)\b|"
                    r"\bho\s+(?:un\s+)?(?:ssd|hdd|disco\s+ssd)\b"),
    ("crash_report", r"\b(?:schermate|errori)\s+blu\b|\b(?:mostr\w*|fammi\s+vedere|controll\w*|guard\w*)\s+(?:gli\s+|le\s+)?"
                     r"(?:spegnimenti|riavvi|crash|blocchi)\b"),
    ("hibernation_off", r"\b(?:disattiv\w*|togli\w*|spegni\w*|disabilit\w*|elimin\w*)\s+(?:l\s+)?ibernazione\b"),
    ("hibernation_on", r"\b(?:attiv\w*|riattiv\w*|accendi\w*|abilit\w*|rimetti)\s+(?:l\s+)?ibernazione\b"),
    ("update_apps", r"\baggiorn\w*\s+(?:tutti\s+|tutte\s+)?(?:i\s+|le\s+)?(?:miei\s+|mie\s+)?(?:programmi|app|applicazioni|software)\b|"
                    r"\bwinget\s+upgrade\b"),
    ("store_reset", r"\b(?:resett\w*|ripar\w*|reimpost\w*|sblocc\w*)\s+(?:il\s+|lo\s+)?(?:microsoft\s+)?store\b|\bwsreset\b"),
    ("pc_info", r"\b(?:che|quale|quanta|quanto|quali)\b.*\b(?:ram|memoria|processore|cpu|scheda\s+video|windows|sistema\s+operativo|"
                r"versione\s+di\s+windows|modello\s+del\s+pc)\b.*\b(?:ho|ha|c\s+e|monta|il\s+(?:mio\s+)?pc)\b|"
                r"\b(?:che|quale)\s+(?:pc|computer|portatile)\s+ho\b|\bcaratteristiche\s+del\s+(?:mio\s+)?(?:pc|computer)\b"),
]


# ---- rules (their order is in router.RULES) ----------------------------------

def rule_close_program(raw, n, said, original):
    m = re.match(r"(?:mingo,?\s+)?(?:chiudi|chiudimi|termina|ferma|killa)\s+(?:il programma |l'app |il processo )?(.+)", raw, re.I)
    if m and not re.search(r"\b(finestra|file|documento)\b", n):
        name = re.sub(r"^(?:il|lo|la|l['’]|i|gli|le)\s*", "", m.group(1).strip(" .!?"), flags=re.I)
        return Intent("close_program", {"name": re.sub(r"\s+(?:per favore|grazie)$", "", name, flags=re.I)})


def rule_performance(raw, n, said, original):
    if re.search(r"\b(lent[oaie]\b|lentissim|rallent|velocizz|prestazion|performance|bloccat|scatta|processi\b|ram\b|ventola|si blocca)", n) \
            or re.search(r"\b(?:pc|computer|portatile|notebook)\b.*\bva\s+(?:troppo\s+|molto\s+|cosi\s+)?piano\b", n):
        return Intent("performance")


# ---- the actions (found by pcdo.match, done here: Assistant.do_pc_do asks for act_<action>). What cannot be
# undone is only proposed, with a button to confirm (power, empty_bin_now).

def act_pc_info(core) -> dict:
    i = pcdo.pc_info()
    return reply(f"{i['windows']}, processore {i['cpu']} ({i['cores']} core), {i['ram_gb']} GB di RAM.")


def act_lock(core) -> dict:
    threading.Timer(1.0, pcdo.lock).start()  # the answer first, then the lock screen
    return reply("Blocco il PC.", kind="ok")


def _when(minutes) -> str:
    if not minutes:
        return "adesso"
    if minutes % 60 == 0:
        hours = minutes // 60
        return "tra un'ora" if hours == 1 else f"tra {hours} ore"
    return f"tra {minutes} minuti"


def act_shutdown(core, minutes=None) -> dict:
    when = _when(minutes)
    return reply(f"Spengo il PC {when}? Salva prima il lavoro aperto.",
                 {"type": "buttons", "buttons": [btn(f"Spegni {when}", "power", {"what": "shutdown", "minutes": minutes or 0},
                                                     style="danger")]}, kind="warn")


def act_restart(core, minutes=None) -> dict:
    when = _when(minutes)
    return reply(f"Riavvio il PC {when}? Salva prima il lavoro aperto.",
                 {"type": "buttons", "buttons": [btn(f"Riavvia {when}", "power", {"what": "restart", "minutes": minutes or 0},
                                                     style="danger")]}, kind="warn")


def act_shutdown_cancel(core) -> dict:
    if pcdo.power("cancel", None):
        return reply("Spegnimento annullato.", kind="ok")
    return reply("Va bene, non spengo niente.", kind="ok")  # also «non spegnere il computer che sto scrivendo»


def act_sleep(core, minutes=None) -> dict:
    return reply("Metto il PC in sospensione?",
                 {"type": "buttons", "buttons": [btn("Sospendi", "power", {"what": "sleep"}, style="primary")]})


def act_power(core, what: str, minutes: int = 0) -> dict:
    if what == "sleep":
        threading.Timer(1.0, pcdo.sleep_now).start()
        return reply("Vado in sospensione.", kind="ok")
    if pcdo.power(what, minutes):
        verb = "Spengo" if what == "shutdown" else "Riavvio"
        extra = " Se cambi idea dimmi «annulla lo spegnimento»." if minutes else ""
        return reply(f"{verb} il PC {_when(minutes)}.{extra}", kind="ok")
    return reply("Windows non me lo ha lasciato fare.", kind="warn")


def act_empty_bin(core) -> dict:
    return reply("Svuoto il Cestino? I file dentro spariranno per sempre.",
                 {"type": "buttons", "buttons": [btn("Svuota il Cestino", "empty_bin_now", style="danger")]}, kind="warn")


def act_empty_bin_now(core) -> dict:
    # the button of act_empty_bin: act_empty_bin itself is the action «svuota il cestino», which only asks
    if pcdo.empty_bin():
        return reply("Cestino svuotato.", kind="ok")
    return reply("Non sono riuscito a svuotarlo.", kind="warn")


# ---- «il PC è lento», «chiudi Spotify» ---------------------------------------------------------------

def do_performance(core) -> dict:
    perf = system.performance_report()
    procs = system.heavy_processes()
    level = lambda v, hi, mid: "alta" if v >= hi else "media" if v >= mid else "ok"
    blocks = [
        {"type": "stats", "items": [
            {"label": "Memoria (RAM)", "value": f"{perf['ram_percent']}% usata", "level": level(perf["ram_percent"], 85, 70)},
            {"label": "Processore", "value": f"{perf['cpu_percent']}%", "level": level(perf["cpu_percent"], 85, 60)},
            {"label": "Disco libero", "value": perf["disk_free"], "level": "alta" if perf["disk_free_percent"] < 10 else "ok"},
            {"label": "Acceso da", "value": f"{perf['uptime_days']:.0f} giorni", "level": "media" if perf["uptime_days"] > 7 else "ok"},
        ]},
        {"type": "tips", "items": perf["tips"]},
        {"type": "list", "title": "Programmi che pesano di più adesso", "items": [
            {"title": p["label"] + (f" ({p['count']} finestre/processi)" if p["count"] > 1 else ""),
             "subtitle": f"Memoria {p['ram']} · Processore {p['cpu']}%",
             "buttons": [btn("Chiudi", "close_program", {"name": p["name"]}, style="danger",
                             confirm=f"Chiudo {p['label']}? Se hai lavoro non salvato, salvalo prima.")]}
            for p in procs]},
    ]
    tools = [btn("Programmi all'avvio", "open_tool", {"tool": "startup"}), btn("Gestione attività", "open_tool", {"tool": "taskmgr"})]
    blocks.append({"type": "buttons", "buttons": tools})
    return reply("Ho dato un'occhiata al PC:", *blocks)


def do_close_program(core, name: str) -> dict:
    # «Chiudi Spotify»: closed at once, as its X would (the program itself asks to save what is not saved)
    match = system.find_program(name)
    if not match:
        return reply(f"Non trovo nessun programma aperto che si chiama «{name}».", kind="warn")
    if match.get("similar"):  # never closed on a guess
        return reply(f"Non trovo «{name}» aperto. Intendevi {match['label']}?", {"type": "buttons", "buttons": [
            btn(f"Chiudi {match['label']}", "close_shown", {"name": match["name"]}, style="primary")]})
    return _close(match)


def act_close_shown(core, name: str) -> dict:
    match = system.find_program(name)
    return _close(match) if match else reply("Il programma era già chiuso.")


def _close(match: dict) -> dict:
    try:
        how = system.close_gracefully(match["name"])
    except PermissionError as exc:
        return reply(str(exc), kind="warn")
    label = match["label"]
    force = {"type": "buttons", "buttons": [btn(f"Chiudi {label} di forza", "close_program", {"name": match["name"]},
                                                style="danger", confirm="Quello che non è salvato va perso. Procedo?")]}
    if how == "closed":
        return reply(f"Ho chiuso {label}.", kind="ok")
    if how == "asking":
        return reply(f"{label} ti sta chiedendo qualcosa prima di chiudersi (forse di salvare): rispondi lì.", force)
    return reply(f"{label} non si chiude da solo: lavora senza finestre.", force, kind="warn")


def act_close_program(core, name: str) -> dict:
    closed, stubborn = system.close_program(name)
    if not closed:
        return reply("Il programma era già chiuso.")
    if stubborn:
        return reply("Il programma non voleva chiudersi, l'ho fermato con decisione.", kind="warn")
    return reply("Programma chiuso.", kind="ok")


# ---- jobs (JOBS; run by the core's engines/background.py) ------------------------------------------------

HOUR = 3600


def job_health_watch(core) -> None:
    report = system.performance_report(include_temp=False)
    if report["disk_free_percent"] < 10 and not core.throttled("disk", 24 * HOUR):
        text = f"Il disco è quasi pieno: restano {report['disk_free']}. Posso aiutarti a fare spazio."
        core.news.add("disk", text, [{"label": "Libera spazio", "action": "chat", "args": {"text": "libera spazio"}, "style": "primary"}], key="disk")
        core.notify("Disco quasi pieno", text)
    state = core.state.setdefault(NAME, {})
    state["ram_high"] = state.get("ram_high", 0) + 1 if report["ram_percent"] >= 90 else 0
    if state["ram_high"] >= 2 and not core.throttled("ram", 2 * HOUR):
        top = system.heavy_processes(limit=1)
        who = f" {top[0]['label']} usa {top[0]['ram']}." if top else ""
        text = f"Il PC è in affanno: la memoria è piena al {report['ram_percent']}%.{who}"
        core.news.add("gauge", text, [{"label": "Vedi cosa pesa", "action": "chat", "args": {"text": "il pc è lento"}, "style": "primary"}], key="ram")
        core.notify("PC in affanno", text + " Apri Mingo per vedere cosa chiudere.")

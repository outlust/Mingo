"""Internet: il Wi-Fi, la rete, il router e i problemi del browser. Leggi README.md."""
from mingo.understanding.problems import _BROKEN

from . import windows

NAME = "internet"
TITLE = "Internet"
EXAMPLES = ["non mi va internet", "il wifi non si collega", "la pagina web è diventata gigante",
            "chrome non compila più le password salvate", "spegni il wifi"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes are the ones of
# fixit._RULES and pcguide.GUIDES, moved as they were.
PROBLEMS = [
    {"id": "internet", "group": "Wi-Fi e rete",
     "about": r"\b(?:internet|wifi|wi\s+fi|wi\s+fy|wireless|wlan|rete|connessione|connessioni|online|router|"
              r"modem|hotspot|ethernet|cavo\s+di\s+rete|navigare|navigo|sito|siti|pagina|pagine|youtube|google|fibra|adsl|"
              r"linea|wi)\b|non\s+(?:mi\s+)?(?:connette|collega|naviga)|sono\s+offline|senza\s+connessione|"
              r"\b(?:mi|si|ti)\s+connett\w*|\bconnetter\w*|\bconnesso\b|\bsi\s+collega\b|\b(?:pc|computer|portatile)\s+e\s+offline|"
              r"\bcampo\b|modalita\s+aereo|mappamondo",
     "broken": _BROKEN + r"|lent\w*|cade|caduta|caduto|salta\w*|scarso|debol\w*|pers[oa]\b|non\s+carica\w*|"
               r"non\s+ho\s+(?:piu\s+)?(?:internet|connessione|rete|campo)|spent\w*|spegn\w*|grigi\w*|croce|"
               r"\bno\b|offline|aereo|mappamondo|non\s+(?:mi\s+)?(?:riesco\s+a\s+)?conn\w*|a\s+scatti|aggancia\w*|"
               r"(?:funziona|va)\s+(?:sul|col|con\s+il)\s+(?:telefono|cellulare)\s+ma\s+non",
     "examples": ["mi si è staccato internet e non torna più", "il pc dice connesso ma senza internet",
                  "netflix non carica, il wifi è collegato"],
     "fix": windows.fix_internet},
    {"id": "browser_zoom", "group": "Browser",
     "about": r"\b(?:sito|siti|browser|chrome|edge|firefox|scheda|youtube|gmail|esplora\s+file|"
              r"pagin[ae]\s+(?:web|internet|del\s+sito|dei\s+siti|di\s+\w+))\b",
     "broken": r"gigant\w*|enorm\w*|minuscol\w*|ingrandit\w*|rimpicciolit\w*|troppo\s+(?:grand|piccol)\w*|zoom\w*|"
               r"piccolissim\w*|tutto\s+grande|tutto\s+piccolo",
     "examples": ["la pagina web è diventata gigante", "il sito è tutto piccolo", "chrome è ingrandito"],
     "guide": "È lo zoom della pagina: premi Ctrl+0 (zero) e torna al 100%. Succede girando la rotellina del mouse tenendo "
              "premuto Ctrl. Se è tutto il PC a essere grande o piccolo, dimmi «lo schermo è sgranato».",
     "first": True},
    {"id": "browser_cache", "group": "Browser",
     "about": r"\b(?:sito|siti|pagina|pagine|browser|chrome|edge|firefox)\b",
     "broken": r"vecchi\w*|non\s+si\s+aggiorn\w*|senza\s+(?:immagini|grafica|stile|colori)|formattat\w*\s+male|"
               r"solo\s+(?:il\s+)?testo|grafica\s+sballata|non\s+carica\s+(?:le\s+)?immagini|si\s+vede\s+male|"
               r"in\s+bianco\s+e\s+nero|tutto\s+storto",
     "examples": ["il sito mostra la pagina vecchia", "la pagina si vede male", "il sito è senza immagini"],
     "guide": "Premi Ctrl+F5 nella pagina: la ricarica da capo, senza la copia vecchia. Se non basta, disattiva per un "
              "momento il blocco pubblicità (AdBlock, uBlock) o cancella «Immagini e file nella cache» nelle impostazioni "
              "del browser.",
     "first": True},
    {"id": "browser_only", "group": "Browser",
     "about": r"\b(?:chrome|edge|firefox|browser|opera)\b",
     "broken": r"\bsolo\s+(?:su|con|in)\s+(?:chrome|edge|firefox|opera|un\s+browser)|"
               r"(?:va|funziona)\s+(?:su|con|in)\s+\w+\s+(?:ma|e)\s+non\s+(?:su|con|in)|altri\s+programmi\s+(?:vanno|funzionano)|"
               r"non\s+(?:va|funziona)\s+ma\s+(?:su|con|in)\s+\w+\s+(?:si|va|funziona)|"
               r"tutto\s+il\s+resto\s+(?:va|funziona)",
     "examples": ["internet va su edge ma non su chrome", "il problema è solo su firefox",
                  "chrome non va ma tutto il resto funziona"],
     "guide": "Se internet va negli altri programmi ma non in quel browser: disattiva un momento la VPN o le estensioni "
              "(soprattutto proxy e blocco pubblicità), poi cancella cookie e dati dei siti che non si aprono.",
     "first": True},
    # answered by the time check (in the pc package): certificates depend on the PC's date
    {"id": "cert_error", "group": "Browser",
     "about": r"\bconnessione\s+non\s+(?:e\s+)?privata\b|\berr\s+cert\w*|\bnet\s+err\s+cert\w*|"
              r"\b(?:errore|errori)\s+(?:di\s+|del\s+)?certificat\w*|"
              r"\bcertificat\w*\s+(?:di\s+sicurezza|non\s+valid\w*|scadut\w*|ssl|del\s+sito|dei\s+siti)",
     "broken": None,
     "examples": ["i siti danno errore connessione non privata", "chrome dice net err cert date invalid",
                  "il certificato del sito è scaduto"],
     "guide": "", "same_as": "time", "first": True},
    # answered by the internet check (it empties the DNS memory)
    {"id": "dns_error", "group": "Wi-Fi e rete",
     "about": r"\berr\s+name\s+not\s+resolved\b|\berr\s+connection\s+(?:reset|refused|timed\s+out|closed)\b|"
              r"\bdns\s+probe\w*|\bdns\b.*\b(?:errore|non)\b",
     "broken": None,
     "examples": ["chrome dice err name not resolved", "esce dns probe finished nxdomain", "errore err connection reset"],
     "guide": "", "same_as": "internet", "first": True},
    {"id": "browser_popups", "group": "Browser",
     "about": r"\b(?:pop\s*up|popup|notifiche|notifica|avvisi|finestrelle|messaggi)\b",
     "broken": r"virus|infett\w*|pubblicit\w*|fastidios\w*|di\s+continuo|continuamente|ogni\s+(?:secondo|minuto)|truff\w*|"
               r"strani|strane",
     "examples": ["mi escono notifiche di virus", "compaiono popup di pubblicità di continuo",
                  "arrivano messaggi strani sul pc"],
     "guide": "Non è un virus: un sito ha avuto il permesso di mandarti notifiche. Nel browser: Impostazioni › Privacy e "
              "sicurezza › Impostazioni sito › Notifiche, e rimuovi i siti che non conosci. Non cliccare quegli avvisi e "
              "non chiamare i numeri che mostrano.",
     "first": True},
    {"id": "browser_passwords", "group": "Browser",
     "about": r"\b(?:password|credenziali|accessi)\b",
     "broken": r"compil\w*|autocompil\w*|non\s+(?:mi\s+|me\s+le\s+|le\s+)?(?:ricorda|salva|mette|inserisce|propone)\w*|"
               r"non\s+ci\s+sono\s+piu|salvate\s+non",
     "examples": ["chrome non compila più le password salvate", "il browser non ricorda le password",
                  "le password salvate non ci sono più"],
     "guide": "Nel browser: Impostazioni › Password (o Compilazione automatica): controlla che «Chiedi di salvare le "
              "password» sia attivo e di essere ancora collegato al tuo account. Succede dopo aver cancellato i dati di "
              "navigazione.",
     "first": False},
]


# «accendi il Wi-Fi», «spegni il Wi-Fi»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>)
def act_wifi_on(core) -> dict:
    return windows.wifi_on(core)


def act_wifi_off(core) -> dict:
    return windows.wifi_off(core)

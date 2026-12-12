"""Internet: il Wi-Fi, la rete, il router e i problemi del browser. Leggi README.md."""
from mingo.core.answer import btn, reply
from mingo.tools import fixit, pcdo
from mingo.understanding.problems import BROKEN

from . import windows

NAME = "internet"
TITLE = "Internet"
EXAMPLES = ["non mi va internet", "il wifi non si collega", "la pagina web è diventata gigante",
            "chrome non compila più le password salvate", "spegni il wifi"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes moved
# as they were from the old fixit and pcguide.
PROBLEMS = [
    {"id": "internet", "group": "Wi-Fi e rete",
     "about": r"\b(?:internet|wifi|wi\s+fi|wi\s+fy|wireless|wlan|rete|connessione|connessioni|online|router|"
              r"modem|hotspot|ethernet|cavo\s+di\s+rete|navigare|navigo|sito|siti|pagina|pagine|youtube|google|fibra|adsl|"
              r"linea|wi)\b|non\s+(?:mi\s+)?(?:connette|collega|naviga)|sono\s+offline|senza\s+connessione|"
              r"\b(?:mi|si|ti)\s+connett\w*|\bconnetter\w*|\bconnesso\b|\bsi\s+collega\b|\b(?:pc|computer|portatile)\s+e\s+offline|"
              r"\bcampo\b|modalita\s+aereo|mappamondo",
     "broken": BROKEN + r"|luc\w*\s+ross\w*|lampegg\w*|lent\w*|va\s+(?:troppo\s+|molto\s+)?piano|singhiozz\w*|a\s+tratti|cade|caduta|caduto|salta\w*|scarso|debol\w*|pers[oa]\b|non\s+carica\w*|"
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
               r"(?:va|funziona)\s+(?:su|con|in)\s+\w+\s+(?:ma|e)\s+(?:su|con|in)\s+\w+\s+no\b|"
               r"non\s+(?:va|funziona)\s+ma\s+(?:su|con|in)\s+\w+\s+(?:si|va|funziona)|"
               r"tutto\s+il\s+resto\s+(?:va|funziona)|"
               # two browsers named, one goes and the other «no»: «su firefox internet funziona ma su chrome no»
               r"\b(?:chrome|edge|firefox|opera|safari|brave)\b.*\bma\b.*\b(?:chrome|edge|firefox|opera|safari|brave)\b.*\bno\b",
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
     "same_as": "time", "first": True},
    # answered by the internet check (it empties the DNS memory)
    {"id": "dns_error", "group": "Wi-Fi e rete",
     "about": r"\berr\s+name\s+not\s+resolved\b|\berr\s+connection\s+(?:reset|refused|timed\s+out|closed)\b|"
              r"\bdns\s+probe\w*|\bdns\b.*\b(?:errore|non)\b",
     "broken": None,
     "examples": ["chrome dice err name not resolved", "esce dns probe finished nxdomain", "errore err connection reset"],
     "same_as": "internet", "first": True},
    {"id": "attachment_open", "group": "Posta",
     "about": r"\ballegat\w*",
     "broken": r"non\s+(?:si\s+)?(?:riesco\s+ad?\s+)?apr\w*|non\s+(?:me\s+)?lo\s+apre|non\s+si\s+vede",
     "examples": ["mi è arrivato un allegato nella posta ma non si apre", "non riesco ad aprire l'allegato",
                  "l'allegato della mail non si apre"],
     "guide": "Prima scaricalo (la freccia o «Scarica»), poi aprilo dalla cartella Download. Se è un PDF serve un "
              "lettore PDF (va bene anche Edge). Se il nome finisce con .exe, .zip, .js o .scr non aprirlo: può essere "
              "un virus. Chiedi a chi te l'ha mandato.",
     "button": ("Apri Download", "chat", None, {"text": "apri i download"}),
     "first": False},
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
     "broken": r"compil\w*|autocompil\w*|non\s+(?:mi\s+|me\s+le\s+|le\s+|si\s+)?(?:piu\s+)?(?:ricorda|salva|mette|inserisce|propone)\w*|"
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
    # only asks: «disattiva il wifi del telefono» or «il wifi no» also land here
    return reply("Spengo il Wi-Fi del PC? Internet si stacca finché non lo riaccendi.",
                 {"type": "buttons", "buttons": [btn("Spegni il Wi-Fi", "wifi_off_now", style="danger")]}, kind="warn")


def act_wifi_off_now(core) -> dict:
    return windows.wifi_off(core)


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
WHATSAPP = r"(?:whatsapp|whats\s+app|uozzap|wazzap|watsapp|uatsap|uozap)"

HOWTO = [
    ("whatsapp_photo", r"(?:mand\w*|invi\w*|spedi\w*)\s+.*\bfoto\b.*\b" + WHATSAPP + r"|" + WHATSAPP + r"\b.*\b(?:mand\w*|invi\w*)\s+.*\bfoto\b",
     "In WhatsApp sul computer apri la chat, premi la graffetta (o il +) › «Foto e video», scegli la foto e premi la "
     "freccia verde. Puoi anche trascinare la foto dentro la chat.", None),
    ("whatsapp", WHATSAPP + r"\b.*\b(?:computer|pc|portatile|inquadr\w*|quadrato|qr)\b|(?:mett\w*|install\w*|usa\w*)\s+" + WHATSAPP,
     "Apri web.whatsapp.com (oppure l'app WhatsApp dal Microsoft Store). Sul telefono apri WhatsApp › i tre puntini "
     "(o Impostazioni) › «Dispositivi collegati» › «Collega un dispositivo» e inquadra col telefono il quadrato che "
     "vedi sullo schermo. Fatto: i messaggi compaiono anche sul computer.", {"do": "apri web.whatsapp.com"}),
    ("wifi_on", r"\b(?:accend\w*|attiv\w*|riaccend\w*|riattiv\w*)\b.*\b(?:wifi|wi\s+fi|wireless)\b",
     "Clicca l'icona della rete in basso a destra (vicino all'orologio) e premi «Wi-Fi»; poi scegli la tua rete. "
     "Su alcuni portatili c'è anche un tasto con l'antenna (spesso Fn + F2, F5 o F12). Oppure dimmi «accendi il Wi-Fi».",
     {"do": "accendi il wifi"}),
    ("reopen_tab", r"(?:riapr\w*|recuper\w*|riavere)\s+(?:una\s+|la\s+)?scheda|scheda\s+chiusa|chiuso\s+(?:una\s+)?scheda",
     "Ctrl+Maiusc+T riapre l'ultima scheda chiusa (anche più volte).", None),
    ("connect_wifi", r"collegar\w*\s+(?:a\s+|al\s+)?(?:wi\s*fi|wifi|rete)|connett\w*\s+(?:a\s+|al\s+)?(?:wi\s*fi|wifi|rete)",
     "Clicca l'icona della rete vicino all'orologio, scegli il tuo Wi-Fi, «Connetti» e scrivi la password.",
     {"settings": "ms-settings:network-wifi"}),
    ("wifi_password", r"password\s+(?:del\s+)?(?:wi\s*fi|wifi)|chiave\s+(?:del\s+)?(?:wi\s*fi|wifi)",
     "Su Windows 11: Impostazioni › Rete e Internet › Wi-Fi › proprietà della tua rete › «Visualizza» accanto alla "
     "chiave di sicurezza Wi-Fi. È scritta anche sotto il router.", {"settings": "ms-settings:network-wifi"}),
    ("default_browser", r"browser\s+predefinit\w*|predefinit\w*.*(?:chrome|edge|firefox|brave|browser)",
     "Impostazioni › App › App predefinite › scegli il browser › «Imposta come predefinito».",
     {"settings": "ms-settings:defaultapps"}),
    ("browser_history", r"cronologia",
     "Nel browser Ctrl+H apre la cronologia; Ctrl+Maiusc+Canc la cancella (scegli il periodo).", None),
    ("incognito", r"incognito|navigazione\s+(?:anonima|privata|in\s+privato)|in\s+privato",
     "Ctrl+Maiusc+N in Chrome, Edge e Brave; Ctrl+Maiusc+P in Firefox.", None),
    ("bookmark", r"preferit\w*|segnalibr\w*|salvare\s+(?:un\s+)?sito",
     "Ctrl+D salva la pagina tra i preferiti; Ctrl+Maiusc+O li mostra tutti.", None),
    ("zoom_page", r"zoom\w*\s+(?:della\s+)?pagina|ingrandire\s+(?:la\s+)?pagina|pagina\s+(?:piu\s+)?grande|rimpicciolire\s+la\s+pagina",
     "Ctrl e + ingrandisce, Ctrl e − rimpicciolisce, Ctrl+0 torna normale.", None),
    ("clear_cache", r"cache|cookie|dati\s+di\s+navigazione",
     "Nel browser Ctrl+Maiusc+Canc › scegli «Dall'inizio» › spunta cookie e immagini nella cache › «Cancella».", None),
    ("attachment", r"allegat\w*|allegare|mandare\s+(?:un\s+)?file\s+(?:per|via)\s+(?:mail|email)",
     "Nella nuova email premi la graffetta (Allega) e scegli il file, oppure trascinalo dentro il messaggio.", None),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("wifi_off", r"^(?:il\s+)?(?:wifi|wi\s+fi)\s+(?:off|no)$|\b(?:spegni|spegnimi|disattiva|disabilita|togli|stacca)\s+(?:il\s+|l\s+|la\s+rete\s+|la\s+connessione\s+)?(?:wifi|wi\s+fi|wireless|internet)\b|"
                 r"\b(?:stacca|staccami)\s+la\s+(?:rete|connessione)\b"),
    ("wifi_on", r"^(?:il\s+)?(?:wifi|wi\s+fi)\s+(?:on|si|acceso)$|\b(?:accendi|accendimi|attiva|riaccendi|riattiva|abilita|rimetti)\s+(?:il\s+|l\s+|la\s+rete\s+|la\s+connessione\s+)?(?:wifi|wi\s+fi|wireless|internet)\b|"
                r"\b(?:collegati|connettiti|ricollegati|riconnettiti|collegami|connettimi|ricollegami)\s+(?:a\s+|al\s+|alla\s+)?"
                r"(?:wifi|wi\s+fi|rete|internet)\b"),
    ("ip_address", r"^(?:il\s+)?(?:mio\s+)?ip$|\b(?:indirizzo\s+ip|il\s+mio\s+ip|qual\s+e\s+(?:il\s+)?(?:mio\s+)?ip)\b"),
    ("network_reset", r"\b(?:resett\w*|reimpost\w*|azzer\w*|ripristin\w*)\s+(?:la\s+|le\s+|tutta\s+la\s+)?(?:rete|impostazioni\s+(?:di|della)\s+rete)\b|"
                      r"\breset\s+(?:della\s+|di\s+)?(?:rete|winsock|tcp\s*ip)\b|\bnetsh\s+winsock\b"),
]


# Rimettere a nuovo la rete di Windows (items 300, 317 of the list: risky, so it is only proposed, with a button)
NETWORK_RESET = "netsh winsock reset | Out-Null; $r.winsock = $LASTEXITCODE; netsh int ip reset | Out-Null; ipconfig /flushdns | Out-Null"


def act_network_reset(core) -> dict:
    return reply("Rimetto a nuovo la rete di Windows (Winsock e TCP/IP) e svuoto la memoria dei siti (DNS): serve quando "
                 "internet non va in nessun modo. Le reti Wi-Fi salvate restano; un indirizzo IP fisso, un proxy o una VPN "
                 "impostati a mano vanno rifatti, e alla fine bisogna riavviare il PC. Procedo?",
                 {"type": "buttons", "buttons": [btn("Sì, rimetti a nuovo la rete", "network_reset_now", style="danger")]},
                 kind="warn")


def act_network_reset_now(core) -> dict:
    got = fixit.elevated(NETWORK_RESET, timeout=180)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    if got.get("winsock") != 0:
        return reply("Windows non ha rimesso a nuovo la rete" + (f": {got['error']}" if got.get("error") else ".")
                     + " Prova da Impostazioni › Rete e Internet › Impostazioni di rete avanzate › Reimpostazione rete.", kind="warn")
    return reply("Fatto: la rete di Windows è come nuova. Riavvia il PC per finire, poi ricollegati al Wi-Fi se serve.",
                 {"type": "buttons", "buttons": [btn("Riavvia adesso", "power", {"what": "restart"}, style="primary",
                                                     confirm="Riavvio il PC adesso? Salva prima quello che stai facendo.")]},
                 kind="ok")


def act_ip_address(core) -> dict:
    # «qual è il mio ip»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>)
    ip = pcdo.local_ip()
    return reply(f"L'indirizzo del PC nella tua rete è {ip}." if ip else "Il PC non è collegato a nessuna rete.")

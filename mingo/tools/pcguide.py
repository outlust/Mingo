"""More everyday PC problems, from the list the team wrote of the problems they had and how they solved them
(«Problemi del PC e soluzioni»): what each one is said like, and the answer in a few plain steps. Where Mingo can
do the fix itself, the answer has a button for it (act_fix_offscreen, act_restart_explorer, …).

The rules read the request as fixit._plain writes it: lower case, no accents, apostrophes as spaces.
"""
import re

# (id, what it is about, how it is broken (None: the first part says it all), answer, extra, before)
# extra: {"settings": page} for a Windows page, {"do": (label, action, confirm)} for something Mingo does.
# before=True: checked before the older rules, which would take it for something else («la finestra è fuori dallo
# schermo» is not the resolution, «la barra delle applicazioni è bloccata» is not a program that froze).
GUIDES = [
    # the keyboard only: «il mouse wireless non va» is answered by the mouse check, the pairing by the Bluetooth one
    ("wireless_input", r"\btastiera\s+(?:wireless|senza\s+fili|bluetooth|bt)\b",
     r"^(?!.*\b(?:abbin|accoppi|colleg|connett)\w*).*(?:\bnon\s+\w+|mort\w*|spent\w*|impazzit\w*|rott\w*|niente|ko\b)",
     "Per un mouse o una tastiera senza fili: 1) controlla l'interruttore ON/OFF sotto; 2) cambia le pile (o mettilo "
     "in carica); 3) stacca e riattacca la chiavetta USB del ricevitore, meglio in un'altra porta. Se è Bluetooth, "
     "controlla che il Bluetooth del PC sia acceso.",
     {"do": ("Accendi il Bluetooth", "pc_do", None, {"action": "bluetooth_on"})}, True),
    ("offscreen_window", r"\b(?:finestr\w*|programma|programmi|app|applicazione|word|excel|chrome|edge|firefox|spotify|"
                         r"teams|team|outlook|zoom|discord|whatsapp|powerpoint|esplora\s+file)\b",
     r"(?<!escono\s)(?<!esce\s)fuori\s+(?:dallo|dal|dello)?\s*schermo|fuori\s+dal\s+monitor|non\s+(?:si\s+)?vede\s+la\s+finestra|"
     r"non\s+vedo\s+(?:la\s+)?finestr\w*|finestr\w*\s+(?:invisibil\w*|sparit\w*|che\s+non\s+si\s+vede)|"
     r"apert\w*\s+ma\s+non\s+(?:lo\s+|la\s+)?vedo|apert\w*\s+ma\s+(?:la\s+finestra\s+)?non\s+si\s+vede|nell\s+altro\s+schermo|"
     r"finestra\s+non\s+si\s+vede|(?:staccat\w*|scollegat\w*|tolto)\s+(?:il\s+)?(?:secondo\s+|altro\s+)?(?:monitor|schermo)\b"
     r".*\bnon\s+(?:si\s+)?(?:vede|vedo|trovo|compare)",
     "Succede quando si stacca un secondo monitor: la finestra resta dove c'era lui. La riporto io qui sotto. "
     "A mano: clicca il programma nella barra in basso, premi Alt+Spazio, poi M, e muovila con le frecce.",
     {"do": ("Riporta le finestre nello schermo", "fix_offscreen", None, {})}, True),
    ("taskbar", r"\bbarra\s+(?:delle\s+applicazioni|di\s+windows|in\s+basso|degli\s+strumenti\s+in\s+basso)\b|\btaskbar\b|"
                r"\bicone\s+(?:fantasma|vicino\s+all\s+orologio)\b|\borologio\b.*\bicone\b|\barea\s+di\s+notifica\b",
     r"bloccat\w*|congelat\w*|non\s+(?:risponde|funziona|va|si\s+apre|si\s+clicca)|fantasma|residu\w*|"
     r"non\s+spariscono|impallat\w*|freez\w*",
     "La barra delle applicazioni si sblocca riavviando Esplora risorse: lo faccio io qui sotto (le finestre di "
     "Esplora file aperte si chiudono, i programmi no). A mano: Ctrl+Maiusc+Esc › Esplora risorse › Riavvia.",
     {"do": ("Riavvia la barra", "restart_explorer", "Riavvio Esplora risorse: le cartelle aperte si chiudono.", {})},
     True),
    ("start_menu", r"\bstart\b|\bmenu\s+start\b|\bricerca\s+di\s+windows\b|\bbarra\s+di\s+ricerca\b|\bcerca\s+di\s+windows\b",
     r"non\s+(?:si\s+apre|risponde|funziona|va|trova\s+niente|esce|compare|succede\s+niente)|bloccat\w*|non\s+parte",
     "Il menu Start e la ricerca ripartono riavviando Esplora risorse: lo faccio io qui sotto. Se non basta, "
     "riavvia il PC.",
     {"do": ("Riavvia Start e ricerca", "restart_explorer", "Riavvio Esplora risorse: le cartelle aperte si chiudono.", {})},
     True),
    ("desktop_icons", r"\b(?:icone|icona|collegamenti|collegamento)\b.*\b(?:desktop|scrivania)\b|"
                      r"\b(?:desktop|scrivania)\b.*\b(?:icone|collegamenti)\b|\b(?:desktop|scrivania)\s+(?:e\s+)?(?:tutto\s+)?vuot\w*",
     r"sparit\w*|non\s+(?:si\s+)?ved\w*|vuot\w*|non\s+ci\s+sono|scompars\w*|non\s+(?:le\s+)?trovo",
     "Le icone del desktop si nascondono con un clic: tasto destro sul desktop › Visualizza › «Mostra icone del "
     "desktop». Le rimetto io qui sotto.",
     {"do": ("Mostra le icone", "show_desktop_icons", None, {})}, True),
    ("browser_zoom", r"\b(?:sito|siti|browser|chrome|edge|firefox|scheda|youtube|gmail|esplora\s+file|"
                     r"pagin[ae]\s+(?:web|internet|del\s+sito|dei\s+siti|di\s+\w+))\b",
     r"gigant\w*|enorm\w*|minuscol\w*|ingrandit\w*|rimpicciolit\w*|troppo\s+(?:grand|piccol)\w*|zoom\w*|"
     r"piccolissim\w*|tutto\s+grande|tutto\s+piccolo",
     "È lo zoom della pagina: premi Ctrl+0 (zero) e torna al 100%. Succede girando la rotellina del mouse tenendo "
     "premuto Ctrl. Se è tutto il PC a essere grande o piccolo, dimmi «lo schermo è sgranato».", None, True),
    ("browser_cache", r"\b(?:sito|siti|pagina|pagine|browser|chrome|edge|firefox)\b",
     r"vecchi\w*|non\s+si\s+aggiorn\w*|senza\s+(?:immagini|grafica|stile|colori)|formattat\w*\s+male|"
     r"solo\s+(?:il\s+)?testo|grafica\s+sballata|non\s+carica\s+(?:le\s+)?immagini|si\s+vede\s+male|"
     r"in\s+bianco\s+e\s+nero|tutto\s+storto",
     "Premi Ctrl+F5 nella pagina: la ricarica da capo, senza la copia vecchia. Se non basta, disattiva per un "
     "momento il blocco pubblicità (AdBlock, uBlock) o cancella «Immagini e file nella cache» nelle impostazioni "
     "del browser.", None, True),
    ("browser_only", r"\b(?:chrome|edge|firefox|browser|opera)\b",
     r"\bsolo\s+(?:su|con|in)\s+(?:chrome|edge|firefox|opera|un\s+browser)|"
     r"(?:va|funziona)\s+(?:su|con|in)\s+\w+\s+(?:ma|e)\s+non\s+(?:su|con|in)|altri\s+programmi\s+(?:vanno|funzionano)|"
     r"non\s+(?:va|funziona)\s+ma\s+(?:su|con|in)\s+\w+\s+(?:si|va|funziona)|"
     r"tutto\s+il\s+resto\s+(?:va|funziona)",
     "Se internet va negli altri programmi ma non in quel browser: disattiva un momento la VPN o le estensioni "
     "(soprattutto proxy e blocco pubblicità), poi cancella cookie e dati dei siti che non si aprono.", None, True),
    ("audio_balance", r"\b(?:audio|suono|cuffi\w*|auricolar\w*|casse|cassa|altoparlant\w*|musica)\b|\bsento\s+solo\b|"
                      r"\bsi\s+sente\s+solo\b",
     r"(?:da\s+)?un\s+(?:solo\s+)?lato|solo\s+(?:a\s+|da\s+)?(?:destra|sinistra)|una\s+(?:sola\s+)?(?:cuffia|cassa)|"
     r"un\s+(?:solo\s+)?(?:orecchio|auricolare|altoparlante)|sbilanciat\w*|bilanciament\w*",
     "L'audio da un lato solo è quasi sempre il bilanciamento destra/sinistra spostato: lo rimetto al centro io. "
     "Se resta, controlla che «Audio spaziale» (Impostazioni › Audio) sia spento.",
     {"do": ("Rimetti l'audio al centro", "fix_balance", None, {})}, True),
    ("usb_eject", r"\b(?:chiavetta|usb|pennetta|disco\s+esterno|hard\s+disk|scheda\s+sd)\b",
     r"espell\w*|rimuov\w*\s+in\s+sicurezza|rimozione\s+sicura|dispositivo\s+in\s+uso",
     "Windows non la espelle se qualcosa la sta usando: chiudi le finestre di Esplora file aperte sulla chiavetta e "
     "i file aperti da lì, aspetta che l'antivirus finisca, poi riprova. Se nessuna copia è in corso, staccarla "
     "una volta non fa danni, ma non farlo sempre.", None, True),
    ("long_path", r"\b(?:file|cartella|cartelle|percorso|nome)\b",
     r"percorso\s+(?:e\s+)?troppo\s+lung\w*|nome\s+(?:del\s+file\s+|della\s+cartella\s+)?(?:e\s+)?troppo\s+lung\w*|"
     r"troppo\s+lung\w*\s+per",
     "Windows ha un limite alla lunghezza dei percorsi. Sposta la cartella più esterna direttamente in C:\\ (così il "
     "percorso si accorcia), poi cancellala o rinominala da lì.", None, True),
    ("blank_window", r"\b(?:programma|app|applicazione|discord|spotify|teams|team|outlook|posta|finestra|whatsapp|steam)\b",
     r"tutt[oa]\s+bianc\w*|schermata\s+bianca|finestra\s+bianca|resta\s+bianc\w*|e\s+bianc[oa]\b|"
     r"bianc[oa]\s+e\s+vuot\w*|tutt[oa]\s+ner[oa]\b.*\bapr|si\s+apre\s+ma\s+(?:e\s+)?(?:bianc|ner|vuot)\w*",
     "Chiudi del tutto il programma (anche dall'icona vicino all'orologio, o da Ctrl+Maiusc+Esc › Termina attività) "
     "e riaprilo. Se resta bianco, nelle sue impostazioni spegni «Accelerazione hardware».", None, True),
    ("cert_error", r"\bconnessione\s+non\s+(?:e\s+)?privata\b|\berr\s+cert\w*|\bnet\s+err\s+cert\w*|"
                   r"\b(?:errore|errori)\s+(?:di\s+|del\s+)?certificat\w*|"
                   r"\bcertificat\w*\s+(?:di\s+sicurezza|non\s+valid\w*|scadut\w*|ssl|del\s+sito|dei\s+siti)",
     None, "", None, True),  # answered by the time check: certificates depend on the PC's date
    ("dns_error", r"\berr\s+name\s+not\s+resolved\b|\berr\s+connection\s+(?:reset|refused|timed\s+out|closed)\b|"
                  r"\bdns\s+probe\w*|\bdns\b.*\b(?:errore|non)\b",
     None, "", None, True),  # answered by the internet check (it empties the DNS memory)
    ("browser_popups", r"\b(?:pop\s*up|popup|notifiche|notifica|avvisi|finestrelle|messaggi)\b",
     r"virus|infett\w*|pubblicit\w*|fastidios\w*|di\s+continuo|continuamente|ogni\s+(?:secondo|minuto)|truff\w*|"
     r"strani|strane",
     "Non è un virus: un sito ha avuto il permesso di mandarti notifiche. Nel browser: Impostazioni › Privacy e "
     "sicurezza › Impostazioni sito › Notifiche, e rimuovi i siti che non conosci. Non cliccare quegli avvisi e "
     "non chiamare i numeri che mostrano.", None, True),
    ("graphics_glitch", r"\b(?:schermo|finestre|finestra|menu|grafica|immagine|monitor|display)\b",
     r"sfarfall\w*|lampegg\w*|\bscie\b|tremol\w*|glitch\w*|artefatt\w*|pezzi\s+neri|trasparent\w*|righe\s+colorate",
     "Di solito è il driver della scheda video: aggiorna Windows (e il programma della scheda video: NVIDIA, AMD o "
     "Intel), poi riavvia il PC.", {"settings": "update"}, True),
    ("black_screen", r"\b(?:schermo|monitor|display)\b",
     r"nessun\s+segnale|no\s+signal|non\s+(?:da|ha|c\s+e)\s+segnale|"
     r"(?:si\s+accende|acces\w*|ventol\w*|spi[ae]|luci)\b.*\b(?:ner[oa]|spent[oa]|non\s+si\s+vede\s+niente|buio)",
     "Se il PC è acceso ma lo schermo resta nero: 1) premi il tasto di accensione del monitor; 2) controlla il cavo "
     "di corrente; 3) stacca e riattacca il cavo video (HDMI o DisplayPort) da tutte e due le parti; 4) sul PC fisso "
     "con scheda video, il cavo va nella scheda video (in basso), non nell'uscita della scheda madre (in alto).",
     None, False),
    ("uninstall_blocked", r"\b(?:disinstall\w*|rimuover\w*\s+(?:un\s+|il\s+)?programma|togliere\s+(?:un\s+|il\s+)?programma|"
                          r"cancellare\s+(?:un\s+|il\s+)?programma)\b",
     r"non\s+(?:riesco|si\s+puo|mi\s+fa|me\s+lo\s+fa|va|parte)|errore|in\s+uso|bloccat\w*|non\s+si\s+disinstall\w*",
     "Se un programma non si disinstalla perché «in uso»: chiudilo del tutto, anche dall'icona vicino all'orologio "
     "o da Ctrl+Maiusc+Esc › Termina attività, poi riprova da Impostazioni › App. Se ancora no, riavvia il PC e "
     "disinstallalo appena acceso.", {"settings": "apps"}, False),
    ("browser_passwords", r"\b(?:password|credenziali|accessi)\b",
     r"compil\w*|autocompil\w*|non\s+(?:mi\s+|me\s+le\s+|le\s+)?(?:ricorda|salva|mette|inserisce|propone)\w*|"
     r"non\s+ci\s+sono\s+piu|salvate\s+non",
     "Nel browser: Impostazioni › Password (o Compilazione automatica): controlla che «Chiedi di salvare le "
     "password» sia attivo e di essere ancora collegato al tuo account. Succede dopo aver cancellato i dati di "
     "navigazione.", None, False),
    ("wrong_app", r"\b(?:si\s+apr\w*|apr\w*|parte|partono)\b",
     r"programma\s+sbagliat\w*|app\s+sbagliat\w*|con\s+(?:il\s+)?browser|nel\s+browser|con\s+(?:un\s+)?altro\s+programma|"
     r"con\s+(?:edge|chrome|firefox|paint|il\s+blocco\s+note)\b",
     "Tasto destro sul file › Apri con › Scegli un'altra app › scegli il programma e spunta «Usa sempre questa "
     "app». Per tutti i tipi di file insieme: Impostazioni › App › App predefinite.", {"settings": "default_apps"}, False),
    ("file_in_use", r"\b(?:file|cartella|documento|pdf)\b",
     r"in\s+uso|aperto\s+in\s+un\s+altro|azione\s+non\s+(?:completata|puo)|"
     r"non\s+(?:riesco\s+a|si\s+(?:puo|lascia|riesce\s+a))\s+(?:rinomin|spost|cancell|elimin)\w*",
     "Windows lo tiene «aperto»: chiudi l'anteprima in Esplora file (il riquadro a destra), chiudi il programma o "
     "la scheda del browser in cui l'avevi aperto, poi riprova. Se non basta, riavvio io Esplora risorse.",
     {"do": ("Riavvia Esplora risorse", "restart_explorer", "Riavvio Esplora risorse: le cartelle aperte si chiudono.", {})},
     False),
    ("overwrite_mode", r"\b(?:scrivo|scrivendo|scrive|lettere|testo|cursore|parole)\b",
     r"cancell\w*\s+(?:le\s+)?(?:lettere|parole)\s+(?:dopo|avanti|successiv\w*)|mangia\w*|sovrascri\w*|"
     r"si\s+mangia|sostitui\w*\s+(?:le\s+)?lettere|si\s+cancellano\s+(?:le\s+)?(?:lettere|parole)|"
     r"(?:lettere|parole)\s+(?:dopo\s+)?si\s+cancell\w*",
     "È la «sovrascrittura»: premi una volta il tasto Ins (su alcuni portatili Fn+Ins). Le lettere nuove torneranno "
     "a spingere avanti quelle dopo invece di cancellarle.", None, False),
    ("boot_slow", r"\b(?:pc|computer|portatile|windows|accension\w*|all\s+avvio)\b",
     r"(?:avvi|accend|accension|parte|partire)\w*\b.*\b(?:lent\w*|tanto|minuti|una\s+vita|un\s+sacco|un\s+eternita)|"
     r"ci\s+mette\s+(?:tanto|una\s+vita|minuti|un\s+sacco|un\s+eternita)\s+(?:ad?\s+)?(?:avviarsi|accendersi|partire)|"
     r"si\s+aprono\s+(?:tanti|troppi|un\s+sacco\s+di)\s+programmi",
     "All'accensione partono da soli tanti programmi. Apri «App di avvio» qui sotto (o Ctrl+Maiusc+Esc › App di "
     "avvio) e disattiva quelli che non ti servono subito: non si disinstallano, smettono solo di partire da soli.",
     {"settings": "startup"}, False),
    ("archive", r"\b(?:zip|rar|7z|archivio|archivi|file\s+compress\w*)\b",
     r"non\s+(?:riesco\s+ad?\s+)?apr\w*|non\s+si\s+apr\w*|danneggiat\w*|formato\s+sconosciuto|errore|non\s+va|"
     r"non\s+si\s+estra\w*",
     "Windows 11 aggiornato apre zip, rar e 7z da solo (tasto destro › Estrai tutto). Su Windows 10 serve un "
     "programma gratuito come 7-Zip. Se dà «archivio danneggiato», riscaricalo: il download si era interrotto.",
     None, False),
    ("recycle_bin", r"\bcestino\b",
     r"non\s+(?:si\s+)?(?:riesco\s+a\s+)?svuot\w*|non\s+si\s+svuota|errore|file\s+fantasma|non\s+trov\w*|"
     r"non\s+(?:si\s+)?cancell\w*|non\s+va",
     "Prova a dirmi «svuota il cestino». Se Windows dà ancora errore, il cestino è rovinato: apri il Prompt dei "
     "comandi come amministratore e scrivi  rd /s /q C:\\$Recycle.Bin  poi Invio (Windows lo ricrea pulito).",
     None, False),
    ("app_language", r"\b(?:word|excel|powerpoint|office|chrome|edge|programma|app|applicazione|teams|team|spotify|outlook)\b",
     r"in\s+(?:inglese|tedesco|francese|spagnolo|un\s+altra\s+lingua|lingua\s+straniera)|lingua\s+sbagliata|"
     r"non\s+(?:e\s+)?in\s+italiano",
     "Nelle impostazioni del programma cerca «Settings» o «Preferences» › «Language» e scegli Italiano. Se sono "
     "tanti programmi insieme, controlla la lingua di Windows.", {"settings": "language"}, False),
    ("login_password", r"\b(?:password|pin|accesso|login)\b.*\b(?:windows|pc|computer|blocco|accesso)\b|"
                       r"\b(?:windows|pc|computer)\b.*\b(?:password|pin)\b",
     r"non\s+(?:la\s+|lo\s+|mi\s+)?accett\w*|sbagliat\w*|errat\w*|non\s+(?:e\s+)?corrett\w*|non\s+entr\w*|"
     r"non\s+riesco\s+ad?\s+(?:entrare|accedere)",
     "Controlla che Bloc Maiusc e Bloc Num siano spenti (la password distingue maiuscole e minuscole), e prova "
     "l'accesso con il PIN o l'impronta. Con un account Microsoft, il PC deve essere collegato a internet la prima "
     "volta dopo un cambio di password.", None, False),
]
_COMPILED = [(gid, re.compile(subject), re.compile(symptom) if symptom else None, before)
             for gid, subject, symptom, _, _, before in GUIDES]
# problems that the older checks answer better: the certificate is the PC's date, the DNS error is internet
SAME_AS = {"cert_error": "time", "dns_error": "internet"}
IDS = [gid for gid, *_ in GUIDES if gid not in SAME_AS]


def match(n: str, before: bool) -> str | None:
    """The problem for a request written as fixit._plain writes it; before: the ones checked before the old rules."""
    for gid, subject, symptom, first in _COMPILED:
        if first == before and subject.search(n) and (symptom is None or symptom.search(n)):
            return SAME_AS.get(gid, gid)
    return None


def guide(gid: str) -> tuple[str, dict | None]:
    for g, _, _, answer, extra, _ in GUIDES:
        if g == gid:
            return answer, extra
    raise KeyError(gid)

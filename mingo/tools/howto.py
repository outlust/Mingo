"""«Come faccio uno screenshot?», «come zippo una cartella?», «come metto il numero di pagina su Word?»: the
everyday how-to questions about Windows, Office and the browser, answered with the right steps (written here,
checked, not made up by the AI). match() finds the question; each answer may offer to do it or open the page.
"""
import re
import unicodedata


def _plain(text: str) -> str:
    text = text.replace("@", " chiocciola ").replace("€", " euro ").replace("#", " cancelletto ")
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    text = re.sub(r"[’'`´]", " ", text)
    return re.sub(r"[^a-z0-9+%]+", " ", text).strip()


# (id, what the question is about, the answer, extra: {"settings": page} or {"do": request for Mingo})
GUIDE = [
    ("wifi_on", r"\b(?:accend\w*|attiv\w*|riaccend\w*|riattiv\w*)\b.*\b(?:wifi|wi\s+fi|wireless)\b",
     "Clicca l'icona della rete in basso a destra (vicino all'orologio) e premi «Wi-Fi»; poi scegli la tua rete. "
     "Su alcuni portatili c'è anche un tasto con l'antenna (spesso Fn + F2, F5 o F12). Oppure dimmi «accendi il Wi-Fi».",
     {"do": "accendi il wifi"}),
    ("screenshot", r"screenshot|screen\s*shot|screen\b|cattur\w*\s+(?:lo\s+|lo\s+|dello\s+|una\s+parte\s+dello\s+)?schermo|foto\s+(?:allo|dello)\s+schermo|schermata",
     "Win+Maiusc+S: scegli la parte di schermo, poi incollala dove vuoi (Ctrl+V). Win+Stamp salva tutto lo schermo "
     "in Immagini › Screenshot. Oppure dimmi «fammi uno screenshot».", {"do": "fammi uno screenshot"}),
    ("record_screen", r"registr\w*\s+(?:lo\s+)?schermo|video\s+dello\s+schermo|registrazione\s+(?:dello\s+)?schermo",
     "Apri lo Strumento di cattura, scegli la videocamera (Registra), seleziona la zona e premi Avvia. Con Win+Alt+R "
     "registri il gioco o il programma aperto (Xbox Game Bar).", {"do": "apri lo strumento di cattura"}),
    ("unzip", r"\bestra(?:rre|ggo|rlo|rla|rli|rle|i|e|endo)\b|scompatt\w*|decomprim\w*|apr\w*\s+(?:un\s+|il\s+|uno\s+)?(?:file\s+)?(?:zip|rar|7z)|unzip|\brar\b|\b7z\b",
     "Tasto destro sul file ZIP › «Estrai tutto» › «Estrai». I RAR e 7z si aprono allo stesso modo su Windows 11; "
     "su Windows 10 serve un programma come 7-Zip.", None),
    ("zip", r"\bzip\w*|comprim\w*|compress\w*|archivio\s+zip|file\s+zip|cartella\s+compressa|ridurre\s+(?:il\s+)?peso\s+di\s+una\s+cartella",
     "Tasto destro sulla cartella (o sui file) › «Comprimi in» › «File ZIP» (su Windows 10: «Invia a» › «Cartella "
     "compressa»). Per aprire uno ZIP: tasto destro › «Estrai tutto».", None),
    ("usb_copy", r"(?:copiare|mettere|salvare|spostare)\s+.*\b(?:chiavetta|pennetta|usb|disco\s+esterno)\b",
     "Apri Esplora file, seleziona i file, Ctrl+C, poi apri la chiavetta (sotto «Questo PC») e Ctrl+V. Prima di "
     "staccarla: icona USB vicino all'orologio › «Espelli».", None),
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
    ("install", r"install\w*\s+(?:un\s+|una\s+|le\s+|i\s+|gli\s+|dei\s+|delle\s+|nuov[ei]\s+)?(?:programm\w*|app|applicazion\w*|software|gioc\w*)|scaricare\s+(?:un\s+)?(?:programma|app)",
     "Il modo più sicuro è il Microsoft Store: cerca l'app e premi «Installa». Altrimenti scaricala solo dal sito "
     "ufficiale, apri il file da Download e segui «Avanti». Prima di aprirlo posso controllarlo io.",
     {"settings": "ms-windows-store:"}),
    ("uninstall", r"disinstall\w*|rimuov\w*\s+(?:un\s+)?(?:programma|app|applicazione|gioco)|eliminare\s+(?:un\s+)?(?:programma|app)|togliere\s+(?:un\s+)?programma|"
                  r"(?:cancellar\w*|eliminar\w*|toglier\w*|rimuover\w*)\s+(?:un\s+|una\s+|i\s+|le\s+|gli\s+)?(?:programm\w*|app|applicazion\w*|gioc\w*)"
                  r"(?!.*\b(?:avvio|accensione|automatic\w*|esecuzione))",
     "Impostazioni › App › App installate › i tre puntini accanto al programma › «Disinstalla».",
     {"settings": "ms-settings:appsfeatures"}),
    ("page_numbers", r"numer\w*\s+(?:di\s+|alle\s+|le\s+)?pagin\w*|numerare\s+le\s+pagine",
     "In Word: Inserisci › «Numero di pagina» e scegli dove (in basso al centro è il classico). Per non numerare la "
     "prima pagina: doppio clic sul piè di pagina › «Diversa per la prima pagina».", None),
    ("toc", r"sommario|indice\s+(?:automatico|in\s+word|del\s+documento)|indice\s+nella\s+tesi|indice\s+della\s+tesi",
     "In Word: dai ai titoli lo stile «Titolo 1» (e «Titolo 2» ai sottotitoli), poi Riferimenti › «Sommario». Quando "
     "cambi il testo: clic sul sommario › «Aggiorna sommario».", None),
    ("save_pdf", r"(?:salv\w*|trasform\w*|convert\w*|esport\w*|fare)\s+.*\bpdf\b|\bin\s+pdf\b|\bpdf\s+da\s+word",
     "Da Word (o Excel, PowerPoint): File › «Salva con nome» › come tipo scegli «PDF». Da qualsiasi programma: Ctrl+P "
     "› stampante «Microsoft Print to PDF».", None),
    ("excel_sum", r"(?:somm\w*|totale|sommare).*(?:excel|colonna|celle|foglio)|excel.*(?:somm\w*|totale)",
     "In Excel: clicca sotto i numeri e premi Alt+= (somma automatica), poi Invio. Oppure scrivi =SOMMA(A1:A10).", None),
    ("excel_percent", r"percentual\w*.*excel|excel.*percentual\w*",
     "In Excel: =A1/B1 dà la parte sul totale; poi Home › «%» per vederla in percentuale. Per aggiungere il 22%: =A1*1,22.", None),
    ("excel_freeze", r"blocc\w*\s+(?:la\s+)?(?:prima\s+)?riga|blocc\w*\s+(?:le\s+)?colonn\w*|blocca\s+riquadri|riga\s+fissa|"
                     r"intestazione\s+ferma|ferm\w*\s+(?:l\s+)?intestazione",
     "In Excel: Visualizza › «Blocca riquadri» › «Blocca riga superiore» (o «Blocca prima colonna»).", None),
    ("print", r"stampar\w*|stampa\s+(?:un|il|la|questo)|come\s+stampo",
     "Ctrl+P nel programma aperto, scegli la stampante e premi «Stampa». Se la stampante non va, dimmi «la stampante non stampa».", None),
    ("rename", r"rinomin\w*|cambiare\s+(?:il\s+)?nome\s+(?:a\s+|di\s+)?(?:un\s+)?(?:file|cartella)|cambio\s+nome\s+a\s+un\s+file",
     "Clicca una volta sul file e premi F2, scrivi il nuovo nome e Invio.", None),
    ("reopen_tab", r"(?:riapr\w*|recuper\w*|riavere)\s+(?:una\s+|la\s+)?scheda|scheda\s+chiusa|chiuso\s+(?:una\s+)?scheda",
     "Ctrl+Maiusc+T riapre l'ultima scheda chiusa (anche più volte).", None),
    ("empty_bin", r"svuot\w*\s+(?:il\s+)?cestino",
     "Tasto destro sul Cestino (sul desktop) › «Svuota cestino». Oppure dimmi «svuota il cestino».", {"do": "svuota il cestino"}),
    ("recover_deleted", r"recuper\w*|ripristin\w*\s+(?:un\s+)?file|file\s+cancellat\w*|cancellato\s+(?:un\s+)?file|cestino",
     "Apri il Cestino sul desktop, tasto destro sul file › «Ripristina»: torna dov'era. Se l'ho spostato io, dimmi «annulla».", None),
    ("switch_windows", r"passare\s+(?:da\s+una\s+finestra|tra\s+(?:le\s+)?finestre)|cambiare\s+finestra|alt\s*\+?\s*tab|altra\s+finestra",
     "Alt+Tab per passare da una finestra all'altra (tieni Alt e premi Tab più volte). Win+Tab le mostra tutte.", None),
    ("split_screen", r"due\s+finestre\s+(?:affiancate|vicine|insieme)|affianc\w*|divid\w*\s+lo\s+schermo|schermo\s+diviso|meta\s+schermo|"
                     r"accanto\s+all\s+altra|una\s+accanto",
     "Clicca sulla finestra e premi Win+Freccia sinistra: va a metà schermo; poi scegli l'altra finestra per la metà "
     "destra. Su Windows 11 puoi anche passare sul quadratino in alto a destra della finestra.", None),
    ("task_manager", r"gestione\s+attivita|task\s+manager",
     "Ctrl+Maiusc+Esc apre Gestione attività. Da lì vedi cosa pesa e puoi chiudere un programma bloccato.", {"do": "apri il task manager"}),
    ("close_frozen", r"chiudere\s+un\s+programma\s+(?:bloccato|che\s+non\s+risponde)|programma\s+che\s+non\s+risponde|forzare\s+la\s+chiusura",
     "Alt+F4 sulla finestra; se non va, Ctrl+Maiusc+Esc › clic sul programma › «Termina attività». Oppure dimmi «chiudi» e il nome.", None),
    ("lock", r"blocc\w*\s+(?:lo\s+)?schermo|blocc\w*\s+il\s+(?:pc|computer)",
     "Win+L blocca il PC subito (per tornare serve la password o il PIN). Oppure dimmi «blocca il PC».", {"do": "blocca il pc"}),
    ("emoji", r"emoji|faccin\w*|emoticon",
     "Win+. (punto) apre le emoji in qualsiasi programma: scegli e clicca.", None),
    ("clipboard", r"appunti|cronologia\s+(?:degli\s+)?appunti|cose\s+copiate",
     "Win+V mostra le ultime cose copiate (la prima volta premi «Attiva»).", None),
    ("dictation", r"dettatura|dettare|scrivere\s+(?:con|a)\s+voce|parlare\s+e\s+(?:lui\s+)?scrive",
     "Premi Ctrl+Alt+D: detti e io scrivo nel programma aperto (o Win+H, la dettatura di Windows).", None),
    ("keyboard_language", r"lingua\s+(?:della\s+)?tastiera|tastiera\s+(?:in\s+)?(?:italiano|inglese)|layout",
     "Win+Spazio cambia la lingua della tastiera: scegli «Italiano». Per toglierne una: Impostazioni › Ora e lingua › "
     "Lingua e area geografica.", {"settings": "ms-settings:regionlanguage"}),
    ("special_chars", r"chiocciola|cancelletto|parentesi\s+(?:quadr|graff)|tilde|accento\s+grave|e\s+maiuscol\w*\s+accentat\w*|"
                      r"simbolo\s+(?:dell\s+)?euro|segno\s+(?:dell\s+)?euro",
     "Sulla tastiera italiana: @ = AltGr+ò, # = AltGr+à, € = AltGr+E, [ ] = AltGr+è e AltGr++, { } = AltGr+Maiusc+è "
     "e AltGr+Maiusc++. Con il tastierino: ~ = Alt+126, ` = Alt+96, È = Alt+0200.", None),
    ("change_password", r"cambi\w*\s+(?:la\s+)?password|cambi\w*\s+(?:il\s+)?pin|password\s+del\s+pc",
     "Premi Ctrl+Alt+Canc › «Cambia password». Per il PIN: Impostazioni › Account › Opzioni di accesso.",
     {"settings": "ms-settings:signinoptions"}),
    ("new_user", r"(?:nuovo|altro|aggiung\w*\s+(?:un\s+)?)\s*(?:utente|account)",
     "Impostazioni › Account › «Altri utenti» › «Aggiungi account».", {"settings": "ms-settings:otherusers"}),
    ("update", r"aggiorn\w*\s+(?:windows|il\s+pc|il\s+computer)|windows\s+update|aggiornament\w*\s+(?:di\s+)?windows",
     "Impostazioni › Windows Update › «Verifica disponibilità aggiornamenti», poi riavvia quando te lo chiede.",
     {"settings": "ms-settings:windowsupdate"}),
    ("backup", r"backup|copia\s+di\s+sicurezza|salvare\s+tutti\s+i\s+(?:miei\s+)?file",
     "Il modo più semplice: copia Documenti, Immagini e Desktop su un disco esterno. In automatico: Impostazioni › "
     "Account › «Backup di Windows» (su OneDrive). Posso anche caricare io i file su Google Drive.",
     {"settings": "ms-settings:backup"}),
    ("eject", r"espell\w*|(?:stacc|togl|rimuov)\w*\s+(?:la\s+)?(?:chiavetta|pennetta|usb)|rimozione\s+sicura|in\s+modo\s+sicuro",
     "Clicca l'icona USB vicino all'orologio (o in Esplora file tasto destro sulla chiavetta) › «Espelli», poi staccala.", None),
    ("connect_wifi", r"collegar\w*\s+(?:a\s+|al\s+)?(?:wi\s*fi|wifi|rete)|connett\w*\s+(?:a\s+|al\s+)?(?:wi\s*fi|wifi|rete)",
     "Clicca l'icona della rete vicino all'orologio, scegli il tuo Wi-Fi, «Connetti» e scrivi la password.",
     {"settings": "ms-settings:network-wifi"}),
    ("wifi_password", r"password\s+(?:del\s+)?(?:wi\s*fi|wifi)|chiave\s+(?:del\s+)?(?:wi\s*fi|wifi)",
     "Su Windows 11: Impostazioni › Rete e Internet › Wi-Fi › proprietà della tua rete › «Visualizza» accanto alla "
     "chiave di sicurezza Wi-Fi. È scritta anche sotto il router.", {"settings": "ms-settings:network-wifi"}),
    ("pair_bluetooth", r"(?:collegar\w*|connett\w*|accoppi\w*|abbin\w*)\s+.*\b(?:bluetooth|cuffie|auricolari|airpods|cassa|mouse|tastiera)\b",
     "Metti il dispositivo in accoppiamento (tieni premuto il tasto finché la luce lampeggia), poi Impostazioni › "
     "Bluetooth e dispositivi › «Aggiungi dispositivo» › Bluetooth.", {"settings": "ms-settings:bluetooth"}),
    ("add_printer", r"(?:aggiung\w*|install\w*|collegar\w*|configur\w*)\s+.*\bstampant\w*",
     "Accendi la stampante e collegala (cavo o stesso Wi-Fi), poi Impostazioni › Bluetooth e dispositivi › "
     "«Stampanti e scanner» › «Aggiungi dispositivo».", {"settings": "ms-settings:printers"}),
    ("scan", r"scannerizz\w*|scansion\w*|scanner",
     "Metti il foglio nello scanner, poi apri l'app «Scanner Windows» (o Stampanti e scanner › la tua › «Apri "
     "scanner») e premi «Analizza».", {"settings": "ms-settings:printers"}),
    ("night_light", r"luce\s+notturna|filtro\s+(?:della\s+)?luce\s+blu|luce\s+blu",
     "Impostazioni › Schermo › «Luce notturna»: la accendi o la programmi la sera.", {"settings": "ms-settings:nightlight"}),
    ("text_size", r"ingrandi\w*\s+(?:il\s+|le\s+|i\s+)?(?:testo|scritte|caratteri|lettere)|scritte\s+piu\s+grandi|testo\s+piu\s+grande|"
                  r"rimpicciol\w*|caratteri\s+piu\s+grandi|ingrandire\s+tutto",
     "Impostazioni › Schermo › «Ridimensionamento» (125% o 150% ingrandisce tutto). Solo il testo: Accessibilità › "
     "Dimensioni testo. In una pagina web: Ctrl e + / Ctrl e −.", {"settings": "ms-settings:display"}),
    ("default_browser", r"browser\s+predefinit\w*|predefinit\w*.*(?:chrome|edge|firefox|brave|browser)",
     "Impostazioni › App › App predefinite › scegli il browser › «Imposta come predefinito».",
     {"settings": "ms-settings:defaultapps"}),
    ("open_with", r"aprire\s+(?:un\s+file\s+|i\s+file\s+)?con\s+(?:un\s+altro|un\s+altra|sempre)|programma\s+predefinit\w*|apri\s+con",
     "Tasto destro sul file › «Apri con» › «Scegli un'altra app», selezionala e spunta «Usa sempre».", None),
    ("extensions", r"estension\w*|vedere\s+(?:il\s+)?tipo\s+(?:di\s+)?file|\.pdf\s+alla\s+fine",
     "In Esplora file: Visualizza › Mostra › «Estensioni nomi file» (su Windows 10: scheda Visualizza › spunta).", None),
    ("hidden_files", r"file\s+nascost\w*|cartelle\s+nascost\w*|mostra\w*\s+(?:i\s+)?nascost\w*",
     "In Esplora file: Visualizza › Mostra › «Elementi nascosti».", None),
    ("startup_apps", r"(?:programmi|app)\s+(?:che\s+partono\s+)?all\s+avvio|avvio\s+automatico|partono\s+da\s+soli",
     "Ctrl+Maiusc+Esc › «App di avvio» › tasto destro › «Disabilita» su quello che non ti serve. Te lo apro?",
     {"settings": "ms-settings:startupapps"}),
    ("sleep_settings", r"(?:non\s+(?:si\s+)?spenga|si\s+spegne\s+(?:lo\s+schermo|da\s+solo)|sospensione\s+automatica|"
                       r"tempo\s+(?:dello\s+)?schermo|schermo\s+si\s+spegne)",
     "Impostazioni › Sistema › Alimentazione › «Schermo e sospensione»: scegli dopo quanto si spegne lo schermo e "
     "quando va in sospensione.", {"settings": "ms-settings:powersleep"}),
    ("dark_mode", r"modalita\s+scura|tema\s+scuro|dark\s+mode",
     "Impostazioni › Personalizzazione › Colori › «Scegli la modalità» › Scuro. Oppure dimmi «metti la modalità scura».",
     {"do": "metti la modalità scura"}),
    ("do_not_disturb", r"non\s+disturbare|notifich\w*|togliere\s+le\s+notifiche|silenziare\s+le\s+notifiche",
     "Impostazioni › Sistema › Notifiche › «Non disturbare» (o clic sull'orologio › campanella). Lì spegni anche le "
     "notifiche di un'app.", {"settings": "ms-settings:notifications"}),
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
    ("second_screen", r"(?:colleg\w*|us\w*|duplic\w*|estend\w*|attacc\w*)\s+.*\b(?:secondo\s+schermo|monitor|proiettore|tv|televisore)\b|win\s*\+?\s*p",
     "Collega il cavo (HDMI), poi Win+P: «Duplica» per vedere lo stesso, «Estendi» per due schermi diversi.", None),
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
    ("share_screen", r"condivid\w*\s+(?:lo\s+)?schermo|mostrare\s+lo\s+schermo\s+in\s+(?:chiamata|videochiamata)",
     "In Teams, Zoom o Meet c'è il pulsante «Condividi» (un riquadro con la freccia): scegli lo schermo o la finestra.", None),
    ("attachment", r"allegat\w*|allegare|mandare\s+(?:un\s+)?file\s+(?:per|via)\s+(?:mail|email)",
     "Nella nuova email premi la graffetta (Allega) e scegli il file, oppure trascinalo dentro il messaggio.", None),
]
_COMPILED = [(gid, re.compile(rf"\b(?:{rx})"), text, extra) for gid, rx, text, extra in GUIDE]
_QUESTION = re.compile(r"\b(?:come|dove|quale|quali|qual|cosa\s+devo|si\s+puo|posso|spiegami|insegnami|mi\s+insegni|"
                       r"in\s+che\s+modo|in\s+quale\s+modo|"
                       r"mi\s+spieghi|tutorial|scorciatoi\w*|"
                       r"combinazion\w*|tasti\s+per|tasto\s+per|non\s+so|vorrei\s+sapere|voglio\s+sapere|mi\s+dici|"
                       r"c\s+e\s+un\s+modo|esiste\s+un\s+modo|modo\s+per|procedura|aiutami\s+a|mi\s+aiuti\s+a|"
                       r"istruzioni|passaggi|guida)\b")


# a question for sure (not «blocca il PC», not «le cuffie non vanno»): the guide answers before anything else
_TEACH = re.compile(r"\b(?:come\s+(?:faccio|si\s+fa|posso|si\s+puo|devo|dovrei|fare|si)|mi\s+insegni|insegnami|mi\s+spieghi|"
                    r"in\s+(?:che|quale)\s+modo|"
                    r"spiegami|c\s+e\s+un\s+modo|esiste\s+un\s+modo|non\s+so\s+come|vorrei\s+sapere|voglio\s+sapere|"
                    r"qual\s+e\s+la\s+scorciatoia|scorciatoia\s+per|aiutami\s+a|mi\s+aiuti\s+a|tutorial|"
                    r"come\s+\w+(?:are|ere|ire)(?:lo|la|li|le|ne|mi|ci)?|dove\s+(?:trovo|si\s+trova|vedo|leggo)|"
                    r"come\s+(?:metto|attivo|disattivo|tolgo|cambio|collego|accoppio|aggiorno|blocco|svuoto|apro|chiudo|"
                    r"installo|disinstallo|faccio|scrivo|vedo|recupero|copio|salvo|stampo|registro|condivido|allego|"
                    r"zippo|estraggo|comprimo|rinomino|uso|imposto|ingrandisco|espello|tolgo))\b")
_BROKEN = re.compile(r"\bnon\s+(?!so\b|sapevo\b|ricordo\b)\w+|\b(?:bloccat\w*|rott\w*|impallat\w*|sparit\w*|problem\w*)\b")


def is_lesson(text: str) -> bool:
    """«Come faccio a…», «mi insegni a…» — and not «… non va»: wants to know how, nothing is broken."""
    n = _plain(text)
    return bool(_TEACH.search(n)) and not _BROKEN.search(n)


def match(text: str) -> str | None:
    """The guide entry for a how-to question, None if it is not one (or not one the guide knows)."""
    n = _plain(text)
    if not (_QUESTION.search(n) or text.strip().endswith("?")):
        return None
    if re.match(r"(?:cerca|cercami|googla|cercare)\s+(?:su\s+internet|online|sul\s+web|su\s+google|in\s+rete)\b", n):
        return None  # «cerca su internet come pulire la cache»: a search on the web, asked as such
    if re.search(r"\bcome\s+(?:si\s+)?scrive\s+(?!.*\b(?:tastiera|simbolo|chiocciola)\b)|\bcome\s+stai\b|"
                 r"\bcome\s+si\s+dice\b|\bcome\s+si\s+chiama\b|\bdove\s+(?:ho\s+messo|ho\s+salvato|sono\s+(?:i|le)\s+mie|"
                 r"si\s+trova\s+(?:il|la|l|lo|i|gli|le|un|una)\s+(?!tasto))", n):
        return None  # spelling, small talk, translation: other answers
    inf = _infinitive(n)
    for gid, rx, _, _ in _COMPILED:  # each guide on both forms, in the guide's order (the specific ones first)
        if rx.search(n) or rx.search(inf):
            return gid
    return None


# «come collego», «come tolgo», «in che modo allego»: the guide is written with the infinitive
_IRREGULAR = {"tolgo": "togliere", "faccio": "fare", "spengo": "spegnere", "scelgo": "scegliere", "metto": "mettere",
              "tengo": "tenere", "vengo": "venire", "pongo": "porre", "do": "dare", "vado": "andare", "esco": "uscire"}


def _infinitive(n: str) -> str:
    from mingo.tools import italian

    def verb(m: re.Match) -> str:
        w = m.group(2)
        if w in _IRREGULAR:
            return m.group(1) + _IRREGULAR[w]
        stem = w[:-1]
        for end in ("are", "ere", "ire"):
            if italian.known(stem + end):
                return m.group(1) + stem + end
        if w.endswith("isco") and italian.known(w[:-4] + "ire"):  # «pulisco» → «pulire»
            return m.group(1) + w[:-4] + "ire"
        return m.group(0)
    return re.sub(r"\b((?:come|modo)\s+(?:(?:lo|la|li|le|ne|ci|mi|si)\s+)?)([a-z]{3,}o)\b", verb, n)


def answer(gid: str) -> tuple[str, dict | None]:
    for g, _, text, extra in GUIDE:
        if g == gid:
            return text, extra
    raise KeyError(gid)

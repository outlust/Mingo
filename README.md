# Mingo

**Il tuo amico del computer.** Un assistente IA che gira tutto sul tuo PC Windows: niente abbonamenti, niente account, nessun dato personale mandato su internet.

Pensato per chi usa il PC tutti i giorni per lavoro ma non è un esperto: fa al posto tuo i lavoretti noiosi che ti fanno perdere tempo.

## Installazione: un click

1. Scarica **`MingoSetup.exe`** dalla pagina [Releases](../../releases) (oppure dall'ultima build in *Actions → Build → Artifacts*).
2. Aprilo: si installa da solo, **senza chiedere la password di amministratore**.
3. Mingo si apre. Al primo avvio scarica in automatico il suo "cervello" IA (circa 1 GB, una volta sola). Nel frattempo puoi già usarlo per tutto il resto. Sui PC leggeri (poca RAM o vecchi) non lo scarica da solo: lo scarichi quando vuoi con il pulsante «Scarica il cervello IA».

Requisiti: Windows 10/11 64 bit, 8 GB di RAM consigliati. Nessuna scheda video richiesta.

## Come si usa

Mingo **non ha una finestra fissa**: è una piccola **isola** nascosta in alto al centro dello schermo.

- **Porta il mouse sul bordo in alto**: l'isola si apre (microfono, chat, menu). Si richiude da sola quando ti allontani. Resta nascosta solo durante video, giochi e presentazioni a schermo intero.
- **Ctrl+Alt+M** da qualsiasi programma: si apre la chat, una barra in alto. Scrivi, oppure premi il microfono e parla: smette di ascoltare quando smetti di parlare (o quando lo premi di nuovo).
- **Ctrl+Alt+D**: detti nel programma aperto. **Ctrl+Alt+C**: corregge il testo selezionato.
- **Icona vicino all'orologio**: il menu con Novità (cosa ha fatto da solo, con *Annulla*), Impostazioni ed Esci.
- **Esc** o un clic fuori: chat e menu spariscono.

Al primo avvio un mini tutorial di pochi secondi mostra come funziona (si rivede da «Come funziona» nel menu).

### Lavori automatici (si possono spegnere dal menu)

| Lavoro | Quando | Cosa fa |
|---|---|---|
| Sorveglia i download | sempre | appena scarichi un file pericoloso arriva una notifica |
| Ordina Download | 1 volta al giorno | sposta in sottocartelle **solo** i file più vecchi di 7 giorni (annullabile) |
| Cerca file doppi | 1 volta a settimana | se trova copie, lo segnala nelle Novità: non tocca niente da solo |
| Salute del PC | ogni 5 minuti | avvisa se il disco è quasi pieno o la memoria è al limite (massimo una notifica ogni tanto) |

I lavori pesanti partono solo quando il PC è poco usato e non con la batteria scarica.

### Voce

Premi il microfono **nell'isola** e parla: le parole compaiono lì mentre parli, senza aprire la chat. Quando smetti resta scritto quello che Mingo ha capito, poi arriva la risposta, scritta nell'isola e detta a voce. I suoi pulsanti («Sì», «Apri») si premono lì, «Leggi tutto» la apre intera nella chat e ■ lo fa tacere. Se Mingo ti chiede qualcosa, dopo la domanda ascolta da solo per 7 secondi: basta rispondere «sì», «no» o «alle sei». Se la risposta tarda te lo dice («Un momento, signore»).

Con il microfono **della chat** le parole compaiono nella casella mentre parli, con punteggiatura e maiuscole, e quando smetti di parlare partono come se le avessi scritte. Con «Quando smetto di parlare, manda quello che ho detto» spento, le mandi tu premendo di nuovo il microfono, nell'isola e nella chat.

Con «Ascolta sempre» acceso non serve nemmeno il microfono: di' «Hey Mingo» e la tua richiesta, e Mingo risponde nell'isola allo stesso modo.

Mingo ti chiama «signore». Per cambiare di' «chiamami signora», «chiamami Anna» o «non chiamarmi signore», oppure scrivilo in **Impostazioni → Personalizza Mingo**.

Tutto avviene sul PC, senza internet e senza finestre di Windows: la voce la capisce **Parakeet** di NVIDIA (circa 670 MB, scaricato una volta), dentro Mingo. Finché non è scaricato, capisce whisper.cpp.

La dettatura nei programmi (Ctrl+Alt+D) e le lezioni usano ancora **whisper.cpp**, sul PC e offline. Al primo uso scarica un modello: *medium* (circa 540 MB, più preciso) sui PC con almeno 4 core, *small* (circa 190 MB) sui PC più deboli, così la risposta resta veloce. Mingo misura comunque quanto ci mette: se sul tuo PC la voce precisa impiega più di 8 secondi a frase per tre volte di fila, passa da sola a quella veloce (e te lo dice nelle Novità).

Mingo ti risponde con una **voce da uomo**, anche lei sul PC e senza internet (Supertonic 3, circa 400 MB scaricati una volta; le voci più leggere sono di Klein-TTS, 53 MB). In **Impostazioni → Personalizza Mingo → La voce di Mingo** scegli quale, e «Ascolta» te la fa sentire: Leo (allegra, quella di partenza), Fabio (brillante), Dario (cordiale), Sandro (calda) o Marco (calma). Puoi anche dirlo: «cambia voce», «usa la voce di Fabio», «vorrei una voce più calda». Finché non è scaricata legge la voce italiana di Windows.

### Google Drive e ponte tra due IA

Con Drive collegato (Impostazioni ⚙️ → Google Drive → Collega) Mingo:
- carica file nella cartella **Mingo** del tuo Drive («carica su drive il contratto», o il pulsante «Drive» accanto a un file trovato);
- usa la cartella nascosta dell'app come **ponte** con un'altra IA (il «fratello minore» sul telefono o un altro PC con Mingo): messaggi `task`, `note`, `memory`, `reply`, un file JSON per messaggio, mai modificato. Da remoto si può solo leggere e cercare (e farsi mandare un file su Drive): niente spostamenti o programmi chiusi.

Permessi usati: solo `drive.file` e `drive.appdata` (Mingo vede solo i file che crea lui). Il token è cifrato con DPAPI di Windows.

Per attivarlo nella build servono due *repository secrets* su GitHub, `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET`, di un client OAuth di tipo **App desktop** creato su Google Cloud Console (progetto con Google Drive API attiva).

### Agenda e calendario del telefono

Basta dirlo come a una persona: «segna dal dentista martedì alle 10», «domani alle 10 ho il dottore, me lo ricordi un'ora prima?», «che impegni ho domani?», «sposta il dentista a giovedì», «cancella la cena di sabato». Mingo avvisa sul PC un'ora prima (o quando gli hai detto), dice se a quell'ora hai già qualcosa e ogni cosa si annulla con un pulsante. Le frasi solite le capiscono le regole, subito e senza IA.

Senza collegare niente l'agenda sta sul PC. Con **Impostazioni ⚙️ → Calendario → Google** (o **Outlook**) gli appuntamenti vanno nel calendario del telefono e quelli messi sul telefono Mingo li vede e li ricorda. Detto senza internet, resta sul PC e parte appena torna.

Per attivare Google e Outlook nella build (una volta sola, chi usa Mingo preme solo «Collega»):
- **Google**: nello stesso progetto di Drive attiva la *Google Calendar API* e aggiungi il permesso `calendar.events.owned` alla schermata di consenso. Lo stesso client OAuth (`GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`) vale per Drive e calendario. Il permesso del calendario è «sensibile»: finché Google non verifica l'app (serve una pagina con l'informativa sulla privacy), chi si collega vede «app non verificata» e si possono collegare al massimo 100 utenti di prova.
- **Outlook**: su Microsoft Entra (portal.azure.com → *App registrations*) registra un'app per «account di qualsiasi organizzazione e account Microsoft personali», piattaforma *Mobile and desktop applications* con redirect `http://localhost`, permesso delegato `Calendars.ReadWrite`. Il suo *Application (client) ID* va nel secret `MICROSOFT_CLIENT_ID` (nessun secret del client: è un'app pubblica con PKCE).

## Cosa fa

| | Funzione | Esempio | Serve l'IA? |
|---|---|---|---|
| 🔎 | **Trova file in un attimo** anche senza il nome esatto: perdona plurali ed errori di battitura, capisce le parole di tutti i giorni (luce → Enel, busta paga → cedolino), guarda le cartelle e mette in cima i file più probabili | «trovami la bolletta della luce di marzo» | No |
| 📅 | **Agenda**: segna gli appuntamenti detti a parole, avvisa prima, dice cosa hai in un giorno, sposta e cancella; si collega al calendario Google o Outlook del telefono | «segna dal dentista martedì alle 10», «che impegni ho domani?» | No |
| 🧹 | **Mette in ordine** Download, Desktop e Documenti per argomento (Bollette, Banca, Salute…), con un solo «Annulla»; il desktop resta pieno ma raggruppato | «metti in ordine download, desktop e documenti», «riordina tutto», «sistema il desktop» | No |
| 👯 | **Trova i file doppi** (contenuto identico, non solo nome) e mette da parte le copie | «trova i file doppi» | No |
| 💾 | **Spazio su disco**: file più grandi, vecchi installer, file temporanei | «libera spazio» | No |
| 🐢 | **PC lento**: programmi più pesanti (con pulsante Chiudi), consigli chiari, programmi all'avvio | «il pc è lento» | No |
| 🛡️ | **Siti truffa**: riconosce i siti che imitano Poste, banche, Amazon, PayPal, corrieri… | «è sicuro poste-ita1iane.com?» | No |
| 📥 | **Sorveglia i download**: avvisa subito se scarichi un file pericoloso (es. `fattura.pdf.exe`) e lo fa controllare a Windows Defender | automatico | No |
| 🌐 | **Risposte da internet**: alle domande sul mondo (prezzi, orari, risultati, persone, pratiche degli uffici) cerca su DuckDuckGo e risponde in una o due frasi, con le pagine da cui viene la risposta; apre i siti solo dopo averli controllati, legge e riassume una pagina | «quanto costa il passaporto?», «cerca su google chi ha vinto Sanremo», «riassumi https://…» | Sì (risposta, riassunto) |
| ✍️ | **Scrittura**: corregge errori, trova le frasi che possono essere fraintese, rende un testo più formale o più semplice | «correggi un testo» | Sì |
| 🎓 | **Lezioni, riunioni, interrogazioni**: «trascrivi la lezione di storia» ascolta il microfono, l'audio del PC (videolezioni, Teams/Zoom) o tutti e due e scrive tutto dal vivo (anche una voce lontana dal microfono: si scarta solo il silenzio), con l'orario, in un file nella memoria di Mingo. Alla fine: riassunto, punti chiave e parole da sapere; poi «interrogami» fa le domande e valuta le risposte; «cosa vuol dire …» spiega una parola usando la lezione | «trascrivi la lezione», «interrogami» | Sì (riassunto, domande) |
| 🎙️ | **Dettatura nei documenti**: premi **Ctrl+Alt+D** (o «Detta nel documento» nel menu) e quello che dici viene scritto nel programma aperto (Word, email, Blocco note…), frase per frase. Comandi a voce: «a capo», «nuovo paragrafo», «virgola», «punto», «cancella», «fine dettatura» | Ctrl+Alt+D | No |
| ✅ | **Correzione in qualsiasi programma**: selezioni il testo, premi **Ctrl+Alt+C** e viene sostituito con la versione corretta (Ctrl+Z per tornare indietro) | Ctrl+Alt+C | Sì |
| ✅ | **Correggi il file aperto**: Mingo capisce da solo su quale documento stai lavorando (anche tra più finestre Word), chiede «Vuoi modificare …?» e corregge errori, stile e concetti sbagliati (evidenziati con un commento) | Menu, «correggi il file aperto» | Sì |
| ✅ | **Correggi e schematizza**: gli appunti presi di fretta diventano appunti da studiare (titoli, punti, dettagli), con i concetti capiti male corretti e segnati in «Da ricontrollare» | Menu, «schematizza» | Sì |
| ✅ | **Scheda «Mingo» in Word**: Correggi, Schematizza, Correggimi mentre scrivo e Chiedi a Mingo, nella barra in alto di Word, sul documento che hai davanti | Word, scheda «Mingo» | Sì (schematizza) |
| ✅ | **Correzione live in Word, Obsidian, VS Code, Notepad++, Typora**: ogni frase finita viene corretta appena ti fermi, mai quella che stai scrivendo; nei file Markdown codice, link e tag restano intatti | Menu, «correggimi mentre scrivo» | Sì |
| ✅ | **Correzione nei file**: Word (.docx), Excel (.xlsx), PowerPoint (.pptx), LibreOffice (.odt, .ods, .odp), Markdown (.md) e testo (.txt), con la formattazione intatta e *Annulla*. I **PDF** non si toccano: il testo corretto va in un file Word nuovo accanto, «nome (corretto).docx» | «correggi il file relazione», «correggi l'excel delle spese», «correggi il pdf del verbale» | Sì |
| ✅ | **Si adatta al PC**: sceglie IA, voce e memoria da core e RAM (dai 12 GB un'IA più intelligente, Qwen3-4B Instruct: nelle prove 14 concetti sbagliati su 14 e 20 errori comuni su 21), motori a bassa priorità con un core sempre libero, metà dei core a batteria, IA leggera se la memoria è poca; se un modello è lento lo misura e passa da solo a quello leggero. Profilo scelto a mano in Impostazioni → Prestazioni | Automatico | Sì |
| 🔁 | **Converte i file** in un altro formato, lasciando l'originale com'è: Word ↔ PDF, Excel ↔ CSV ↔ PDF, PowerPoint → PDF, CSV ↔ JSON ↔ XML, foto ↔ PNG/JPG e foto → PDF. Usa Word, Excel e PowerPoint del PC (o LibreOffice), il resto senza programmi; se manca un passaggio diretto li concatena (Excel → CSV → XML) | «converti il contratto in pdf», «trasforma clienti.csv in xml», «fai diventare questo word un pdf» | No |
| 🧠 | **Memoria** in file Markdown compatibili con **Obsidian** (`Documenti\Mingo`) | «ricorda che le fatture sono in C:\Lavoro\Fatture» | No |
| 🕒 | **Vita di tutti i giorni**: ora, che giorno è, quanto manca a una data o a una festa, calcoli e percentuali, conversioni (km, kg, °C…) | «quanti giorni mancano a Natale?», «quanto fa il 22% di 350?» | No |
| ⏰ | **Timer e promemoria** che suonano anche dopo un riavvio | «ricordami tra 10 minuti di togliere la pasta», «sveglia alle 7» | No |
| 🌦️ | **Meteo** di oggi, domani o della settimana (Open-Meteo: niente account, esce solo il nome della città) | «abito a Bologna», «domani piove?» | No |
| 🛠️ | **Assistente IT**: capisce i problemi del PC detti come vengono («non va internet», «audio rotto», «la stampante non stampa», «la finestra è fuori dallo schermo») e li controlla dalle cose più semplici: riaccende il Wi-Fi spento, sposta l'audio sulle cuffie, raddrizza lo schermo, svuota la coda di stampa, riporta le finestre nello schermo; per il resto spiega i passi e apre la pagina giusta di Windows. Più di 40 problemi, compresi quelli della lista del team | «il wifi non va», «sento solo da una cuffia» | No |
| 💻 | **Azioni sul PC**: volume, luminosità, Wi-Fi e Bluetooth, screenshot, tema scuro, blocca, spegni o riavvia (con conferma), svuota cestino, apri programmi e cartelle | «alza il volume», «wifi off», «spegni il pc tra un'ora» | No |
| 💬 | **Chiedi come ti viene**: un ordine, una domanda gentile o un desiderio valgono uguale («cerca la bolletta», «potresti cercarmi la bolletta?», «mi trovi la bolletta?», «vorrei che mi trovassi la bolletta»); più richieste in una frase si fanno tutte, con una risposta sola; «non voglio che apri word» non fa niente | «che ore sono e che tempo fa?», «spegni il wifi e il bluetooth» | No |
| ❓ | **Come si fa**: più di 60 guide brevi con il pulsante «Fallo tu» quando Mingo può farlo da solo | «come faccio uno screenshot?» | No |
| 🎣 | **Protezione ClickFix**: blocca i comandi truffa che i siti copiano negli appunti («premi Win+R e incolla»), mostra quale comando e chi l'ha avviato, e permette di consentirlo se era tuo | automatico | No |

## Le regole di Mingo

- **Mai cancellare.** Le copie e i file sospetti vanno in un'area "messa da parte" per 30 giorni, poi nel Cestino di Windows.
- **Tutto si annulla.** Ogni spostamento compare in «Cosa ho fatto» con il pulsante *Annulla*.
- **Chiede prima** di chiudere programmi o spostare molti file, mostrando cosa farà.
- **Non tocca Windows**: lavora solo nelle cartelle personali (Documenti, Download, Desktop, Immagini, …) e non chiude mai i processi di sistema.
- **Non avvia programmi** scaricati: per i file `.exe` mostra solo dove si trovano.
- **Offline**: internet serve solo per scaricare il modello la prima volta e per aprire/riassumere le pagine che chiedi tu.

## Come è fatto (per chi sviluppa)

```
mingo/
├── app.py · __main__.py        avvio (python -m mingo), icona e scorciatoie
├── core/
│   ├── assistant.py            esegue le richieste: intento → strumento → risposta con pulsanti
│   ├── answer.py · intent.py   risposte con pulsanti · la richiesta capita (Intent)
│   ├── actions.py · memory.py  registro azioni con Annulla (SQLite) · memoria in Markdown
│   └── config.py               impostazioni e cartelle
├── understanding/
│   ├── heard.py → router.py    capire: pulizia della voce, poi regole (istantanee): decidono da sole solo i comandi sicuri
│   ├── plain.py                le parole di tutti i giorni in quelle di Mingo («la freccina», «la spazzatura», «è una lumaca»)
│   ├── asking.py               il modo di chiedere come ordine («potresti cercarmi…?» → «cerca…») e più richieste in una frase
│   ├── context.py · learned.py la conversazione per «correggilo», «quello di prima»; le scelte insegnate con «Intendi…?»
│   ├── problems.py             i problemi del PC: quale è e come si risolve
│   ├── classifier.py           modello minuscolo: le sue 3 ipotesi vanno all'IA, che sceglie; senza IA agisce se è sicuro
│   ├── catalog.py              cosa sa fare Mingo, per l'IA (i pacchetti aggiungono le loro azioni con SKILLS)
│   └── addons.py               le note per l'IA quando nessuno script fa la cosa (vedi docs/addon.md)
├── engines/
│   ├── llm.py · engine.py      IA locale (llama.cpp): legge le richieste che le regole non leggono con sicurezza
│   ├── machine.py              quali modelli e quanti core usare su questo PC
│   └── background.py           lavori automatici (download, doppioni, salute del PC)
├── audio/
│   ├── voice.py · speech.py    voce → testo (whisper.cpp + Silero VAD) · testo → voce (Supertonic 3, Klein-TTS)
│   └── dictation.py · live.py  dettatura nei programmi · trascrizione di lezioni e riunioni
├── desktop/
│   ├── island_native.py · shell.py   isola in alto e barra della chat (finestre native + pywebview)
│   ├── tray.py · winsys.py     icona vicino all'orologio · chiamate a Windows (appunti, tasti)
│   ├── appearance.py           aspetto di Mingo (colori, tema) e costumi durante le attività
│   └── server.py               API locale su 127.0.0.1 con token segreto per sessione
├── cloud/                      Google Drive e ponte tra due IA
├── packages/                   parti facoltative (everyday, devices, internet, audio_video, screen, desktop, updates, battery, pc, files, security, memory, conversation, documents, study, phone, conversions), vedi docs/pacchetti.md
├── tools/
│   ├── fixit.py                assistente IT: gli attrezzi di Windows dei controlli
│   ├── pcdo.py · howto.py      motori delle azioni sul PC e delle guide «come si fa» (azioni e guide sono nei pacchetti: ACTIONS, HOWTO)
│   ├── security.py             download e siti pericolosi (il blocco ClickFix è nel pacchetto security)
│   ├── files.py · finder.py    trovare, doppioni (riordino e Windows Search: pacchetto files)
│   ├── writing.py · docfix.py  scrivere, correggere i file (Word, editor e correzione: pacchetto documents)
│   ├── italian.py · hunspell/  la lingua italiana (dizionario, e/è, accenti)
│   └── browser.py · system.py · ocr.py · textract.py
├── data/classifier/            i pesi del modello minuscolo
├── addons/                     le note per l'IA: Excel, posta, mail e lettere, ufficio del personale
└── ui/                         interfaccia HTML/CSS/JS
packaging/                      build (PyInstaller + Inno Setup) e banchi di prova
tests/                          test automatici (pytest)
```

**Principio: regole prima, IA dopo.** Una frase passa da `heard.py` (toglie «ehm», ripetizioni, parole sentite male come «uai fai», numeri in lettere) e poi dalle regole di `router.py`, `fixit.py`, `pcdo.py`, `howto.py`: risposta immediata e sempre uguale. Solo le frasi che le regole non capiscono passano all'IA, che può scegliere **unicamente da una lista chiusa di azioni** (output JSON vincolato): non può inventare azioni pericolose. Le azioni sono codice normale, testato, con log e annulla.

### Come misuriamo la comprensione

| Banco | Cosa misura |
|---|---|
| `packaging/simple_corpus.py` | le frasi più semplici: «non va internet», «audio rotto», «batteria?», «wifi on» |
| `packaging/heldout_corpus.py` (set a, b, c, d) | frasi scritte **senza** guardare le regole, e quelle in cui un'azione sbagliata farebbe danni («non spegnere il pc») |
| `packaging/voice_corpus.py` | centinaia di migliaia di richieste con gli effetti della voce (intercalari, ripetizioni, parole sentite male) |
| `fixit_corpus.py` · `skills_corpus.py` · `create_corpus.py` · `intent_corpus.py` | problemi del PC, azioni e guide, nuovi file, richieste di tutti i giorni |
| `packaging/train_classifier.py` + `packaging/data/frasi_di_tutti.txt` | addestra il modello minuscolo sulle frasi come le dice la gente (non è un banco: si rilancia dopo aver aggiunto frasi) |
| `voice_accuracy.py` | voci italiane vere lette da Whisper (in CI) |

Si lanciano con `python packaging/<nome>.py [quante frasi]`. Regola: una modifica non deve far scendere nessun banco, e le azioni pericolose sbagliate devono restare **zero**.

### Sviluppo

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python -m mingo                 # apre la finestra
python -m mingo --server-only   # solo server, stampa l'indirizzo da aprire nel browser
```

Per usare l'IA in sviluppo basta avere `llama-server` nel PATH (da [llama.cpp](https://github.com/ggml-org/llama.cpp)).

### Build dell'installer

Ogni push avvia la GitHub Action **Build** che, su Windows:
1. esegue i test;
2. scarica il motore `llama-server.exe` (CPU) dall'ultima release ufficiale di llama.cpp;
3. crea l'app con PyInstaller e l'installer con Inno Setup;
4. avvia l'app per una prova automatica;
5. pubblica `MingoSetup.exe` come artifact. Con un tag `v*` (es. `v0.1.0`) lo pubblica anche nelle Releases.

In locale su Windows: `powershell -ExecutionPolicy Bypass -File packaging\build.ps1`.

## Idee da realizzare (task del team)

Spunta la casella quando un'idea è fatta e provata. Ognuno può aggiungerne.

### Avvisi a comparsa (pop-up) su molte cose
- [ ] **Sito non sicuro**: quando apri un sito sospetto (truffa, indirizzo che imita una banca o un negozio), un avviso di Mingo te lo dice prima che inserisci dati.
- [ ] **Mail di phishing**: avviso quando una mail aperta sembra una truffa (mittente falso, link che non porta dove dice, urgenza sospetta, allegati pericolosi).
- [ ] **Attività che fai spesso**: Mingo nota le cose che ripeti (es. ogni lunedì apri la stessa cartella o lo stesso file) e ti propone di farle lui o di ricordartele.
- [ ] **Ricordarsi dei compiti detti a Mingo**: le cose che gli hai chiesto di ricordare («devo pagare la bolletta», «chiama Luca») tornano fuori con un avviso al momento giusto, anche se non hai fissato un'ora.
- [ ] Regola comune per tutti gli avvisi: pochi e utili, sempre spegnibili dal menu, mai sopra quello che stai facendo nel momento sbagliato.

### Personalizzazione del personaggio
- [ ] Scegliere l'aspetto di Mingo (colori, stile, espressioni).
- [x] Scegliere nome e voce con cui risponde.
- [ ] Scegliere il carattere delle risposte (più breve, più scherzoso, più formale).

## Componenti e licenze

- **Modelli IA**: Qwen3-1.7B o Qwen3-4B Instruct, quantizzati Q4_K_M (licenza Apache 2.0), scaricati da Hugging Face al primo avvio, controllati con `sha256` (`mingo/core/config.py`).
- **Voce**: whisper.cpp (MIT), Silero VAD con `silero-vad-lite` (MIT), voci Vittorio, Enea, Bruno e Pietro di Supertonic 3 (modello OpenRAIL-M, si scarica da Hugging Face), le altre miscelate dai parlanti di Klein-TTS X1.5 Pro (Apache 2.0; anche `mingo/audio/ehi_mingo.wav`), eSpeak NG 1.52.0 (GPL 3, programma a parte in `bin/espeak`, con le sue licenze e l'indirizzo del codice sorgente accanto).
- **Microfono**: Parakeet TDT 0.6b v3 di NVIDIA (licenza CC BY 4.0), nella versione ONNX di [istupakov](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx) (CC BY 4.0), letto con `onnx-asr` (MIT).
- **Riconoscere se chi parla è solo**: [WeSpeaker ResNet34-LM](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM) (26 MB), imparato dalle voci di VoxCeleb (licenza CC BY 4.0). Lo scarica solo chi accende «Risponde anche alle domande che fai ad alta voce».
- **Tabella e/è, a/ha, li/gli** (`mingo/tools/omofoni.json.gz`): imparata da `packaging/italian_corpus.py` su circa 800 000 frasi italiane di [Tatoeba](https://tatoeba.org) (licenza CC BY 2.0 FR); contiene solo le decisioni, non le frasi.
- **Dizionario italiano di LibreOffice** (`mingo/tools/hunspell/`, LibreItalia, licenza GPL 3, letto con `spylls`).

## Da fare / da verificare

- **Firma del codice**: senza certificato, Windows SmartScreen mostra «App sconosciuta». Per il pubblico finale va messo a budget.
- Benchmark su un PC reale da 8 GB: tempi di risposta e RAM di picco.
- Provare sul PC vero le azioni che le macchine di prova non possono fare: riaccendere il Wi-Fi, riportare le finestre nello schermo, bilanciamento audio.
- Fine-tuning del modello sui comandi italiani di Mingo.

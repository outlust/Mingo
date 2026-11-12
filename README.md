# Mingo

**Il tuo amico del computer.** Un assistente IA locale per Windows, con una prima versione desktop per macOS Monterey: niente abbonamenti, niente account, nessun dato personale mandato su internet.

Pensato per chi usa il PC tutti i giorni per lavoro ma non è un esperto: fa al posto tuo i lavoretti noiosi che ti fanno perdere tempo.

## Installazione: un click

1. Scarica **`MingoSetup.exe`** dalla pagina [Releases](../../releases) (oppure dall'ultima build in *Actions → Build → Artifacts*).
2. Aprilo: si installa da solo, **senza chiedere la password di amministratore**.
3. Mingo si apre. Al primo avvio scarica in automatico il suo "cervello" IA (circa 1 GB, una volta sola). Nel frattempo puoi già usarlo per tutto il resto.

Requisiti: Windows 10/11 64 bit, 8 GB di RAM consigliati. Nessuna scheda video richiesta.

## Come si usa: niente finestre

Mingo **non ha una finestra**. Vive vicino all'orologio, accanto all'icona del Wi-Fi, e lavora in silenzio.

- **Clic su Mingo** (sinistro o destro): si apre il menu di Mingo, da cui si gestisce tutto: chat, **Novità** (cosa ha fatto da solo, con *Annulla*), azioni rapide, **Impostazioni** (lavori automatici, Google Drive, memoria) ed Esci.
- **Ctrl+Alt+M** da qualsiasi programma (o «Apri la chat» nel menu): si apre la chat, una piccola barra in alto. Scrivi o premi il microfono e parli; **Cancella** la svuota.
- **Esc** o un clic fuori: menu e chat spariscono.

### Lavori automatici (si possono spegnere dal menu)

| Lavoro | Quando | Cosa fa |
|---|---|---|
| Sorveglia i download | sempre | appena scarichi un file pericoloso arriva una notifica |
| Ordina Download | 1 volta al giorno | sposta in sottocartelle **solo** i file più vecchi di 7 giorni (annullabile) |
| Cerca file doppi | 1 volta a settimana | se trova copie, lo segnala nelle Novità: non tocca niente da solo |
| Salute del PC | ogni 5 minuti | avvisa se il disco è quasi pieno o la memoria è al limite (massimo una notifica ogni tanto) |

I lavori pesanti partono solo quando il PC è poco usato e non con la batteria scarica.

### Voce

Il riconoscimento vocale usa **whisper.cpp**, sul PC e offline. Al primo uso scarica un modello: *medium* (circa 540 MB, più preciso) sui PC con almeno 4 core, *small* (circa 190 MB) sui PC più deboli, così la risposta resta veloce. Mingo misura comunque quanto ci mette: se sul tuo PC la voce precisa impiega più di 8 secondi a frase per tre volte di fila, passa da sola a quella veloce (e te lo dice nelle Novità).

### Google Drive e ponte tra due IA

Con Drive collegato (Impostazioni ⚙️ → Google Drive → Collega) Mingo:
- carica file nella cartella **Mingo** del tuo Drive («carica su drive il contratto», o il pulsante «Drive» accanto a un file trovato);
- usa la cartella nascosta dell'app come **ponte** con un'altra IA (il «fratello minore» sul telefono o un altro PC con Mingo): messaggi `task`, `note`, `memory`, `reply`, un file JSON per messaggio, mai modificato. Da remoto si può solo leggere e cercare (e farsi mandare un file su Drive): niente spostamenti o programmi chiusi.

Permessi usati: solo `drive.file` e `drive.appdata` (Mingo vede solo i file che crea lui). Il token è cifrato con DPAPI di Windows.

Per attivarlo nella build servono due *repository secrets* su GitHub, `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET`, di un client OAuth di tipo **App desktop** creato su Google Cloud Console (progetto con Google Drive API attiva).

## Cosa fa

| | Funzione | Esempio | Serve l'IA? |
|---|---|---|---|
| 🔎 | **Trova file in un attimo** anche senza il nome esatto: perdona plurali ed errori di battitura, capisce le parole di tutti i giorni (luce → Enel, busta paga → cedolino), guarda le cartelle e mette in cima i file più probabili | «trovami la bolletta della luce di marzo» | No |
| 🧹 | **Mette in ordine** Download, Desktop e Documenti per argomento (Bollette, Banca, Salute…), con un solo «Annulla»; il desktop resta pieno ma raggruppato | «metti in ordine download, desktop e documenti», «riordina tutto», «sistema il desktop» | No |
| 👯 | **Trova i file doppi** (contenuto identico, non solo nome) e mette da parte le copie | «trova i file doppi» | No |
| 💾 | **Spazio su disco**: file più grandi, vecchi installer, file temporanei | «libera spazio» | No |
| 🐢 | **PC lento**: programmi più pesanti (con pulsante Chiudi), consigli chiari, programmi all'avvio | «il pc è lento» | No |
| 🛡️ | **Siti truffa**: riconosce i siti che imitano Poste, banche, Amazon, PayPal, corrieri… | «è sicuro poste-ita1iane.com?» | No |
| 📥 | **Sorveglia i download**: avvisa subito se scarichi un file pericoloso (es. `fattura.pdf.exe`) e lo fa controllare a Windows Defender | automatico | No |
| 🌐 | **Browser al posto tuo**: cerca su internet, apre siti solo dopo averli controllati, legge e riassume una pagina | «riassumi https://…» | Sì (riassunto) |
| ✍️ | **Scrittura**: corregge errori, trova le frasi che possono essere fraintese, rende un testo più formale o più semplice | «correggi un testo» | Sì |
| 🎓 | **Lezioni, riunioni, interrogazioni**: «trascrivi la lezione di storia» ascolta il microfono, l'audio del PC (videolezioni, Teams/Zoom) o tutti e due e scrive tutto dal vivo (anche una voce lontana dal microfono: si scarta solo il silenzio), con l'orario, in un file nella memoria di Mingo. Alla fine: riassunto, punti chiave e parole da sapere; poi «interrogami» fa le domande e valuta le risposte; «cosa vuol dire …» spiega una parola usando la lezione | «trascrivi la lezione», «interrogami» | Sì (riassunto, domande) |
| 🎙️ | **Dettatura nei documenti**: premi **Ctrl+Alt+D** (o «Detta nel documento» nel menu) e quello che dici viene scritto nel programma aperto (Word, email, Blocco note…), frase per frase. Comandi a voce: «a capo», «nuovo paragrafo», «virgola», «punto», «cancella», «fine dettatura» | Ctrl+Alt+D | No |
| ✅ | **Correzione in qualsiasi programma**: selezioni il testo, premi **Ctrl+Alt+C** e viene sostituito con la versione corretta (Ctrl+Z per tornare indietro) | Ctrl+Alt+C | Sì |
| ✅ | **Correggi il file aperto**: Mingo capisce da solo su quale documento stai lavorando (anche tra più finestre Word), chiede «Vuoi modificare …?» e corregge errori, stile e concetti sbagliati (evidenziati con un commento) | Menu, «correggi il file aperto» | Sì |
| ✅ | **Correggi e schematizza**: gli appunti presi di fretta diventano appunti da studiare (titoli, punti, dettagli), con i concetti capiti male corretti e segnati in «Da ricontrollare» | Menu, «schematizza» | Sì |
| ✅ | **Correzione live in Word, Obsidian, VS Code, Notepad++, Typora**: ogni frase finita viene corretta appena ti fermi, mai quella che stai scrivendo; nei file Markdown codice, link e tag restano intatti | Menu, «correggimi mentre scrivo» | Sì |
| ✅ | **Correzione nei file**: Word (.docx), LibreOffice (.odt), PowerPoint (.pptx), Markdown (.md) e testo (.txt), con la formattazione intatta e *Annulla* | «correggi il file relazione» | Sì |
| ✅ | **Si adatta al PC**: sceglie IA, voce e memoria da core e RAM (dai 12 GB un'IA più intelligente, Qwen3-4B Instruct: nelle prove 14 concetti sbagliati su 14 e 20 errori comuni su 21), motori a bassa priorità con un core sempre libero, metà dei core a batteria, IA leggera se la memoria è poca; se un modello è lento lo misura e passa da solo a quello leggero. Profilo scelto a mano in Impostazioni → Prestazioni | Automatico | Sì |
| 🧠 | **Memoria** in file Markdown compatibili con **Obsidian** (`Documenti\Mingo`) | «ricorda che le fatture sono in C:\Lavoro\Fatture» | No |
| 🕒 | **Vita di tutti i giorni**: ora, che giorno è, quanto manca a una data o a una festa, calcoli e percentuali, conversioni (km, kg, °C…) | «quanti giorni mancano a Natale?», «quanto fa il 22% di 350?» | No |
| ⏰ | **Timer e promemoria** che suonano anche dopo un riavvio | «ricordami tra 10 minuti di togliere la pasta», «sveglia alle 7» | No |
| 🌦️ | **Meteo** di oggi, domani o della settimana (Open-Meteo: niente account, esce solo il nome della città) | «abito a Bologna», «domani piove?» | No |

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
├── app.py          avvio, finestra nativa (pywebview + WebView2 già presente in Windows)
├── server.py       API locale su 127.0.0.1 con token segreto per sessione
├── assistant.py    orchestratore: comando → strumento → risposta
├── router.py       comandi italiani riconosciuti con regole (istantaneo, zero IA)
├── llm.py          llama.cpp (llama-server) avviato solo quando serve, spento dopo 10 min
├── actions.py      registro azioni + Annulla (SQLite)
├── memory.py       memoria in Markdown/Obsidian
├── tools/          files, system, security, browser, writing
└── ui/             interfaccia HTML/CSS/JS
```

**Principio: modello piccolo + strumenti deterministici.** I comandi comuni sono riconosciuti da regole (risposta immediata). Solo le frasi non riconosciute passano all'IA, che può scegliere **unicamente da una lista chiusa di azioni** (output JSON vincolato): non può inventare azioni pericolose. Le azioni sono codice normale, testato, con log e annulla.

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
- [ ] Scegliere nome e voce con cui risponde.
- [ ] Scegliere il carattere delle risposte (più breve, più scherzoso, più formale).

## Da fare / da verificare

- **Modello IA**: di default `Qwen3-1.7B` quantizzato Q4_K_M (~1,1 GB, licenza Apache 2.0) scaricato da Hugging Face. L'indirizzo è in `mingo/config.py` e va verificato al primo test reale (dall'ambiente di sviluppo non era raggiungibile), aggiungendo anche il codice `sha256` del file.
- **Tabella e/è, a/ha, li/gli** (`mingo/tools/omofoni.json.gz`): imparata da `packaging/italian_corpus.py` su circa 800 000 frasi italiane di [Tatoeba](https://tatoeba.org) (licenza CC BY 2.0 FR); contiene solo le decisioni, non le frasi.
- **Dizionario italiano di LibreOffice** (`mingo/tools/hunspell/`, LibreItalia, licenza GPL 3, letto con `spylls`): dice se una parola esiste in tutte le sue forme (verbi coniugati compresi).
- **Editor del Quaderno**: TipTap e ProseMirror (licenza MIT) con tiptap-markdown, uniti in `mingo/ui/vendor/editor.js` da `packaging/editor` (`npm ci && npm run build`).
- **Silero VAD** (`silero-vad-lite`, licenza MIT): riconosce la voce dal rumore nella trascrizione dal vivo e nei comandi vocali.
- **Firma del codice**: senza certificato, Windows SmartScreen mostra «App sconosciuta». Per il pubblico finale va messo a budget.
- Icona nell'area di notifica e avvio automatico con Windows (per la sorveglianza dei download anche a finestra chiusa).
- Benchmark su un PC reale da 8 GB: tempi di risposta e RAM di picco.
- Fine-tuning del modello sui comandi italiani di Mingo (vedi le note di progetto).


## macOS Monterey (12) — versione desktop di sviluppo

Avvio verificato su macOS **12.7.6 Intel**, con Python 3.15.2 e il backend Cocoa/WKWebView di pywebview 6.2.1.
La finestra Mac è ridimensionabile e rimane aperta quando passi a un'altra applicazione.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m mingo --no-model
```

Dopo aver preparato l'ambiente puoi fare doppio clic su **Avvia Mingo.command**.
Il launcher disattiva i download automatici all'avvio; il pulsante di download nell'app resta disponibile.
Non è un installer autonomo: richiede questa cartella e il suo ambiente `.venv`.

Funzioni portate su Mac: chat e comandi locali, gestione dei file con annullamento,
apertura documenti e visualizzazione nel Finder, memoria, menu/impostazioni,
lettura delle risposte con la voce di sistema (`say`). Le attività periodiche seguono le impostazioni.
Il tema rosa usa la mascotte originale 3D, con sguardo interattivo e battiti delle palpebre;
rispetta «Riduci movimento» e sospende il movimento nelle pagine nascoste.

I dati Mac sono in `~/Library/Application Support/Mingo`; la memoria è in `~/Documents/Mingo`.
Il riconoscimento vocale e l'IA richiedono rispettivamente `whisper-server` e `llama-server`
compatibili con Monterey, oltre ai modelli: non sono inclusi nel launcher e non sono stati
validati in questa configurazione. La lettura delle risposte usa invece la voce già presente su macOS.

Non ancora portati: isola flottante, scorciatoie globali, dettatura/correzione dentro altre app,
controlli Windows Defender/ClickFix, automazioni Word tramite COM e installer Mac firmato.
Le azioni esclusivamente Windows non devono essere considerate equivalenti su Mac.
La compatibilità Apple Silicon deve essere verificata su un Mac dedicato.

Dipendenze native: [pywebview su macOS](https://pywebview.flowrl.com/guide/installation)
e [piattaforme supportate da PyObjC](https://pyobjc.readthedocs.io/en/latest/supported-platforms.html).

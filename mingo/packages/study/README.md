# Studio

## Cosa fa

Aiuta a seguire e ripassare una lezione o una riunione:

- **trascrive dal vivo** («trascrivi la lezione di storia», «prendi appunti della riunione», «Trascrivi dal vivo» nel menu): prima chiede «Scrivo la trascrizione in «Appunti.docx»?» per il documento su cui stai lavorando, con «Sì, scrivi lì», altri documenti probabili e «In un file nuovo». Poi chiede cosa ascoltare: il microfono (lezione in aula), l'audio del PC (video, lezione online) o tutti e due (riunione online). Nel documento scelto scrive in fondo, nel suo formato (Word, .md, .txt, .docx chiuso), prima la data e l'ora in parole e poi ogni frase con il minuto. Scrive sempre anche nella chat e in un file Markdown nella memoria di Mingo (`Documenti\Mingo\Trascrizioni`): se chiudi il documento, la lezione continua lì;
- **scrive giuste le parole del corso**: appena parte, in sottofondo, legge il documento scelto e le slide, i PDF e gli appunti della sua cartella (se la cartella è di un corso, non il Desktop o Documenti), oppure i file che si chiamano come la lezione («biologia»), e dà al riconoscimento vocale i nomi e i termini rari («Robespierre», «girondini», «ATP»). In chat: «Ho preso 23 parole del corso da «Appunti.docx» e da altri 3 file della cartella…». Misurato con 8 frasi di lezione lette da Piper: 29 parole sbagliate su 117 senza, 17 con (`mingo/tools/glossary.py`);
- **in una riunione dice chi parla**: con microfono e audio del PC insieme le due voci restano separate e ogni frase è «Io:» o «Altri:». Senza cuffie il microfono sente anche la chiamata dalle casse: quella frase non viene scritta due volte (la riconosce perché ha quasi le stesse parole di ciò che l'audio del PC ha detto nello stesso momento). Non serve registrare la propria voce;
- **mentre ascolta puoi segnare** la frase che stai sentendo come «⭐ Importante» o «❓ Non ho capito» e mettere nel testo la **foto della slide** sullo schermo: con i pulsanti sotto la trascrizione in chat, oppure da qualsiasi programma con Ctrl+Alt+I, Ctrl+Alt+N e Ctrl+Alt+F. Il segno va sulla frase detta in quel momento (o su quella appena finita, se premi entro 4 secondi dalla fine) anche se la trascrizione è un po' indietro. La foto è della finestra che stavi guardando prima (il browser con la lezione, PowerPoint, il PDF), non di Mingo né del documento in cui scrive, anche se è coperta da altre finestre; senza una finestra adatta, dello schermo intero;
- alla fine, con l'IA, fa il **riassunto** con i punti chiave e le parole da sapere, e lo aggiunge in fondo al file («riassumi la lezione» lo rifà);
- alla fine propone «**Spiegami i punti che non ho capito**»: l'IA spiega ogni frase segnata ❓ con quello che è stato detto subito prima e dopo. La trascrizione nel tuo documento resta com'è stata detta: Mingo non la trasforma in appunti o schemi;
- **ti interroga** («interrogami»): 5 domande sulla lezione, giudica ogni risposta (giusta, quasi, non proprio) e alla fine dice quante ne hai fatte bene; «salta», «non lo so» e «basta» funzionano durante l'interrogazione;
- **spiega una parola** («cosa vuol dire entropia?»), tenendo conto di come è stata usata nella lezione, se c'è.

È un pacchetto **extra** (regole, `do_`, `act_`). Prima tutto questo era in `assistant.py` e i comandi all'IA in `tools/study.py` (ora sono in `__init__.py` del pacchetto). Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

Resta nel **nucleo** il motore della trascrizione, `mingo/audio/live.py` (`LiveSession`: ascolto, taglio delle frasi, file Markdown), come il motore della dettatura: il microfono è uno solo e lo guardano anche l'ascolto della domanda, l'isola e i check su Windows (`packaging/vad_check.py`, `windows_check.py`). Il nucleo legge `core.state["study"]["live"]` per dire «Il microfono sta trascrivendo la lezione», per l'isola («Trascrivo «…» · 12:30»), per la pagina iniziale e il menu (`live_status`).

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «trascrivi la lezione di storia», «prendi appunti della riunione», «trascrivi dal vivo» | `live_start` | «Scrivo la trascrizione in «…»?» se c'è un documento aperto o recente, poi «Cosa devo ascoltare?» con tre pulsanti (saltata se la frase lo dice: «videochiamata», «video», «in aula») |
| «ferma la trascrizione», «basta ascoltare» | `live_stop` | «Fermo la trascrizione: finisco le ultime frasi e poi preparo il riassunto.» |
| «riassumi la lezione», «punti chiave della riunione» | `live_summary` | il riassunto, i «Punti chiave», le «Parole da sapere», «Interrogami» |
| «interrogami», «fammi qualche domanda», «mettimi alla prova» | `quiz_start` | «Ti interrogo su «…»: 5 domande…» e la prima domanda |
| durante l'interrogazione: la risposta, «salta», «non lo so», «basta» | (nessun intent: `do_quiz_answer`) | il giudizio e la domanda dopo, oppure il risultato finale |
| «cosa vuol dire entropia?», «spiegami cos'è la fotosintesi» | `explain` | «**entropia**: …» |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «riassumi: <testo incollato>» | `write` di `documents`: `route_study` scarta «riassumi:» seguito da un testo |
| «sistemami gli appunti» | `doc_work` di `documents` (viene prima in `RULES`) |
| «ferma la correzione» | `doc_live_stop` di `documents` |
| «il microfono non funziona» | il problema `mic` di `audio_video` (`rule_fix_pc` viene prima) |

## Regole e posizione in RULES

La regola `rule_study` è in `__init__.py` (le regex di prima, spostate da `router.py`, dove era `route_study`); `router.RULES` la mette in ordine, segnata `"study"`, dopo `rule_documents` e prima di `rule_help` di `conversation`. Durante l'interrogazione `do_quiz_answer` usa `rule_study` per lasciar passare un'altra richiesta di studio («ferma la trascrizione», «interrogami» di nuovo).

## Intent e pulsanti

- `do_live_start(text, source)`, `do_live_stop`, `do_live_summary`, `do_quiz_start`, `do_explain(term)`.
- `do_quiz_answer(text)`: non è un intent. `Assistant.handle` lo chiede per primo a ogni frase (`packages.find`): se c'è un'interrogazione aperta prende la risposta, altrimenti restituisce `None` e la frase va alle regole come sempre.
- `act_live_start(source, title, place)`: «Sì, scrivi lì», «No, in «…»», «In un file nuovo» (`source` ancora `None`: poi chiede cosa ascoltare), «Il microfono (lezione in aula)», «L'audio del PC (video, lezione online)», «Tutti e due (riunione online)», «Usa il microfono». `place` è un documento di `places_to_write`, oppure `{"kind": "new"}` o `None` per il solo file nella memoria di Mingo. `act_live_stop`: «Ferma» e «Ferma la trascrizione» (anche dal menu dell'app).
- `act_live_mark(kind, from_key)`: «⭐ Importante» (`important`) e «❓ Non ho capito» (`unclear`), anche Ctrl+Alt+I e Ctrl+Alt+N (`app.py`). `act_live_picture(from_key)`: «📷 Foto della slide», anche Ctrl+Alt+F. Rispondono in silenzio con un evento `live_note` («⭐ Segnato «Importante» alle 12:34») e, dalla tastiera, con un avviso. `act_live_unclear`: «Spiegami i punti che non ho capito».

Usa il pulsante `chat` del nucleo («Interrogami», «Ancora domande») e `open_file` di `files` («Apri il file»): se `files` è spento, il pulsante lo dice.

## Uso dell'IA

La trascrizione non usa l'IA, solo la voce (`core.whisper`). Riassunto, interrogazione e «cosa vuol dire» sì: senza IA rispondono con il pulsante per scaricarla (`core.llm_missing`, `core.llm_download_block()`). I comandi all'IA sono in `__init__.py` con lo schema JSON di ogni risposta: `NOTE_SYSTEM` (appunti a pezzi di 1100 parole), `SUMMARY_SYSTEM`, `QUESTIONS_SYSTEM`, `GRADE_SYSTEM`, `EXPLAIN_SYSTEM`, `UNCLEAR_SYSTEM` (un punto «non ho capito» con le frasi intorno). Il ripiego IA del router può scegliere `live_start`, `live_stop`, `live_summary`, `quiz_start`, `explain` (`router.LLM_INTENTS`).

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

`places_to_write` e `writer_for` di `documents` (con `core.tool`): quali documenti proporre e come scriverci. Se `documents` è spento, la trascrizione va solo nel file nella memoria di Mingo, come prima. Dal nucleo: `core.llm`, `core.llm_missing()`, `core.llm_download_block()`, `core.whisper`, `core.recorder`, `core.dictation` (il microfono è già in uso?), `core.memory.root` (la cartella delle trascrizioni), `core.events`, `core.notify`, `core.on_dictation()` (l'icona vicino all'orologio diventa rossa mentre ascolta), `core.state`; il motore `mingo/audio/live.py`; `mingo/tools/glossary.py` (le parole del corso); `core.index` (i file che si chiamano come la lezione, il percorso del documento Word); `core.foreground.history` e `desktop/winsys.py` (`window_info`, `window_picture`) per la foto della slide; `finder.STOP` per scegliere le frasi della lezione che parlano della domanda.

## Impostazioni e lavori automatici

Nessuna impostazione (`SETTINGS = {}`) e nessun lavoro automatico (`JOBS = {}`).

Lo stato sta in `core.state["study"]`: `live` (la trascrizione in corso), `last_lesson` (titolo, file, testo, riassunto e punti «non ho capito» dell'ultima) e `quiz` (l'interrogazione aperta). Si perde alla chiusura di Mingo: la trascrizione resta nel file.

## Novità ed eventi

Nessuna Novità. Eventi nella chat: `live_state` (acceso o spento), `live_line` (ogni frase, con l'ora e quante frasi aspettano), `live_info` («preparo il riassunto…», le parole del corso), `live_note` (conferma di un segno o di una foto), `live_done` (la risposta finale con il riassunto). Notifiche di Windows: «Trascrizione salvata», «Trascrizione interrotta».

## Cosa si può annullare

Niente da annullare: nel documento scelto aggiunge solo in fondo (in Word, Ctrl+Z). Scrive il suo file nuovo in `Trascrizioni` (e ci aggiunge il riassunto in fondo); le foto delle slide vanno in «<trascrizione> - immagini» accanto.

## Telefono

Niente: nessuno di questi intent è in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`). Dal telefono si risponde «Questo lo posso fare solo dal PC».

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_live.py tests/test_problems.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`tests/test_glossary.py` prova le parole del corso (solo quelle rare, mai un errore di battitura degli appunti, tutte le slide lette, le cartelle generiche escluse, il messaggio in chat). `tests/test_live_marks.py` prova i segni sulla frase giusta (durante, subito dopo, nella pausa, già scritta), la foto dopo la frase del suo momento e dalla finestra giusta, i formati di ogni scrittore e «Spiegami i punti che non ho capito». `tests/test_live.py` prova anche «Io»/«Altri» e l'eco della chiamata lasciata fuori. `tests/test_live_document.py` prova il documento proposto e quelli lasciati fuori, i formati .md, .txt e .docx chiuso, data e ora per prime e la lezione che continua nella copia se il documento si chiude. `packaging/windows_check.py` scrive davvero in un documento aperto in Word e in un .docx chiuso, se Word è installato, con i segni, i colori e la foto della slide (2026-12-02: tutti e due a posto, la foto larga quanto la pagina). `tests/test_live.py` prova le frasi, la trascrizione con una voce finta, il riassunto e l'interrogazione con un'IA finta, l'IA che si ferma durante l'interrogazione e la riunione senza audio del PC (nessun microfono vero: `LiveSession.start` è finto). `test_the_study_package_switched_off` (in `tests/test_problems.py`) prova frasi e pulsanti con il pacchetto spento, e che un'interrogazione rimasta aperta non prenda la chat. Su Windows: `packaging/vad_check.py` e `windows_check.py` provano il motore (`audio/live.py`).

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografia del router identica; parole di `heard` invariate.

## Limiti noti

- Il menu dell'app mostra «Ferma la trascrizione» solo mentre trascrive, quindi mai a pacchetto spento.
- Una sola trascrizione alla volta; l'audio del PC si ascolta solo su Windows (WASAPI).
- Se scrivi anche tu in fondo allo stesso documento mentre trascrive, le tue righe e le sue si alternano.
- In un documento aperto in Word Mingo non salva al posto tuo: alla fine ricorda di farlo (la copia nella memoria di Mingo c'è comunque).
- Nel Blocco note scrive dentro la finestra (senza prendere la tastiera: il cursore resta dov'era), ma solo nella scheda davanti: se sei su un'altra scheda le frasi aspettano; alla fine va salvato (Ctrl+S). Negli altri programmi che non ricaricano il file (VS Code, Notepad++) non scrive mentre il file è aperto.
- Il riassunto finale va solo nel file nella memoria di Mingo, non nel tuo documento.
- «Io»/«Altri» funziona con microfono e audio del PC insieme. In aula, solo con il microfono, le voci non si distinguono: servirebbe un modello che riconosce le persone.
- Le parole del corso aiutano molto se sono quelle dette davvero: dalle slide di tutto il corso ne arrivano anche di altre lezioni, e l'aiuto è minore (misurato: 9 errori su 117 con le sole parole dette, 17 con l'elenco realistico, 29 senza).
- Ctrl+Alt+I, N e F sono di Mingo sempre, anche quando non trascrive (allora dicono «Non sto trascrivendo niente»). In Word Ctrl+Alt+I, N e F hanno già un uso (anteprima di stampa, visualizzazione bozza, nota a piè di pagina), come già Ctrl+Alt+D: mentre Mingo è acceso valgono quelli di Mingo.
- Riassunto e interrogazione valgono per l'ultima lezione di questa sessione di Mingo: dopo un riavvio bisogna trascriverla di nuovo.

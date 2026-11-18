# Studio

## Cosa fa

Aiuta a seguire e ripassare una lezione o una riunione:

- **trascrive dal vivo** («trascrivi la lezione di storia», «prendi appunti della riunione»): ascolta il microfono (lezione in aula), l'audio del PC (video, lezione online) o tutti e due (riunione online), scrive ogni frase con l'ora nella chat e in un file Markdown nella memoria di Mingo (`Documenti\Mingo\Trascrizioni`);
- alla fine, con l'IA, fa il **riassunto** con i punti chiave e le parole da sapere, e lo aggiunge in fondo al file («riassumi la lezione» lo rifà);
- **ti interroga** («interrogami»): 5 domande sulla lezione, giudica ogni risposta (giusta, quasi, non proprio) e alla fine dice quante ne hai fatte bene; «salta», «non lo so» e «basta» funzionano durante l'interrogazione;
- **spiega una parola** («cosa vuol dire entropia?»), tenendo conto di come è stata usata nella lezione, se c'è.

È un pacchetto **extra** (regole, `do_`, `act_`). Prima tutto questo era in `assistant.py` e i comandi all'IA in `tools/study.py` (ora sono in `__init__.py` del pacchetto). Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

Resta nel **nucleo** il motore della trascrizione, `mingo/audio/live.py` (`LiveSession`: ascolto, taglio delle frasi, file Markdown), come il motore della dettatura: il microfono è uno solo e lo guardano anche l'ascolto della domanda, l'isola e i check su Windows (`packaging/vad_check.py`, `windows_check.py`). Il nucleo legge `core.state["study"]["live"]` per dire «Il microfono sta trascrivendo la lezione», per l'isola («Trascrivo «…» · 12:30»), per la pagina iniziale e il menu (`live_status`).

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «trascrivi la lezione di storia», «prendi appunti della riunione», «trascrivi dal vivo» | `live_start` | «Cosa devo ascoltare?» con tre pulsanti, oppure parte subito se la frase lo dice («videochiamata», «video», «in aula») |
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

La regola è ancora scritta in `router.py` (regex non cambiate): `rule_study` → `route_study`, segnata `"study"` in `router.RULES`, dopo `rule_documents` e prima di `rule_help` di `conversation`. Durante l'interrogazione `do_quiz_answer` usa `route_study` per lasciar passare un'altra richiesta di studio («ferma la trascrizione», «interrogami» di nuovo).

## Intent e pulsanti

- `do_live_start(text, source)`, `do_live_stop`, `do_live_summary`, `do_quiz_start`, `do_explain(term)`.
- `do_quiz_answer(text)`: non è un intent. `Assistant.handle` lo chiede per primo a ogni frase (`packages.find`): se c'è un'interrogazione aperta prende la risposta, altrimenti restituisce `None` e la frase va alle regole come sempre.
- `act_live_start(source, title)`: «Il microfono (lezione in aula)», «L'audio del PC (video, lezione online)», «Tutti e due (riunione online)», «Usa il microfono». `act_live_stop`: «Ferma» e «Ferma la trascrizione» (anche dal menu dell'app).

Usa il pulsante `chat` del nucleo («Interrogami», «Ancora domande») e `open_file` di `files` («Apri il file»): se `files` è spento, il pulsante lo dice.

## Uso dell'IA

La trascrizione non usa l'IA, solo la voce (`core.whisper`). Riassunto, interrogazione e «cosa vuol dire» sì: senza IA rispondono con il pulsante per scaricarla (`core.llm_missing`, `core.llm_download_block()`). I comandi all'IA sono in `__init__.py` con lo schema JSON di ogni risposta: `NOTE_SYSTEM` (appunti a pezzi di 1100 parole), `SUMMARY_SYSTEM`, `QUESTIONS_SYSTEM`, `GRADE_SYSTEM`, `EXPLAIN_SYSTEM`. Il ripiego IA del router può scegliere `live_start`, `live_stop`, `live_summary`, `quiz_start`, `explain` (`router.LLM_INTENTS`).

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo: `core.llm`, `core.llm_missing()`, `core.llm_download_block()`, `core.whisper`, `core.recorder`, `core.dictation` (il microfono è già in uso?), `core.memory.root` (la cartella delle trascrizioni), `core.events`, `core.notify`, `core.on_dictation()` (l'icona vicino all'orologio diventa rossa mentre ascolta), `core.state`; il motore `mingo/audio/live.py`; `finder.STOP` per scegliere le frasi della lezione che parlano della domanda.

## Impostazioni e lavori automatici

Nessuna impostazione (`SETTINGS = {}`) e nessun lavoro automatico (`JOBS = {}`).

Lo stato sta in `core.state["study"]`: `live` (la trascrizione in corso), `last_lesson` (titolo, file, testo e riassunto dell'ultima) e `quiz` (l'interrogazione aperta). Si perde alla chiusura di Mingo: la trascrizione resta nel file.

## Novità ed eventi

Nessuna Novità. Eventi nella chat: `live_state` (acceso o spento), `live_line` (ogni frase, con l'ora e quante frasi aspettano), `live_info` («preparo il riassunto…»), `live_done` (la risposta finale con il riassunto). Notifiche di Windows: «Trascrizione salvata», «Trascrizione interrotta».

## Cosa si può annullare

Niente da annullare: non cambia file dell'utente. Scrive solo il suo file nuovo in `Trascrizioni` (e ci aggiunge il riassunto in fondo).

## Telefono

Niente: nessuno di questi intent è in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`). Dal telefono si risponde «Questo lo posso fare solo dal PC».

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_live.py tests/test_problems.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`tests/test_live.py` prova le frasi, la trascrizione con una voce finta, il riassunto e l'interrogazione con un'IA finta, l'IA che si ferma durante l'interrogazione e la riunione senza audio del PC (nessun microfono vero: `LiveSession.start` è finto). `test_the_study_package_switched_off` (in `tests/test_problems.py`) prova frasi e pulsanti con il pacchetto spento, e che un'interrogazione rimasta aperta non prenda la chat. Su Windows: `packaging/vad_check.py` e `windows_check.py` provano il motore (`audio/live.py`).

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografia del router identica; parole di `heard` invariate.

## Limiti noti

- La regola è ancora in `router.py`, non nel pacchetto.
- Il menu dell'app mostra «Ferma la trascrizione» solo mentre trascrive, quindi mai a pacchetto spento.
- Una sola trascrizione alla volta; l'audio del PC si ascolta solo su Windows (WASAPI).
- Riassunto e interrogazione valgono per l'ultima lezione di questa sessione di Mingo: dopo un riavvio bisogna trascriverla di nuovo.

# Come Mingo capisce una richiesta

La frase passa prima da regole scritte a mano, poi dal modello minuscolo (`mingo/understanding/classifier.py`, 1,3 MB, agisce solo se è sicuro); l'LLM (Qwen3 su llama.cpp, in locale) entra solo se nessuna regola la riconosce, e può scegliere solo tra le azioni dei pacchetti accesi. Prima delle regole Mingo divide la frase se contiene più richieste (passo 4b) e riscrive il modo di chiedere come un ordine (passo 5c).

```mermaid
flowchart TB
    Voce["Voce<br/>VAD, Whisper, pulizia"] --> Q
    Testo["Testo<br/>dalla chat"] --> Q
    Q{"Quiz in corso o «aprilo»?"} -- sì --> Subito["Risposta immediata<br/>voto al quiz, apre il file mostrato"]
    Q -- no --> Piu{"Più richieste in una frase?<br/>«apri spotify e alza il volume»"}
    Piu -- sì --> Tutte["Ogni pezzo capito da solo<br/>le risposte unite in una"]
    Piu -- no --> Pulizia["Pulizia della frase<br/>riempitivi, «uai fai» → wifi, numeri"]
    Pulizia --> Forma["Forma della richiesta<br/>«potresti cercarmi la bolletta?» → «cerca la bolletta»"]
    Forma --> R{"Regola o guida?"}
    R -- sì --> Strumento["Strumento senza IA<br/>file, PC, meteo, guide"]
    R -- no --> M{"Modello minuscolo<br/>sicuro ≥ 0,95?"}
    M -- sì, azione non rischiosa --> Strumento
    M -- no --> L{"LLM presente?"}
    L -- no --> Scarica["«Intendi…?» con le 3 ipotesi del modello<br/>e pulsante «scarica l'IA»"]
    L -- sì --> LLM["LLM sceglie 1 azione dei pacchetti accesi<br/>JSON vincolato, temperatura 0"]
    LLM --> V{"Azione valida?"}
    V -- no --> NonCapito["Non ho capito<br/>esempi di frasi"]
    V -- sì --> K{"Il modello minuscolo<br/>è d'accordo?"}
    K -- sì --> Esegue["Esegue l'azione"]
    K -- no --> Chiede["«Intendi una di queste?»"]
    style Strumento stroke-width:3px
```

Ogni ramo finisce con testo e pulsanti; nell'isola la risposta viene anche letta ad alta voce.

## Passo per passo

1. **Ingresso.** Chat → `POST /api/chat` → `Assistant.handle()`. Voce dalla chat → `/api/voice` → `listen()` → il testo torna alla chat. Voce dall'isola → `voice_turn()` → `handle(voice_mode=True)`.
2. **Audio** (`voice.py`). 16 kHz mono, blocchi da 100 ms. Silero VAD ≥ 0,5 e livello > 1,5 × rumore = sta parlando. Pause lunghe accorciate a 0,8 s, guadagno normalizzato. Chat: si ferma dopo 1,6 s di silenzio.
3. **Whisper** (`Whisper.transcribe`). `language=it`, `temperature=0`, beam 2 (isola) o 5, prompt con le parole di Mingo per guidare la grafia. `clean_transcript` toglie le frasi inventate dal silenzio («sottotitoli a cura di…», «grazie per la visione»).
4. **Quiz / seguito.** Se c'è un'interrogazione in corso la frase è una risposta. Se Mingo ha appena mostrato file e la frase ha al massimo 6 parole: «aprilo», «il secondo», «l'ultima».
4b. **Più richieste in una frase** (`router.route_many`, `asking.splits`, `Assistant._run_many`). «apri spotify e alza il volume», «che ore sono e che tempo fa?», «spegni il wifi e il bluetooth» (il verbo detto una volta vale per tutti e due): ogni pezzo passa da `router.route` da solo, Mingo li esegue in ordine e unisce le risposte (`answer.together`). La frase si divide solo se il primo pezzo è una richiesta che finisce lì (`asking.ENDS_THERE`: azioni del PC dette come ordine, ora, meteo, calcoli…) e il secondo è una richiesta vera (non un saluto, un «non fare», né «scrivi ciao», che scriverebbe nella finestra di prima). Restano intere «ricordami di comprare il pane e il latte», «cerca il file di mario e luigi», «fai uno screenshot e mandalo sul telefono» (il «-lo» si appoggia al primo pezzo), «spegni il bluetooth e il wifi non va». Una richiesta ripetuta si esegue una volta. Oltre 40 parole la frase non si divide. Le parole che uniscono i pezzi («poi», «anche») non contano come rimandi alla conversazione (`asking.unjoined`).
4c. **Una frase che si appoggia alla conversazione** (`context.refers`, `Assistant._llm_route(with_context=True)`). «correggilo», «quello di prima», «anche l'altro»: se c'è già stato uno scambio e l'IA è pronta, la legge per prima con gli ultimi 4 scambi e i file nominati. Se l'IA risponde `chat`, decidono le regole.
5. **Pulizia** (`heard.fix`, `heard.swaps`, `router.clean`). Toglie «ehm», «per favore», parole ripetute; «daunload» → download, «u s b» → usb, «vetnola» → ventola, «cetca» → cerca; numeri scritti in lettere → cifre.
5b. **Quello che la persona ha insegnato** (`Assistant._learnt`, `mingo/understanding/learned.py`). Se ha già scelto un pulsante «Intendi…?» dopo aver detto le stesse parole (stesse radici, in qualsiasi ordine, senza «Mingo», articoli e simili), Mingo fa subito quella scelta, con sotto il pulsante «Non intendevo questo» (`act_unlearn`). Le scelte stanno solo su questo PC, in `capito.json` nella cartella dei dati, come radici delle parole e non come frase; al massimo 500. Le azioni rischiose non si imparano mai.
5c. **La forma della richiesta** (`mingo/understanding/asking.py`, dentro `router.route`). Le regole conoscono l'ordine all'imperativo; `asking.as_order` riscrive prima ogni altro modo di chiedere: «potresti cercarmi la bolletta?», «mi trovi la bolletta?», «vorrei che mi trovassi la bolletta», «ho bisogno di trovare la bolletta», «cercare la bolletta» → «cerca la bolletta». Cambia solo il modo di chiedere: il nome di un file o il fatto da ricordare restano come detti. Le regole provano prima l'ordine, poi la frase com'era: se l'ordine non porta a niente, tutto resta come prima. Restano come sono una domanda per sapere («devo spegnere il computer ogni sera?»), un racconto («devo mandare la foto ma non so come»), «sai aprire i pdf?» e «ti ricordi…?»; «voglio togliere quel programma» resta la guida. Un ordine di non fare («non aprire word», «non voglio che fai uno screenshot», «non devi alzare il volume») non esegue niente (`asking.says_not` → `dont_act`), tranne «non dire…», che è un fatto da ricordare. Un verbo nuovo è una riga in `asking.VERBS`.
6. **Regole** (`router._route`), in ordine, vince la prima — vedi tabella sotto. Se nessuna risponde: le 65 guide «come si fa» (`HOWTO` dei pacchetti, provate da `howto.py` nell'ordine `howto.ORDER`).
6b. **Il dubbio** (`Assistant._doubt`, `classifier.doubts`). Se le regole hanno risposto ma il modello minuscolo è sicuro di un'altra cosa (prima scelta ≥ 0,5 e almeno 10 volte più probabile della risposta delle regole), Mingo non esegue e chiede «Intendi una di queste?» con due pulsanti: la scelta del modello (`act_guess`) e quella delle regole (`act_as_said`). Non succede per le frasi sotto le 3 parole, per gli ordini negati, per le etichette che il modello non conosce, se una delle due è in un pacchetto spento, o se la persona ha già detto che le regole avevano ragione per quelle parole. Esempio: «è comparsa una schermata blu» → screenshot per le regole, schermata blu per il modello.
7. **Modello minuscolo** (`Assistant._guess`, `mingo/understanding/classifier.py`). Legge la frase già tradotta nelle parole di Mingo (`plain.py`): vettori statici delle parole + radici delle parole → regressione logistica, in puro Python, circa 7 ms. Si addestra con `packaging/train_classifier.py` sulle frasi di `packaging/data/frasi_di_tutti.txt`. Agisce solo con sicurezza ≥ 0,95, mai su un ordine negato («non abbassare il volume», `classifier.told_not_to`) e mai sulle azioni rischiose (spegni, riavvia, sospendi, blocca, svuota cestino, Wi-Fi e Bluetooth spenti) né su quelle che chiedono un dettaglio (volume a un numero, quale app). Se non è sicuro, la risposta «Non ho capito» mostra le sue 3 ipotesi come pulsanti «Intendi…?» (`act_guess`), con per prima la scelta fatta per una frase molto simile (`learned.close`); il pulsante scelto viene ricordato (passo 5b). Prova e numeri: [piani/modelli-specifici.md](piani/modelli-specifici.md).
8. **LLM** (`Assistant._llm_route`). Prompt e schema dal catalogo dei pacchetti accesi (`catalog.available`, vedi [addon.md](addon.md)): `llm.chat(catalog.system(skills), frase, max_tokens=120, temperature=0, schema=catalog.schema(skills))` → `{"intent", "arg"}`. Se le parole chiave delle note sono sicure (2+) si salta questo passo e si va a `chat`. `intent_from_llm` valida: senza argomento utile → non capito; `fix_pc` ripassa da `problems.match` (o un id di `problems.for_ai()`); `write` con meno di 4 parole → `chat`.
8b. **Il controllo sull'azione dell'IA** (`Assistant._check_ai`). Da sola l'IA sbaglia azione circa una volta su tre («zittisci il computer» → chiudi un programma). La sua azione parte solo se il modello minuscolo la ha tra le sue prime 3 scelte, o se il modello non conosce quel tipo di azione (le note, `write`). Un'azione del PC che le regole non hanno riconosciuto non parte mai da sola. Altrimenti Mingo chiede «Intendi una di queste?» con la scelta dell'IA, quella del modello e «Nessuna: rispondimi e basta». Un ordine di non fare non viene mai eseguito.
9. **Esecuzione.** `do_<intent>` dell'Assistant → risposta `{text, blocks, kind}`.
10. **Voce in uscita** (`speech.py`). Toglie markdown e URL, massimo 400 caratteri. Piper «Paola» se presente, altrimenti la voce italiana di Windows.

I comandi dal telefono (ponte Drive, `cloud/bridge.py`) usano solo `router.route()` e solo `REMOTE_INTENTS`: **mai l'LLM**.

## Le regole, in ordine (`router.py`)

| # | Intent | Esempi |
| --- | --- | --- |
| 1 | `undo_last` | «annulla», «torna indietro» |
| 2 | saluti, grazie, come stai | «ciao mingo», «grazie mille» |
| 3 | `create_file` (`compose.py`) | «crea spesa.txt nei documenti e scrivi…» |
| 4 | `howto` lezione | «come faccio uno screenshot» |
| 5 | `pc_do` (`pcdo.py`) | «alza il volume», «spegni il pc tra un'ora», «quanta batteria ho» |
| 6 | `dont_act` | «non toccare niente», «lascia stare il cestino» (gli ordini negati di un'azione di Mingo li prende già il passo 5c) |
| 7 | `fix_pc` (`problems.py` + i `PROBLEMS` dei pacchetti) | «non mi va internet», «le cuffie non si sentono», «la stampante non stampa» |
| 8 | `type_here`, `spell` | «scrivimi Chanel», «come si scrive Chanel» |
| 9 | documenti e conversioni | «correggi il documento aperto», «schematizza gli appunti», «correggimi mentre scrivo», «converti il contratto in pdf» |
| 10 | studio | «trascrivi la lezione», «interrogami», «cosa vuol dire entropia» |
| 11 | `help` | «cosa sai fare» |
| 12 | everyday | promemoria, timer, città, meteo, ora, conto alla rovescia, data, calcoli, conversioni |
| 13 | `send_to_phone`, `drive_upload` | «manda al telefono: …», «carica su drive la bolletta» |
| 14 | memoria | «ricorda che le fatture sono in…», «salva il sito…», «cosa sai di…», «dove ho messo…» |
| 15 | URL | «questo sito è sicuro? …», «riassumi www…», «apri www…» |
| 16 | `web_search` | «cerca su internet orari farmacia» |
| 17 | file e PC | doppioni, riordino, sicurezza, download, spazio, chiudi programma, PC lento |
| 18 | `correct_file`, `write` | «correggi il file relazione.docx», «rendilo più formale: …» |
| 19 | `web_search` domanda | «cerca chi ha vinto lo scudetto», «cerca quando apre la posta»: dopo i controlli del PC, così «cerca cosa rallenta il computer» resta il controllo di Mingo |
| 20 | `find_file` | «trovami il pdf del contratto», «non trovo più il cedolino» |
| 21 | `howto` generico | qualsiasi domanda che corrisponde a una guida |

Fuori dal router: comandi di dettatura («a capo», «virgola», «fine dettatura») e correzione senza IA (`italian.tidy`: accenti → errori comuni → e/è, a/ha → refusi hunspell → maiuscole), usata di default (`ai_correction=False`).

## Dove si usa ancora l'LLM

| Dove | Scopo |
| --- | --- |
| `Assistant._llm_route` | scegliere l'azione (fallback) |
| `do_chat` del pacchetto `conversation` | risposta libera con le note adatte (`mingo/addons/`, [addon.md](addon.md)); 160 token a voce, 400–650 in chat |
| `everyday._fill_info` | riempire «scrivicelo tu» in un file nuovo |
| `recall_by_meaning` del pacchetto `memory` | ricordi per significato, se la ricerca per parole fallisce |
| `everyday.do_read_page` | riassunto di una pagina web |
| `organize._ask_ai` del pacchetto `files` | classificare i file che le parole chiave non riconoscono |
| `writing.rewrite` | riscrivere testo, Ctrl+Alt+C |
| `review.py` del pacchetto `documents` | correzione e schemi con IA (solo se `ai_correction` è attivo) |
| `packages/study` (era `tools/study.py`) | riassunto lezione, domande, voto, spiegazioni |

# Come Mingo capisce una richiesta

Le regole scritte a mano e il modello minuscolo (`mingo/understanding/classifier.py`, 1,3 MB) danno una lettura veloce, ma sono solo una scorciatoia: se la frase si può leggere in un altro modo e l'IA (Qwen3 su llama.cpp, in locale) è pronta, è l'IA che legge tutta la frase e sceglie cosa vuole la persona tra poche letture: quella delle regole, le 3 del modello minuscolo e «rispondere a parole» (passo 6b, decisione del 2026-12-08). Le regole decidono da sole solo quando la frase non si legge in altro modo (un ordine del PC detto chiaro, una richiesta di 3 parole o meno, un «non fare», un testo da correggere) o quando il modello minuscolo, che legge tutta la frase, trova la stessa cosa. Senza IA tutto va come prima: regole, poi modello minuscolo se è sicuro. Le risposte restano quelle scritte (guide, controlli del PC): cambia solo il modo di capire. Prima delle regole Mingo divide la frase se contiene più richieste (passo 4b) e riscrive il modo di chiedere come un ordine (passo 5c).

```mermaid
flowchart TB
    Voce["Voce<br/>VAD, Whisper, pulizia"] --> Q
    Testo["Testo<br/>dalla chat"] --> Q
    Q{"Quiz in corso o «aprilo»?"} -- sì --> Subito["Risposta immediata<br/>voto al quiz, apre il file mostrato"]
    Q -- no --> Piu{"Più richieste in una frase?<br/>«apri spotify e alza il volume»"}
    Piu -- sì --> Tutte["Ogni pezzo capito da solo<br/>le risposte unite in una"]
    Piu -- no --> Pulizia["Pulizia della frase<br/>riempitivi, «uai fai» → wifi, numeri"]
    Pulizia --> Forma["Forma della richiesta<br/>«potresti cercarmi la bolletta?» → «cerca la bolletta»"]
    Forma --> R["Regole e guide<br/>una lettura veloce, senza IA"]
    R --> S{"La lettura è sicura?<br/>ordine del PC detto chiaro, 3 parole o meno,<br/>«non fare», testo da correggere,<br/>o il modello minuscolo trova lo stesso"}
    S -- sì --> Strumento["Strumento senza IA<br/>file, PC, meteo, guide"]
    S -- no --> A{"IA grande pronta?<br/>(con la piccola si guadagna poco)"}
    A -- sì --> Sceglie["L'IA legge tutta la frase e dice un numero:<br/>la lettura delle regole, le 3 del modello minuscolo<br/>(«PC:» davanti a quelle sul computer),<br/>rispondere a parole, nessuna"]
    Sceglie -- una lettura --> Strumento
    Sceglie -- "a parole, ma le regole<br/>hanno letto un'azione" --> Strumento
    Sceglie -- "a parole, o nessuna<br/>senza lettura delle regole" --> Parole["L'IA risponde a parole"]
    Sceglie -- "un ordine del PC<br/>che solo l'IA ha visto" --> Chiede["«Intendi…?»"]
    Sceglie -- "nessuna, con una<br/>lettura delle regole" --> Dubbio["Il dubbio del modello minuscolo,<br/>poi la lettura delle regole"]
    Dubbio --> Strumento
    A -- no --> M{"Le regole hanno una lettura,<br/>o il modello minuscolo è sicuro ≥ 0,95?"}
    M -- sì --> Strumento
    M -- no --> Scarica["«Intendi…?» con le 3 ipotesi del modello<br/>e pulsante «scarica l'IA»"]
    style Strumento stroke-width:3px
```

Ogni ramo finisce con testo e pulsanti; nell'isola la risposta viene anche letta ad alta voce.

## Passo per passo

1. **Ingresso.** Chat → `POST /api/chat` → `Assistant.handle()`. Voce dalla chat → `/api/voice` → `listen()` → il testo torna alla chat. Voce dall'isola → `voice_turn()` → `handle(voice_mode=True)`.
2. **Audio** (`voice.py`). 16 kHz mono, blocchi da 100 ms. Silero VAD ≥ 0,5 e livello > 1,5 × rumore = sta parlando. Pause lunghe accorciate a 0,8 s, guadagno normalizzato. Chat: si ferma dopo 1,6 s di silenzio.
3. **Whisper** (`Whisper.transcribe`). `language=it`, `temperature=0`, beam 2 (isola) o 5, prompt con le parole di Mingo per guidare la grafia. `clean_transcript` toglie le frasi inventate dal silenzio («sottotitoli a cura di…», «grazie per la visione»).
4. **Quiz / seguito.** Se c'è un'interrogazione in corso la frase è una risposta. Se Mingo ha appena mostrato file e la frase ha al massimo 6 parole: «aprilo», «il secondo», «l'ultima».
4b. **Più richieste in una frase** (`router.route_many`, `asking.splits`, `Assistant._run_many`). «apri spotify e alza il volume», «che ore sono e che tempo fa?», «spegni il wifi e il bluetooth» (il verbo detto una volta vale per tutti e due): ogni pezzo passa da `router.route` da solo, Mingo li esegue in ordine e unisce le risposte (`answer.together`). La frase si divide solo se il primo pezzo è una richiesta che finisce lì (`asking.ENDS_THERE`: azioni del PC dette come ordine, ora, meteo, calcoli…) e il secondo è una richiesta vera (non un saluto, un «non fare», né «scrivi ciao», che scriverebbe nella finestra di prima). Restano intere «ricordami di comprare il pane e il latte», «cerca il file di mario e luigi», «fai uno screenshot e mandalo sul telefono» (il «-lo» si appoggia al primo pezzo), «spegni il bluetooth e il wifi non va». Una richiesta ripetuta si esegue una volta. Oltre 40 parole la frase non si divide. Le parole che uniscono i pezzi («poi», «anche») non contano come rimandi alla conversazione (`asking.unjoined`).
4c. **Una frase che si appoggia alla conversazione** (`context.refers`, `Assistant._llm_route(with_context=True)`). «correggilo», «quello di prima», «anche l'altro»: se c'è già stato uno scambio e l'IA è pronta, la legge per prima con gli ultimi 4 scambi e i file nominati. Se l'IA risponde `chat`, decidono le regole. Non quando le regole la capiscono già da sole e non riguarda una cosa della conversazione (`context.stands_alone`: «torna alla canzone di prima», «è sicuro questo sito www…», «…ricordatelo»), né il «la» a metà frase, che è un articolo («chi ha scritto la divina commedia?»).
5. **Pulizia** (`heard.fix`, `heard.swaps`, `router.clean`). Toglie «ehm», «per favore», parole ripetute; «daunload» → download, «u s b» → usb, «vetnola» → ventola, «cetca» → cerca; numeri scritti in lettere → cifre.
5b. **Quello che la persona ha insegnato** (`Assistant._learnt`, `mingo/understanding/learned.py`). Se ha già scelto un pulsante «Intendi…?» dopo aver detto le stesse parole (stesse radici, in qualsiasi ordine, senza «Mingo», articoli e simili), Mingo fa subito quella scelta, con sotto il pulsante «Non intendevo questo» (`act_unlearn`). Le scelte stanno solo su questo PC, in `capito.json` nella cartella dei dati, come radici delle parole e non come frase; al massimo 500. Le azioni rischiose non si imparano mai. Lo stesso vale per quello che ha capito l'IA (passi 6b e 8), se poi è andato bene (idea presa da Atticus, 2026-12-09): la seconda volta le stesse parole partono subito, senza IA (`Assistant._learn`, `learned.remember_intent`). Si tiene l'azione con i suoi dettagli («bolletta gas»); dove l'azione prende tutta la frase si mette quella nuova. Non si impara: una risposta a parole, un ordine del PC, un file della conversazione, una frase che si appoggia alla conversazione («quello», «-lo», «lì»), una risposta con un problema o una domanda.
5c. **La forma della richiesta** (`mingo/understanding/asking.py`, dentro `router.route`). Le regole conoscono l'ordine all'imperativo; `asking.as_order` riscrive prima ogni altro modo di chiedere: «potresti cercarmi la bolletta?», «mi trovi la bolletta?», «vorrei che mi trovassi la bolletta», «ho bisogno di trovare la bolletta», «cercare la bolletta» → «cerca la bolletta». Cambia solo il modo di chiedere: il nome di un file o il fatto da ricordare restano come detti. Le regole provano prima l'ordine, poi la frase com'era: se l'ordine non porta a niente, tutto resta come prima. Restano come sono una domanda per sapere («devo spegnere il computer ogni sera?»), un racconto («devo mandare la foto ma non so come»), «sai aprire i pdf?» e «ti ricordi…?»; «voglio togliere quel programma» resta la guida. Un ordine di non fare («non aprire word», «non voglio che fai uno screenshot», «non devi alzare il volume») non esegue niente (`asking.says_not` → `dont_act`), tranne «non dire…», che è un fatto da ricordare. Un verbo nuovo è una riga in `asking.VERBS`.
6. **Regole** (`router._route`), in ordine, vince la prima — vedi tabella sotto. Se nessuna risponde: le 65 guide «come si fa» (`HOWTO` dei pacchetti, provate da `howto.py` nell'ordine `howto.ORDER`).
6b. **L'IA sceglie** (`Assistant._sure`, `Assistant._choose`, `catalog.CHOOSE`). Le regole hanno dato una lettura veloce; se non è sicura (`_sure`: è sicura solo per un ordine del PC detto chiaro anche dopo la traduzione delle parole di tutti i giorni, «metti la musica più piano» → «abbassa il volume», per le richieste di 3 parole o meno, per «non fare», per un testo da correggere, per le domande che l'IA risponde comunque e quando il modello minuscolo trova la stessa cosa nella frase intera, tranne per gli ordini del PC, dove i verbi ingannano tutti e due: «abbassa la serranda») e l'IA è pronta ed è quella grande (con quella piccola, sui PC fino a 11,5 GB, guadagna poco e fa aspettare: resta il modo di prima, `LocalLLM.status()["chooses"]`), l'IA legge tutta la frase con un elenco numerato: 1) la lettura delle regole, se c'è, poi fino a 3 ipotesi del modello minuscolo (non quelle rischiose, non quelle che chiedono un dettaglio, non quelle dei pacchetti spenti), poi «rispondere a parole», 0) nessuna di queste. Le letture che riguardano il computer (i suoi problemi, i suoi comandi, le sue guide tranne quelle sulle truffe, la pulizia) iniziano con «PC:» (`catalog.choice`): le istruzioni dicono che vanno bene solo se la richiesta parla del computer, perché «blocca la porta» non è un programma bloccato. Quando va bene «rispondere a parole» (cultura generale, consigli, traduzioni, chiacchiere, cose che non sono il PC: la casa, il telefono, il televisore…) lo dicono le istruzioni, non l'elenco: le istruzioni sono sempre le stesse e vengono prima, il server le tiene già lette e legge solo la richiesta e l'elenco (llama-server con `--cache-ram 256`: di suo terrebbe fino a 8 GB di richieste lette). L'IA non scrive una risposta: Mingo le fa iniziare la risposta con `{"scelta": ` e legge solo il token dopo, il numero, con quanto è sicura (`LocalLLM.next_token`, logprobs). Mediana 1,65 s sul PC di prova (8 thread). Dopo una pausa l'IA è spenta (si spegne dopo 10 minuti senza richieste) e la prima richiesta aspettava 7 s: ora l'IA grande si accende e legge le istruzioni appena si comincia a scrivere nella chat o si preme il microfono (`Assistant.warm_ai`, `/api/warm`). Ci mette 6-7 s: chi scrive per 8 s non aspetta più del solito. Poi: la lettura delle regole → la esegue; un'ipotesi del modello minuscolo → la esegue, prendendo le parole che servono dalla frase con una seconda domanda breve se l'azione ne ha bisogno (`Assistant._arg`: «cerca la bolletta del gas» → «bolletta del gas»); un'azione del PC che le regole non hanno letto → non la esegue, chiede «Intendi…?» (i verbi ingannano: «alza la cornetta»); «a parole» → `chat`, ma se le regole avevano letto un'azione resta quella (l'IA non sa il meteo); «nessuna» senza lettura delle regole → `chat`, senza la domanda lenta con tutte le azioni; «nessuna» con una lettura delle regole, o l'IA non risponde → la via di prima (passi 6c–8b). Un ordine di non fare non esegue mai l'azione scelta dall'IA. Misure: [piani/modelli-specifici.md](piani/modelli-specifici.md).
6c. **Il dubbio** (senza IA, o se l'IA ha detto «nessuna»; `Assistant._doubt`, `classifier.doubts`). Se le regole hanno risposto ma il modello minuscolo è sicuro di un'altra cosa (prima scelta ≥ 0,5 e almeno 10 volte più probabile della risposta delle regole), Mingo non esegue e chiede «Intendi una di queste?» con due pulsanti: la scelta del modello (`act_guess`) e quella delle regole (`act_as_said`). Non succede per le frasi sotto le 3 parole, per gli ordini negati, per le etichette che il modello non conosce, se una delle due è in un pacchetto spento, o se la persona ha già detto che le regole avevano ragione per quelle parole. Esempio: «è comparsa una schermata blu» → screenshot per le regole, schermata blu per il modello.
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
| `Assistant._choose` | capire le richieste che le regole non leggono con sicurezza: un numero tra poche letture (passo 6b) |
| `Assistant._arg` | le parole che servono all'azione scelta dall'IA («bolletta del gas») |
| `Assistant._llm_route` | scegliere l'azione tra tutte, quando l'IA ha detto «nessuna» (passo 8) |
| `do_chat` del pacchetto `conversation` | risposta libera con le note adatte (`mingo/addons/`, [addon.md](addon.md)); 160 token a voce, 400–650 in chat; con le ultime 4 battute della conversazione (meno di 30 minuti, con i titoli dell'elenco mostrato: «2 anno · 7 file») prima della richiesta |
| `everyday._fill_info` | riempire «scrivicelo tu» in un file nuovo |
| `recall_by_meaning` del pacchetto `memory` | ricordi per significato, se la ricerca per parole fallisce |
| `everyday.do_read_page` | riassunto di una pagina web |
| `organize._ask_ai` del pacchetto `files` | classificare i file che le parole chiave non riconoscono |
| `recon.Recon.orders` del pacchetto `files` | capire come la persona tiene una sua cartella (argomento, divisa per cosa, il periodo di adesso), una volta: lo scrive in `Ordine.md` |
| `recon.Recon.where` del pacchetto `files` | in quale cartella di quel tipo va un file, anche nuova («storia» accanto a «biologia») |
| `writing.rewrite` | riscrivere testo, Ctrl+Alt+C |
| `review.py` del pacchetto `documents` | correzione e schemi con IA (solo se `ai_correction` è attivo) |
| `packages/study` (era `tools/study.py`) | riassunto lezione, domande, voto, spiegazioni |

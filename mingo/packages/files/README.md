# File e cartelle

## Cosa fa

Tutto quello che riguarda i file della persona:

- **trova** un file dal nome (o da cosa c'è scritto dentro, con l'indice di Windows) e dice **dov'è** una cosa che gli era stata detta («le bollette sono in …»);
- **apre** il file o la sua cartella (i pulsanti «Apri» e «Mostra», usati da tutta Mingo) e capisce cosa viene dopo un elenco: «aprilo», «apri il secondo», «fammi vedere dov'è»;
- **mette in ordine** Download, Desktop e Documenti per argomento, toglie i **file doppi**, mostra dove va lo **spazio** sul disco;
- nel riordino **usa le cartelle della persona** (`user_style.py` le legge, `organize.user_place` sceglie), anche vuote, guardando come guarda una persona: i nomi delle cartelle principali di Documenti, Desktop e Immagini («ricetta tiramisù» → `Ricette`, singolare e plurale uguali); nel dubbio quello che c'è dentro, solo il primo strato («Casa» contiene «Bollette», «Lavoretti» contiene «ripetizioni marzo»); poi l'argomento nel nome («scuola» per gli appunti); non l'IA, che sceglieva quasi sempre la prima cartella dell'elenco. Poi scende solo nella cartella scelta allo stesso modo («scuola › 1 anno › biologia»). Quando i nomi non bastano capisce come la persona tiene la cartella (`recon.py`, l'IA una volta per cartella, scritto in `Ordine.md` nella memoria): i periodi portano a quello di adesso («1 anno» e «2 anno» → «2 anno»), le cartelle divise per materia, cliente, fornitore ricevono il file nella sua, anche nuova («tema storia» → «storia» accanto a «biologia»). Voce «stile utente» (o «IA» se l'argomento l'ha detto l'IA). Non usa le cartelle dei programmi, quelle di Windows, «temp», «backup» e le «Nuova cartella». Usa spazi o trattini bassi nei nomi come fa lei;
- **la prima volta chiede** come mettere in ordine (`Settings.tidy_style`), una domanda alla volta e solo quando serve: se usare le sue cartelle (se ne ha) e, quando si riordina il desktop, se i file restano sul desktop in cartelle o vanno in Documenti. «Cambia come ordino» nell'anteprima le rifà;
- **riconosce dal contenuto** bollette, fatture, cedolini ed estratti conto anche con nomi come `scan_001.pdf` (l'ispettore, `mingo/tools/inspector.py`), li manda nell'argomento giusto (`INSPECTOR_TOPICS`: un tipo che non conosce resta dov'è) e propone un **nome ordinato** («Bolletta Enel Energia 2024-03-15.pdf»), mostrato nell'anteprima come «vecchio → nuovo». Si rinomina solo con una data letta nel documento (mai quella di oggi o del file) e l'estensione non cambia mai (`tidy_name`);
- tre **lavori automatici**: tiene aggiornato l'elenco dei file, mette in ordine Download ogni giorno, cerca i doppioni ogni settimana;
- cinque **guide** su problemi dei file.

I problemi, per gruppo (`group` in `PROBLEMS`):
- **Copiare, spostare, cancellare**: `long_path`, `file_in_use`
- **Aprire i file**: `wrong_app`, `archive`
- **Cestino**: `recycle_bin`

È un pacchetto **extra** (regole, `do_`, `act_`, `job_`) con in più cinque `PROBLEMS` che prova il motore del nucleo (`mingo/understanding/problems.py`). Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md). Prima tutto questo era in `assistant.py`, `engines/background.py` e `tools/pcguide.py`.

Guide «come si fa» (`HOWTO`, 11): `unzip` (anche «la cartella zippata come si apre?»), `zip`, `rename`, `downloads_folder` («dove va a finire l'allegato quando lo scarico», con «Fallo tu» che apre Download), `bin_explain` («il cestino lo devo svuotare o no?»: no, e Mingo non lo svuota mai senza chiedere), `empty_bin`, `recover_deleted`, `backup`, `open_with`, `extensions`, `hidden_files`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 1): `open_folder`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Intent / problema | Risposta |
|---|---|---|
| «trovami il pdf del contratto», «dov'è la bolletta della luce» | `find_file` | l'elenco dei file con «Apri», «Mostra», «Correggi», «Drive»; a voce apre subito la cartella del primo |
| «trova la cartella della scuola», «apri la cartella fatture», «dov'è la cartella delle foto del mare» | `find_file` | le cartelle con quelle parole nel nome (quelle sopra contano: «compiti di scuola» trova Scuola\Compiti), con «Apri» e «Mostra»; a voce apre la prima. Senza la parola «cartella» («trova scuola») le cartelle vengono prima dei file. Prese dai percorsi dei file già nell'indice (`FileIndex.folders`): una cartella vuota non si trova |
| «dove ho messo le bollette» | `where_is` | il posto ricordato con «Apri la cartella», altrimenti come `find_file` |
| «apri zoom», «avvia il programma VLC» (senza articolo) | `find_file` | se nel menu Start c'è un programma con quel nome lo apre, prima di cercare tra i file |
| «aprilo», «apri il secondo», «fammi vedere dov'è» (dopo un elenco) | `open_shown` | apre il file o la sua cartella |
| «metti in ordine la cartella Download», «metti in ordine download, desktop e documenti» | `organize` | il piano per argomento con il pulsante «Metti in ordine» |
| «trova i file doppi» | `duplicates` | i gruppi di copie con «Togli N copie» |
| «libera spazio sul disco» | `space` | spazio libero, cartelle grandi, vecchi installer, file più grandi |
| «il percorso è troppo lungo», «il nome del file è troppo lungo» | `long_path` | guida |
| «il pdf si apre con il browser», «il file si apre con paint» | `wrong_app` | guida con «Apri le impostazioni» (App predefinite) |
| «il file è in uso e non si cancella», «la cartella non si lascia rinominare» | `file_in_use` | guida con «Riavvia Esplora risorse» (`restart_explorer`, del nucleo) |
| «il rar non si apre», «l'archivio è danneggiato» | `archive` | guida |
| «il cestino non si svuota», «il cestino dà errore» | `recycle_bin` | guida |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «cerca su internet orari farmacia» | `web_search` di `everyday` (`rule_web_search` viene prima di `rule_find_file`) |
| «trova la parola nel documento», «correggi il file relazione.docx» | `correct_file` / `doc_work` (documenti) |
| «svuota il cestino» | `pc_do` `empty_bin` del nucleo, con la conferma; `recycle_bin` è solo quando il cestino **non** si svuota |
| «controlla i download» | `check_downloads` (sicurezza), non `organize` |
| «ricorda che le bollette sono in Documenti» | `remember_place` del pacchetto `memory`; `where_is` poi la legge |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`, con `FILE_WORDS`); `router.RULES` le mette in ordine, segnate `"files"`. `find_folder_word` e `organize_args` restano nel router, perché li usa anche il ripiego IA:

- `rule_where_is` dopo le regole della memoria (`remember_*`, `recall`);
- `rule_duplicates`, `rule_organize` dopo le regole dei link (`rule_url_check`, `rule_url_open`, `rule_web_search`);
- `rule_space` dopo `rule_pc_security` e `rule_check_downloads`;
- `rule_find_file` per **ultima** prima del ripiego `howto`: tutto quello che comincia con «trova/cerca» e nessun altro ha preso.

Il seguito di un elenco («aprilo», «il secondo») lo riconosce il nucleo con `router.route_followup` in `Assistant.handle`, prima delle regole, solo se `core.last_files` non è vuoto; l'intent `open_shown` lo gestisce questo pacchetto.
Le cinque guide le prova il motore dei problemi (`rule_fix_pc`, in alto): `long_path` tra le prime (`"first": True`), le altre in fondo (`"first": False`), nello stesso posto di `problems.ORDER` di prima.

## Intent e pulsanti

- L'azione `act_open_folder` («apri i download», «la cartella documenti»): era `_do_open_folder` di `assistant.py`.
- `do_find_file`, `do_where_is`, `do_open_shown`, `do_organize`, `do_duplicates`, `do_space`.
- `act_open_file`, `act_open_location`: i pulsanti «Apri» e «Mostra». Li usano anche il nucleo (lezioni, documenti corretti), il pacchetto `desktop` (screenshot), il pacchetto `memory` («Apri la memoria», le note salvate), i pacchetti `devices` (chiavetta) e il ponte del telefono: spento questo pacchetto, quei pulsanti dicono che è spento.
- `act_organize_style` e `act_organize_style_again` (le domande della prima volta e «Cambia come ordino»); `act_organize_drop` (la × accanto a un gruppo dell'anteprima: quei file restano dove sono); `do_make_folders` (`folders.py`): le cartelle chiamate per nome («crea una cartella Vacanze», «due cartelle nei documenti, una per la casa e una per la macchina») le crea subito, con il nome scritto come è stato detto e «Annulla»; senza un posto vanno sul desktop, senza un nome chiede «Come la chiamo?» (`act_make_folders_names`: basta «Vacanze»). Quelle che sceglie Mingo le propone prima («dentro 2 anno crea cartelle per ogni materia» → la cartella trovata tra le tue per nome, le materie che usi già accanto più, con l'IA, quelle dei file che ci sono; ognuna con la ×, create con «Crea le cartelle», annullabile, e scritto in `Ordine.md` come è divisa);
- `act_organize_apply` («Metti in ordine»), `act_dup_apply` («Togli N copie») e `act_quarantine_apply` («Metti da parte i vecchi installer» in «Libera spazio»; era del nucleo fino al pacchetto `security`): passano dalla quarantena del nucleo `core.quarantine`.
- Pulsanti del nucleo che mostra: `open_tool` (Pulizia disco), `undo`, `restart_explorer`, `fix_settings` e `drive_upload` (accanto a ogni file trovato); `correct_file` («Correggi») è del pacchetto `documents`: spento, il pulsante lo dice.
- `file_row(path)` e `file_list(core, righe)` fanno l'elenco dei file con i pulsanti e lo ricordano in `core.last_files`.

## Uso dell'IA

Facoltativa. `organize` chiede all'IA (`core.llm_if_ready()`, solo se è già pronta) l'argomento dei file che le regole non riconoscono (anche quelli con solo due parole di un argomento nel testo: con l'IA ne servono tre; mai i file di testo semplice, .txt e .md, che sono quasi sempre appunti scritti a mano; si ricorda la risposta per ogni file e lo stesso documento in un altro formato va con lui: `docs/piani/ordine-cartelle.md`)  con un limite di 25 domande e 90 secondi (10 e 60 nel riordino automatico, che la usa solo se è già accesa: non la fa partire da solo); senza IA quei file restano dove sono. Il ripiego IA del router può scegliere `find_file`, `where_is`, `duplicates`, `organize`, `space` (`router.LLM_INTENTS`).

## Strumenti offerti

Nessuno (`TOOLS = {}`). I pulsanti `open_file` e `open_location` si chiamano come azioni (`btn("Apri", "open_file", …)`), non come strumenti.

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo: `core.index` (l'elenco dei file, `tools/files.FileIndex`), `core.roots()`, `core.memory` (i posti ricordati), `core.make_plan()` / `core.take_plan()`, `core.quarantine()`, `core.reindex_moves()`, `core.resolve_folder()`, `core.llm_if_ready()`, `core.voice_mode`, `core.last_files`, `core.google.connected` (il pulsante «Drive»), `core.news`, `core.notify`, `core.log`. Suoi, nella cartella del pacchetto: `organize.py` (il riordino) e `winsearch.py` (la ricerca dentro i file di Windows). Attrezzi comuni: `tools/files.py` (indice, doppioni, `apply_plan`, quarantena), `system.py`, `security.py` (estensioni rischiose), `docfix.py` (quali file si correggono). Restano in `mingo/tools/` perché li usano anche il nucleo e i corpora.

## Impostazioni e lavori automatici

`JOBS` (li esegue `engines/background.py`, solo se il pacchetto è acceso):

| Lavoro | Ogni | Pesante | Interruttore |
|---|---|---|---|
| `index_refresh`: rifà l'elenco dei file se ha più di 5 ore | 6 ore | sì | sempre |
| `tidy_downloads`: mette in ordine i file di Download più vecchi di `Settings.tidy_after_days` (7) giorni | 1 giorno | sì | `tidy_downloads` |
| `duplicate_scan`: avvisa se ci sono almeno 3 copie o 50 MB sprecati | 7 giorni | sì | `duplicate_scan` |

I lavori pesanti saltano il giro se il PC è occupato o a batteria sotto il 30%. `SETTINGS` ha le due voci «Metti in ordine Download ogni giorno» e «Cerca file doppi ogni settimana»: la pagina Impostazioni le mostra solo se il pacchetto è acceso.

## Novità ed eventi

- `tidy_downloads` aggiunge una Novità (icona `tidy`) con «Annulla» e «Apri Download» e manda un avviso («Download in ordine»).
- `duplicate_scan` aggiunge la Novità `duplicates` (icona `copy`) con «Vedi e sistema» e manda l'avviso «File doppi».

## Cosa si può annullare

Tutto quello che sposta. Riordino (a mano e automatico) passa da `files.apply_plan` e `core.log`; un file rinominato nel riordino torna con il suo nome di prima; i doppioni da `core.quarantine` (area sicura per 30 giorni, poi Cestino). Ogni risposta ha il pulsante «Annulla»; l'elenco dei file si aggiorna senza rifarlo (`core.reindex_moves`). Non cancella mai niente e tocca solo le cartelle personali (`files.is_allowed`).

## Telefono

Dal telefono si chiedono `find_file`, `where_is`, `duplicates` e `space` (sono in `REMOTE_INTENTS`, `mingo/cloud/bridge.py`): passano dalle regole e da `packages.find` come dal PC; spento il pacchetto, il telefono riceve «Questo è nel pacchetto File e cartelle, spento…». `organize` e i pulsanti no: dal telefono non si sposta niente. Il ponte manda anche la Novità con il pulsante «Apri» (`open_location`).

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_assistant.py tests/test_organize.py tests/test_performance_guards.py tests/test_background_voice.py tests/test_files_and_undo.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`test_the_files_package_switched_off` (in `tests/test_problems.py`) prova le frasi, le guide, «aprilo» e i pulsanti con il pacchetto spento; i test non aprono mai Esplora file davvero (con il pacchetto acceso fingono `act_open_file` e `act_open_location`). `packaging/windows_check.py` prova la ricerca dentro i file (`winsearch`) su Windows vero.

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografie di router e `heard` identiche.

## Limiti noti

- Spento il pacchetto, smettono anche i pulsanti «Apri» e «Mostra» del resto di Mingo e i tre lavori automatici; l'elenco dei file si rifà solo quando lo si usa ed è vecchio (`FileIndex.search`), e lo usa anche «correggi il file».
- Le due voci della pagina Impostazioni restano visibili anche a pacchetto spento: la pagina non legge ancora i `SETTINGS` dei pacchetti.
- `restart_explorer` (pulsante di `file_in_use`) e `empty_bin` restano nel nucleo.

# Quotidiano

## Cosa fa

Risponde alle domande di tutti i giorni che non riguardano il PC: che ore sono, che giorno è, quanto manca a una festa, che tempo fa, calcoli e conversioni.
Mette promemoria e timer che suonano anche dopo un riavvio.
Crea un file nuovo con le parole dettate e apre, cerca o riassume pagine web.

È il primo pacchetto spostato: è l'esempio da copiare. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

## Frasi che capisce

| Frase | Intent |
|---|---|
| «che ore sono» | `time` |
| «che giorno è oggi», «quanti ne abbiamo oggi», «oggi è martedì o mercoledì?» | `date` |
| «quanti giorni mancano a Natale» | `countdown` |
| «quanto fa 12 per 7», «il 20% di 350» | `calc` |
| «10 miglia in km» | `convert` |
| «abito a Bologna» | `set_city` |
| «che tempo fa domani a Milano» | `weather` |
| «ricordami tra 10 minuti di togliere la pasta», «timer di 5 minuti» | `reminder` |
| «mi ricordi tutti i giorni alle 9 di prendere la pastiglia» (ogni giorno), «domani alle 10 ho il dottore, me lo ricordi un'ora prima?», «giovedì alle dieci e mezza…», «ricordami domani di chiamare il nipote» / «il 3 dicembre pago la luce, me lo ricordi?» (giorno senza ora: alle 9) | `reminder` |
| «quali promemoria ho» | `reminders_list` |
| «annulla il timer», «togli il promemoria della torta» (solo quello: se non è chiaro quale, chiede), «annulla tutti i promemoria» | `reminders_cancel` |
| «crea un file sul desktop chiamato spesa e dentro scrivi latte e pane» | `create_file` |
| «crea un file word chiamato appunti», «nuovo file word appunti», «creami un docx appunti» | `create_file` (un vero file Word, .docx) |
| «cerca su internet orari farmacia» | `web_search` |
| «cerca chi ha vinto lo scudetto», «cerca quando apre la posta» (una domanda per sapere, non sui propri file) | `web_search` |
| «apri www.comune.bologna.it» | `open_site` |
| «riassumi www.ilpost.it/…» | `read_page` |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «trova la foto della pioggia» | `find_file` (nucleo): `rule_everyday` si ferma se la frase comincia con trova, cerca, apri o dove |
| «cerca il pdf della banca» | `find_file` (nucleo): senza «su internet» non è una ricerca sul web |
| «cerca dove ho messo la bolletta» | `where_is` (nucleo): «ho», «mio», «mi» dicono che è una cosa della persona |
| «cerca cosa rallenta il computer», «cerca quale cartella occupa più spazio» | `performance`, `space`: `rule_web_question` viene dopo i controlli del PC |
| «questo sito è sicuro? poste-ita1iane.com» | `check_url` (sicurezza): `rule_url_check` viene prima di `rule_url_open` |
| «ricordati che le fatture sono in Documenti» | `remember_place` (pacchetto `memory`): «ricordati» senza un'ora non è un promemoria |
| «dove ho messo il contratto» | `where_is` (nucleo) |

## Regole e posizione in RULES

Le regole sono in `__init__.py`; l'ordine lo decide solo la lista `RULES` di `mingo/understanding/router.py`.

| Regola | Posizione | Perché lì |
|---|---|---|
| `rule_create_file` | subito dopo annulla e saluti, prima di tutte le altre | il testo da scrivere nel file può dire qualsiasi cosa («crea nota.txt e scrivi non mi va internet») |
| `rule_everyday` | dopo studio e aiuto, prima di telefono e dei ricordi | «ricordami tra 10 minuti…» è un promemoria, non un ricordo da salvare |
| `rule_url_open` | tra `rule_url_check` e `rule_url_any` (sicurezza) | prima si controlla se un sito è sicuro, poi si apre o si riassume; un indirizzo da solo si controlla |
| `rule_web_search` | dopo le regole degli indirizzi, prima del riordino | «cerca su internet…» non deve finire nella ricerca dei file, che è l'ultima regola |
| `rule_web_question` | dopo i controlli del PC e la scrittura, subito prima di `rule_find_file` | «cerca chi ha vinto…» va su internet e non tra i file, ma «cerca cosa rallenta il computer» resta il controllo di Mingo |

Le regole ricevono `(raw, n, said, original)`: la frase pulita, normalizzata, come è stata detta e come è arrivata.

## Intent e pulsanti

- `do_time`, `do_date`, `do_countdown`, `do_calc`, `do_convert`, `do_set_city`, `do_weather`
- `do_reminder`, `do_reminders_list`, `do_reminders_cancel`
- `do_create_file`, che usa `_fill_info` per riempire «scrivicela tu»
- `do_web_search`, `do_open_site`, `do_read_page`
- `act_reminder_cancel`: il pulsante «Annulla» sotto un promemoria, mostrato da `do_reminder` e `do_reminders_list`.

Tutti ricevono il nucleo (`core`) come primo argomento. I pulsanti che il pacchetto mostra ma che sono di altri: `open_file` e `open_location` (file creato, pacchetto `files`), `open_url` (sito, nucleo), `save_note` (riassunto di una pagina, pacchetto `memory`).

## Uso dell'IA

- Le voci `time`, `date`, `countdown`, `weather`, `reminder`, `calc`, `convert`, `create_file` e `web_search` sono nel prompt fisso del ripiego IA (`LLM_INTENTS` e `LLM_SYSTEM` in `router.py`, nel nucleo).
- `do_read_page` usa l'IA per il riassunto: senza modello `handle` risponde che l'IA non c'è.
- `_fill_info` chiede all'IA solo le informazioni che non sa da sé (meteo, ora e data le sa), e solo se il modello è già pronto. Senza modello la frase resta come è stata detta.
- Tutto il resto funziona senza IA.

## Strumenti offerti

| Nome | Riceve | Restituisce | Chi lo usa |
|---|---|---|---|
| `meteo` | `(core, city)` | la temperatura di adesso in °C, intera; `None` se non si riesce a leggere (niente internet, città sconosciuta) | crea file (`_fill_info`), con `core.tool("meteo")` |

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Crea file chiede il suo `meteo` con `core.tool("meteo")` e non importandolo: se un giorno crea file diventa un pacchetto a parte, funziona uguale. Se lo strumento manca, il file si crea lo stesso, senza temperatura.

## Impostazioni e lavori automatici

- `SETTINGS = {}`: la città è un testo, non un sì/no, quindi resta in `Settings.city` (si imposta con «abito a Bologna»). `do_web_search` legge `Settings.search_engine`.
- `JOBS = {}`.
- `start(core)` fa partire il controllo dei promemoria (un thread che guarda ogni secondo). Lo chiama `Assistant.start_background`.
- Lo stato (la cache del meteo e i promemoria) sta in `core.state["everyday"]`: lo crea `state(core)` la prima volta che serve.

## Novità ed eventi

- Un promemoria che suona manda `core.notify(titolo, testo)`, l'evento `{"type": "reminder", "text": ...}` e, se `speak_replies` è acceso, lo dice a voce.
- Un promemoria scaduto mentre Mingo era spento suona al riavvio con «(mentre Mingo era spento)».
- Nessuna Novità.

## Cosa si può annullare

- Il pacchetto non sposta e non cancella file. Crea file non scrive mai sopra un file che c'è già: aggiunge « (2)» al nome. Il file creato non passa da `ActionLog`, quindi «annulla» non lo toglie.
- Promemoria e timer si annullano con il pulsante «Annulla» o con «annulla il timer».

## Telefono

Nessun intent di questo pacchetto è in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiedono.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_everyday.py tests/test_assistant.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/intent_corpus.py
python packaging/create_corpus.py
python packaging/skills_corpus.py
python packaging/live_check.py       # meteo vero, serve internet
```

Ultima misura (2026-11-18, spostamento nel pacchetto, numeri identici a prima):

- `intent_corpus`: 10000 richieste, capite 9992 (99.9%), AZIONE SBAGLIATA 0, non capite 8.
- `create_corpus`: 49739/50000 giuste (99.5%); i 261 errori sono tutti «testo … invece di …» (il testo del file preso un po' diverso).
- `skills_corpus`: 50000/50000 giuste (100.0%).

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`. Il pacchetto non ha check solo Windows.

## Limiti noti

- Il meteo serve internet (Open-Meteo, senza account: manda solo il nome della città).
- I promemoria suonano solo con Mingo acceso; quelli scaduti suonano al riavvio.
- Le regole girano anche col pacchetto spento: la frase arriva qui e `handle` risponde che il pacchetto è spento.
- Il riassunto di una pagina che chiede di accedere o è fatta solo di effetti non riesce.

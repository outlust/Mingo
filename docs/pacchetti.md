# Come si scrive un pacchetto

Un pacchetto è una parte di Mingo che si può spegnere (per ora solo a mano, in `settings.json` sotto `"packages"`: la pagina Impostazioni → Pacchetti non c'è ancora; vale dal prossimo avvio). Sta in `mingo/packages/<nome>/` ed è un normale modulo Python: niente classi base, decoratori o registri automatici. Com'è fatto Mingo a pacchetti, per intero: [architettura-pacchetti.md](architettura-pacchetti.md); la storia delle decisioni: [piani/pacchetti.md](piani/pacchetti.md).

## File

```
mingo/packages/<nome>/
  __init__.py   # i campi qui sotto e le funzioni: è l'unico file che il nucleo legge
  README.md     # la documentazione, con i titoli controllati da tests/test_packages.py
  ...           # gli altri moduli del pacchetto
```

Per accenderlo si aggiunge **a mano** una riga in `mingo/packages/__init__.py`:

```python
from mingo.packages import meteo_prova
ALL = [meteo_prova]
```

## Campi obbligatori di `__init__.py`

| Campo | Cosa contiene |
|---|---|
| docstring | una riga: cosa fa. Il menu la mostra |
| `NAME` | nome breve e unico, in inglese. È la chiave in `settings.json`: **non si rinomina più** (rinominarlo riaccende il pacchetto a chi l'aveva spento: è successo una volta, il 2026-11-18, con `quotidiano` → `everyday` e `periferiche` → `devices`) |
| `TITLE` | nome nel menu |
| `EXAMPLES` | 3-5 frasi vere che il pacchetto capisce |
| `SETTINGS` | `{chiave: etichetta}` delle impostazioni sì/no che sono sue (anche vuoto) |
| `JOBS` | lavori periodici `{nome: {"every": secondi, "heavy": False, "setting": None}}`, il lavoro è `job_<nome>(core)` (anche vuoto). `setting`, facoltativo: la chiave di `Settings.jobs` che lo spegne. Li esegue `engines/background.py`, solo a pacchetto acceso |
| `TOOLS` | strumenti offerti agli altri pacchetti: `{"nome": funzione}` (anche vuoto). `goes_on(core, text, read)` è chiesto dal nucleo a ogni richiesta: una frase che da sola non basta («facciamo un'ora dopo»), quando il pacchetto sa di cosa parla; `follows(core, text, read)` subito dopo, se nessun `goes_on` l'ha capita: la può leggere con l'IA grande |
| `INSTRUCTIONS` | facoltativo: le istruzioni per l'IA (`system`) che non cambiano mai, sempre le stesse lettera per lettera. Lette una volta, restano sul disco e tornano subito (`LocalLLM.keep_read`). Mai con dentro parole della persona, date o nomi |
| `USES` | nomi degli strumenti di altri pacchetti che usa (anche vuoto) |

## `PROBLEMS` (solo pacchetti problema)

L'elenco dei problemi noti dell'area. Li prova il motore del nucleo, `mingo/understanding/problems.py`: il pacchetto dà solo i dati.

```python
PROBLEMS = [
    {"id": "printer",                                   # va messo anche in problems.ORDER, al suo posto
     "group": "Stampante",                               # il gruppo dentro il pacchetto (facoltativo)
     "about": r"\bstampant\w*",                      # di cosa parla la frase
     "broken": problems.BROKEN,                    # cosa non va (None: basta about)
     "examples": ["la stampante non stampa", "non riesco a stampare", "problemi con la stampante"],
     "fix": windows.fix_printer,             # fix(core): guarda, sistema, risponde
     "related": ["internet"]},                # controllati anche loro, in cascata (facoltativo)
]
```

- Ogni voce ha `fix(core)` **oppure** `guide` (i passi a mano) con, se serve, `button` = `(etichetta, azione, conferma, argomenti)` o `settings` = la pagina di Windows.
- `"first": True` la prova prima degli altri problemi, `"first": False` dopo (come il vecchio `before` di `pcguide.GUIDES`).
- `related`: i problemi vicini che possono essere la causa vera, o una causa in più. Mingo controlla prima il problema, poi i vicini in ordine, e dà **una sola risposta** con tutto quello che ha guardato e sistemato (`answer.together`): «le cuffie non si collegano» guarda l'audio **e** il Bluetooth. Si eseguono solo i vicini con `fix` (non le guide) e si saltano quelli di un pacchetto spento.
- Almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.
- `group`: un nome breve in italiano per chi usa Mingo («Stampante», «Browser», «Start»). Serve solo a ordinare il README («Cosa fa» elenca i problemi per gruppo) e, più avanti, la pagina delle impostazioni: il motore lo ignora. In un pacchetto o ce l'hanno **tutte** le voci o nessuna (`tests/test_packages.py`); un pacchetto con una sola area non ne ha bisogno.
- L'ordine fra tutti i problemi è uno solo, `problems.ORDER`. I dettagli sono nella sezione 5 di [architettura-pacchetti.md](architettura-pacchetti.md).

## `HOWTO` (facoltativo)

Le guide «come si fa» dell'area: «come faccio uno screenshot?», «come zippo una cartella?». Le trova e le risponde il nucleo (`mingo/tools/howto.py` e `do_howto`): il pacchetto dà solo i dati.

```python
HOWTO = [
    ("zip",                                              # va messo anche in howto.ORDER, al suo posto
     r"\bzip\w*|comprim\w*",                              # di cosa parla la domanda
     "Tasto destro sulla cartella › «Comprimi in» › «File ZIP».",   # la risposta
     None),                                              # oppure {"do": "frase per Mingo"} (pulsante «Fallo tu») o {"settings": "ms-settings:..."}
]
```

- L'ordine fra tutte le guide è uno solo, `howto.ORDER`: vince la prima che corrisponde, le più precise prima.
- A pacchetto spento la domanda si riconosce lo stesso e Mingo risponde che il pacchetto è spento.
- `heard.py` legge le parole delle guide come prima (da `HOWTO`, anche se sono in `__init__.py`).

## `ACTIONS` (facoltativo)

Le azioni sul PC dell'area, dette a parole: «alza il volume», «fammi uno screenshot», «spegni il PC tra un'ora». Le trova il motore del nucleo (`mingo/tools/pcdo.py`, `pcdo.match`: pulisce la frase, scarta «non spegnere…», le domande e le parole di altri); `Assistant.do_pc_do` chiama `act_<azione>` del pacchetto.

```python
ACTIONS = [
    ("battery_level",                                   # va messo anche in pcdo.ORDER, al suo posto
     r"^(?:la\s+)?batteria$|\b(?:quanta|che|quanto)\b.*\bbatteria\b"),   # la frase come la scrive pcdo._plain
]


def act_battery_level(core) -> dict:                    # fa l'azione e risponde
    ...
```

- Quello che non si annulla (spegnere, svuotare il Cestino) `act_<azione>` lo **chiede soltanto**, con un pulsante di conferma che è un altro `act_` (`power`, `empty_bin_now` nel pacchetto `pc`).
- I dettagli (il livello del volume, i minuti, l'app, la cartella) li legge `pcdo.match` per nome dell'azione e arrivano come argomenti di `act_<azione>`.
- L'ordine fra tutte le azioni è uno solo, `pcdo.ORDER`. A pacchetto spento la frase si riconosce lo stesso e Mingo risponde che il pacchetto è spento.

## Funzioni

- `rule_*(raw, n, said, original)`: una regola del router, restituisce un `Intent` oppure `None`. Sta nel pacchetto (tutte le regole dei pacchetti sono nei loro `__init__.py`); l'ordine non lo decide il pacchetto ma la lista `RULES` in `router.py`. Una regola che usa un attrezzo del router (`find_folder_word`, `organize_args`, `FOLDER_WORDS`) lo importa dentro la funzione: il router importa i pacchetti.
- `do_<intent>(core, **args)`: il gestore di un intent. Restituisce la risposta come i `do_` di `assistant.py`.
- `act_<nome>(core, **args)`: un pulsante.
- `job_<nome>(core)`: un lavoro di `JOBS`.
- `start(core)` / `stop(core)`, facoltativi: creano lo stato e avviano o fermano le guardie. `start` si richiama anche quando cambia una chiave di `SETTINGS` del pacchetto (da Impostazioni): deve accendere o spegnere ogni guardia come dicono le impostazioni, senza rifare quelle già giuste (esempio: [mingo/packages/security](../mingo/packages/security/README.md)). `stop` lo chiama `app.py` alla chiusura.

Nessun `do_`/`act_` può avere lo stesso nome di un metodo di `Assistant` o di un altro pacchetto: lo controlla il test.

## Cosa può usare del nucleo

`core.settings` (e `core.settings.save()`), `core.news`, `core.events`, `core.log`, `core.plans`, `core.memory`, `core.state`, `core.tool()`, `core.act()` (preme il pulsante di un altro pacchetto, o dice che è spento), `core.notify()`, `core.throttled(chiave, secondi)` (vero se lo stesso avviso è già stato dato da meno di tanti secondi, anche dopo un riavvio: lo usa `health_watch` del pacchetto `pc`), `core.speaker`, `core.llm`. Per i file (li usa il pacchetto `files`): `core.index` (l'elenco dei file), `core.roots()` (le cartelle personali), `core.resolve_folder()`, `core.make_plan()` / `core.take_plan()` (una proposta da confermare con un pulsante), `core.quarantine()` (mette da parte, annullabile), `core.reindex_moves()`, `core.llm_if_ready()` (l'IA solo se è già accesa), `core.voice_mode`, `core.last_files` (i file dell'ultimo elenco, per «aprilo»), `core.google`. Per Drive e il telefono (li usa il pacchetto `phone`): `core.drive` e `core.bridge`. Per i documenti e la voce (li usa il pacchetto `documents`): `core.foreground` (la finestra usata per ultima), `core.dictation`, `core.whisper`, `core.recorder`, `core.llm_missing()` (la risposta «mi serve l'IA» con il pulsante per scaricarla). Per le lezioni (le usa il pacchetto `study`): `core.llm_download_block()` (solo il pulsante, o la barra, per scaricare l'IA) e `core.on_dictation()` (l'icona vicino all'orologio diventa rossa mentre il microfono ascolta). Per l'isola e il microfono (li usa «Ascolta sempre» del pacchetto `everyday`): `core.island_say()` (una frase), `core.island_ask()` (una domanda con i suoi pulsanti, che resta una trentina di secondi da quando si vede e non parla mai) e `core.island_unask()` (la toglie), `core.say_aloud()` (scrive una risposta nell'isola e la legge a voce, con i suoi pulsanti principali; se è una domanda poi ascolta la risposta), `core.sir()` (mette «signore», o come la persona vuole essere chiamata, in una frase da dire: `say_aloud` lo fa già), `core.sign_shown()` (il segno che Mingo ascolta si può vedere?), `core.ears` (il riconoscitore), `core.voice_state`, `core.live_status()` e `core.speaker.speaking()` (chi sta usando il microfono o parlando). Per le risposte: `btn`, `reply`, `settings_btn` (pulsante che apre una pagina delle impostazioni di Windows), `checks` (la lista ✓/✗ di cosa Mingo ha controllato) e `undo_block` (il pulsante «Annulla») da `mingo.core.answer`. Gli attrezzi comuni (`mingo.tools.files`, `finder`, `italian`, `textract`…) si importano normalmente.

## Regole

1. **Un pacchetto non importa mai un altro pacchetto.** Uno strumento di un altro pacchetto si chiede con `core.tool("nome")` e si scrive in `USES`.
2. `core.tool(...)` restituisce `None` se il pacchetto che lo offre è spento: bisogna andare avanti lo stesso, con meno.
3. Lo stato del pacchetto sta in `core.state[NAME]`, non in variabili globali.
4. Mai spostare o cancellare file da soli: si passa da `core.log` e `files.apply_plan`, così tutto si può annullare.
5. Gli import solo Windows (`ctypes.windll`, `win32com`, `winrt`, `webview`) vanno dentro le funzioni: la CI gira su Linux.
6. Se il pacchetto è spento, Mingo risponde da solo «Questo è nel pacchetto X, spento».
7. Niente metodi privati del nucleo (`core._qualcosa`): se serve, l'attrezzo va spostato in `mingo/core/answer.py` o nell'elenco qui sopra.
8. `heard.py` impara le parole che la gente dice leggendo **tutte le stringhe** delle regole (`rule_*` in `RULES`), dei testi e delle regex del pacchetto che usano (`OPEN_DOC`, `FILE_WORDS`) e dei file del pacchetto che chiamano (per `everyday`: `everyday.py`, `compose.py`), mai `windows.py`; poi `PROBLEMS`, `HOWTO` e `ACTIONS`. Le risposte, i comandi PowerShell e gli attrezzi solo del pacchetto (`office.py`, `organize.py`…) non li legge. Nei file letti si usano commenti invece di docstring. Se cambia una parola, `tests/test_snapshot_heard.py` fallisce: si rigenera con `python packaging/make_snapshot.py --heard` **nello stesso commit**.

## Esempio minimo da copiare

Un pacchetto vero, con README completo: [mingo/packages/everyday](../mingo/packages/everyday/README.md); un pacchetto problema, con `PROBLEMS` e `windows.py`: [mingo/packages/devices](../mingo/packages/devices/README.md).

```python
"""Meteo di prova: dice che tempo fa. Leggi README.md."""
from mingo.core.intent import Intent

NAME = "meteo_prova"
TITLE = "Meteo di prova"
EXAMPLES = ["che tempo fa"]
SETTINGS = {}
JOBS = {}
TOOLS = {"meteo": lambda core, city: f"A {city} c'è il sole."}  # a tool always gets core first
USES = []


def rule_weather(raw, n, said, original):          # «che tempo fa»
    if "tempo fa" in n:
        return Intent("weather_demo")


def do_weather_demo(core):
    city = core.settings.city or "Roma"
    return {"text": TOOLS["meteo"](core, city), "blocks": [], "kind": "info"}
```

## Titoli del README.md

```
# <Titolo del pacchetto>
## Cosa fa
## Frasi che capisce
## Frasi che NON deve prendere
## Regole e posizione in RULES
## Intent e pulsanti
## Uso dell'IA
## Strumenti offerti
## Strumenti usati
## Impostazioni e lavori automatici
## Novità ed eventi
## Cosa si può annullare
## Telefono
## Test, corpus e check su Windows
## Limiti noti
```

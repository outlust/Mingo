# Come si scrive un pacchetto

Un pacchetto è una parte di Mingo che si può spegnere da Impostazioni → Pacchetti (vale dal prossimo avvio). Sta in `mingo/pacchetti/<nome>/` ed è un normale modulo Python: niente classi base, decoratori o registri automatici. Il piano completo è in [piani/pacchetti.md](piani/pacchetti.md).

## File

```
mingo/pacchetti/<nome>/
  __init__.py   # i campi qui sotto e le funzioni: è l'unico file che il nucleo legge
  README.md     # la documentazione, con i titoli controllati da tests/test_pacchetti.py
  ...           # gli altri moduli del pacchetto
```

Per accenderlo si aggiunge **a mano** una riga in `mingo/pacchetti/__init__.py`:

```python
from mingo.pacchetti import meteo_prova
ALL = [meteo_prova]
```

## Campi obbligatori di `__init__.py`

| Campo | Cosa contiene |
|---|---|
| docstring | una riga: cosa fa. Il menu la mostra |
| `NAME` | nome breve e unico. È la chiave in `settings.json`: **non si rinomina più** |
| `TITLE` | nome nel menu |
| `EXAMPLES` | 3-5 frasi vere che il pacchetto capisce |
| `SETTINGS` | `{chiave: etichetta}` delle impostazioni sì/no che sono sue (anche vuoto) |
| `JOBS` | lavori periodici `{nome: {"every": secondi, "heavy": False}}`, il lavoro è `job_<nome>(core)` (anche vuoto) |
| `TOOLS` | strumenti offerti agli altri pacchetti: `{"nome": funzione}` (anche vuoto) |
| `USES` | nomi degli strumenti di altri pacchetti che usa (anche vuoto) |

## Funzioni

- `rule_*(raw, n, said, original)`: una regola del router, restituisce un `Intent` oppure `None`. L'ordine non lo decide il pacchetto ma la lista `RULES` in `router.py`.
- `do_<intent>(core, **args)`: il gestore di un intent. Restituisce la risposta come i `do_` di `assistant.py`.
- `act_<nome>(core, **args)`: un pulsante.
- `job_<nome>(core)`: un lavoro di `JOBS`.
- `start(core)` / `stop(core)`, facoltativi: creano lo stato e avviano o fermano le guardie.

Nessun `do_`/`act_` può avere lo stesso nome di un metodo di `Assistant` o di un altro pacchetto: lo controlla il test.

## Cosa può usare del nucleo

`core.settings` (e `core.settings.save()`), `core.news`, `core.events`, `core.log`, `core.plans`, `core.memory`, `core.state`, `core.tool()`, `core.notify()`, `core.speaker`, `core.llm`. Gli attrezzi comuni (`mingo.tools.files`, `finder`, `italian`, `textract`…) si importano normalmente.

## Regole

1. **Un pacchetto non importa mai un altro pacchetto.** Uno strumento di un altro pacchetto si chiede con `core.tool("nome")` e si scrive in `USES`.
2. `core.tool(...)` restituisce `None` se il pacchetto che lo offre è spento: bisogna andare avanti lo stesso, con meno.
3. Lo stato del pacchetto sta in `core.state[NAME]`, non in variabili globali.
4. Mai spostare o cancellare file da soli: si passa da `core.log` e `files.apply_plan`, così tutto si può annullare.
5. Gli import solo Windows (`ctypes.windll`, `win32com`, `winrt`, `webview`) vanno dentro le funzioni: la CI gira su Linux.
6. Se il pacchetto è spento, Mingo risponde da solo «Questo è nel pacchetto X, spento: accendilo da Impostazioni → Pacchetti».

## Esempio minimo da copiare

Un pacchetto vero, con README completo: [mingo/pacchetti/quotidiano](../mingo/pacchetti/quotidiano/README.md).

```python
"""Meteo di prova: dice che tempo fa. Leggi README.md."""
from mingo.intent import Intent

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
    return {"text": TOOLS["meteo"](city), "blocks": [], "kind": "info"}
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

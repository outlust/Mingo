# Proposta: Mingo come nucleo piccolo più pacchetti

> **Stato: approvata nelle linee generali da Marco il 2026-11-18.** Le scelte ancora aperte sono segnate con **[DA DECIDERE]** e sono raccolte nella sezione 12.
> Per scriverla ho letto `docs/` e ho controllato sul codice: `router._route`, `assistant.handle` (:500-515), `act` (:2382), i dispatch interni `_fix_*` (:981) e `_do_*` (:1379), `start_background` (:182-188), `background.JOBS`, `config.DEFAULT_JOBS`, `tests/` e `git log`.

---

## 1. Obiettivo di Mingo

Mingo è «il tuo amico del computer». È pensato per chi usa Windows ogni giorno ma non è un esperto. Capisce l'italiano detto male, a voce o scritto, risolve i problemi del PC e fa al posto tuo i lavoretti noiosi, e ogni cosa che fa si può annullare. Gira tutto in locale, anche su un PC da 4 GB: prima prova con le regole, e solo se non bastano usa un piccolo modello locale.

**Nucleo**, cioè le parti senza cui Mingo non esiste:
- capire la frase (regole e ripiego sull'IA);
- parlare con l'utente (voce, isola, chat, menu);
- Annulla, memoria, impostazioni, Novità e lavori in background;
- trovare i file (lo usano quasi tutte le altre funzioni).

**Pacchetti primari**, accesi di serie:
- **Aiuto PC**: fixit, pcdo, howto, pcguide. È la direzione attuale del progetto.
- **Riordino**: ordina le cartelle, trova i doppioni, libera spazio.

**Pacchetti secondari**: documenti e Word, quotidiano (meteo, timer, calcoli), crea file, studio, dettatura, web, telefono e cloud, sicurezza. La sicurezza resta secondaria per scelta di Marco.

---

## 2. Nucleo: cosa resta

**Il nucleo resta dove è oggi, in `mingo/*.py`.** Non lo spostiamo in `mingo/core/`, perché si romperebbero circa 20 import nei test, i corpora e lo spec di PyInstaller senza guadagnare niente. In pratica, «nucleo» vuol dire tutto quello che non sta in `mingo/pacchetti/`.

| File | Ruolo |
|---|---|
| `app.py`, `__main__.py`, `shell.py`, `island_native.py`, `tray.py`, `ui/`, `server.py` | ingresso e uscita |
| `voice.py`, `speech.py`, `heard.py` | voce e pulizia del parlato |
| `router.py` | `normalize`, `route`, `route_followup`, la lista `RULES` (sezione 5), le regole del nucleo (annulla, saluti, aiuto, memoria, `find_file`) e il ripiego LLM (`LLM_SYSTEM`, `intent_from_llm`) |
| `intent.py` **(nuovo)** | contiene solo la classe `Intent`. `router.py` la reimporta, così i test non cambiano |
| `assistant.py` | `handle`, `act`, `set_setting`, `home`, `voice_turn`, `island_*`, `start_background`, Annulla (`do_undo_last`, `act_undo`), memoria (`remember_*`, `recall`), `do_find_file`, `do_where_is`, `do_open_shown`, `do_chat`, il quiz (per ora, vedi 12) |
| `config.py`, `memory.py`, `actions.py` (Annulla), `background.py` (scheduler e `News`), `engine.py`, `llm.py`, `machine.py`, `winsys.py` | servizi comuni |
| `tools/files.py`, `tools/finder.py`, `tools/winsearch.py` | ricerca e spostamento dei file. Restano nel nucleo perché ne dipendono `background.py:10`, i lavori `index_refresh`, `route_followup`, `do_where_is`, `bridge.py` (`assistant.index`) e `find_file`, che è l'ultima regola |
| `tools/italian.py`, `tools/textract.py`, `tools/ocr.py`, `tools/security.py` | attrezzi comuni: ogni pacchetto li può importare |
| `tools/testo.py` **(nuovo)** | le parole delle cartelle oggi copiate in 4 posti (`router.py:14`, `compose.py:69`, `finder.py:69`, `pcdo.py:42`), `human_size`, `close`, `_distance` |

Alla fine `assistant.py` dovrebbe scendere da circa 2650 righe a circa 800.

---

## 3. Il contratto del pacchetto

### File obbligatori

```
mingo/pacchetti/<nome>/
  __init__.py   # la «carta d'identità» e le funzioni pubbliche: è l'unico file che il nucleo legge
  README.md     # la documentazione, con lo schema della sezione 7
  ...           # i moduli che c'erano già (fixit.py, pcdo.py...): spostati, NON riscritti
  dati/         # facoltativo: file di dati del pacchetto (vedi «Cosa richiede»)
```

Non servono classi base, decoratori o registri automatici: un pacchetto è un modulo Python con alcuni campi.

### Campi di `__init__.py`

| Campo | Obbligatorio | Cosa contiene |
|---|---|---|
| `NAME` | sì | nome breve, unico (`"aiuto_pc"`) |
| `TITLE` | sì | nome nel menu (`"Aiuto PC"`) |
| docstring | sì | una riga: cosa fa. Il menu la mostra |
| `NEEDS` | sì | insieme scelto tra `{"windows", "ai", "voce", "internet"}` |
| `USES` | sì, anche vuoto | strumenti di altri pacchetti che usa (sezione 4) |
| `TOOLS` | sì, anche vuoto | strumenti che offre agli altri: `{"nome": funzione}` |
| `LLM` | sì, anche vuoto | `{intent: descrizione}` per il prompt del ripiego IA |
| `REMOTE` | sì, anche vuoto | intent usabili dal telefono |
| `SETTINGS` | sì, anche vuoto | `{chiave: etichetta}`, solo valori sì/no |
| `JOBS` | sì, anche vuoto | lavori periodici (vedi sotto) |
| `EXAMPLES` | sì | 3-5 frasi per il menu e l'aiuto (sostituiscono `HELP_EXAMPLES`) |
| `rule_*` | almeno una | le regole del router |
| `do_<intent>` | una per intent | i gestori |
| `act_<nome>` | facoltativi | i pulsanti |
| `start(core)` / `stop(core)` | facoltativi | crea lo stato e avvia o ferma le guardie |

Il pacchetto non ha un numero di versione: le versioni sono quelle di Mingo (sezione 8).

### Esempio reale, ridotto (Aiuto PC)

```python
"""Aiuto PC: capisce i problemi del computer e li risolve. Leggi README.md."""
from mingo.core.intent import Intent

NAME = "aiuto_pc"
TITLE = "Aiuto PC"
NEEDS = {"windows"}
USES = []
TOOLS = {}                     # es. {"guida_pc": pcguide.answer} quando servirà a qualcuno
LLM = {"fix_pc": "un problema del computer: internet, audio, schermo, stampante, bluetooth",
       "pc_do": "un'azione sul PC: volume, screenshot, blocca, apri un programma"}
REMOTE = set()
SETTINGS = {"health_watch": "Controlla la salute del PC"}
JOBS = {"health_watch": {"every": 300, "heavy": False}}
EXAMPLES = ["non mi va internet", "alza il volume", "come faccio uno screenshot"]

# Regole: ricevono la frase in 3 forme, restituiscono un Intent oppure None.
# Gli import stanno dentro le funzioni, come oggi in router.py: avvio leggero e niente Windows su Linux.
def rule_lesson(raw, n, said):           # «come faccio ad alzare il volume» = guida, non azione
    from . import howto
    if howto.is_lesson(said) and (topic := howto.match(said)):
        return Intent("howto", {"topic": topic})

def rule_pc_do(raw, n, said):            # «alza il volume»
    from . import pcdo
    if action := pcdo.match(said):
        return Intent("pc_do", action)

def rule_fix(raw, n, said):              # «non mi va internet»
    from . import fixit
    from mingo.understanding import heard
    if problem := fixit.match(heard.numbers(said)):
        return Intent("fix_pc", {"problem": problem})

# Gestori e pulsanti: stesso nome di oggi, con il nucleo come primo argomento.
def do_fix_pc(core, problem): ...
def do_pc_do(core, **action): ...
def act_fix_retry(core, problem): ...
def job_health_watch(core): ...
```

Il codice delle tre regole è identico alle righe di `router.py` di oggi (319-339): cambia solo il posto in cui sta.

### Regole e ordine

- Il pacchetto **scrive** le sue regole `rule_*`, ma **non decide in che ordine girano**. L'ordine lo stabilisce una sola lista `RULES` in `router.py` (sezione 5), che si legge dall'alto in basso: vince la prima regola che risponde.
- Un pacchetto può avere regole in punti diversi della lista. Aiuto PC ne ha quattro: la lezione, l'azione, il problema e, in fondo, il ripiego `howto.match`.

### Gestori (`do_*`) e livelli interni

- `do_<intent>(core, **args)`: il nucleo lo chiama con `functools.partial(f, self)` (sezione 5), quindi `handle` continua a fare `handler(**intent.args)` come oggi.
- I dispatch interni si spostano **insieme** al gestore. `_fix_<problem>` (:981) e `_do_<action>` (:1379) oggi usano `getattr(self, ...)`; nel pacchetto diventano `globals().get(f"_fix_{problem}")` e ricevono `core`. Le funzioni si spostano senza cambiarle, aggiungendo solo `core` al posto di `self`.

### Azioni (`act_*`)

- I nomi restano quelli di oggi, così `ui/menu.js`, `/api/action` e le scorciatoie di `app.py:185-186` non cambiano.
- Se il pacchetto è spento, `act` risponde «Questa funzione è nel pacchetto X, che è spento: accendilo da Impostazioni → Pacchetti» e il menu non mostra il pulsante.

### Lavori

- `JOBS` ha la stessa forma di `background.JOBS` (`every`, `heavy`) e il lavoro vero è la funzione `job_<nome>(core)` del pacchetto. Lo scheduler di `background.py` aggiunge alla sua lista i `JOBS` dei pacchetti accesi.
- Le guardie che oggi partono a mano in `start_background` (`download_guard`, `clickfix_guard`, i promemoria) passano in `start(core)` e `stop(core)`. `set_setting` chiama `start` o `stop` del pacchetto al posto della catena di `if` scritta a mano.

### Impostazioni

- Solo valori sì/no, come accetta già `/api/settings`.
- **Le chiavi che esistono già non cambiano posto**: `Settings.jobs`, `city`, `ai_correction`, `clickfix_allowed` restano nel dataclass, così il `settings.json` degli utenti si legge identico. Il pacchetto in `SETTINGS` dichiara solo *quali* chiavi sono sue, per il menu.
- Per l'acceso/spento si aggiunge un solo campo nuovo: `Settings.packages: dict[str, bool]`. Una chiave che manca vale «acceso», così dopo l'aggiornamento nessuno perde funzioni.
- Le impostazioni del nucleo (`speak_replies`, `autostart`, `island_autohide`) restano nel nucleo.

### Stato, Novità, eventi, Annulla

- **Stato:** quello che oggi sta in `Assistant.__init__` (ad esempio `self.weather`, `self.reminders`) lo crea `start(core)` dentro `core.state[NAME]`.
- **Novità:** solo `core.news.add(...)`. Un pulsante di una Novità che rilancia una frase in chat («libera spazio», «controlla i download») si mostra solo se il pacchetto che gestisce quella frase è acceso.
- **Eventi:** `core.events.push(...)`. I tipi di oggi restano. Per i tipi nuovi c'è un solo tipo generico, `{"type": "card", "text": ...}`, con un solo ramo in `ui/app.js`, così non serve aggiungere un `if` per ogni pacchetto.
- **Annulla:** un pacchetto non sposta né cancella mai file da solo. Usa sempre `core.log.begin(...)`, `files.apply_plan(core.log, ...)` e `core.plans`.

### Cosa richiede

- **Import:** a livello di modulo è vietato importare `ctypes.windll`, `win32com`, `winrt` o `webview`. Quegli import vanno dentro le funzioni, oppure sotto `IS_WINDOWS`, come fanno già `ocr.py`, `clickfix.py` e `system.py`. Altrimenti la CI su Ubuntu non riesce a caricare il pacchetto.
- **Nucleo:** il pacchetto usa solo la parte «pubblica» del nucleo: `core.settings`, `news`, `events`, `log`, `plans`, `memory`, `state`, `tool()`, `llm_if_ready()`, `btn`. Questa lista sarà scritta in `docs/pacchetti.md`.
- **Dati:** i file di dati stanno nella cartella del pacchetto e vanno aggiunti alle `datas` di `packaging/mingo.spec`, come oggi si fa per `hunspell` e `omofoni`.
- **`NEEDS`:** dice al nucleo quando il pacchetto non può girare (sezione 5).

---

## 4. Usare gli strumenti di un altro pacchetto

**Un pacchetto non importa mai un altro pacchetto.** Chiede lo strumento al nucleo, per nome:

```python
meteo = core.tool("meteo")        # None se il pacchetto «quotidiano» è spento
riga = meteo(core.settings.city) if meteo else ""    # crea_file funziona lo stesso, senza meteo
```

Le regole sono tre:
1. Chi usa uno strumento lo dichiara in `USES = ["meteo"]`. Un test controlla che ogni nome in `USES` sia offerto da qualche pacchetto.
2. Chi lo usa **deve sempre** gestire il caso `None` e andare avanti con meno, senza fermarsi con un errore.
3. Se senza quello strumento il pacchetto non ha proprio senso, risponde con una frase chiara: «Per questo serve il pacchetto Quotidiano: accendilo dalle impostazioni». I pacchetti non si accendono a catena da soli.

Gli attrezzi comuni (`italian`, `textract`, `files`, `finder`, `testo`, l'IA con `core.llm_if_ready()`) non passano da `core.tool`: sono nel nucleo e si importano normalmente.

Il primo caso reale è `_fill_info` di crea_file (`assistant.py:~600-622`), che usa il meteo.

---

## 5. Come il nucleo carica e accende i pacchetti

**Elenco scritto a mano** in `mingo/pacchetti/__init__.py`, con import normali. PyInstaller li vede da solo, quindi non serve `importlib` né la lettura della cartella:

```python
from mingo.pacchetti import quotidiano, crea_file, aiuto_pc   # una riga per pacchetto
ALL = [quotidiano, crea_file, aiuto_pc]

def on(core):
    return [p for p in ALL if core.settings.packages.get(p.NAME, True) and usable(core, p)]

def find(core, fname):                   # cerca do_x o act_x tra i pacchetti accesi
    for p in on(core):
        if hasattr(p, fname):
            return functools.partial(getattr(p, fname), core)

def tool(core, name):
    for p in on(core):
        if name in p.TOOLS:
            return p.TOOLS[name]
```

**Ordine delle regole:** una sola lista in `router.py`. È la tabella di `flusso-richiesta.md` trasformata in codice:

```python
RULES = [  # L'ORDINE È IL COMPORTAMENTO: vince la prima regola che risponde
    ("crea_file",  crea_file.rule_create),      # prima di tutto: «crea nota.txt e scrivi non mi va internet»
    ("aiuto_pc",   aiuto_pc.rule_lesson),       # la guida prima dell'azione
    ("aiuto_pc",   aiuto_pc.rule_pc_do),
    ("aiuto_pc",   aiuto_pc.rule_fix),
    ("nucleo",     rule_type_here), ("nucleo", rule_spell),
    ("documenti",  documenti.rule),
    ("studio",     studio.rule),
    ("nucleo",     rule_help),
    ("quotidiano", quotidiano.rule),            # si ferma su «trova/cerca/apri/dove»
    ...
    ("nucleo",     rule_find_file),             # sempre per ultima
    ("aiuto_pc",   aiuto_pc.rule_howto_fallback),
]
```

- `route(text)` salta le regole dei pacchetti spenti. Se è tutto acceso si comporta esattamente come oggi.
- Non usiamo numeri di priorità sparsi nei pacchetti: con la lista l'ordine si legge in un solo posto e due pacchetti non possono mai pareggiare.
- `type_here` e `spell` restano regole del nucleo finché non si verifica a quale pacchetto appartengono.

**Gestori e pulsanti:** in `handle` (:509) e in `act` (:2383) cambia una riga sola:

```python
handler = getattr(self, f"do_{intent.name}", None) or packages.find(self, f"do_{intent.name}")
```

Un test controlla che nessun `do_`/`act_` di un pacchetto abbia lo stesso nome di un metodo di `Assistant`: se succedesse, vincerebbe il metodo senza che nessuno se ne accorga. Non usiamo `__getattr__` su `Assistant`.

**Menu:** Impostazioni → Pacchetti mostra per ogni pacchetto `TITLE`, la docstring, l'interruttore e gli `EXAMPLES`. Se `USES` contiene uno strumento che manca, mostra un avviso. Se il PC non ha quello che c'è in `NEEDS`, il pacchetto appare come «non disponibile su questo PC».

**Accendere e spegnere** ha effetto al riavvio di Mingo. È semplice e onesto: Python non sa «scaricare» un modulo. **[DA DECIDERE]**

**RAM su 4 GB:**
- `usable()` salta i pacchetti con `"ai"` in `NEEDS` quando il piano del PC (`machine.pc_plan().brain`) non ha l'IA. Studio, per esempio, sparisce da solo.
- Un pacchetto spento non registra regole, voci IA, lavori, strumenti né guardie: niente thread e niente memoria occupata dallo stato.
- Il modulo di un pacchetto spento viene comunque importato, ma gli import pesanti sono dentro le funzioni, quindi costa poco. **Al passo 0 si misura la RAM all'avvio** e la si rimisura dopo ogni pacchetto: se cresce, si riapre la decisione sul caricamento pigro.
- I lavori `heavy` e i pacchetti con `"ai"` o `"voce"` passano dal nucleo (`machine.py`, `engine.py`): mai due motori pesanti accesi insieme.

**Prompt IA:** `LLM_INTENTS` e la parte variabile di `LLM_SYSTEM` si costruiscono all'avvio con le voci `LLM` dei soli pacchetti accesi. Un prompt più corto dà una risposta più veloce sul PC da 4 GB.
- Le righe di oggi si spostano **identiche e nello stesso ordine**.
- I casi di `intent_from_llm` che passano da un pacchetto all'altro (`doc_correct` → `doc_work`, `write` corto → `chat`, `fix_pc` che ripassa da `fixit.match`) **restano nel nucleo**: un adattamento per pacchetto non li coprirebbe.

**Telefono:** `REMOTE_INTENTS` di `cloud/bridge.py` diventa l'unione dei `REMOTE` dei pacchetti accesi più quelli del nucleo. Se un intent appartiene a un pacchetto spento, il telefono riceve la stessa frase chiara di `act`.

---

## 6. Albero delle cartelle dopo il refactor

```
mingo/
  app.py  assistant.py  router.py  intent.py  background.py  config.py
  server.py  voice.py  speech.py  heard.py  engine.py  llm.py  machine.py ...   (nucleo, dove è oggi)
  tools/
    files.py  finder.py  winsearch.py                (ricerca e file: nucleo)
    italian.py  textract.py  ocr.py  security.py  testo.py   (attrezzi comuni)
    fixit.py  pcdo.py ...                            (alias temporanei di una riga, tolti alla fine)
    hunspell/  omofoni.json.gz
  pacchetti/
    __init__.py          (ALL, on, find, tool)
    _esempio/            (pacchetto minimo da copiare, circa 30 righe, spento)
    aiuto_pc/            __init__.py  fixit.py  pcdo.py  pcguide.py  howto.py  system.py  README.md
    riordino/            __init__.py  organize.py  README.md
    quotidiano/          __init__.py  everyday.py  README.md
    crea_file/           __init__.py  compose.py  README.md
    documenti/           __init__.py  review.py  docfix.py  office.py  textdocs.py  README.md
    dettatura/           __init__.py  dictation.py  writing.py  README.md
    studio/              __init__.py  study.py  live.py  README.md
    web/                 __init__.py  browser.py  README.md
    sicurezza/           __init__.py  clickfix.py  README.md
    telefono_cloud/      __init__.py  (cloud/ spostato)  README.md
tests/                   (resta piatta, senza sottocartelle: pytest non confonde i nomi)
  test_pacchetti.py      (il contratto, controllato su tutti i pacchetti)
  test_ordine_regole.py  (fotografia del router: circa 2000 frasi → intent)
  test_fixit.py  test_everyday.py ...   (nomi di oggi; i nuovi si chiamano test_<pacchetto>_<cosa>.py)
packaging/               (corpora e check restano qui: li usano i workflow CI)
docs/
  pacchetti.md           (il contratto, cosa offre il nucleo, tabella dei pacchetti)
```

---

## 7. Schema della documentazione di ogni pacchetto

Ogni pacchetto ha il suo `README.md` dentro la propria cartella, così codice e documentazione si spostano insieme. Chi cambia il codice aggiorna il README nello stesso commit. Titoli obbligatori (li controlla `test_pacchetti.py`):

```
# <Titolo del pacchetto>
## Cosa fa                (3 righe, per chi non programma)
## Frasi che capisce      (esempi veri, uno per intent)
## Frasi che NON deve prendere   (e dove devono finire: «trova la foto della pioggia» non è meteo)
## Regole e posizione in RULES   (perché sta in quel punto della lista)
## Intent e pulsanti      (do_*, act_*, e chi chiama i pulsanti: risposte, menu.js, scorciatoie)
## Uso dell'IA            (quali intent, cosa succede senza modello)
## Strumenti offerti      (nome, cosa riceve, cosa restituisce, chi li usa)
## Strumenti usati        (da quali pacchetti, cosa succede se mancano)
## Impostazioni e lavori automatici
## Novità ed eventi
## Cosa si può annullare
## Requisiti              (windows / ai / voce / internet, comportamento sul PC da 4 GB)
## Telefono               (intent in REMOTE)
## Test, corpus e check su Windows   (comandi esatti, numeri dell'ultima misura)
## Limiti noti
```

---

## 8. Git

**Situazione di oggi:**
- su 160 commit, 158 hanno «Claude» come autore;
- il ramo di riferimento su GitHub (`origin/HEAD`) è `claude/compassionate-meitner-t9iwuh`, ma `origin/main` esiste già;
- in `docs/` ci sono file ancora non committati.

**Rami:**
- `main` diventa il ramo stabile e protetto: ci si arriva solo con una PR e la CI verde. Si usa `origin/main`, che esiste già, al posto di rinominare. Prima va controllato cosa contiene rispetto a `claude/compassionate-meitner-t9iwuh`. **[DA DECIDERE]**
- `dev-marco` (e `dev-pietro`) sono rami personali.
- Per ogni passo del refactor si fa un ramo breve, staccato da `main`: `refactor/00-rete`, `refactor/01-scheletro`, `refactor/02-rules`, `pacchetto/quotidiano`, `pacchetto/aiuto-pc`...
- Il lavoro macOS di Pietro (revertito in `51591d1`) rientra su un suo ramo **dopo** lo scheletro, come pacchetto oppure come modifica al nucleo. **[DA DECIDERE]**

**Flusso di ogni giorno:**
```
git switch main && git pull
git switch -c pacchetto/quotidiano
... lavoro, pytest ...
git commit -m "quotidiano: move everyday into the package"
git push -u origin pacchetto/quotidiano
gh pr create --base main      # Marco fa il merge quando la CI è verde
```

**Autore dei commit:**
- L'autore è sempre Marco (`Marchy02`), o Pietro per i commit di Pietro. Claude non è mai l'autore, e non si usa mai `--author`.
- La storia passata non si riscrive.
- Non basta ricordarselo, serve un controllo: un passo della CI che fallisce se nei commit della PR (`git log --format=%an origin/main..HEAD`) c'è un autore diverso da Marchy02 o Pietro. Va aggiunta anche una riga nel CLAUDE.md.
- Niente riga `Co-Authored-By` di Claude (deciso da Marco).

**Commit:**
- I messaggi restano in inglese come oggi, con il pacchetto in testa: `aiuto_pc: printer, restart the queue`.
- Un commit sposta **oppure** modifica, mai le due cose insieme, così la differenza si legge.
- Ogni commit lascia i test verdi. Niente `[skip ci]` sui commit del refactor.

**PR:**
- **Una PR per ogni pacchetto spostato.** Contiene solo quel pacchetto, la sua riga in `ALL`, le sue righe in `RULES` e il suo README.
- La PR non corregge bug: i bug 13 e 14 (ordine di fixit e di help) vanno in PR separate, dopo.
- La descrizione riporta i conteggi dei corpora prima e dopo («SBAGLIATA», «non capita»), che devono essere identici, e la RAM all'avvio.
- CODEOWNERS (`mingo/*.py` assegnato a Marco) si aggiunge solo quando ci lavora più di una persona. **[DA DECIDERE]**

**Versioni:**
- Un tag `v0.N` su `main` dopo ogni passo della migrazione: `v0.1` per lo scheletro, `v0.2` per quotidiano...
- Niente versioni per singolo pacchetto.
- I tag `v*` restano quelli che fanno partire `build.yml` per l'installer.

**Controlli CI**, usando i workflow che ci sono già:
1. pytest su Ubuntu, come oggi;
2. `test_pacchetti.py`, che controlla:
   - i campi obbligatori e i `NAME` unici;
   - nessun `do_`/`act_` doppio, né tra pacchetti né con `Assistant`;
   - nessun `from mingo.pacchetti.<altro>` dentro un pacchetto;
   - ogni nome in `USES` esiste;
   - ogni pacchetto si importa su Linux;
   - il README ha tutti i titoli;
3. `test_ordine_regole.py`: la fotografia di circa 2000 frasi, veloce, a ogni PR;
4. test «tutto spento»: Mingo parte, risponde a «ciao» e trova i file;
5. test «uno spento alla volta»: scopre chi non gestisce `core.tool(...) is None`;
6. test con un `settings.json` vecchio, che deve essere letto identico;
7. il controllo dell'autore dei commit;
8. i corpora completi (300k frasi) **solo** nella PR del pacchetto toccato. Prima va misurato quanto ci mettono (passo 0);
9. la build PyInstaller su Windows (`windows-check.yml`), con un controllo che l'exe contenga tutti i pacchetti di `ALL`.

---

## 9. Piano di migrazione a passi piccoli

Ogni passo è una PR. Dopo ognuno Mingo funziona e i test sono verdi.

0. **Prima di tutto:**
   - fare le correzioni 6-12 di `analisi-problemi.md` (perdita di dati), con i test verdi; quelle di sicurezza (1-5) si fanno quando si sposta il pacchetto `sicurezza`;
   - committare i documenti ancora aperti in `docs/`;
   - scegliere `main` e mettere il controllo dell'autore in CI;
   - **rete di sicurezza:** lanciare tutti i corpora e salvare i conteggi e il tempo che ci mettono, misurare la RAM all'avvio, creare `test_ordine_regole.py` (circa 2000 frasi prese dai corpora, con l'intent attuale salvato in un JSON).

   In questo passo non si cambia nessun comportamento.
1. **Scheletro:**
   - `intent.py` (con il re-export da `router.py`);
   - `pacchetti/__init__.py` con `ALL = []`;
   - `core.tool`, `core.state`, la riga di fallback in `handle` e `act`;
   - `test_pacchetti.py`, `docs/pacchetti.md`, il pacchetto `_esempio`.

   Nessun comportamento cambia.
2. **`_route` diventa la lista `RULES`**, ancora con le funzioni di oggi. Questo passo si fa **da solo**: è il più delicato. La fotografia e i corpora devono dare numeri identici.
3. **Primo pacchetto: `quotidiano`.** Perché lui:
   - è piccolo, ha già `test_everyday.py` e gira su Linux;
   - `route_everyday` è già una funzione separata;
   - tocca quasi tutti i punti del contratto: regola, voce IA con `EVERYDAY_INTENTS`, impostazione `city`, stato (meteo e promemoria) in `start`, eventi `reminder`;
   - offre lo strumento `meteo`, che serve al passo dopo;
   - toglie `from mingo.tools import everyday` dalla riga 6 di `router.py`.

   In `mingo/tools/everyday.py` resta per ora un alias di una riga, così le `monkeypatch` e i corpora continuano a funzionare:
   ```python
   import sys; from mingo.pacchetti.quotidiano import everyday; sys.modules[__name__] = everyday  # alias temporaneo
   ```
   Un test controlla che `mingo.tools.everyday is mingo.pacchetti.quotidiano.everyday`.
4. **`crea_file`:** è la prima prova vera della sezione 4, perché usa `core.tool("meteo")`. Si controlla anche che con quotidiano spento continui a funzionare. In questo passo `_distance` sale in `tools/testo.py`.
5. **I piccoli secondari, uno per PR:** `web`, `sicurezza`, `dettatura`, `telefono_cloud`. `studio` è il primo con `NEEDS = {"ai"}`: serve a provare che sul piano da 4 GB si spegne da solo.
6. **`documenti`:** è grande ma ha molti test, quindi è un buon banco di prova per le `monkeypatch`.
7. **`riordino`:** prima le parole delle cartelle salgono in `tools/testo.py`, poi si sposta `organize` con i lavori `tidy_downloads` e `duplicate_scan`.
8. **`aiuto_pc`:** il più grande e il più prezioso (circa 600 righe in `assistant.py` più i 1008 di `fixit.py`). Arriva quando il contratto ha già funzionato più volte, in un momento concordato in cui Marco non ci sta lavorando, per evitare conflitti. `_fix_*` e `_do_*` si spostano senza cambiarli. Prima e dopo si lanciano tutti i corpora e `fixit_check` su Windows vero.
9. **Pulizia:**
   - si tolgono gli alias e si aggiornano gli import di test e `packaging/`;
   - `LLM_INTENTS` fisso sparisce;
   - si aggiorna `docs/flusso-richiesta.md` e si mette il tag.

In ogni PR di pacchetto, i test che chiamavano `assistant.do_x(...)` continuano a funzionare grazie al fallback, oppure passano a `a.handle("frase")`.

---

## 10. Diagramma

```mermaid
flowchart TB
    U([Utente: voce, isola, chat, telefono]) --> IO[Ingresso e uscita<br/>voice, shell, island, server, bridge]
    IO --> H[assistant.handle<br/>quiz e route_followup, poi router]
    H --> R[router.RULES<br/>lista unica, vince la prima<br/>salta i pacchetti spenti]
    R -- nessuna regola --> LLM[Ripiego IA<br/>prompt con le voci LLM dei soli pacchetti accesi]
    R --> D{do_intent}
    LLM --> D
    D -- metodo del nucleo --> N[Nucleo<br/>Annulla, memoria, trova file, chat]
    D -- packages.find --> P

    subgraph NUCLEO[Servizi del nucleo]
        S[Settings + packages]:::c
        NW[News / EventBus]:::c
        AL[ActionLog - Annulla]:::c
        BG[Background - JOBS]:::c
        T[core.tool - registro strumenti]:::c
        AT[tools: files, finder, italian, textract, testo]:::c
    end

    subgraph P[Pacchetti - stesso contratto]
        PC[aiuto_pc]
        RI[riordino]
        QU[quotidiano<br/>TOOLS: meteo]
        CF[crea_file<br/>USES: meteo]
        DO[documenti]
        ST[studio<br/>NEEDS: ai]
        AL2[dettatura, web, sicurezza, telefono_cloud]
    end

    QU -- offre meteo --> T
    T -- core.tool meteo, None se spento --> CF
    P -- core.news / core.events --> NW
    P -- core.log.begin --> AL
    P -- JOBS / start / stop --> BG
    P -- import diretto --> AT
    S -- acceso / spento / NEEDS --> P
    classDef c fill:#eef,stroke:#88a
```

---

## 11. Rischi e cosa NON fare

**Rischi:**
- **Ordine delle regole.** Basta spostare una regola senza la fotografia e i corpora prima e dopo, e Mingo cambia risposta su migliaia di frasi senza che nessuno se ne accorga. Per questo il passo 2 va da solo, e ogni PR riporta i numeri.
- **Testo di `LLM_SYSTEM`.** Se cambia, cambia il comportamento del modello. Le righe si spostano identiche e nello stesso ordine.
- **Import Windows all'avvio** in un pacchetto: fanno cadere tutta la suite su Linux.
- **`monkeypatch` su `mingo.core.assistant` e su `mingo.tools.<x>`** (94 in tutto nei test). Dopo lo spostamento potrebbero sostituire la cosa sbagliata e far passare test che non provano niente. Gli alias `sys.modules` e il test che li verifica servono a questo. Il comportamento con `monkeypatch` va provato al passo 3.
- **Import circolare** router → pacchetti → router. Si evita con `intent.py`, e nessun pacchetto importa `router` a livello di modulo.
- **PyInstaller:** ogni file di dati di un pacchetto va aggiunto allo spec, altrimenti l'exe parte ma la funzione non va.
- **Pulsanti fissi** in `menu.js` e `app.py` verso pacchetti spenti: vanno nascosti o devono dare una risposta chiara.
- **Corpora lenti in CI:** se un giro dura decine di minuti, il confronto non verrà fatto davvero. Per questo a ogni PR gira la fotografia, e i corpora completi solo per il pacchetto toccato.

**Cosa NON fare:**
- niente registro automatico, entry point, decoratori, classi base, `importlib` o lettura della cartella;
- niente `__getattr__` magico su `Assistant`;
- niente numeri di priorità sparsi nei pacchetti;
- non spostare il nucleo in `mingo/core/`;
- niente impostazioni che non siano sì/no, per ora;
- non riscrivere la UI degli eventi: basta il tipo generico `card`;
- non spezzare `fixit.py`;
- non accendere e spegnere i pacchetti a caldo;
- niente versioni per singolo pacchetto;
- non correggere bug durante uno spostamento;
- non fare tutto in una PR;
- non cominciare prima delle correzioni 6-12.

---

## 12. Decisioni aperte per Marco

1. **Nomi di pacchetti e campi in italiano o in inglese?** Raccomandazione: cartelle in italiano (`aiuto_pc`, `quotidiano`), campi in inglese (`NAME`, `RULES`, `do_*`) come il resto del codice.
2. **Trovare file resta nel nucleo?** Raccomandazione: sì. Quasi tutto ne dipende (background, bridge, `route_followup`, `find_file` come ultima regola). Diventa pacchetto solo il riordino.
3. **L'ordine sta in una lista unica in `router.py` o in un numero dentro ogni pacchetto?** Raccomandazione: lista unica, perché si legge in un solo posto e non ci sono pareggi.
4. **Spegnere un pacchetto vale subito o al riavvio?** Raccomandazione: al riavvio.
5. **Caricamento pigro dei pacchetti spenti, per risparmiare RAM?** Raccomandazione: per ora no. Si misura la RAM al passo 0 e dopo ogni pacchetto, e se ne riparla solo se cresce.
6. **Il quiz e `route_followup` restano casi speciali del nucleo?** Raccomandazione: sì, per ora, scritto nel README di studio. Un aggancio «prima del router» si aggiunge solo se un secondo pacchetto ne ha bisogno.
7. **Primo pacchetto da spostare?** Raccomandazione: `quotidiano`, poi `crea_file`. `aiuto_pc` per ultimo, in un momento concordato.
8. **Ramo di riferimento?** Raccomandazione: usare `origin/main`, che esiste già, dopo aver controllato la differenza con `claude/compassionate-meitner-t9iwuh`, e proteggerlo. Il ramo `claude/...` si archivia.
9. **CODEOWNERS?** Raccomandazione: solo se Pietro, o un altro, lavora davvero sul progetto.
10. **Il lavoro macOS di Pietro?** Raccomandazione: rientra dopo lo scheletro, su un suo ramo e in una PR separata.
11. **Corpora completi in CI?** Raccomandazione: si decide dopo aver misurato il tempo al passo 0. A ogni PR la fotografia da 2000 frasi, i corpora completi solo per il pacchetto toccato.

---

*Cosa non ho controllato:*
- *non ho eseguito né i test né i corpora;*
- *non ho letto riga per riga i gestori di ogni pacchetto dentro `assistant.py`, quindi le firme `do_x(core, ...)` vanno verificate pacchetto per pacchetto;*
- *l'appartenenza di `type_here` e `spell` non è verificata;*
- *l'alias `sys.modules` usato insieme a `monkeypatch` non l'ho provato.*

*Rischio principale: il passo 2 (`_route` trasformato in `RULES`) può cambiare le risposte senza farsi notare. Va approvato solo se la fotografia e i conteggi dei corpora restano identici.*

---

## 13. Decisioni prese (2026-11-18)

Ho confrontato le tre proposte e ho ricontrollato sul codice i fatti su cui si basano le scelte.

| Punto | Decisione | Perché (una riga) |
|---|---|---|
| D1 Nomi | Le cartelle sono in italiano dentro `mingo/pacchetti/`: `aiuto_pc`, `riordino`, `quotidiano`, `documenti`, `studio`, `sicurezza`, `telefono`. Campi, funzioni, intent e commit restano in inglese. I moduli dentro la cartella tengono il nome di oggi (`quotidiano/everyday.py`). I `NAME` si fissano al passo 1 e un test li blocca, perché sono chiavi di `settings.json`: rinominarli riaccenderebbe un pacchetto spento. | Tutto in inglese avrebbe perso: chi apre il progetto è uno studente italiano, che cerca «quotidiano» e non «everyday». Con i moduli che tengono il nome, grep trova lo stesso il codice. |
| D2 Ricerca file | Resta nel nucleo, con `files.py`, `finder.py` e `winsearch.py`. Restano nel nucleo anche gli attrezzi usati da più parti: `system.py`, `security.py`, `browser.py`, `writing.py`. `organize.TOPICS` e `review._distance` salgono in `finder.py`. Non si crea `testo.py`. | `finder.py:109` importa `organize.TOPICS`, `router.py:209` e `compose.py:79` importano `review._distance`, `background.py:10` importa `files`, `organize` e `system`. Con `testo.py` ci sarebbe stato un file in più senza un motivo. |
| D3 Ordine regole | Una sola lista `RULES` in `router.py`, letta dall'alto in basso: vince la prima regola che risponde. Nessun numero dentro i pacchetti. | Con i numeri l'ordine sarebbe sparso in 7 cartelle e potrebbero esserci pareggi. Oggi l'ordine è la catena di `_route` più il ripiego `howto` dentro `route()`. |
| D4 Acceso/spento | Vale **al riavvio** e il menu lo dice («vale dal prossimo avvio»). Le regole di un pacchetto spento **girano lo stesso**. `handle`/`act` rispondono «Questo è nel pacchetto X, spento: accendilo da Impostazioni → Pacchetti». Di quel pacchetto non partono `start`, `JOBS` e guardie. Il prompt IA (`LLM_INTENTS`/`LLM_SYSTEM`) resta un testo fisso. Gli interruttori interni ai pacchetti (le guardie) restano a caldo, come oggi in `set_setting`. | «Subito» avrebbe perso: bisognerebbe ricostruire a caldo regole, prompt e lavori, ed è proprio lì che nascono i bug. Saltare le regole dei pacchetti spenti farebbe finire le loro frasi su `find_file`, che è l'ultima regola. |
| D5 Caricamento pigro | No: tutti i pacchetti si importano all'avvio. Si misura la RAM al passo 0 e in ogni PR di pacchetto, e se ne riparla solo se sale di più di circa 20 MB. **Il campo `NEEDS` si toglie.** | Gli import pesanti sono già dentro le funzioni. Lo spegnimento automatico «senza IA» non scatterebbe mai: `machine.plan` sceglie sempre `"small"` o `"large"` (`machine.py:68-69`) e `pc_plan()` non esiste. |
| D6 Quiz e follow-up | Restano due casi speciali del nucleo. `route_followup` e `last_files` sono del nucleo. `handle` tiene `if self.quiz`, ma chiama `packages.find(self, "quiz_answer")`, che restituisce `None` se la frase è un comando di studio. Al passo 0 la chiamata entra nel `try` (bug 10). | Un aggancio generico «prima del router» avrebbe perso: lo userebbe un solo pacchetto. |
| D7 Ordine di migrazione | Rete, scheletro, attrezzi comuni, `RULES`, macOS di Pietro. Poi `quotidiano` (con crea_file e web), `sicurezza`, `telefono`, `studio`, `documenti`, `riordino`, `aiuto_pc`, pulizia. Le correzioni 13, 14 e 19 vengono dopo, in PR proprie. | `studio` come secondo avrebbe perso: serviva a provare `NEEDS ai`, che è stato tolto. `sicurezza` va seconda perché è la prima che usa `start`/`stop`, con le guardie. |
| D8 Ramo stabile | `main` diventa il ramo stabile e predefinito, protetto con PR e CI verde. Si apre una PR `dev-marco` → `main`, che è un fast-forward (verificato: 0 commit dietro, 3 avanti). L'account proprietario del repo (`outlust`) imposta `main` come predefinito e lo protegge. `claude/compassionate-meitner-t9iwuh` riceve il tag `archive/claude-meitner` e si cancella: il suo unico commit in più, `cc099c3`, è già in `dev-marco`. `dev-marco` resta il ramo personale di Marco. | Due rami stabili avrebbero perso: sarebbe solo confusione. Marco da solo non può cambiare il ramo predefinito. |
| D9 CODEOWNERS | Più avanti: il giorno in cui un'altra persona fa PR con regolarità. | Oggi c'è un solo revisore. Le protezioni vere sono la protezione di `main` e il controllo dell'autore in CI. |
| D10 macOS di Pietro | Rientra come lavoro del **nucleo**, non come pacchetto, subito dopo il passo `RULES` e prima di spostare i pacchetti. Pietro fa due PR dal suo ramo, ribasato su `main`: (a) `platforms.py`, `macos.py`, le modifiche ad `app.py`, `config.py`, `speech.py` e `assistant.py`, e `test_macos.py`; (b) il nuovo aspetto della chat e la mascotte, con `mascot-3d.png` (1,4 MB) rimpicciolito. Se servirà nascondere su Mac i pacchetti solo Windows, il campo si aggiunge nella PR (a). | Dopo gli spostamenti avrebbe perso: `fe8ba7a` cambia 22 righe di `assistant.py` (16 file, +419 righe), quindi i conflitti crescerebbero a ogni pacchetto spostato. |
| D11 Corpora in CI | A ogni PR gira solo pytest con le «fotografie»: circa 2000 frasi → intent, il vocabolario di `heard` e l'impronta di `LLM_SYSTEM`. I corpora completi si lanciano in locale prima e dopo ogni PR di pacchetto, e i conteggi vanno nella descrizione della PR. Ogni PR che sposta un file aggiorna nello stesso commit i filtri `paths:` che lo nominano. | Un workflow nuovo per i corpora avrebbe perso: oggi nessun workflow fa girare i corpora delle regole, e un giro lungo verrebbe saltato. `windows-check.yml:6` nomina `mingo/tools/office.py`: dopo lo spostamento quel check smetterebbe di partire senza che nessuno se ne accorga. |
| D12 Pacchetti | Restano **7** pacchetti (erano 10). crea_file e web entrano in `quotidiano`. La dettatura va nel nucleo con la voce. La voce resta nucleo. Niente `_esempio`. Il contratto si riduce (vedi sotto). | `web` dentro `sicurezza` avrebbe perso: `security.py` resta nel nucleo, quindi non serve. Una cartella `scrittura` con la dettatura avrebbe perso: la dettatura parte da un tasto rapido (`app.py:185`), non ha regole nel router e usa lo stesso registratore della voce. |

### Pacchetti definitivi

| Cartella | Titolo | File di oggi che ci vanno | NEEDS | Ordine di migrazione |
|---|---|---|---|---|
| `mingo/pacchetti/quotidiano` | Quotidiano | `tools/everyday.py`, `tools/compose.py`. Da `assistant.py`: `do_time/date/countdown/calc/convert/set_city/weather/reminder/reminders_list/reminders_cancel`, `act_reminder_cancel`, `_on_reminder`, `do_create_file`, `_fill_info`, `do_web_search`, `do_open_site`, `do_read_page`. Lo stato `weather` e `reminders` va in `start(core)`. Regole: crea (prima in `RULES`), `route_everyday`, `web_search`, apri/leggi URL | — (campo tolto; in pratica serve internet per il meteo) | 1° |
| `mingo/pacchetti/sicurezza` | Sicurezza | `tools/clickfix.py` (solo guardie e controlli). Da `assistant.py`: `set_download_guard`, `set_clickfix_guard` (diventano `start`/`stop`), `_on_clickfix_*`, `_on_download_alert`, `act_clickfix_allow`, `act_restore_clipboard`, `act_defender_scan`, `do_pc_security`, `do_check_downloads`, `do_check_url`. Regole: `check_url` (anche l'URL senza altre parole), `pc_security`, `check_downloads`. Correzioni 2 e 3 | — (Windows) | 2° |
| `mingo/pacchetti/telefono` | Telefono e Drive | `cloud/bridge.py` (con `REMOTE_INTENTS` fisso, come oggi), `cloud/google.py`, `cloud/secret_store.py`. Da `assistant.py`: la creazione di Google e Drive in `__init__` (va in `start`), `do_drive_upload`, `act_drive_upload`, `do_send_to_phone`, `act_google_connect`, `act_google_disconnect`. Il lavoro `drive_bridge`. Regole: `send_to_phone`, `drive_upload`. Aggancio `file_buttons` (pulsante «Drive»). Correzioni 1 e 5 | — (internet, account Google) | 3° |
| `mingo/pacchetti/studio` | Studio | `live.py`, `tools/study.py`. Da `assistant.py`: `do_live_start`, `act_live_start`, `_on_live_end`, `do_live_stop`, `act_live_stop`, `do_live_summary`, `do_quiz_start`, `_quiz_answer` (diventa `quiz_answer`), `do_explain`. Regola `route_study` | — | 4° |
| `mingo/pacchetti/documenti` | Documenti | `office.py`, `textdocs.py`, `tools/review.py` (senza `_distance`), `tools/docfix.py`. Da `assistant.py`: `do_doc_work`, `act_doc_pick`, `act_doc_run`, `do_doc_live_stop`, `act_doc_live_stop`, `do_correct_file`, `act_correct_file`, `act_apply_file_fix`, `do_write`, `act_write`, `act_correct_selection`, `act_save_note`. Regole: `route_documents`, `correct_file`, modi di `write`. Aggancio `file_buttons` (pulsante «Correggi»). Filtro di `windows-check.yml` | — (Windows) | 5° |
| `mingo/pacchetti/riordino` | Riordino | `tools/organize.py` (senza `TOPICS`). Da `assistant.py`: `do_organize`, `do_duplicates`, `do_space`, `act_organize_apply`, `act_dup_apply`, `act_quarantine_apply`. Da `background.py`: i lavori `tidy_downloads` e `duplicate_scan`. Regole: `duplicates`, `organize`, `space` | — | 6° |
| `mingo/pacchetti/aiuto_pc` | Aiuto PC | `tools/fixit.py`, `tools/pcdo.py`, `tools/pcguide.py`, `tools/howto.py`. Da `assistant.py`: `do_fix_pc` con tutti i `_fix_*` e gli `act_fix_*` collegati, `do_pc_do` con tutti i `_do_*`, `act_power`, `act_empty_bin`, `act_pc_do`, `do_howto`, `do_performance`, `do_close_program`, `act_close_program`. Da `background.py`: il lavoro `health_watch`. Regole: lezione, `pc_do`, `fix` (in alto), `performance`, `close_program`, il ripiego `howto` (in fondo) | — (Windows) | 7°, in un momento concordato |

### Resta nel nucleo

- Ingresso e uscita: `mingo/app.py`, `__main__.py`, `shell.py`, `island_native.py`, `tray.py`, `server.py`, `ui/`.
- Voce e dettatura: `voice.py`, `speech.py`, `heard.py`, `dictation.py`. Da `assistant.py`: `do_type_here`, `act_type_here`, `do_spell`, `act_copy_text`, `act_dictation_toggle`, `act_last_answer`, `voice_turn`, `island_*`.
- `router.py`: `normalize`, `clean`, `route`, `route_followup`, la lista `RULES` e le regole del nucleo (annulla, saluti, `type_here`, `spell`, aiuto, `remember_*`, `recall`, `where_is`, `find_file` per ultima). Poi `LLM_INTENTS`/`LLM_SYSTEM`, che restano un testo fisso, `intent_from_llm` ed `EVERYDAY_INTENTS`.
- `intent.py` (nuovo): solo la classe `Intent`, reimportata da `router.py`.
- `assistant.py`: `handle` (con il quiz e `route_followup`), `act`, `set_setting`, `home`, `start_background`, Annulla, memoria, `do_find_file`, `do_where_is`, `do_open_shown`, `_file_list` (che chiede `file_buttons` ai pacchetti), `do_chat`, `act_open_*`, `act_quarantine_file`, `act_dismiss_news`, `act_download_model`, `act_download_voice`, saluti e aiuto.
- Servizi: `config.py` (+ `Settings.packages`, dove una chiave che manca vale «acceso»), `memory.py`, `actions.py`, `background.py` (scheduler, `News`, `index_refresh`), `engine.py`, `llm.py`, `machine.py`, `winsys.py` (+ `_dlls`, `read_clipboard`, `write_clipboard` presi da `clickfix`).
- Attrezzi comuni: `tools/files.py`, `tools/finder.py` (+ `TOPICS`, + `_distance`), `tools/winsearch.py`, `tools/italian.py`, `hunspell/`, `omofoni.json.gz`, `tools/textract.py`, `tools/ocr.py`, `tools/security.py`, `tools/browser.py`, `tools/writing.py`, `tools/system.py`.
- `mingo/pacchetti/__init__.py`: `ALL` scritto a mano, `on(core)` e `find(core, nome)`.
- Test: `test_pacchetti.py` e le tre fotografie (router, vocabolario di `heard`, impronta di `LLM_SYSTEM`).

### Ordine di lavoro del refactor

Ogni passo è una PR verso `main`, con i test verdi. Un commit sposta **oppure** modifica, mai le due cose insieme.

0. **Rete di sicurezza e correzioni.** Nessun cambio di comportamento oltre ai bug corretti.
   1. Una PR `dev-marco` → `main` (fast-forward). L'account `outlust` rende `main` il ramo predefinito e lo protegge. Si mette il tag `archive/claude-meitner` e si cancella `claude/compassionate-meitner-t9iwuh`.
   2. `refactor/00-autore`: un controllo in CI che fallisce se un commit della PR ha un autore diverso da Marchy02 o Pietro.
   3. `fix/06-annulla`, `fix/07-salvataggi`, `fix/08-riordino-interrotto`, `fix/09-doppioni-grandi`, `fix/10-quiz-try`, `fix/11-word-live`, `fix/12-file-live`: una PR per correzione, ognuna con il suo test.
   4. `refactor/00-rete`: la fotografia di circa 2000 frasi → intent, presa dai corpora e con anche i casi di follow-up. Poi la fotografia del vocabolario di `heard._vocab()`, l'impronta del testo di `LLM_SYSTEM` e la RAM all'avvio. In locale si lanciano i corpora completi e si annotano conteggi e tempi.
1. **`refactor/01-scheletro`:** `intent.py`, `pacchetti/__init__.py` con `ALL = []`, `on`, `find`, la riga di ripiego in `handle` e `act` con il messaggio «pacchetto spento», `core.state`, `Settings.packages`, `test_pacchetti.py` e `docs/pacchetti.md`. Il quiz passa da `packages.find` con un ripiego sul metodo di oggi.
2. **`refactor/02-attrezzi`:** solo spostamenti, con un re-export di una riga dal posto vecchio. Le funzioni degli appunti vanno da `clickfix` a `winsys`, `TOPICS` va in `finder`, `_distance` va in `finder`.
3. **`refactor/03-rules`:** `_route` diventa `RULES` con le funzioni di oggi, in una PR da sola. Le tre fotografie e i conteggi dei corpora devono restare identici.
4. **Pietro, ramo `dev-pietro`:** PR (a) per la piattaforma macOS nel nucleo, poi PR (b) per l'aspetto della chat e la mascotte.
5. **`pacchetto/quotidiano`:** everyday, compose e web. `router.py:6` smette di importare `everyday`. `heard._vocab` e `heard.py:29` leggono i nuovi percorsi: è l'unica eccezione ammessa, scritta in `test_pacchetti.py`. In `tools/` resta l'alias di una riga. Il README di questo pacchetto fa da esempio da copiare.
6. **`pacchetto/sicurezza`:** le guardie passano in `start`/`stop`. Le correzioni 2 e 3 vanno in commit separati, dopo lo spostamento.
7. **`pacchetto/telefono`:** sparisce `cloud/` e nasce l'aggancio `file_buttons`. Correzioni 1 e 5.
8. **`pacchetto/studio`.**
9. **`pacchetto/documenti`:** nello stesso commit si aggiorna il filtro di `windows-check.yml`.
10. **`pacchetto/riordino`.**
11. **`pacchetto/aiuto-pc`:** in un momento concordato. Prima e dopo si lanciano tutti i corpora e `fixit_check` su Windows.
12. **`refactor/12-pulizia`:** si tolgono gli alias e i re-export, si aggiornano gli import di test e `packaging/` e le `datas` di `mingo.spec`, si aggiorna `docs/flusso-richiesta.md` e si mette il tag `v0.N`.
13. **Dopo il refactor, una PR ciascuna con la differenza della fotografia spiegata:** `fix/13-fixit-largo`, `fix/14-regole`, `fix/19-folder-words` (usa `router.FOLDER_WORDS`), `fix/04-dettatura`.

### Cosa cambia rispetto alla proposta

- **Sezioni 1 e 6:** i pacchetti scendono da 10 a 7. `crea_file` e `web` entrano in `quotidiano`, `dettatura` finisce nel nucleo, `telefono_cloud` diventa `telefono`. Spariscono `_esempio` e `tools/testo.py`.
- **Sezione 2:** nel nucleo ci sono anche `dictation.py`, `system.py`, `browser.py`, `writing.py` e le funzioni degli appunti in `winsys.py`. `system.py` non va più in `aiuto_pc` e `writing.py` non va più in `dettatura`.
- **Sezione 3:** il contratto si riduce a `NAME`, `TITLE`, docstring, `EXAMPLES`, `SETTINGS`, `JOBS`, `rule_*`, `do_*`, `act_*`, `job_*`, più `start`/`stop` e `file_buttons(core, path)` facoltativi, e il README. Si tolgono `NEEDS`, `USES`, `TOOLS`, `LLM`, `REMOTE` e l'evento generico `card`.
- **Sezione 4** (strumenti di un altro pacchetto): **si toglie tutta**. Non esistono `core.tool` né `USES`. La regola diventa: «un pacchetto importa solo il nucleo; quello che serve a due pacchetti sale nel nucleo».
- **Sezione 5:** `route()` non salta le regole dei pacchetti spenti, perché ci pensa il messaggio di `handle`/`act`. `usable()` e lo spegnimento automatico sui PC da 4 GB spariscono. Il prompt IA non si costruisce dai pacchetti accesi e `LLM_INTENTS` resta fisso: si annulla la riga «`LLM_INTENTS` fisso sparisce» del passo 9. `REMOTE_INTENTS` resta una lista fissa in `bridge.py`.
- **Sezione 7:** dallo schema del README si tolgono «Strumenti offerti», «Strumenti usati» e «Requisiti».
- **Sezione 8:** `main` è deciso, `claude/...` va archiviato con un tag e cancellato, CODEOWNERS si rimanda. I corpora completi non girano in CI: si lanciano in locale e i conteggi vanno nella PR. Il controllo in CI di `USES` sparisce. Si aggiungono le fotografie del vocabolario di `heard` e dell'impronta di `LLM_SYSTEM`. Il test «uno spento alla volta» diventa «ogni frase di un pacchetto spento dà il messaggio di pacchetto spento».
- **Sezione 9:** nuovo ordine (quotidiano, sicurezza, telefono, studio, documenti, riordino, aiuto_pc). C'è un passo in più per gli attrezzi comuni prima di `RULES`, e il lavoro macOS rientra subito dopo `RULES`. La correzione 4 (dettatura) non è più legata a un pacchetto.
- **Sezione 10:** dal diagramma si tolgono `core.tool`, `TOOLS: meteo`, `USES: meteo` e `NEEDS: ai`.
- **Sezione 11:** nuovo rischio. `heard._vocab()` legge le stringhe dei moduli delle regole (`heard.py:249-275`), quindi spostare le regole cambia in silenzio la pulizia del parlato. Lo copre la fotografia del vocabolario.

*Non ho eseguito né i test né i corpora. I numeri di riga dei gestori di `assistant.py` li ho ricontrollati solo in parte. L'alias `sys.modules` insieme a `monkeypatch` resta da provare al passo 5.*

### Correzione di Marco alle decisioni: gli strumenti tra pacchetti restano

L'arbitro aveva tolto `core.tool`, `TOOLS` e `USES` (sezione 4). Marco li ha chiesti esplicitamente: ogni pacchetto espone i suoi strumenti e gli altri li possono usare. Restano, nella forma più semplice:

- `TOOLS = {"meteo": funzione}`: gli strumenti che il pacchetto offre (anche vuoto).
- `USES = ["meteo"]`: gli strumenti di altri pacchetti che usa (anche vuoto); un test controlla che ogni nome esista.
- `core.tool("meteo")` restituisce la funzione, oppure `None` se il pacchetto che la offre è spento: chi la usa deve andare avanti senza.
- Un pacchetto non importa mai un altro pacchetto. Quello che serve a tanti sale nel nucleo; quello che appartiene a un pacchetto si espone con `TOOLS`.

Contratto finale: `NAME`, `TITLE`, docstring, `EXAMPLES`, `SETTINGS`, `JOBS`, `TOOLS`, `USES`, `rule_*`, `do_*`, `act_*`, `job_*`, `start`/`stop` e `file_buttons(core, path)` facoltativi, `README.md`.

---

## 14. Nuovo taglio: un pacchetto per ogni area di problemi (2026-11-18)

Decisione di Marco: **ogni pacchetto è un problema della persona** («non va internet»), non un tipo di funzione. Non troppo specifico, altrimenti i pacchetti diventano troppi. Sostituisce la tabella «Pacchetti definitivi» della sezione 13; il resto (scheletro, `RULES`, contratto, test) resta valido.

### La forma di ogni pacchetto problema

Ogni pacchetto problema risponde alle stesse quattro domande:

1. **Capisci:** le frasi che lo riguardano (`rule_*`).
2. **Controlla:** com'è la situazione vera sul PC.
3. **Sistema:** la riparazione sicura, con conferma e Annulla, solo se si può fare senza rischi.
4. **Spiega:** se non può sistemare, i passi semplici da fare a mano.

Aggiungere un problema noto = aggiungere una voce al pacchetto della sua area. Le guide «come faccio…» (`howto.py`) e le azioni dirette (`pcdo.py`, per esempio «alza il volume») vanno nel pacchetto del loro argomento.

### Pacchetti

| Pacchetto | Area | Cosa ci va (dal codice di oggi) |
| --- | --- | --- |
| `internet` | rete e browser | internet, Wi-Fi, errori DNS e certificato, zoom/cache/pop-up/password del browser, «solo un sito non va» |
| `audio_video` | sentire, parlare, vedersi | audio, microfono, webcam, bilanciamento, volume, musica |
| `schermo` | quello che si vede | schermo girato o nero, risoluzione, secondo monitor, luminosità, finestra fuori schermo o bianca, tema scuro, screenshot |
| `periferiche` | cose collegate al PC | stampante, tastiera, mouse (anche senza fili), chiavette USB e rimozione sicura, Bluetooth |
| `pc` | Windows e velocità | PC lento, programma bloccato, chiudi programma, avvio lento, aggiornamenti, ora sbagliata, Start, barra, icone, accesso, lingua, disinstallare, batteria, spegni/riavvia/blocca |
| `file` | i propri file | riordino, doppioni, disco pieno, file in uso, zip, cestino, percorsi troppo lunghi |
| `sicurezza` | truffe e pericoli | siti truffa, download sospetti, ClickFix, antivirus |

Pacchetti extra (aiutano, non risolvono problemi): `quotidiano` (fatto), `documenti`, `studio`, `telefono`.

### Decisioni prese con questo taglio

- **Ricerca dei file:** il motore (indice, `files.py`, `finder.py`, `winsearch.py`) resta nel nucleo, perché lo usano follow-up, ponte e riordino. Le frasi «non trovo il file», «dov'è…» restano per ora nel nucleo: si spostano in `file` solo se il ponte e `route_followup` passano da `pacchetti.find`.
- **Ordine:** dentro `fixit.match` l'ordine dei controlli conta (`_simple`, guide prima, `_RULES`, guide dopo). Spezzando `fixit.py` per area, l'ordine resta nella lista unica `RULES` e la fotografia delle frasi deve restare identica.
- **`aiuto_pc` non esiste più:** il suo contenuto si divide tra `internet`, `audio_video`, `schermo`, `periferiche`, `pc`.

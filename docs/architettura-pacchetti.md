# Come funziona Mingo a pacchetti

Aggiornato al 2026-11-18. È la descrizione completa di dove vogliamo arrivare. Il contratto breve per chi scrive un pacchetto è in [pacchetti.md](pacchetti.md); la storia delle decisioni è in [piani/pacchetti.md](piani/pacchetti.md).

## 1. In una frase

Mingo è un **nucleo piccolo** che capisce la persona e parla con lei, più tanti **pacchetti** che si agganciano tutti allo stesso modo. Quasi ogni pacchetto è **un'area di problemi** della persona («non va internet», «non sento»): la capisce, controlla il PC, la sistema se può, altrimenti spiega cosa fare.

## 2. Due tipi di pacchetto

**Pacchetti problema**: risolvono un'area di problemi.

| Pacchetto | Area | Esempi |
| --- | --- | --- |
| `internet` | rete e browser | «non va internet», Wi-Fi, un sito non si apre, pagine giganti |
| `audio_video` | sentire, parlare, vedersi | «non sento», microfono, webcam in chiamata, volume |
| `screen` | quello che si vede | schermo girato o nero, secondo monitor, luminosità, finestra sparita |
| `devices` | cose collegate al PC | stampante, tastiera, mouse, chiavetta, Bluetooth |
| `desktop` | barra, Start, icone | barra delle applicazioni bloccata, Start non si apre, icone del desktop sparite |
| `updates` | Windows Update | aggiornamenti bloccati, il PC non si aggiorna |
| `battery` | la batteria del portatile | si scarica subito, non si carica |
| `pc` | Windows e velocità | PC lento, programma bloccato, ora, password, disinstallare, spegni/riavvia |
| `files` | i propri file | riordino, doppioni, disco pieno, zip, cestino |
| `security` | truffe e pericoli | siti truffa, download sospetti, ClickFix |

**Pacchetti extra**: aiutano, ma non risolvono un problema.

| Pacchetto | Cosa fa |
| --- | --- |
| `everyday` | ora, date, meteo, timer, calcoli, crea un file, web (**già fatto**) |
| `memory` | ricorda fatti, link e posti e li ritrova; «Salva come nota» (**già fatto**; il magazzino `core.memory` resta nel nucleo) |
| `conversation` | ciao, grazie, «come stai?», «aiuto», la chiacchiera libera con l'IA (**già fatto**; «Non ho capito» e il pulsante `chat` restano nel nucleo) |
| `documents` | correggere testi e documenti, correzione mentre scrivi, schemi, «come si scrive», dettatura (**già fatto**; `office`, `textdocs`, `review` sono nella sua cartella; il motore della dettatura e gli attrezzi `docfix`, `writing` restano condivisi) |
| `study` | trascrivere lezioni, riassunti, interrogazioni |
| `conversions` | un file in un altro formato: Word ↔ PDF, Excel ↔ CSV, CSV ↔ JSON ↔ XML, immagini (**già fatto**, l'originale non si tocca; vedi il suo README) |
| `phone` | Google Drive e ponte con il telefono (**già fatto**; il trasporto `mingo/cloud/` resta nel nucleo) |

Regola per decidere se serve un pacchetto nuovo: se la persona lo direbbe come «ho un problema con …», è un'area; se l'area esiste già, il problema è **una voce** in quel pacchetto, non un pacchetto nuovo.

**Un solo livello di pacchetti, con i gruppi dentro.** Non ci sono pacchetti dentro i pacchetti: un pacchetto grande divide i suoi problemi in **gruppi** con la chiave `group` delle voci di `PROBLEMS` (in `devices`: Stampante, Bluetooth, Tastiera e mouse, Chiavetta USB). Il motore ignora i gruppi: servono a ordinare il README e, più avanti, la pagina delle impostazioni. Così ci sono meno interruttori per chi usa Mingo e meno regole per gli studenti che scrivono un pacchetto. Quando un gruppo diventa un'area a sé si fa un pacchetto nuovo, come `updates`, `battery` e `desktop` usciti da `pc`.

## 3. Il nucleo: cosa c'è sempre

- Finestre (isola, chat, menu), server, impostazioni, voce e dettatura.
- Pulizia della frase (`heard.py`), regole di base (annulla anche come «no annulla, rimetti tutto com'era», «aprilo», «sì vai» / «no aspetta» subito dopo una domanda con un solo pulsante: `Assistant.waiting`, mai un pulsante con la sua conferma; saluti e aiuto sono nel pacchetto `conversation`), ricerca dei file, memoria, registro Annulla.
- **La lista unica delle regole** `router.RULES`: l'ordine in cui si prova a capire una frase, per tutti i pacchetti.
- **Il motore dei problemi** (nuovo, `mingo/understanding/problems.py`): un solo codice che, per tutti i pacchetti problema, trova il problema nella frase ed esegue i quattro passi.
- **Il catalogo per il modello** (nuovo): l'elenco delle cose che il modello può scegliere, costruito dai pacchetti accesi.
- Il motore IA (facoltativo) e, in futuro, il classificatore minuscolo ([piani/modelli-specifici.md](piani/modelli-specifici.md)).
- Gli attrezzi comuni: `files`, `finder`, `italian`, `textract`, `ocr`, `security`, `browser`, `writing`, `system`, `winsys`.

## 4. Com'è fatto un pacchetto

```
mingo/packages/<nome>/
  __init__.py   carta d'identità + (pacchetti problema) l'elenco PROBLEMS + regole/gestori
  windows.py    le chiamate al PC: guardare com'è e sistemare (solo se servono)
  README.md     la documentazione, con titoli obbligatori
```

Campi della carta d'identità, uguali per tutti:

| Campo | Cosa contiene |
| --- | --- |
| docstring | una riga: cosa fa, la mostra il menu |
| `NAME`, `TITLE` | nome tecnico (non si cambia più: è una chiave di `settings.json`) e nome nel menu |
| `EXAMPLES` | 3-5 frasi per il menu e l'aiuto |
| `SETTINGS`, `JOBS` | interruttori sì/no e lavori periodici (anche vuoti) |
| `TOOLS`, `USES` | strumenti offerti agli altri pacchetti, strumenti usati dagli altri (anche vuoti) |
| `PROBLEMS` | solo pacchetti problema: l'elenco dei problemi noti (sezione 5) |
| `rule_*`, `do_*`, `act_*`, `job_*` | regole, gestori, pulsanti, lavori: soprattutto nei pacchetti extra |
| `start(core)`, `stop(core)` | facoltativi: preparare lo stato, avviare e fermare guardie |

Il campo `FOR_AI` (le scelte che il modello può fare nel pacchetto, sezione 8) arriverà con il catalogo per il modello: oggi nessun pacchetto lo ha.

## 5. Un pacchetto problema

### L'elenco dei problemi noti

Ogni problema è una voce con le stesse chiavi. Esempio semplificato (le regex vere sono quelle di oggi in `fixit._RULES` e `pcguide.GUIDES`, spostate così come sono):

```python
PROBLEMS = [
    {"id": "printer",
     "about": r"\bstampant\w*|\bstampa(?:re)?\b",       # di cosa parla la frase
     "broken": BROKEN,                              # cosa non va (BROKEN = le parole comuni del nucleo)
     "examples": ["la stampante non stampa", "non riesco a stampare", "problemi con la stampante"],
     "fix": windows.fix_printer,               # guarda, sistema se si può, risponde
     "ask_first": False},                             # True se la riparazione può dare fastidio
    {"id": "usb_eject",                                  # un problema con la sola guida (da pcguide.GUIDES)
     "about": r"\bchiavett\w*|\busb\b",
     "broken": r"togli\w*|rimuov\w*|espell\w*",
     "examples": ["come tolgo la chiavetta"],
     "guide": "1) Clicca la freccia in basso a destra; 2) l'icona della chiavetta; 3) «Espelli».",
     "button": ("Espelli la chiavetta", "pc_do", None, {"action": "eject"})},
]
```

Ogni problema ha **o** `fix` (Mingo guarda e sistema) **o** `guide` (solo i passi a mano, con un pulsante se Mingo può farlo).

### I quattro passi, fatti dal motore del nucleo

```mermaid
flowchart LR
    F[Frase] --> C["1 Capisci<br/>about + broken<br/>di tutti i pacchetti"]
    C --> R{"ha fix?"}
    R -- sì --> K["2 Controlla<br/>3 Sistema<br/>(fix)"]
    R -- no --> G["4 Spiega<br/>guide + button"]
    K -- non si può sistemare --> G
```

1. **Capisci.** Il motore prova i problemi di tutti i pacchetti problema accesi, con la correzione dei refusi e le parole comuni del «non funziona» (oggi in `problems.BROKEN`, `_simple`, `_fix_typos`), sempre nello stesso ordine.
2. **Controlla** e 3. **Sistema.** Il motore chiama `fix(core)`: guarda il PC, sistema se è sicuro (chiedendo prima se `ask_first`), risponde con cosa ha fatto.
4. **Spiega.** Se non c'è `fix`, o non si può sistemare, mostra la `guide` con il pulsante.

Il pacchetto **non scrive** la logica dei quattro passi: la scrive una volta sola il nucleo. Il pacchetto dà solo i dati e le chiamate al PC.

All'inizio `fix` è il metodo `_fix_<id>` di oggi spostato così com'è: fa controllo, riparazione e risposta insieme. Separarlo in funzioni più piccole si fa dopo, un problema alla volta, solo dove serve.

### Aggiungere un problema noto

1. Scegli l'area (il pacchetto). Se il problema non sta in nessuna area, se ne parla prima di creare un pacchetto.
2. Aggiungi una voce in `PROBLEMS`, con almeno 3 `examples`.
3. Se Mingo può sistemarlo, scrivi `fix` in `windows.py`; altrimenti basta la `guide`.
4. Lancia i test: ogni esempio deve portare al suo problema, e la fotografia delle frasi non deve cambiare per le altre.

## 6. Un pacchetto extra

Funziona come `everyday` oggi: regole `rule_*` (messe in ordine nella lista `router.RULES`), gestori `do_*`, pulsanti `act_*`, lavori `job_*`. Vedi il suo [README](../mingo/packages/everyday/README.md): è l'esempio da copiare.

## 7. Collegamenti tra pacchetti

- **Un pacchetto non importa mai un altro pacchetto.**
- Offre strumenti in `TOOLS = {"connesso": windows.connesso}`; chi li usa li scrive in `USES = ["connesso"]` e li chiede al nucleo: `core.tool("connesso")`.
- Se il pacchetto che lo offre è spento, `core.tool` restituisce `None`: chi lo usa va avanti con meno, senza errori.
- Esempio: «non sento in videochiamata» è di `audio_video`, che può chiedere a `internet` se la rete c'è.
- Quello che serve a tanti pacchetti non è uno strumento: sale nel nucleo.

## 8. Il modello e i pacchetti

Il modello **non** parla con i pacchetti attraverso server o endpoint. Ogni pacchetto **dichiara** cosa il modello può scegliere, e il nucleo fa il resto:

```python
FOR_AI = {
    "risolvi_problema": {"descrizione": "la persona ha un problema con internet, il Wi-Fi o un sito",
                         "parametri": {"problema": "una parola: wifi, sito, lento"}},
}
```

```mermaid
flowchart LR
    P1[FOR_AI di ogni pacchetto acceso] --> CAT[Catalogo nel nucleo]
    CAT --> M["Modello: UNA scelta<br/>JSON vincolato"]
    M --> V{"scelta valida<br/>e non rischiosa?"}
    V -- sì --> E[Il nucleo esegue la funzione del pacchetto]
    V -- no --> N[«Non ho capito» + esempi]
```

- **Il catalogo si costruisce dai pacchetti accesi**: nessuna scelta dimenticata. Oggi l'elenco è scritto a mano in `router.LLM_INTENTS` e ne mancano 9 (vedi la valutazione in [piani/modelli-specifici.md](piani/modelli-specifici.md)). Una fotografia del testo del catalogo avvisa quando cambia.
- **Una sola scelta per frase**, in JSON vincolato, come oggi. Niente catene di chiamate: i modelli piccoli non le reggono.
- **Le azioni rischiose** (spegnere, cancellare, svuotare il cestino) passano sempre dalla conferma, anche se le sceglie il modello.
- **Il classificatore minuscolo** usa le stesse etichette del catalogo: regole, classificatore e modello parlano la stessa lingua dei pacchetti.
- **Perché non server MCP per pacchetto**: un processo per pacchetto costa RAM e tempo (il PC da 4 GB non se lo può permettere), e i modelli piccoli sono scarsi con gli strumenti in più passaggi. L'idea di MCP (ogni pacchetto descrive i suoi strumenti) la teniamo, dentro Mingo.
- **In futuro, facoltativo:** un solo server MCP nel nucleo che espone gli stessi strumenti ad assistenti esterni (per esempio un parente che aiuta da remoto). Uno solo, non uno per pacchetto.

## 9. Ordine e frasi

- L'ordine in cui si prova a capire una frase è **una sola lista**, `router.RULES`, letta dall'alto in basso: vince la prima regola che risponde. Il motore dei problemi è una voce di quella lista, nello stesso punto di `fixit` oggi.
- Dentro il motore, l'ordine tra i problemi è quello di oggi: prima le frasi semplici («audio rotto»), poi le guide che vanno prima, poi i problemi in ordine, poi le altre guide.
- La **fotografia** di circa 2000 frasi (`tests/test_snapshot_router.py`) deve restare identica a ogni spostamento.

## 10. I test che obbligano la forma

- `tests/test_packages.py`: campi obbligatori, nomi unici e bloccati, nessun import tra pacchetti, ogni `USES` esiste, README con tutti i titoli, gruppi tutti o nessuno.
- `tests/test_problems.py` (nuovo): per ogni pacchetto problema, ogni voce ha `fix` o `guide`, almeno 3 `examples`, e ogni esempio porta al suo problema.
- Le fotografie di router, vocabolario di `heard` e catalogo per il modello.

## 11. L'albero

```
mingo/
  app.py  __main__.py                                     avvio
  core/          assistant.py (la macchina: handle, act, i motori do_fix_pc/do_pc_do/do_howto, «Intendi…?», Annulla,
                 quarantena, download dei modelli, impostazioni)
                 answer.py  intent.py  config.py  memory.py  actions.py
  understanding/ router.py (RULES: l'ordine di tutte le regole)  heard.py  classifier.py
                 problems.py (il motore dei quattro passi + il confronto unico delle frasi)
  engines/       engine.py  llm.py  machine.py  background.py
  audio/         voice.py  speech.py  dictation.py  live.py
  desktop/       server.py  shell.py  island_native.py  appearance.py  tray.py  winsys.py
  ui/                                                     finestre
  tools/         attrezzi comuni: files finder italian textract ocr
                 security browser writing system docfix
                 pcdo (motore delle azioni + attrezzi di Windows)  howto (motore delle guide)
  packages/
    __init__.py      ALL, on, find, tool, switched_off + catalogo per il modello
    internet/        __init__.py  windows.py  README.md   (fatto)
    audio_video/     __init__.py  windows.py  README.md   (fatto)
    screen/          __init__.py  windows.py  README.md   (fatto)
    devices/         __init__.py  windows.py  README.md   (fatto)
    desktop/         __init__.py  windows.py  README.md   (fatto)
    updates/         __init__.py  windows.py  README.md   (fatto)
    battery/         __init__.py  windows.py  README.md   (fatto)
    pc/              __init__.py  windows.py  README.md   (fatto)
    files/           __init__.py  organize.py  winsearch.py  README.md   (fatto)
    security/        __init__.py  windows.py  README.md    (fatto)
    memory/          __init__.py  README.md                (fatto)
    conversation/    __init__.py  README.md                (fatto)
    documents/       __init__.py  office.py  textdocs.py  review.py  README.md   (fatto)
    everyday/        __init__.py  everyday.py  compose.py  README.md   (fatto)
    study/           __init__.py  README.md                (fatto; il motore audio/live.py resta nel nucleo)
    phone/           __init__.py  README.md                (fatto; il trasporto cloud/ resta nel nucleo)
tests/
  test_packages.py  test_problems.py  test_snapshot_*.py  test_<area>.py …
docs/
  architettura-pacchetti.md   questo file
  pacchetti.md                il contratto breve per gli studenti
```

Da dove arriva il contenuto dei pacchetti problema: `tools/fixit.py` (17 problemi con controllo e riparazione), `tools/pcguide.py` (27 guide), `tools/pcdo.py` (azioni dirette come «alza il volume», ora negli `ACTIONS`), `tools/howto.py` (guide «come faccio…», ora negli `HOWTO`) e i metodi `_fix_*`, `act_fix_*`, `_do_*` di `assistant.py`. Di `pcdo.py` e `howto.py` restano solo i motori (la pulizia della frase, l'ordine, gli attrezzi di Windows): i dati sono divisi per area.

## 12. Cosa c'è già e cosa manca (controllato il 2026-11-19)

| Pezzo | Stato |
| --- | --- |
| `mingo/packages/__init__.py` con `ALL`, `on`, `find`, `tool`, `switched_off` | c'è |
| `router.RULES` con il pacchetto di ogni regola | c'è; le regole dei pacchetti sono nei loro `__init__.py` (nel router restano solo `undo` e i motori del nucleo, cioè lezione, azioni, problemi e ripiego `howto`, segnati `core`). `heard` legge le regole, i testi e i file del pacchetto che usano |
| Pacchetto `everyday` con README | c'è |
| Primo pacchetto problema `devices` con `PROBLEMS` e README | c'è |
| Pacchetto problema `internet` (Wi-Fi, rete, browser; `wifi_on`/`wifi_off`) con `PROBLEMS` e README | c'è |
| Pacchetto problema `audio_video` (audio, microfono, webcam, bilanciamento; volume e musica) con `PROBLEMS` e README | c'è |
| Pacchetto problema `screen` (schermo girato, risoluzione, secondo monitor, luminosità, finestre fuori schermo o bianche, sfarfallio, schermo nero; luminosità a comando) con `PROBLEMS` e README | c'è |
| Pacchetto problema `pc` (ora, programmi bloccati, avvio lento, password di Windows, disinstallare, lingua dei programmi) con `PROBLEMS` e README | c'è |
| Pacchetti problema `desktop` (barra, Start, icone del desktop), `updates` (aggiornamenti), `battery` (batteria), divisi da `pc`, con `PROBLEMS` e README | ci sono |
| Pacchetto `files` (trova e apri i file, «aprilo», riordino, doppioni, spazio; 5 guide sui file in `PROBLEMS`; i lavori `index_refresh`, `tidy_downloads`, `duplicate_scan`) con README | c'è; `pcguide.GUIDES` è vuoto e non c'è più |
| Pacchetto `security` (link e download sospetti, «il PC è protetto?», «Mettilo da parte», Defender; le guardie dei download e ClickFix in `start`/`stop`, `tools/clickfix.py` ora è il suo `windows.py`) con README | c'è; `set_setting` richiama `start` del pacchetto che dichiara la chiave in `SETTINGS` |
| Pacchetto `memory` (ricorda fatti, link e posti, «cosa sai di…», «Apri la memoria», «Salva come nota») con README | c'è; il magazzino `core/memory.py` resta nel nucleo |
| Pacchetto `conversation` (ciao, grazie, «come stai?», «aiuto», chiacchiera con l'IA) con README | c'è; «Non ho capito», «Intendi…?», i pulsanti `chat`, «Leggi tutto» e «Copia» restano nel nucleo; `HELP_EXAMPLES` è in `core/answer.py` |
| Pacchetto `documents` (testi, documento aperto, correzione live, file, «come si scrive», «scrivimi», Ctrl+Alt+D e Ctrl+Alt+C) con README | c'è; stato in `core.state["documents"]`, letto dall'isola; restano nel nucleo il motore della dettatura, «Copia» e l'impostazione «Correzione anche con l'IA»; `office`, `review`, `textdocs` sono nella cartella del pacchetto; `docfix` (anche `files`) e `writing` (anche `everyday`) restano in `tools/` |
| `JOBS` dei pacchetti eseguiti da `engines/background.py` | c'è (solo a pacchetto acceso) |
| `test_packages.py`, fotografie di router e `heard` | ci sono |
| Gruppi dentro i pacchetti (`group` in `PROBLEMS`) per `desktop`, `internet`, `audio_video`, `screen`, `devices`, `files` | ci sono (la pagina delle impostazioni non li mostra ancora) |
| `docs/pacchetti.md` (contratto breve) | c'è, va aggiunto `PROBLEMS` |
| Motore dei problemi `mingo/understanding/problems.py` | c'è |
| Guide «come si fa» nei `HOWTO` dei pacchetti (65, in 10 pacchetti); il motore `tools/howto.py` tiene l'ordine unico `howto.ORDER`, `do_howto` dice quando il pacchetto è spento | c'è |
| Azioni sul PC negli `ACTIONS` dei pacchetti (31, in 8 pacchetti) con i loro `act_<azione>`; il motore `tools/pcdo.py` tiene `match`, l'ordine unico `pcdo.ORDER` e gli attrezzi di Windows; `do_pc_do` chiede `act_<azione>` al pacchetto. «Il PC è lento», «chiudi…» e il lavoro `health_watch` sono del pacchetto `pc` (con `core.throttled`) | c'è; in `assistant.py` resta solo la macchina |
| `FOR_AI` e catalogo per il modello (al posto di `LLM_INTENTS` scritto a mano) | manca |
| `test_problems.py` | c'è |
| Pacchetto `study` (trascrizione di lezioni e riunioni, riassunto, interrogazione, «cosa vuol dire») con README | c'è; stato in `core.state["study"]`, il nucleo legge `live` per il microfono e l'isola e chiede `do_quiz_answer` a ogni frase; il motore `audio/live.py` resta nel nucleo come la dettatura; i comandi all'IA di `tools/study.py` sono ora in `__init__.py` del pacchetto |
| Pacchetto `phone` (carica su Drive, manda al telefono, collega e scollega Google, il lavoro `drive_bridge`) con README | c'è; `mingo/cloud/` (`google.py`, `bridge.py`, `secret_store.py`) resta nel nucleo come trasporto: `core.google`, `core.drive`, `core.bridge`; il ponte chiede `upload_to_drive` al pacchetto con `core.tool` |

## 13. Ordine di lavoro

1. Sistemare i punti lasciati dalla revisione del primo giro (ponte del telefono che non passa da `packages.find`, la chat che usa `everyday` dal vecchio indirizzo, i trucchi in `heard.py`).
2. **Motore dei problemi** in `mingo/understanding/problems.py`: sposta il confronto comune di `fixit.match` così com'è, con la stessa fotografia.
3. **Primo pacchetto problema piccolo**, `devices` (stampante, tastiera, mouse, chiavetta, Bluetooth): prova la forma `PROBLEMS`.
4. Gli altri pacchetti problema uno per volta: `screen`, `audio_video`, `internet`, `pc`.
5. I pacchetti `files`, `security`, `memory`, `conversation`, `documents`, `study`, `phone`.
6. **Catalogo per il modello** da `FOR_AI`, con la sua fotografia; via `LLM_INTENTS` scritto a mano.
7. Pulizia: via `fixit.py`, `pcguide.py`, `pcdo.py`, `howto.py` e gli alias; documenti aggiornati.

Ogni passo: un ramo, test verdi (anche su Windows), fotografia identica, commit a nome di Marco.

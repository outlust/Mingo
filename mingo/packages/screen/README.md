# Schermo

## Cosa fa

Aiuta quando lo schermo è girato, sgranato o con le scritte troppo grandi o piccole, quando il secondo monitor (o il proiettore, la TV) non si vede, quando lo schermo è troppo scuro o giallo, e quando una finestra è sparita fuori dallo schermo, resta bianca, sfarfalla o lo schermo resta nero.
Per lo schermo girato guarda come è messo ogni schermo e lo raddrizza da solo. Per la risoluzione confronta quella in uso con quella dello schermo e offre un pulsante per rimetterla. Per il secondo monitor estende lo schermo (come Win+P › Estendi) e guarda se Windows ora ne vede due. Per la luminosità offre due pulsanti (80% e 40%) e la Luce notturna. Per le finestre fuori dallo schermo le riporta dentro con un pulsante. Finestra bianca, sfarfallio e schermo nero sono guide a mano.
Alza, abbassa o mette a un numero la luminosità quando lo chiedi («alza la luminosità», «luminosità al 50»), sui portatili.

I problemi, per gruppo (`group` in `PROBLEMS`):
- **Schermo**: `display_rotated`, `display_resolution`, `brightness`, `graphics_glitch`, `black_screen`
- **Secondo monitor**: `second_monitor`
- **Finestre**: `offscreen_window`, `blank_window`

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

Guide «come si fa» (`HOWTO`, 3): `record_screen`, `split_screen`, `second_screen`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 3): `brightness_set`, `brightness_up`, `brightness_down`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

**La schermata blu** (2026-12-10): `blue_screen` non è più solo una guida. `fix_blue_screen` chiede al pacchetto `pc` lo strumento `crash_report` (le schermate blu e gli spegnimenti degli ultimi 30 giorni, con il codice spiegato e cosa fare); a pacchetto `pc` spento dà il consiglio di prima. «è uscita la schermata blu» non fa più uno screenshot: la parola «schermata» seguita da blu, nera, bianca, di errore o di blocco non è una foto dello schermo (regola e guida `screenshot` del pacchetto `desktop`).

**Le impostazioni della persona** (`usual.py`): alla prima accensione Mingo segna com'è Windows (colori, contrasto, lente, assistente vocale, tema, sfondo, barra, mouse, tasti) in `impostazioni.json`, solo su questo PC. Quando qualcosa è strano («lo schermo è in bianco e nero», «il mouse va troppo veloce», «il computer non è più come prima») confronta e rimette le sue, con «Annulla». «le impostazioni vanno bene così» le segna di nuovo. Le impostazioni che sono un numero nel registro stanno in `IN_THE_REGISTRY`, una riga l'una. Se una è davvero cambiata e la frase ne parla, è quella che la persona intende, comunque lo dica (`setting_said`, prima dell'IA). «sposta le icone della barra a sinistra» la cambia e la ricorda. `WISHES`: quello che la persona vuole anche se la foto dice che è sempre stato così («lo schermo si spegne troppo presto», «il puntatore è piccolissimo», «togli le pubblicità da windows», «scrive tutto in maiuscolo»): fatto subito, con «Annulla». I colori, la lente e gli altri accesi quasi sempre per sbaglio si propongono anche se erano già così al primo avvio.

## Frasi che capisce

| Frase | Problema (`fix_pc`) o azione | Risposta |
|---|---|---|
| «lo schermo è girato», «il monitor è capovolto», «lo schermo è sottosopra» | `display_rotated` | `fix`: raddrizza gli schermi girati |
| «lo schermo è sgranato», «le icone sono enormi», «le scritte sono troppo piccole» | `display_resolution` | `fix`: risoluzione di ogni schermo, pulsante «Rimetti L×A» (`act_fix_resolution`) |
| «il secondo monitor non si vede», «il proiettore non funziona», «il monitor che ho attaccato resta nero» | `second_monitor` | `fix`: estende lo schermo e conta i monitor. Il televisore solo con una parola del PC (pc, hdmi, collegato, segnale…): «il televisore in cucina non si accende» non è il secondo schermo |
| «lo schermo è troppo scuro», «lo schermo è giallo», «il monitor è accecante» | `brightness` | `fix`: i passi, pulsanti «Luminosità 80%/40%» (`act_fix_brightness`) e Luce notturna |
| «la finestra di word è fuori dallo schermo», «excel è aperto ma non lo vedo» | `offscreen_window` | `guide` con il pulsante «Riporta le finestre nello schermo» (`act_fix_offscreen`) |
| «spotify si apre ma è bianco», «outlook è tutto bianco» | `blank_window` | `guide` |
| «lo schermo sfarfalla», «il monitor lampeggia» | `graphics_glitch` | `guide` con la pagina Windows Update |
| «il monitor dice nessun segnale», «il pc si accende ma lo schermo resta nero» | `black_screen` | `guide` |
| «alza la luminosità», «abbassa la luminosità», «luminosità al 50» | `pc_do` `brightness_up` / `brightness_down` / `brightness_set` | `act_brightness_up` (90%) / `act_brightness_down` (40%) / `act_brightness_set` |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «alza la luminosità», «schermo più scuro» | `pc_do` (`rule_pc_do` viene prima del motore), non il problema `brightness` |
| «fammi uno screenshot», «come registro lo schermo» | `pc_do` `screenshot` / `howto` `record_screen` |
| «come metto due finestre affiancate», «come accendo la luce notturna» | `howto` (`split_screen`, `night_light`): `rule_lesson` viene prima del motore |
| «la pagina web è diventata gigante» | `browser_zoom` (pacchetto internet), non la risoluzione |
| «non abbassare la luminosità» | niente: un ordine di non fare, `pcdo` e il motore lo scartano |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: `offscreen_window` tra le prime guide (`"first": True`: «la finestra è fuori dallo schermo» non è la risoluzione), `blank_window` e `graphics_glitch` anche loro prima dei controlli; tra i controlli `second_monitor`, `display_rotated`, `display_resolution`, `brightness` in quest'ordine, dopo `mic` e `webcam`; `black_screen` tra le guide provate dopo (`"first": False`). `second_monitor` si dice in due modi: il secondo («il monitor che ho attaccato») sta in `also`. Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «secondo schermo ko», «luminosità non va»).
La luminosità a comando la trova il motore `pcdo.match` (regola `rule_pc_do` del nucleo) dalle `ACTIONS` del pacchetto.

## Intent e pulsanti

- Nessun `do_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`) e come `pc_do` (`Assistant.do_pc_do`, che per la luminosità chiede `act_<azione>` a questo pacchetto).
- In `windows.py`: `fix_display_rotated`, `fix_display_resolution`, `fix_second_monitor`, `fix_brightness` (erano i metodi `_fix_<id>` di `assistant.py`, stesso codice con `core` al posto di `self`), `brightness(core, level)` (era `_brightness`), e gli attrezzi di Windows per lo schermo che erano in `fixit.py`: `screens`, `straighten`, `rotate` (solo per i check), `best_resolution`, `extend_screens`, `monitor_count`, `set_brightness`, `windows_off_screen`.
- `act_fix_resolution(device)`, `act_fix_brightness(percent)`, `act_fix_offscreen`: i pulsanti di `display_resolution`, `brightness` e della guida `offscreen_window` (erano di `assistant.py`).
- `act_brightness_up`, `act_brightness_down`, `act_brightness_set(level)` (erano i `_do_<azione>` di `assistant.py`).
- Pulsanti del nucleo che il pacchetto mostra: `fix_settings` (Impostazioni schermo, Luce notturna, Windows Update).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`; il classificatore piccolo può proporre `pc_do:brightness_*` (`brightness_set` solo con il numero detto).

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`btn`, `checks`, `reply`, `settings_btn`), `fixit.IS_WINDOWS`, `fixit.NO_WINDOW` e `fixit.ps` (PowerShell, per la luminosità).

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. Quello che cambia si rifà con una frase o un clic: la luminosità si rialza o si riabbassa, lo schermo si gira o si estende di nuovo con Ctrl+Alt+Frecce e Win+P, la risoluzione si sceglie da Impostazioni › Schermo; le finestre riportate dentro si spostano a mano.

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_fixit.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
python packaging/fixit_check.py      # solo Windows: schermi veri, uno girato sottosopra e raddrizzato
```

`tests/test_fixit.py` finge gli schermi sostituendo `windows.screens` e `windows.straighten` (uno schermo girato di 90°); `tests/test_problems.py` prova il pacchetto spento.

Ultima misura (2026-11-18, spostamento nel pacchetto): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore (e a `pcdo`) e Mingo risponde che il pacchetto è spento.
- I modi semplici di dire secondo schermo e luminosità in `problems._SIMPLE_THINGS` sono ancora nel nucleo: si spostano quando il motore viene diviso per area. Le guide «come faccio» `night_light` e `sleep_settings` sono dei pacchetti [desktop](../desktop/README.md) e [battery](../battery/README.md).
- La pagina di Windows `display` e `night_light` restano in `fixit.SETTINGS`, che è di tutti.
- La luminosità si regola solo sugli schermi dei portatili (WMI): un monitor esterno ha i suoi pulsanti, e Mingo lo dice.
- `fix_second_monitor` aspetta 3 secondi dopo Win+P › Estendi per contare i monitor.

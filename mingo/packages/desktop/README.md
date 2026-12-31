# Personalizzazione

## Cosa fa

Aiuta con le parti di Windows che si vedono sempre: la barra delle applicazioni bloccata, il menu Start o la ricerca di Windows che non si aprono, le icone del desktop sparite.
Per la barra e Start offre il pulsante che riavvia Esplora risorse; per le icone del desktop le rimette visibili con un pulsante. Sono guide: Mingo non guarda il PC prima di rispondere.

I problemi, per gruppo (`group` in `PROBLEMS`):
- **Barra delle applicazioni**: `taskbar`
- **Scritte piccole** per chi non ci vede bene: `small_text`
- **Start**: `start_menu`
- **Icone del desktop**: `desktop_icons`

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5). Prima era una parte del pacchetto [pc](../pc/README.md).

Guide «come si fa» (`HOWTO`, 14): `screenshot`, `copy_paste`, `select_all`, `undo`, `wallpaper`, `switch_windows`, `emoji`, `clipboard`, `keyboard_language`, `special_chars`, `night_light`, `text_size`, `dark_mode`, `do_not_disturb`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 5): `screenshot`, `light_mode`, `dark_mode`, `show_desktop`, `open_app`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Problema (`fix_pc`) | Risposta |
|---|---|---|
| «la barra delle applicazioni è bloccata», «la taskbar non risponde», «è sparita la barra sotto, quella con le iconcine» | `taskbar` | `guide` (se è sparita: forse è nascosta in automatico) con il pulsante «Riavvia la barra» (`restart_explorer`) |
| «le scritte sono troppo piccole, non ci vedo», «scrivi le cose più grandi» | `small_text` | `guide`: Dimensioni testo e Ridimensionamento («le scritte sono troppo piccole» da sola resta il controllo della risoluzione del pacchetto `screen`) |
| «il menu start non si apre», «la ricerca di windows non trova niente», «start non risponde» | `start_menu` | `guide` con il pulsante «Riavvia Start e ricerca» (`restart_explorer`) |
| «le icone del desktop sono sparite», «il desktop è vuoto», «non vedo più le icone sul desktop» | `desktop_icons` | `guide` con il pulsante «Mostra le icone» (`act_show_desktop_icons`) |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «mostra il desktop» | `pc_do` `show_desktop` del nucleo (riduce le finestre), non `desktop_icons` |
| «word si è bloccato» | `frozen_app` del pacchetto `pc`, non la barra |
| «come cambio lo sfondo» | `howto` `wallpaper`: `rule_lesson` viene prima del motore |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore `taskbar`, `start_menu`, `desktop_icons` sono tra le prime guide (`"first": True`, `problems.ORDER`): «la barra delle applicazioni è bloccata» non è un programma bloccato. Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «start non va», «taskbar ko»).

## Intent e pulsanti

- Le azioni `act_screenshot` (con i pulsanti «Apri», «Mostra» e «Solo una parte»), `act_dark_mode`, `act_light_mode`, `act_show_desktop`, `act_open_app`: erano gli `_do_<azione>` di `assistant.py`, stesso codice con `core` al posto di `self`.
- Nessun `do_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che mostra la `guide` con il pulsante).
- `act_show_desktop_icons` (in `windows.py`): il pulsante della guida `desktop_icons` (era di `assistant.py`, poi del pacchetto `pc`). Usa `show_desktop_icons`, che era in `fixit.py`.
- Pulsante del nucleo che mostra: `restart_explorer` (barra e Start; lo usa anche la guida `file_in_use`, che non è di questo pacchetto).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`reply`), `fixit.IS_WINDOWS` e `fixit.restart_explorer` (per applicare le icone).

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. Le icone del desktop si nascondono di nuovo con tasto destro sul desktop › Visualizza. Riavviare Esplora risorse chiude le cartelle aperte (lo dice la conferma), non i programmi.

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
```

`tests/test_problems.py` prova il pacchetto spento e finge `show_desktop_icons` e `fixit.restart_explorer`: un test non deve mai riavviare Esplora risorse davvero.

Ultima misura (2026-11-18, separato dal pacchetto `pc`): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- Chi aveva spento il pacchetto `pc` prima della divisione ritrova questi problemi accesi: è un pacchetto nuovo, acceso di serie.
- `act_restart_explorer` e `fixit.restart_explorer` restano nel nucleo: li usa anche la guida `file_in_use`. Spento il pacchetto, quel pulsante continua a funzionare.
- Screenshot, tema e app usano gli attrezzi comuni di `mingo/tools/pcdo.py` (`screenshot`, `set_theme`, `open_app`, l'elenco `APPS`): il pacchetto dà la regola e la risposta. «Apri Word» funziona con i programmi di `pcdo.APPS`; prima di dire «Apro…» `open_app` controlla che il programma ci sia, e se non lo trova con quel nome lo cerca nel menu Start («posta» → Outlook), altrimenti «Non riesco ad aprire…». Gli altri programmi del menu Start («apri zoom») li apre `do_find_file` del pacchetto `files`, prima di cercare tra i file.
- Sfondo e colori Mingo non li cambia da solo: sono solo guide «come faccio» (`wallpaper`, `dark_mode`) in `HOWTO`.

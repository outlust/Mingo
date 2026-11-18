# PC e Windows

## Cosa fa

Aiuta con i problemi di Windows stesso: aggiornamenti bloccati, batteria che si scarica o non si carica, ora o data sbagliate, programmi bloccati che non rispondono, barra delle applicazioni o menu Start bloccati, icone del desktop sparite, PC lento ad accendersi, password di Windows non accettata, programmi che non si disinstallano o sono in un'altra lingua.
Per i programmi bloccati guarda quali finestre Windows segna «Non risponde» e offre di chiuderli, uno per pulsante. Per le icone del desktop le rimette visibili con un pulsante. Per aggiornamenti, batteria e ora dice i passi e apre la pagina giusta di Windows. Barra, Start, accensione lenta, password, disinstallare e lingua sono guide a mano (barra e Start con il pulsante «Riavvia» di Esplora risorse).

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

## Frasi che capisce

| Frase | Problema (`fix_pc`) | Risposta |
|---|---|---|
| «gli aggiornamenti sono bloccati», «windows update non funziona», «il pc non si aggiorna» | `updates` | `fix`: i passi e la pagina Windows Update |
| «la batteria si scarica subito», «il portatile non si carica», «la batteria resta al 80» | `battery` | `fix`: i passi e la pagina Batteria |
| «l'ora del pc è sbagliata», «l'orologio va indietro», «la data è sbagliata» | `time` | `fix`: i passi e la pagina Data e ora (ci arriva anche `cert_error` del pacchetto internet, con `same_as`) |
| «word si è bloccato», «chrome non risponde», «il programma è impallato» | `frozen_app` | `fix`: i programmi che non rispondono, un pulsante «Chiudi …» per ognuno (`close_program` del nucleo) |
| «la barra delle applicazioni è bloccata», «la taskbar non risponde» | `taskbar` | `guide` con il pulsante «Riavvia la barra» (`restart_explorer`) |
| «il menu start non si apre», «la ricerca di windows non trova niente» | `start_menu` | `guide` con il pulsante «Riavvia Start e ricerca» (`restart_explorer`) |
| «le icone del desktop sono sparite», «il desktop è vuoto» | `desktop_icons` | `guide` con il pulsante «Mostra le icone» (`act_show_desktop_icons`) |
| «non riesco a disinstallare un programma», «il programma non si disinstalla» | `uninstall_blocked` | `guide` con la pagina App |
| «il pc ci mette tanto ad accendersi», «all'avvio si aprono troppi programmi» | `boot_slow` | `guide` con la pagina App di avvio |
| «word è in inglese», «il programma non è in italiano» | `app_language` | `guide` con la pagina Lingua |
| «windows non accetta la password», «il pin del pc è sbagliato» | `login_password` | `guide` |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «spegni il pc», «riavvia il pc», «metti in sospensione», «blocca il pc» | `pc_do` del nucleo (`shutdown`, `restart`, `sleep`, `lock`), con la sua conferma |
| «quanta batteria ho?» | `pc_do` `battery_level`, non il problema `battery` |
| «chiudi word» | chiudere un programma (`close_program`), non `frozen_app` |
| «come aggiorno windows», «come disinstallo un programma», «come cambio la password» | `howto` (`update`, `uninstall`, `change_password`): `rule_lesson` viene prima del motore |
| «il pc è lento» | il controllo della velocità del nucleo (`performance`), non `boot_slow` |
| «non riesco a cancellare il file, è in uso» | `file_in_use` (resta nel nucleo), non `uninstall_blocked` |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (ancora segnata `pc_help`), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: `taskbar`, `start_menu`, `desktop_icons` tra le prime guide (`"first": True`: «la barra delle applicazioni è bloccata» non è un programma bloccato); tra i controlli `updates`, `battery`, `time`, `frozen_app` in quest'ordine, dopo `usb` e prima di `audio` e `internet`; `uninstall_blocked`, `boot_slow`, `app_language`, `login_password` tra le guide provate dopo (`"first": False`). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «batteria ko», «start non va», «chrome bloccato»).

## Intent e pulsanti

- Nessun `do_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`).
- In `windows.py`: `fix_updates`, `fix_battery`, `fix_time`, `fix_frozen_app` (erano i metodi `_fix_<id>` di `assistant.py`, stesso codice con `core` al posto di `self`), e gli attrezzi di Windows che erano in `fixit.py`: `frozen_programs`, `show_desktop_icons`.
- `act_show_desktop_icons`: il pulsante della guida `desktop_icons` (era di `assistant.py`).
- Pulsanti del nucleo che il pacchetto mostra: `restart_explorer` (barra e Start; lo usa anche la guida `file_in_use`, che non è di questo pacchetto), `close_program` (programmi bloccati), `fix_settings` (Windows Update, Batteria, Data e ora, App, App di avvio, Lingua).

## Uso dell'IA

Niente IA. `FOR_AI = {}`: il catalogo per il modello arriva più avanti. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`btn`, `reply`, `settings_btn`), `fixit.IS_WINDOWS`, `fixit.restart_explorer` (per applicare le icone) e `system._friendly` (il nome che si legge di un programma).

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. Le icone del desktop si nascondono di nuovo con tasto destro sul desktop › Visualizza. Chiudere un programma bloccato chiede conferma (pulsante rosso) perché quello che non era salvato può andare perso: è del nucleo (`close_program`).

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_fixit.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
python packaging/fixit_check.py      # solo Windows: cerca davvero i programmi bloccati
```

`tests/test_fixit.py` finge i programmi bloccati sostituendo `windows.frozen_programs`; `tests/test_problems.py` prova il pacchetto spento.

Ultima misura (2026-11-18, spostamento nel pacchetto): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- `act_restart_explorer` e `fixit.restart_explorer` restano nel nucleo: li usa anche la guida `file_in_use`, che non è di questo pacchetto. Spento il pacchetto, quel pulsante continua a funzionare.
- Spegni, riavvia, sospendi e blocca il PC (`pcdo` `shutdown`, `restart`, `sleep`, `lock`, `shutdown_cancel`) restano nel nucleo con la loro conferma; anche `battery_level`, `pc_info`, `show_desktop` di `pcdo.RULES`.
- I modi semplici di dirlo in `problems._SIMPLE_THINGS` (batteria, aggiornamenti, ora, Start, barra, icone, programmi) e le guide «come faccio» vicine (`howto`: `update`, `uninstall`, `install`, `change_password`, `task_manager`, `close_frozen`, `startup_apps`, `windows_version`, `safe_mode`, `reset_pc`, `schedule_shutdown`) sono ancora nel nucleo: si spostano quando `pcdo.py`, `howto.py` e il motore vengono divisi per area.
- Le pagine di Windows (`update`, `battery`, `time`, `apps`, `startup`, `language`) restano in `fixit.SETTINGS`, che è di tutti.
- `updates`, `battery` e `time` non guardano il PC: dicono i passi e aprono la pagina.

# PC e Windows

## Cosa fa

Aiuta con i problemi di Windows stesso: ora o data sbagliate, programmi bloccati che non rispondono, PC lento ad accendersi, password di Windows non accettata, programmi che non si disinstallano o sono in un'altra lingua.
Per i programmi bloccati guarda quali finestre Windows segna «Non risponde» e offre di chiuderli, uno per pulsante. Per l'ora dice i passi e apre la pagina Data e ora. Accensione lenta, password, disinstallare e lingua sono guide a mano.

Aggiornamenti, batteria e barra/Start/icone del desktop erano qui: ora sono i pacchetti [updates](../updates/README.md), [battery](../battery/README.md) e [desktop](../desktop/README.md).

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

Guide «come si fa» (`HOWTO`, 12): `install`, `uninstall`, `task_manager`, `close_frozen`, `lock`, `change_password`, `new_user`, `startup_apps`, `safe_mode`, `reset_pc`, `windows_version`, `schedule_shutdown`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Problema (`fix_pc`) | Risposta |
|---|---|---|
| «l'ora del pc è sbagliata», «l'orologio va indietro», «la data è sbagliata» | `time` | `fix`: i passi e la pagina Data e ora (ci arriva anche `cert_error` del pacchetto internet, con `same_as`) |
| «word si è bloccato», «chrome non risponde», «il programma è impallato» | `frozen_app` | `fix`: i programmi che non rispondono, un pulsante «Chiudi …» per ognuno (`close_program` del nucleo) |
| «non riesco a disinstallare un programma», «il programma non si disinstalla» | `uninstall_blocked` | `guide` con la pagina App |
| «il pc ci mette tanto ad accendersi», «all'avvio si aprono troppi programmi» | `boot_slow` | `guide` con la pagina App di avvio |
| «word è in inglese», «il programma non è in italiano» | `app_language` | `guide` con la pagina Lingua |
| «windows non accetta la password», «il pin del pc è sbagliato» | `login_password` | `guide` |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «spegni il pc», «riavvia il pc», «metti in sospensione», «blocca il pc» | `pc_do` del nucleo (`shutdown`, `restart`, `sleep`, `lock`), con la sua conferma |
| «chiudi word» | chiudere un programma (`close_program`), non `frozen_app` |
| «la barra delle applicazioni è bloccata» | `taskbar` del pacchetto `desktop`, non un programma bloccato |
| «come disinstallo un programma», «come cambio la password» | `howto` (`uninstall`, `change_password`): `rule_lesson` viene prima del motore |
| «il pc è lento» | il controllo della velocità del nucleo (`performance`), non `boot_slow` |
| «non riesco a cancellare il file, è in uso» | `file_in_use` (resta nel nucleo), non `uninstall_blocked` |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (ancora segnata `pc_help`), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: tra i controlli `time`, `frozen_app` dopo `battery` e prima di `audio` e `internet`; `uninstall_blocked`, `boot_slow`, `app_language`, `login_password` tra le guide provate dopo (`"first": False`). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «orologio rotto», «chrome bloccato»).

## Intent e pulsanti

- Nessun `do_` né `act_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`).
- In `windows.py`: `fix_time`, `fix_frozen_app` (erano i metodi `_fix_<id>` di `assistant.py`, stesso codice con `core` al posto di `self`), e l'attrezzo di Windows che era in `fixit.py`: `frozen_programs`.
- Pulsanti del nucleo che il pacchetto mostra: `close_program` (programmi bloccati), `fix_settings` (Data e ora, App, App di avvio, Lingua).

## Uso dell'IA

Niente IA. `FOR_AI = {}`: il catalogo per il modello arriva più avanti. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`btn`, `reply`, `settings_btn`), `fixit.IS_WINDOWS` e `system._friendly` (il nome che si legge di un programma).

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. Chiudere un programma bloccato chiede conferma (pulsante rosso) perché quello che non era salvato può andare perso: è del nucleo (`close_program`).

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

Ultima misura (2026-11-18, divisione in `updates`, `battery`, `desktop`): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- Spegnere `pc` non spegne più aggiornamenti, batteria, barra, Start e icone: sono pacchetti a parte (chi aveva spento `pc` li ritrova accesi).
- Spegni, riavvia, sospendi e blocca il PC (`pcdo` `shutdown`, `restart`, `sleep`, `lock`, `shutdown_cancel`) restano nel nucleo con la loro conferma; anche `battery_level`, `pc_info`, `show_desktop` di `pcdo.RULES`.
- I modi semplici di dirlo in `problems._SIMPLE_THINGS` sono ancora nel nucleo: si spostano quando il motore viene diviso per area.
- Le pagine di Windows (`time`, `apps`, `startup`, `language`) restano in `fixit.SETTINGS`, che è di tutti.
- `time` non guarda il PC: dice i passi e apre la pagina.

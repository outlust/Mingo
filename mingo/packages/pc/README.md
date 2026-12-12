# PC e Windows

## Cosa fa

Aiuta con i problemi di Windows stesso: ora o data sbagliate, programmi bloccati che non rispondono, PC lento ad accendersi, password di Windows non accettata, programmi che non si disinstallano o sono in un'altra lingua.
Per i programmi bloccati guarda quali finestre Windows segna «Non risponde» e offre di chiuderli, uno per pulsante. Per l'ora dice i passi e apre la pagina Data e ora. Accensione lenta, password, disinstallare e lingua sono guide a mano.

Aggiornamenti, batteria e barra/Start/icone del desktop erano qui: ora sono i pacchetti [updates](../updates/README.md), [battery](../battery/README.md) e [desktop](../desktop/README.md).

Fa anche le azioni sul PC che non si annullano, sempre con un pulsante di conferma (spegni, riavvia, sospendi, svuota il cestino; blocca, annulla lo spegnimento, «che PC ho?»), il controllo «il PC è lento» con i programmi che pesano, «chiudi Spotify», e ogni 5 minuti guarda se il disco è quasi pieno o la memoria è piena (`health_watch`).

È un **pacchetto problema** come [devices](../devices/README.md): dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

Guide «come si fa» (`HOWTO`, 13): `install`, `uninstall`, `task_manager`, `close_frozen`, `lock`, `change_password`, `new_user`, `startup_apps`, `safe_mode`, `reset_pc`, `windows_version`, `schedule_shutdown`, `shutdown` («come si spegne il computer?»: solo i passi, non spegne). «voglio togliere quel programma», «la voglio cambiare» sono domande per la guida (Mingo non disinstalla e non cambia password da solo). Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

**La manutenzione da sistemista** (`maintenance.py`, dalla lista dei 1002 problemi di Windows dell'utente, `mingo/data/problemi_windows.md`, 2026-12-10): ripara i file di Windows (DISM e poi SFC, voci 73 e 855), crea un punto di ripristino (1002), apre il test della memoria (71), dice se i dischi sono SSD o meccanici e se stanno bene (59, 70), legge perché Windows si è fermato da solo negli ultimi 30 giorni: schermate blu con il codice spiegato, spegnimenti di colpo, riavvii di Windows Update (13, 25, 26, 78), spegne o riaccende l'ibernazione (38, 100), aggiorna tutti i programmi con winget (481), fa ripartire pulito il Microsoft Store (504). Quello che chiede l'amministratore lo fa **senza una domanda di Mingo** (decisione dell'utente, 2026-12-10): la domanda è quella di Windows. I lavori lunghi (riparazione, punto di ripristino, programmi) girano a parte e rispondono quando finiscono, in chat e con una notifica (`fixit.later`).

Azioni sul PC (`ACTIONS`, 16): `lock`, `shutdown_cancel`, `shutdown`, `restart`, `sleep`, `empty_bin`, `repair_system`, `restore_point`, `memory_test`, `disk_health`, `crash_report`, `hibernation_off`, `hibernation_on`, `update_apps`, `store_reset`, `pc_info`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri; se la frase comincia col comando vince il comando: «riavvia il computer che me l'ha detto il tecnico», «alza il volume che non sento»). Anche «spegni pure», «riavvia» da soli e «metti in pausa il computer» (sospensione), sempre col pulsante; le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Problema (`fix_pc`) | Risposta |
|---|---|---|
| «l'ora del pc è sbagliata», «l'orologio va indietro», «la data è sbagliata» | `time` | `fix`: i passi e la pagina Data e ora (ci arriva anche `cert_error` del pacchetto internet, con `same_as`) |
| «word si è bloccato», «chrome non risponde», «il programma è impallato» | `frozen_app` | `fix`: i programmi che non rispondono, un pulsante «Chiudi …» per ognuno (`close_program` del nucleo) |
| «non riesco a disinstallare un programma», «il programma non si disinstalla» | `uninstall_blocked` | `guide` con la pagina App |
| «il pc ci mette tanto ad accendersi», «all'avvio si aprono troppi programmi» | `boot_slow` | `guide` con la pagina App di avvio |
| «word è in inglese», «il programma non è in italiano» | `app_language` | `guide` con la pagina Lingua |
| «windows non accetta la password», «il pin del pc è sbagliato», «non mi ricordo la password del computer» | `login_password` | `guide` |
| «il computer fa un rumore di ventola fortissimo e scotta» | `overheat` | `guide` con il pulsante «Vedi cosa pesa» |
| «c'è un programma che si apre da solo e mi fa vedere pubblicità dappertutto» | `adware` | `guide` con la pagina App |
| «il pc si spegne da solo», «il computer si è riavviato da solo stanotte», «il portatile si spegne all'improvviso» | `sudden_restart` | `fix`: le fermate di Windows degli ultimi 30 giorni, cosa fare, «Ripara i file di Windows» e, secondo il codice della schermata blu, «Controlla la memoria» o «Controlla la salute del disco» |

Ordini della manutenzione (`pc_do`): «ripara i file di sistema», «puoi riparare windows», «fai sfc» → `repair_system`; «crea un punto di ripristino» → `restore_point`; «fai il test della memoria», «controlla la ram» → `memory_test`; «in che stato è il disco», «ho un ssd o un hdd?» → `disk_health`; «ho avuto delle schermate blu», «mostrami gli spegnimenti» → `crash_report`; «disattiva l'ibernazione» / «riattiva l'ibernazione»; «aggiorna tutti i programmi» → `update_apps`; «resetta lo store» → `store_reset`.

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «spegni il pc», «riavvia il pc», «metti in sospensione», «blocca il pc» | `pc_do` (`shutdown`, `restart`, `sleep`, `lock`): azioni di questo pacchetto, con la conferma, non un problema |
| «chiudi word» | chiudere un programma (`close_program`), non `frozen_app` |
| «la barra delle applicazioni è bloccata» | `taskbar` del pacchetto `desktop`, non un programma bloccato |
| «come disinstallo un programma», «come cambio la password» | `howto` (`uninstall`, `change_password`): `rule_lesson` viene prima del motore |
| «il pc è lento» | il controllo della velocità (`performance`, di questo pacchetto), non `boot_slow` |
| «non riesco a cancellare il file, è in uso» | `file_in_use` (resta nel nucleo), non `uninstall_blocked` |

## Regole e posizione in RULES

In `router.RULES` sono del pacchetto (owner `pc`) `rule_close_program` e `rule_performance`, scritte in `__init__.py` (le regex di prima, spostate da `router.py`), dopo `rule_check_downloads`/`rule_space` e prima di `rule_correct_file`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: tra i controlli `time`, `frozen_app` dopo `battery` e prima di `audio` e `internet`; `uninstall_blocked`, `boot_slow`, `app_language`, `login_password` tra le guide provate dopo (`"first": False`). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «orologio rotto», «chrome bloccato»).

## Intent e pulsanti

- I problemi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`).
- `do_performance` («il PC è lento»: memoria, processore, disco, da quanto è acceso, i programmi che pesano con «Chiudi»), `do_close_program` («chiudi Spotify», con «Chiudi … di forza» se non si chiude). Erano in `assistant.py`.
- Le azioni (`act_<azione>`, erano gli `_do_<azione>` di `assistant.py`): `act_pc_info`, `act_lock`, `act_shutdown`, `act_restart`, `act_sleep` (solo la domanda con il pulsante `power`), `act_shutdown_cancel`, `act_empty_bin` (solo la domanda con il pulsante `empty_bin_now`).
- Pulsanti: `power` (spegne, riavvia o sospende davvero), `empty_bin_now` (svuota davvero il Cestino; prima si chiamava `empty_bin`, che ora è l'azione che chiede), `close_program` (chiude un programma, anche quelli bloccati).
- In `windows.py`: `fix_time`, `fix_frozen_app` (erano i metodi `_fix_<id>` di `assistant.py`, stesso codice con `core` al posto di `self`), e l'attrezzo di Windows che era in `fixit.py`: `frozen_programs`.
- Pulsanti del nucleo che il pacchetto mostra: `fix_settings` (Data e ora, App, App di avvio, Lingua), `open_tool` (App di avvio, Gestione attività).
- La manutenzione (`maintenance.py`, riesportata in `__init__.py`): `act_repair_system`, `act_restore_point`, `act_memory_test`, `act_disk_health`, `act_crash_report`, `act_hibernation_off`, `act_hibernation_on`, `act_update_apps`, `act_store_reset`, e `fix_sudden_restart`. Sono anche pulsanti: il resoconto delle fermate mostra `repair_system`, `memory_test`, `disk_health`; la chat li offre come «Fallo tu: …» quando la domanda è uno dei problemi della lista che Mingo fa da sé (`windows_kb.DOES`, pulsante `guess`).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

`crash_report()`: le fermate di Windows degli ultimi giorni in parole semplici, come risposta pronta. Lo usa il pacchetto `screen` per «è uscita la schermata blu».

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`btn`, `reply`, `settings_btn`), `fixit.IS_WINDOWS`, `mingo/tools/system.py` (`performance_report`, `heavy_processes`, `find_program`, `close_gracefully`, `close_program`, `_friendly`), `mingo/tools/pcdo.py` (`power`, `lock`, `sleep_now`, `empty_bin`, `pc_info`), `core.news`, `core.notify` e `core.throttled` (per non ripetere lo stesso avviso).

## Impostazioni e lavori automatici

`SETTINGS = {"health_watch": "Avvisami se il PC è in difficoltà"}`, mostrata in Impostazioni se il pacchetto è acceso. `JOBS = {"health_watch": ogni 5 minuti}`, spento da quell'impostazione (`Settings.jobs["health_watch"]`). Era in `engines/background.py`. Stato: `core.state["pc"]["ram_high"]`, quante volte di fila la memoria era piena (avvisa alla seconda). Nessun `start`/`stop`.

## Novità ed eventi

`health_watch` mette nelle Novità «Il disco è quasi pieno» (al massimo una volta al giorno, con «Libera spazio») e «Il PC è in affanno» (al massimo ogni 2 ore, con «Vedi cosa pesa»), e lo dice con una notifica.

## Cosa si può annullare

Non tocca file. Quello che non si annulla lo chiede sempre prima, con un pulsante: spegnere e riavviare (`power`, rosso), sospendere, svuotare il Cestino (`empty_bin_now`, rosso), chiudere un programma bloccato o di forza (`close_program`, rosso, perché quello che non era salvato può andare perso). Lo spegnimento programmato si annulla con «annulla lo spegnimento».

La manutenzione: l'ibernazione spenta si riaccende con «riattiva l'ibernazione»; il punto di ripristino è lui il modo di tornare indietro; la riparazione dei file di Windows e l'aggiornamento dei programmi non si annullano (rimettono a posto, non tolgono niente di tuo); il Microsoft Store ripulito perde solo la sua cache.

## Telefono

`performance` è in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono si può chiedere «il PC è lento?». Nient'altro: spegnere o chiudere programmi dal telefono no.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_fixit.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
python packaging/fixit_check.py      # solo Windows: cerca davvero i programmi bloccati
```

`tests/test_system_admin.py` prova gli ordini della manutenzione e le frasi che non lo sono, la frase finale di SFC, le fermate di Windows da eventi finti (schermata blu contata una volta, tasto, sospensione, corrente, Windows Update, un programma), la tabella di winget e lo script per l'amministratore che va e torna (senza PowerShell: i test non lo lanciano). `tests/test_fixit.py` finge i programmi bloccati sostituendo `windows.frozen_programs`; `tests/test_problems.py` prova il pacchetto spento; `tests/test_skills.py` prova che le azioni rischiose chiedono conferma, che a pacchetto spento azioni, «il PC è lento», «chiudi…» e i pulsanti dicono che è spento, e `health_watch` (finto: non guarda il PC vero).

Ultima misura (2026-11-18, divisione in `updates`, `battery`, `desktop`): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- Spegnere `pc` non spegne più aggiornamenti, batteria, barra, Start e icone: sono pacchetti a parte (chi aveva spento `pc` li ritrova accesi).
- Il motore delle azioni (`pcdo.match`: pulizia della frase, «non spegnere…», domande) e gli attrezzi di Windows (`pcdo.power`, `lock`, `empty_bin`…) restano nel nucleo, in `mingo/tools/pcdo.py`: li usano più pacchetti.
- La manutenzione come amministratore (`fixit.elevated`) non è ancora stata provata sul PC vero con la domanda di Windows (2026-12-10): solo il suo script, senza permessi. SFC si legge nella lingua di Windows: Mingo riporta la sua frase finale così com'è. La tabella di winget si legge dalle colonne dei titoli: se winget la cambia, «aggiorna tutti i programmi» aggiorna lo stesso ma non sa dire quali.
- Spento il pacchetto, «spegni il PC» dice che è spento: si spegne dal menu Start.
- I modi semplici di dirlo in `problems._SIMPLE_THINGS` sono ancora nel nucleo: si spostano quando il motore viene diviso per area.
- Le pagine di Windows (`time`, `apps`, `startup`, `language`) restano in `fixit.SETTINGS`, che è di tutti.
- `time` non guarda il PC: dice i passi e apre la pagina.

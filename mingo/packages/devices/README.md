# Periferiche

## Cosa fa

Aiuta con le cose collegate al PC: stampante, tastiera, mouse e touchpad, chiavetta USB o disco esterno, Bluetooth.
Per stampante, Bluetooth e chiavetta guarda il PC (servizio di stampa, coda delle stampe, servizio Bluetooth, chiavette viste da Windows) e propone il pulsante che sistema; per tastiera e mouse spiega i passi e apre la pagina giusta di Windows.
Accende e spegne il Bluetooth quando lo chiedi.

I problemi, per gruppo (`group` in `PROBLEMS`):
- **Stampante**: `printer`
- **Bluetooth**: `bluetooth`
- **Tastiera e mouse**: `keyboard`, `mouse`, `wireless_input`, `overwrite_mode`
- **Chiavetta USB**: `usb`, `usb_eject`

È il primo **pacchetto problema**: non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. È l'esempio da copiare per gli altri pacchetti problema; il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

Guide «come si fa» (`HOWTO`, 8): `phone_photos` («come metto le foto dal telefono al computer»), `usb_copy` (anche «ho la chiavetta, come ci metto le foto»), `print`, `eject`, `bluetooth_off` («si può spegnere il bluetooth?»: sì, con «Fallo tu»), `pair_bluetooth`, `add_printer`, `scan`. «stampa la foto del nipotino» detto come comando risponde con la guida `print` (regola `rule_print` del pacchetto, dopo `rule_fix_pc`): Mingo non stampa da solo. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 2): `bluetooth_off`, `bluetooth_on`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

**Il servizio di stampa** (2026-12-10, voci 358 e 359 della lista dei problemi di Windows): se è fermo, `fix_printer` lo fa ripartire come amministratore (Windows chiede il permesso) e lo dice; se «Svuota la coda» non toglie le stampe bloccate, `act_fix_print_queue` riavvia il servizio e cancella le stampe in sospeso di tutte le stampanti. Prima diceva solo di riavviare il PC.

## Frasi che capisce

| Frase | Problema (`fix_pc`) o azione | Risposta |
|---|---|---|
| «la stampante non stampa», «problema stampante» | `printer` | `fix`: servizio di stampa, stampanti, coda |
| «il bluetooth non funziona», «le cuffie bluetooth non si accoppiano» | `bluetooth` | `fix`: servizio Bluetooth, poi i passi |
| «non riesco a fare la chiocciola», «tastiera rotta» | `keyboard` | `fix`: i passi per lingua e Bloc Num |
| «la freccia del mouse è sparita», «il touchpad non funziona» | `mouse` | `fix`: i passi per touchpad e pile |
| «il pc non vede l'hard disk esterno», «chiavetta ko» | `usb` | `fix`: le chiavette viste, con «Apri» |
| «la tastiera wireless non va» | `wireless_input` | `guide` con il pulsante «Accendi il Bluetooth» |
| «non riesco a espellere la chiavetta» | `usb_eject` | `guide` |
| «quando scrivo si cancellano le lettere dopo» | `overwrite_mode` | `guide` (il tasto Ins) |
| «la rotellina del mouse va troppo veloce» | `mouse_scroll` | `guide` con la pagina Mouse (righe da scorrere) |
| «accendi il bluetooth», «spegni il bluetooth», «togli il bluetooth» | `pc_do` `bluetooth_on` / `bluetooth_off` | `act_bluetooth_on` / `act_bluetooth_off` |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «le cuffie bluetooth non si sentono» | `audio`: il motore passa all'audio quando si parla di cuffie che non si sentono |
| «il mouse wireless non va» | `mouse`, non `wireless_input` (la guida è solo per la tastiera) |
| «come aggiungo una stampante», «come stampo un pdf» | `howto` (`add_printer`, `print`): `rule_lesson` viene prima del motore |
| «come espello la chiavetta» | `howto` `eject`: una domanda, non un problema |
| «come collego le cuffie bluetooth» | `howto` `pair_bluetooth` |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: `wireless_input` e `usb_eject` stanno tra le guide provate prima (`"first": True`), `bluetooth`, `printer`, `keyboard`, `mouse`, `usb` tra i controlli, `overwrite_mode` tra le guide provate dopo (`"first": False`).
«accendi/spegni il bluetooth» lo trova il motore `pcdo.match` (regola `rule_pc_do` del nucleo) dalle `ACTIONS` del pacchetto.

## Intent e pulsanti

- Nessun `do_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`) e come `pc_do` (`Assistant.do_pc_do`, che per `bluetooth_on`/`bluetooth_off` chiede `act_bluetooth_on`/`act_bluetooth_off` a questo pacchetto).
- In `windows.py`: `fix_bluetooth`, `fix_printer`, `fix_keyboard`, `fix_mouse`, `fix_usb` (erano i metodi `_fix_<id>` di `assistant.py`, stesso codice con `core` al posto di `self`) e `bluetooth(core, on)`.
- `act_fix_print_queue(core, name)`: il pulsante «Svuota la coda di …» del controllo della stampante.
- `act_bluetooth_on`, `act_bluetooth_off`: anche il pulsante «Accendi il Bluetooth» della guida `wireless_input` (che passa da `pc_do`).
- Pulsanti del nucleo che il pacchetto mostra: `fix_settings` (la pagina di Windows), `open_location` (apri la chiavetta).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` (che nomina bluetooth, stampante, tastiera, mouse, chiavetta USB) e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`btn`, `checks`, `reply`, `settings_btn`), `fixit.set_radio`, `fixit.ps` e `fixit.run`.

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. «Svuota la coda» toglie le stampe in attesa e non si annulla: si rimanda la stampa. Il Bluetooth spento si riaccende con «accendi il bluetooth».

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_fixit.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/fixit_check.py      # solo Windows: stampanti, servizi, chiavette veri
```

Ultima misura (2026-11-18, spostamento nel pacchetto, numeri identici a prima): `fixit_corpus` 49944/50000, stesse righe «SBAGLIATA» e «non capita».

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- `fixit.printers`, `clear_print_queue`, `service_running`, `removable_drives` sono alias di una riga verso `windows.py` (per `packaging/fixit_check.py`): si tolgono nella pulizia finale.
- Nessuna azione «espelli la chiavetta»: c'è solo la guida.

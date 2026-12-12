# Batteria

## Cosa fa

Aiuta quando la batteria del portatile si scarica subito, non si carica o resta ferma a una percentuale: dice i passi (caricabatterie giusto e ben inserito, «Risparmio batteria», luminosità più bassa; alcuni PC si fermano all'80% apposta) e apre la pagina Batteria di Windows.
Non guarda il PC e non cambia impostazioni da solo.

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5). Prima era una parte del pacchetto [pc](../pc/README.md).

Guide «come si fa» (`HOWTO`, 1): `sleep_settings`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 1): `battery_level`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

**La salute della batteria** (2026-12-10, voce 784 della lista dei problemi di Windows): «com'è la salute della batteria», «in che stato è la batteria» → `pc_do:battery_health` (`act_battery_health`). Legge il rapporto di Windows (`powercfg /batteryreport /xml`, senza amministratore) e dice quanta carica tiene rispetto a nuova e quanti cicli ha fatto. Anche `fix_battery` comincia da lì quando la batteria dura poco. Provato in `tests/test_system_admin.py` con un rapporto finto.

## Frasi che capisce

| Frase | Problema (`fix_pc`) | Risposta |
|---|---|---|
| «la batteria si scarica subito», «il portatile non si carica», «la batteria resta al 80» | `battery` | `fix`: i passi e la pagina Batteria |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «quanta batteria ho?» | `pc_do` `battery_level` del nucleo, non il problema `battery` |
| «non si caricano le pagine», «youtube non carica i video» | `internet`, non la batteria (lo esclude `broken`) |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. Il suo problema lo prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore `battery` è tra i controlli, dopo `updates` e prima di `time` (`problems.ORDER`). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «batteria ko», «caricabatterie rotto»).

## Intent e pulsanti

- L'azione `act_battery_level` («quanta batteria ho?»): era `_do_battery_level` di `assistant.py`.
- Nessun `do_`: i problemi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)`).
- In `windows.py`: `fix_battery` (era il metodo `_fix_battery` di `assistant.py`, poi del pacchetto `pc`).
- Pulsante del nucleo che mostra: `fix_settings` (pagina Batteria).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`reply`, `settings_btn`).

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca niente: apre solo la pagina di Windows.

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
```

`tests/test_problems.py` prova il pacchetto spento. Non ha check su Windows: non guarda il PC.

Ultima misura (2026-11-18, separato dal pacchetto `pc`): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- Chi aveva spento il pacchetto `pc` prima della divisione ritrova la batteria accesa: è un pacchetto nuovo, acceso di serie.
- «Quanta batteria ho?» (`act_battery_level`) legge solo percentuale, carica e minuti rimasti (`pcdo.battery`, con psutil): non la salute della batteria.
- La pagina `battery` resta in `fixit.SETTINGS`, che è di tutti.

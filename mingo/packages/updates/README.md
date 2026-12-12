# Aggiornamenti

## Cosa fa

Aiuta quando Windows Update è bloccato, fallisce o il PC non si aggiorna: dice i passi (riavviare, «Verifica disponibilità aggiornamenti», lasciare il PC acceso e in carica) e apre la pagina Windows Update.
Non guarda il PC e non installa niente da solo.

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5). Prima era una parte del pacchetto [pc](../pc/README.md).

Guide «come si fa» (`HOWTO`, 1): `update`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

**Rimettere a nuovo Windows Update** (2026-12-10, voce 482 della lista dei problemi di Windows, segnata rischiosa): «ripara windows update», «sblocca gli aggiornamenti» → `pc_do:update_reset`, e il pulsante sotto `fix_updates`. `act_update_reset` spiega e chiede; `act_update_reset_now`, come amministratore, ferma i servizi, rinomina `SoftwareDistribution` e `catroot2` (restano in `C:\Windows` con «.mingo-» e la data nel nome) e li fa ripartire.

## Frasi che capisce

| Frase | Problema (`fix_pc`) | Risposta |
|---|---|---|
| «gli aggiornamenti sono bloccati», «windows update non funziona», «il pc non si aggiorna» | `updates` | `fix`: i passi e la pagina Windows Update |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «come aggiorno windows» | `howto` `update`: `rule_lesson` viene prima del motore |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. Il suo problema lo prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore `updates` è tra i controlli, dopo `usb` e prima di `battery` (`problems.ORDER`). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «aggiornamenti ko»).

## Intent e pulsanti

- Nessun `do_` né `act_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)`).
- In `windows.py`: `fix_updates` (era il metodo `_fix_updates` di `assistant.py`, poi del pacchetto `pc`).
- Pulsante del nucleo che mostra: `fix_settings` (pagina Windows Update).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`reply`, `settings_btn`) e `problems.BROKEN`.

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
- Chi aveva spento il pacchetto `pc` prima della divisione ritrova gli aggiornamenti accesi: è un pacchetto nuovo, acceso di serie.
- Non guarda lo stato di Windows Update: dice i passi e apre la pagina.
- La pagina `update` di `fixit.SETTINGS` resta nel nucleo.

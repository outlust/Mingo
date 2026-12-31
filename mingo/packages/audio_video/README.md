# Audio e video

## Cosa fa

Aiuta quando non si sente, quando in chiamata non ti sentono o non ti vedono, e quando il suono esce da un lato solo.
Per l'audio guarda il PC: quali uscite vede Windows, dove va il suono, se è muto, a che volume. Sistema da solo quello che è sicuro: sposta il suono sulle cuffie se andava sulle casse, toglie il muto, porta un volume quasi a zero al 50%. Per il microfono guarda il permesso di Windows (privacy), toglie il muto e alza un livello troppo basso; per la webcam guarda il permesso e dà i passi. Per il suono da un lato solo rimette il bilanciamento al centro con un pulsante.
Mette una canzone su Spotify («metti Albachiara di Vasco Rossi», regola `rule_play_song`, azione `play_song`): `spotify.py` apre la ricerca dell'app e preme ▶ sul risultato più simile (UI Automation), senza account da collegare; se non ci riesce lascia aperta la ricerca. «metti la musica» resta al tasto multimediale.
Alza, abbassa e azzera il volume, mette in pausa e fa ripartire la musica, passa alla canzone dopo o prima quando lo chiedi.

I problemi, per gruppo (`group` in `PROBLEMS`):
- **Audio**: `audio`, `audio_balance`
- **Microfono**: `mic`
- **Webcam**: `webcam`

È un **pacchetto problema** come [devices](../devices/README.md): a parte `rule_play_song` non ha regole sue: dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

Guide «come si fa» (`HOWTO`, 1): `share_screen`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 9): `volume_set`, `volume_up`, `volume_down`, `unmute`, `mute`, `media_pause`, `media_play`, `media_next`, `media_prev`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Problema (`fix_pc`) o azione | Risposta |
|---|---|---|
| «le cuffie non si sentono», «audio rotto», «le casse sono collegate ma non suonano» | `audio` | `fix`: uscite, uscita in uso, muto, volume; poi il Bluetooth in cascata (`related`) |
| «non mi sentono in videochiamata», «il microfono non funziona» | `mic` | `fix`: permesso, muto, livello; poi il Bluetooth in cascata |
| «la webcam non va», «in videochiamata non mi vedono» | `webcam` | `fix`: permesso della fotocamera, poi i passi |
| «sento solo da una cuffia», «l'audio esce da un lato solo» | `audio_balance` | `guide` con il pulsante «Rimetti l'audio al centro» (`act_fix_balance`) |
| «alza il volume», «abbassa il volume», «volume al 30» | `pc_do` `volume_up` / `volume_down` / `volume_set` | `act_volume_up` / `act_volume_down` / `act_volume_set` |
| «muto», «togli il muto» | `pc_do` `mute` / `unmute` | `act_mute` / `act_unmute` |
| «metti in pausa la musica» o «spegni la musica» (se non suona niente lo dice: il tasto è uno solo e la farebbe partire), «riprendi la musica» (se non riparte niente lo dice), «prossima canzone», «canzone precedente» | `pc_do` `media_pause` / `media_play` / `media_next` / `media_prev` | `act_media_*` (i tasti multimediali di Windows) |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema.

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «le cuffie bluetooth non si accoppiano» | `bluetooth` (pacchetto devices), che controlla anche `audio` in cascata |
| «alza il volume», «muto» | `pc_do` (`rule_pc_do` viene prima del motore), non il problema `audio` |
| «non alzare il volume» | niente: un ordine di non fare, `pcdo` e il motore lo scartano |
| «come collego le cuffie bluetooth» | `howto` `pair_bluetooth`: `rule_lesson` viene prima del motore |
| «cerca su internet musica rilassante» | ricerca sul web (`_NOT_A_PROBLEM` del motore) |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: `audio_balance` tra le guide provate prima (`"first": True`), `mic` e `webcam` per primi tra i controlli (i più specifici), `audio` quasi in fondo (è generico, solo `internet` viene dopo). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «audio rotto», «microfono ko», «webcam?»), e «le cuffie bluetooth non si sentono» lo manda all'`audio` invece che al Bluetooth.
Volume e musica li trova il motore `pcdo.match` (regola `rule_pc_do` del nucleo) dalle `ACTIONS` del pacchetto.

## Intent e pulsanti

- Nessun `do_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`) e come `pc_do` (`Assistant.do_pc_do`, che per volume e musica chiede `act_<azione>` a questo pacchetto).
- In `windows.py`: `fix_audio`, `fix_mic`, `fix_webcam` (erano i metodi `_fix_<id>` di `assistant.py`, stesso codice con `core` al posto di `self`), `volume(core, change, level, muted)` (era `_volume`), e gli attrezzi di Windows per il suono che erano in `fixit.py`: `Audio` (Core Audio via COM, senza librerie in più), `privacy_blocked`, `center_balance`, `HEADPHONE_WORDS`.
- `act_fix_balance(core)`: il pulsante «Rimetti l'audio al centro» della guida `audio_balance` (era di `assistant.py`).
- `act_volume_up`, `act_volume_down`, `act_volume_set(level)`, `act_mute`, `act_unmute`, `act_media_pause`, `act_media_play`, `act_media_next`, `act_media_prev` (erano i `_do_<azione>` di `assistant.py`).
- Pulsanti del nucleo che il pacchetto mostra: `fix_settings` (Impostazioni audio, Bluetooth, Permessi microfono, Permessi fotocamera).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`; il classificatore piccolo può proporre `pc_do:volume_*` e `pc_do:mute` (`volume_set` solo con il numero detto).

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`checks`, `reply`, `settings_btn`), `fixit.IS_WINDOWS` e `pcdo.media` (i tasti multimediali). Il Bluetooth in cascata è del pacchetto devices: se è spento, il motore lo salta.

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. Quello che fa si rifà o si disfa con una frase o un clic: il volume si rialza o si riabbassa, il muto si toglie con «togli il muto», l'uscita audio si riscegli dal pulsante «Scegli l'uscita audio», il bilanciamento centrato si cambia da Impostazioni › Audio.

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_fixit.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
python packaging/fixit_check.py      # solo Windows: uscite audio, permesso del microfono, bilanciamento veri
```

`tests/test_fixit.py` (`FakeAudio`) finge le uscite audio sostituendo `windows.Audio`: suono sulle casse con le cuffie collegate, muto, volume quasi a zero.

Ultima misura (2026-11-18, spostamento nel pacchetto): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore (e a `pcdo`) e Mingo risponde che il pacchetto è spento.
- I modi semplici di dire audio, microfono e webcam in `problems._SIMPLE_THINGS` e il caso «cuffie bluetooth che non si sentono» in `problems.match` sono ancora nel nucleo: si spostano quando il motore viene diviso per area. I tasti multimediali (`pcdo.media`) sono un attrezzo comune del nucleo. La guida `pair_bluetooth` è del pacchetto [devices](../devices/README.md).
- Le pagine di Windows (`sound`, `mic_privacy`, `cam_privacy`) restano in `fixit.SETTINGS`, che è di tutti.
- La webcam non si controlla davvero: si guarda solo il permesso, il resto sono passi a mano.

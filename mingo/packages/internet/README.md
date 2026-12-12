# Internet

## Cosa fa

Aiuta quando internet non va: guarda il PC dal più semplice al meno semplice (Wi-Fi acceso? scheda di rete attiva? collegato a una rete? cavo inserito? il router risponde?) e solo dopo la linea, i nomi dei siti (DNS) e il gestore. Sistema da solo quello che è sicuro: riaccende il Wi-Fi e la scheda di rete, si ricollega a una rete che il PC conosce già, chiede un nuovo indirizzo al router, svuota la memoria dei nomi dei siti. Il resto lo spiega in pochi passi, con la pagina giusta di Windows a un clic.
Per i problemi del browser (pagina gigante, pagina vecchia, va solo in un browser, notifiche che sembrano virus, password non ricordate) dà i passi a mano.
Accende e spegne il Wi-Fi quando lo chiedi.

I problemi, per gruppo (`group` in `PROBLEMS`):
- **Wi-Fi e rete**: `internet`, `dns_error`
- **Browser**: `browser_zoom`, `browser_cache`, `browser_only`, `cert_error`, `browser_popups`, `browser_passwords`

È un **pacchetto problema** come [devices](../devices/README.md): non ha regole sue, dà al motore del nucleo (`mingo/understanding/problems.py`) l'elenco `PROBLEMS`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md) (sezione 5).

Guide «come si fa» (`HOWTO`, 13): `whatsapp_photo` («come si manda una foto per WhatsApp dal computer»), `whatsapp` («come si mette WhatsApp sul computer», con «Fallo tu» che apre web.whatsapp.com), `wifi_on`, `reopen_tab`, `connect_wifi`, `wifi_password`, `default_browser`, `browser_history`, `incognito`, `bookmark`, `zoom_page`, `clear_cache`, `attachment`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

Azioni sul PC (`ACTIONS`, 3): `wifi_off`, `wifi_on`, `ip_address`. Le trova il motore del nucleo `pcdo.match` (regola `rule_pc_do`, nell'ordine unico `pcdo.ORDER`, con i suoi filtri: «non spegnere…», le domande, le parole di altri); le fa `act_<azione>` di questo pacchetto, chiamato da `Assistant.do_pc_do`. A pacchetto spento Mingo dice che è spento.

**Rimettere a nuovo la rete** (2026-12-10, voci 300 e 317 della lista dei problemi di Windows, segnate rischiose): «resetta la rete», «ripristina le impostazioni di rete» → `pc_do:network_reset`. `act_network_reset` spiega cosa cambia (Winsock, TCP/IP e DNS; un IP fisso, un proxy o una VPN vanno rifatti) e chiede con un pulsante; `act_network_reset_now` lo fa come amministratore (Windows chiede il permesso) e offre «Riavvia adesso».

## Frasi che capisce

| Frase | Problema (`fix_pc`) o azione | Risposta |
|---|---|---|
| «non mi va internet», «il wifi non si collega», «sono connesso?» | `internet` | `fix`: Wi-Fi, schede, rete, cavo, router, DNS, linea |
| «mi è arrivato un allegato nella posta ma non si apre» | `attachment_open` | `guide`: scaricalo, aprilo da Download, mai .exe/.zip/.js/.scr; pulsante «Apri Download» |
| «chrome dice err name not resolved», «dns probe finished» | `dns_error` | come `internet` (`same_as`): il controllo svuota la memoria DNS |
| «i siti danno errore connessione non privata» | `cert_error` | come `time` (`same_as`): il controllo dell'ora, che è nel pacchetto `pc` |
| «la pagina web è diventata gigante» | `browser_zoom` | `guide` (Ctrl+0) |
| «il sito mostra la pagina vecchia» | `browser_cache` | `guide` (Ctrl+F5) |
| «internet va su edge ma non su chrome» | `browser_only` | `guide` (VPN, estensioni, cookie) |
| «mi escono notifiche di virus» | `browser_popups` | `guide` (le notifiche dei siti) |
| «chrome non compila più le password salvate» | `browser_passwords` | `guide` |
| «accendi il wifi», «wifi on» | `pc_do` `wifi_on` | `act_wifi_on`: se è già collegato lo dice, altrimenti fa il controllo di `internet` |
| «spegni il wifi», «wifi off» | `pc_do` `wifi_off` | `act_wifi_off` |

Ogni voce di `PROBLEMS` ha almeno 3 `examples`: `tests/test_problems.py` controlla che ognuno porti al suo problema (per `cert_error` e `dns_error`, al problema di `same_as`).

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «cerca su internet come pulire lo schermo», «dai, cerca su google come si fa il pane» | ricerca sul web (`_NOT_A_PROBLEM` del motore) |
| «crea un file chiamato wifi e scrivi la password» | creazione di un file, non un problema |
| «come si accende il wifi», «come mi collego al wifi» | `howto` (`wifi_on`, `connect_wifi`): `rule_lesson` viene prima del motore |
| «ho spento il wifi per sbaglio» | non `pc_do wifi_off`: è il problema `internet` (racconta, non chiede di spegnerlo) |
| «non spegnere il wifi» | niente: un ordine di non fare, il motore lo scarta |
| «la stampante non stampa» | `printer` (pacchetto devices), che controlla anche `internet` in cascata (`related`) |
| «chrome si è bloccato» | `frozen_app`, non un problema di internet |

## Regole e posizione in RULES

Il pacchetto non ha regole `rule_*`. I suoi problemi li prova il motore del nucleo, che in `router.RULES` è la voce `rule_fix_pc` (segnata `core`: è un motore del nucleo), dopo `rule_lesson` e `rule_pc_do`, prima delle regole di scrittura.
Dentro il motore l'ordine è quello di `problems.ORDER`: `browser_zoom`, `browser_cache`, `browser_only`, `cert_error`, `dns_error`, `browser_popups` tra le guide provate prima (`"first": True`), `internet` per ultimo tra i controlli (è il più generico), `browser_passwords` tra le guide provate dopo (`"first": False`). Prima ancora il motore prova i modi più semplici di dirlo (`_SIMPLE_THINGS` in `problems.py`: «non va internet», «wifi ko», «sono connesso?»), che portano a `internet`.
«accendi/spegni il wifi» e «qual è il mio ip» li trova il motore `pcdo.match` (regola `rule_pc_do` del nucleo) dalle `ACTIONS` del pacchetto.

## Intent e pulsanti

- L'azione `act_ip_address` («qual è il mio ip»): era `_do_ip_address` di `assistant.py`.
- Nessun `do_`: le frasi arrivano come `fix_pc` (gestito da `Assistant.do_fix_pc`, che chiama `fix(core)` o mostra la `guide`) e come `pc_do` (`Assistant.do_pc_do`, che per `wifi_on`/`wifi_off` chiede `act_wifi_on`/`act_wifi_off` a questo pacchetto).
- In `windows.py`: `fix_internet(core)` e il suo passo `join_a_network(rows)` (erano `_fix_internet` e `_join_a_network` di `assistant.py`, stesso codice con `core` al posto di `self`), `wifi_on(core)` e `wifi_off(core)` (erano `_do_wifi_on`/`_do_wifi_off`) e gli attrezzi di Windows per la rete (`gateways`, `wifi_details`, `adapters`, `internet_works`, `flush_dns`…), che erano in `fixit.py`.
- Nessun pulsante `act_` suo: le risposte mostrano solo `fix_settings` del nucleo (Wi-Fi, Modalità aereo, Schede di rete, Risoluzione problemi di rete).

## Uso dell'IA

Niente IA. Oggi il ripiego IA può scegliere `fix_pc` dal prompt fisso di `router.py` e `intent_from_llm` passa il problema a `problems.match`; `pc_do:wifi_off` è tra le azioni che il classificatore piccolo non fa mai da solo (`RISKY` in `classifier.py`).

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo usa `mingo.core.answer` (`checks`, `reply`, `settings_btn`), `fixit.set_radio` (lo usa anche devices per il Bluetooth), `fixit.run`, `fixit.ps`, `fixit.IS_WINDOWS`, `fixit.NO_WINDOW`.

## Impostazioni e lavori automatici

`SETTINGS = {}`, `JOBS = {}`, nessun `start`/`stop`, nessuno stato.

## Novità ed eventi

Nessuna Novità e nessun evento.

## Cosa si può annullare

Non tocca file. Quello che fa da solo si rifà o si disfa con una frase: il Wi-Fi spento si riaccende con «accendi il wifi»; riaccendere il Wi-Fi o la scheda di rete, ricollegarsi a una rete conosciuta, chiedere un nuovo indirizzo e svuotare la memoria DNS rimettono il PC come dovrebbe essere. Riattivare la scheda di rete chiede il permesso di amministratore: Windows lo domanda alla persona.

## Telefono

Nessun intent in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiede (e spegnere il Wi-Fi da lontano staccherebbe il PC).

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_fixit.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/fixit_corpus.py
python packaging/intent_corpus.py
python packaging/fixit_check.py      # solo Windows: Wi-Fi, schede, router e internet veri
```

`tests/test_fixit.py` (`FakeNet`) finge la rete sostituendo gli attrezzi di `windows.py`: Wi-Fi spento, spento dal tasto, acceso ma non collegato, nessuna rete conosciuta, modalità aereo, DNS rotto.

Ultima misura (2026-11-18, spostamento nel pacchetto): `fixit_corpus` e `intent_corpus` danno un'uscita identica a prima, riga per riga.

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`.

## Limiti noti

- Spento il pacchetto, le frasi arrivano lo stesso al motore e Mingo risponde che il pacchetto è spento.
- `cert_error` risponde con il controllo dell'ora (`time`), che è nel pacchetto `pc`: con internet o `pc` spento dice che è spento.
- I modi semplici di dire internet in `problems._SIMPLE_THINGS` sono ancora nel nucleo: si spostano quando il motore viene diviso per area.
- `cert_error` e `dns_error` hanno `same_as`: per questo `problems.for_ai()` (i problemi che l'IA può nominare) li lascia fuori.
- `fixit.set_radio` resta nel nucleo perché lo usano internet (Wi-Fi) e devices (Bluetooth).

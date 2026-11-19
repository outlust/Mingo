# Telefono

## Cosa fa

Collega Mingo al Google Drive della persona e, attraverso Drive, al telefono (il «fratello minore») o a un altro PC con Mingo:

- **carica un file** nella cartella «Mingo» del Drive («carica su drive il contratto», o il pulsante «Drive» accanto a un file trovato);
- **manda una nota al telefono** («manda al telefono: comprare il latte»);
- ogni minuto **legge cosa ha mandato il telefono** (note, fatti da ricordare, domande) e risponde;
- i pulsanti «Collega Google Drive» e «Scollega» (anche dalle Impostazioni → Google Drive).

È un pacchetto **extra** (regole, `do_`, `act_`, un lavoro). Il trasporto resta nel nucleo, in `mingo/cloud/`: `google.py` (account Google e Drive: `core.google`, `core.drive`), `bridge.py` (il ponte: `core.bridge`, con `REMOTE_INTENTS`) e `secret_store.py`. Restano lì perché le Impostazioni mostrano lo stato del collegamento (`google_status`), il pacchetto `files` guarda `core.google.connected` per il pulsante «Drive», e i comandi dal telefono passano solo dalle regole e da `REMOTE_INTENTS` per tutti i pacchetti, mai dall'IA. Prima tutto questo era in `assistant.py` e in `engines/background.py`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «carica su drive il contratto d'affitto», «salva la tesi su google drive», «metti in drive le foto» | `drive_upload` | «Quale carico nella cartella «Mingo» del tuo Drive?» con fino a 5 file e «Carica su Drive»; «Non trovo file per «…»» se non trova niente |
| «manda al telefono: comprare il latte», «invia al cellulare: …» | `send_to_phone` | «Mandato al telefono: «…». Lo vedrà appena si collega.» |

Senza Drive collegato tutte e due rispondono «Prima devo collegarmi al tuo Google Drive (una volta sola).» con «Collega Google Drive»; in una versione senza le chiavi Google: «Il collegamento a Google Drive non è ancora attivo in questa versione di Mingo.»

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «apri google drive» | `find_file` di `files`, non un caricamento: manca «carica/salva/metti…» |
| «scrivi sul cellulare ciao» | `type_here` di `documents` (scrive nel programma davanti): le regole dei documenti vengono prima |
| «trovami il contratto» | `find_file` di `files` (il pulsante «Drive» del risultato poi usa questo pacchetto) |
| «ricordati che il commercialista si chiama Rossi» | `remember_fact` di `memory`: resta sul PC, non va al telefono |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`); `router.RULES` le mette in ordine, segnate `"phone"`, in quest'ordine: `rule_send_to_phone`, `rule_drive_upload`. Stanno dopo `rule_everyday` e prima delle regole di `memory` (`rule_remember_place`…), così «manda al telefono» non diventa un promemoria o un fatto.

## Intent e pulsanti

- `do_drive_upload`, `do_send_to_phone`.
- `act_drive_upload` (`path`): «Carica su Drive» e il pulsante «Drive» di `files`. Carica solo file delle cartelle personali (`files.is_allowed`) e fino a 2 GB; risponde con «Apri su Drive» (`open_url`).
- `act_google_connect` / `act_google_disconnect` (`quiet`): «Collega Google Drive», «Ricollega» e il collegamento/scollegamento dalle Impostazioni (con `quiet: true` non scrivono in chat).

## Uso dell'IA

Nessuno. Le due richieste arrivano solo dalle regole (non sono in `router.LLM_INTENTS`), e i comandi dal telefono passano solo dalle regole e da `REMOTE_INTENTS` (`mingo/cloud/bridge.py`), mai dall'IA.

## Strumenti offerti

`TOOLS = {"upload_to_drive": upload_to_drive}`: `upload_to_drive(core, path)` carica un file delle cartelle personali (al massimo 2 GB, altrimenti `PermissionError`) e restituisce le informazioni di Drive (`webViewLink`). Lo usa il ponte del nucleo (`bridge.py`, con `core.tool`) quando il telefono chiede «mandami il contratto».

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`); il pulsante «Apri su Drive» usa `open_url` del nucleo. Dal nucleo: `core.google`, `core.drive`, `core.bridge`, `core.index` (la ricerca dei file), `core.roots()`, `core.news`. Attrezzi comuni: `tools/files.py` (`is_allowed`), `cloud/google.py` (`GoogleError`, `NotConnected`).

## Impostazioni e lavori automatici

Nessuna impostazione sì/no (`SETTINGS = {}`): il collegamento si accende e si spegne da Impostazioni → Google Drive.

`JOBS = {"drive_bridge": {"every": 60, "heavy": False, "setting": None}}`: `job_drive_bridge` ogni minuto, solo con Drive collegato, chiama `core.bridge.poll()`. Spento il pacchetto, il ponte non legge più niente dal telefono.

## Novità ed eventi

- `job_drive_bridge`: «Il collegamento con Google Drive è scaduto: ricollegalo dalle impostazioni.» con «Ricollega» (chiave `drive_expired`, una sola alla volta).
- Il ponte (`bridge.py`, nel nucleo) aggiunge «Nota arrivata dall'altro dispositivo», «Ho imparato dall'altro dispositivo», «Risposta dall'altro dispositivo» e «Ho fatto un compito arrivato dall'altro dispositivo», con una notifica per note e risposte.

## Cosa si può annullare

Niente da annullare con «Annulla»: non sposta né cancella file sul PC. Un file caricato resta sul PC e si toglie dal Drive a mano; una nota mandata non si ritira. «Scollega» toglie l'accesso a Drive.

## Telefono

È il pacchetto del telefono. Dal telefono si possono chiedere solo le richieste in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`: cercare file, «cosa sai di…», ricordare, controllare un link, il PC lento, lo spazio, i doppioni, i download, `drive_upload`): passano dalle regole e da `packages.find` come dal PC. «mandami il contratto» carica con `upload_to_drive` il file trovato solo se è uno solo, o se è l'unico il cui nome contiene tutte le parole cercate; altrimenti risponde con l'elenco e chiede il nome preciso. Le ricerche dal telefono non cambiano i file a cui si riferisce «aprilo» sul PC; spento il pacchetto il telefono riceve «Questo è nel pacchetto Telefono, spento…» (ma spento il pacchetto il ponte non gira, quindi il telefono non riceve risposte).

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_cloud.py tests/test_problems.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`tests/test_cloud.py` prova l'accesso a Google, il caricamento a pezzi, il ponte (compiti, note, «mandami…», anche a pacchetto spento) con un Google finto in memoria: niente rete. `test_the_phone_package_switched_off` (in `tests/test_problems.py`) prova le due frasi e i tre pulsanti con il pacchetto spento. Nessun check su Windows: non c'è niente di solo Windows.

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografia del router identica; fotografia di `heard` identica.

## Limiti noti

- Spento il pacchetto, il pulsante «Drive» di `files`, «Carica su Drive» fra i compiti rapidi della home e «Collega» nelle Impostazioni si vedono ancora (con Drive collegato): premuti, dicono che il pacchetto è spento.
- Il ponte e l'account Google restano nel nucleo: spento il pacchetto, Drive resta collegato ma nessuno lo usa.
- Serve una build con le chiavi Google (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`): senza, ogni richiesta dice che il collegamento non è attivo.

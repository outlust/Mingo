# Sicurezza

## Cosa fa

Protegge la persona dalle truffe e dai file pericolosi:

- **avvisa delle truffe** raccontate a parole («ho vinto un iPhone», «link per il pacco in giacenza»): una risposta fissa e chiara, senza fare niente;
- **controlla un link** prima di aprirlo («questo sito è sicuro?», o un indirizzo scritto da solo): siti che imitano le banche e le Poste, lettere scambiate (`poste-ita1iane`), domini strani;
- **controlla i file scaricati** in Download (gli ultimi 40) e dice quali meritano attenzione, con «Controlla con Windows Defender» e «Mettilo da parte»;
- guarda **cosa c'è davvero dentro** i file che sembrano documenti, foto o archivi (`BYTES_CHECKED`, l'ispettore `mingo/tools/inspector.py`): un programma chiamato `fattura.pdf` è un pericolo; una foto WebP chiamata `.png` è solo segnalata. I file di testo e di codice (`.java`, `.py`, `.yml`…) e i file temporanei non vengono giudicati: misurato su 3 849 file veri, davano solo falsi allarmi;
- dice se **il PC è protetto** (antivirus, protezione in tempo reale, firewall, controllo account), leggendo Sicurezza di Windows;
- due **guardie** sempre accese (si spengono da Impostazioni):
  - la **sorveglianza dei download**: appena un file finisce di scaricarsi, se è rischioso avvisa con una Novità;
  - il **blocco ClickFix**: se una pagina web copia di nascosto un comando pericoloso negli appunti lo toglie, e se il comando parte lo stesso da Esegui (Win+R) o dal Terminale lo ferma.

È un pacchetto **extra** (regole, `do_`, `act_`, guardie in `start`/`stop`, gli avvisi sulle truffe in `HOWTO`, le guide in `PROBLEMS`). Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md), la forma intera in [docs/architettura-pacchetti.md](../../../docs/architettura-pacchetti.md). Prima tutto questo era in `assistant.py` e in `tools/clickfix.py` (ora `windows.py` di questo pacchetto).

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «mi è arrivata una mail che dice che ho vinto un iphone», «mi chiedono i dati della carta per mail», «devo solo pagare la spedizione», «il pacco è fermo, devo pagare due euro» | `howto` `scam` | «È una truffa… non pagare niente» |
| «mia figlia mi ha scritto da un numero nuovo e mi chiede dei soldi», «un sms della banca: il conto è bloccato, devo cliccare» (un messaggio arrivato, da chi, che cosa vuole: tutti e tre) | `fix_pc` `strange_mail` | non cliccare e non rispondere, come si riconosce un messaggio falso (può anche essere vero: non dice «è una truffa») |
| «messaggio con un link: il pacco è in giacenza», «sms dall'INPS con un link per il rimborso» (senza indirizzo) | `howto` `scam_link` | «Non aprirlo…», e se scrive l'indirizzo lo controlla |
| «come faccio a capire se una mail è falsa» | `howto` `phishing` | i segni di una mail falsa |
| «è uscita una finestra che dice che il PC ha virus e devo chiamare un numero», «mcafee è scaduto, devo pagare» | `howto` `fake_virus_popup` | «È una truffa: è una pagina internet…», come chiudere il browser; «Fallo tu» → «controlla se il pc è protetto» |
| «mi hanno chiamato dalla banca e vogliono il codice», «un signore della Microsoft vuole entrare nel computer» | `howto` `scam_call` | «Riattacca…» |
| «mi hanno fatto installare AnyDesk quello della banca», «mi stanno entrando nel computer» | `howto` `scam_remote_access` | staccare internet, disinstallare, chiamare la banca; «Fallo tu» → «spegni il wifi» (chiede conferma) |
| «ho cliccato su quel link della banca, ho messo la password» | `howto` `scam_clicked` | chiamare la banca, cambiare la password |
| «qualcuno mi ha rubato la password della posta» | `howto` `change_email_password` | cambiare la password e attivare la verifica in due passaggi |
| «mail con allegato documento.pdf.exe», «fattura.zip è pericoloso?» | `howto` `dangerous_file` | «non aprirlo, cancellalo»; «Fallo tu» → «controlla i download» |
| «ho scaricato un programma per vedere le partite gratis» | `howto` `pirate_program` | disinstallarlo; «Fallo tu» → «controlla i download», «Apri le impostazioni» → App installate |
| «ho trovato una chiavetta per terra, la metto nel pc?» | `howto` `found_usb` | «No, non metterla…» (prima partiva il controllo USB) |
| «se spengo il pc il virus se ne va?» | `howto` `virus_shutdown` | «No»; «Fallo tu» → «controlla se il pc è protetto» |
| «la carta del bancomat me l'hanno clonata» | `howto` `card_cloned` | chiamare la banca per bloccarla |
| «questo sito è sicuro? www.poste-italiane-verifica.com», «posso fidarmi di questo link …» | `check_url` | il giudizio sul sito (sicuro / attenzione / pericolo) con i motivi; «Apri il sito» solo se è sicuro |
| «www.esempio.it» (un indirizzo e basta) | `check_url` | come sopra |
| «controlla i download», «verifica i file scaricati», «ho scaricato un virus?» | `check_downloads` | quanti file ha guardato e quelli sospetti, ognuno con «Controlla con Windows Defender» (solo su Windows) e «Mettilo da parte» |
| «il mio pc è protetto?», «l'antivirus è attivo?», «il firewall è acceso?», «controlla la sicurezza del computer» | `pc_security` | «Il tuo PC è protetto.» o cosa manca, con «Controlla anche i file scaricati» |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «apri www.wikipedia.org», «riassumi questa pagina …» | `open_site` / `summarize_page` di `everyday` (`rule_url_open` sta tra `rule_url_check` e `rule_url_any`); anche lì il sito si controlla prima di aprirlo |
| «metti in ordine la cartella download» | `organize` di `files` |
| «ricordati il link della banca www.…» | `remember_link` del pacchetto `memory`: non salva un link che sembra una truffa |
| «la stampante non va», «non mi va internet» | i problemi di `devices` / `internet` (`rule_fix_pc`, in alto) |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`); `router.RULES` le mette in ordine, segnate `"security"`:

- `rule_scam` subito dopo i saluti, **prima** delle guide, delle azioni e dei problemi: prova le regex di `HOWTO` (avvisi sulle truffe) su tutta la frase, anche se non è una domanda; con un indirizzo scritto lascia `scam_link` a `rule_url_check`. Gli stessi id sono in fondo a `howto.ORDER`;
- `rule_url_check` dopo `rule_where_is` (files) e **prima** di `rule_url_open` (everyday): «è sicuro?» con un indirizzo è un controllo, non un'apertura;
- `rule_url_any` subito dopo `rule_url_open`: un indirizzo senza altre parole si controlla;
- `rule_pc_security` e `rule_check_downloads` dopo `rule_organize` (files) e prima di `rule_space` (files).

## Intent e pulsanti

- `do_check_url`, `do_check_downloads`, `do_pc_security`.
- `act_quarantine_file` («Mettilo da parte»): passa dalla quarantena del nucleo, `core.quarantine`.
- `act_defender_scan` («Controlla con Windows Defender»): fa controllare il file a `MpCmdRun.exe`.
- `act_clickfix_allow` («Era mio, permettilo»): quel comando non viene più fermato (si salva in `Settings.clickfix_allowed`).
- `act_restore_clipboard` («Era voluto, ripristina»): rimette negli appunti il comando tolto.
- Pulsanti di altri che mostra: `open_url` (`everyday`), `chat` («Controlla i download», «Controlla anche i file scaricati»), `undo` del nucleo.
- `act_quarantine_apply` (i vecchi installer di «Libera spazio») non è qui ma nel pacchetto `files`, che è l'unico a usarlo.

## Uso dell'IA

Nessuno: tutto con regole, elenchi e i controlli di Windows. Il ripiego IA del router può scegliere `check_downloads` e `pc_security` (`router.LLM_INTENTS`); `check_url` no.

## Strumenti offerti

`TOOLS = {"ignore_restored": ignore_restored}`: `ignore_restored(core, paths)` dice alla sorveglianza dei download di non avvisare per i file rimessi in Download da «Annulla». Lo usa il nucleo in `act_undo`; spento il pacchetto, «Annulla» va avanti uguale.

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo: `core.quarantine()`, `core.settings` (`jobs`, `clickfix_allowed`, `save()`), `core.news`, `core.events`, `core.notify`, `core.state`. Attrezzi comuni: `tools/security.py` (`check_url`, `check_file`, `pc_status`, `judge_status`, `defender_scan`, `DownloadGuard`). Resta in `mingo/tools/` perché lo usano anche `everyday` (aprire un sito), `files` (estensioni rischiose) e `memory` (`remember_link`).

## Impostazioni e lavori automatici

`JOBS = {}`. Le guardie sono thread che partono in `start(core)` e si fermano in `stop(core)` (alla chiusura di Mingo, da `app.py`):

| Interruttore (`Settings.jobs`) | Voce in Impostazioni | Cosa accende |
|---|---|---|
| `download_guard` | «Sorveglia i file che scarichi» | `DownloadGuard` (watchdog sulla cartella Download) |
| `clickfix_guard` | «Blocca i comandi truffa copiati dai siti (ClickFix)» | `ClipboardGuard` (appunti, 3 volte al secondo) e `CommandSentinel` (i programmi nuovi, ogni mezzo secondo), solo su Windows |

`SETTINGS` dichiara le due chiavi. Quando una cambia, `set_setting` del nucleo richiama `start(core)` dei pacchetti accesi che la dichiarano, e `start` accende o spegne ogni guardia come dicono le impostazioni. La pagina Impostazioni mostra le due voci solo se il pacchetto è acceso.

## Novità ed eventi

- Download rischioso: Novità (icona `shield`) «Hai scaricato «nome»: motivo» con i pulsanti del file, ed evento `download_alert` (l'isola mostra il giudizio).
- Comando copiato dagli appunti: Novità `clickfix` con «Era voluto, ripristina», evento `security_alert`, avviso «Truffa bloccata».
- Comando fermato: Novità `clickfix_cmd` con «Controlla i download» e «Era mio, permettilo», evento `security_alert`, avviso «Comando pericoloso fermato».

## Cosa si può annullare

«Mettilo da parte» sposta il file nella quarantena del nucleo (area sicura per 30 giorni, poi Cestino) con il pulsante «Annulla»; tocca solo le cartelle personali (`files.is_allowed`). «Era mio, permettilo» si toglie solo modificando `clickfix_allowed` nel `settings.json`. Il comando tolto dagli appunti si rimette con «Era voluto, ripristina». Defender controlla e basta: non cancella niente da sé.

## Telefono

Dal telefono si chiedono `check_url` e `check_downloads` (sono in `REMOTE_INTENTS`, `mingo/cloud/bridge.py`): passano dalle regole e da `packages.find` come dal PC; spento il pacchetto, il telefono riceve «Questo è nel pacchetto Sicurezza, spento…». `pc_security` e i pulsanti no.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_security.py tests/test_assistant.py tests/test_performance_guards.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`test_the_security_package_switched_off` (in `tests/test_problems.py`) prova le frasi e i pulsanti con il pacchetto spento; `test_guard_is_a_setting` finge le guardie (i test non accendono mai le guardie vere). `packaging/windows_check.py` legge lo stato di Sicurezza di Windows su Windows vero; il workflow `build.yml` prova a leggere e scrivere gli appunti con `windows.clipboard_owner_process`.

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografie di router e `heard` identiche.

## Limiti noti

- Le due voci della pagina Impostazioni restano visibili anche a pacchetto spento: la pagina non legge ancora i `SETTINGS` dei pacchetti.
- Spento il pacchetto, smettono anche le guardie: i download non vengono più sorvegliati e i comandi ClickFix non vengono bloccati.
- `tools/security.py` resta fuori dal pacchetto: lo usano anche `everyday`, `files` e il nucleo.
- Il controllo dei link guarda solo l'indirizzo, non apre la pagina.

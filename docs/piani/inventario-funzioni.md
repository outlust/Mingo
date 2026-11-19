# Inventario delle funzioni di Mingo: cosa è già in un pacchetto e cosa no

Controllato il 2026-11-18 sul codice (commit `2dd0b21`), non sui documenti: `do_`/`act_`/`job_` dell'Assistant e dei pacchetti, `problems.entries()`, `pcdo.RULES`, `howto`, i lavori di `engines/background.py`. Aggiornato dopo lo spostamento dei pacchetti `files`, `security`, `memory`, `conversation`, `documents`, `study` e `phone`, delle guide «come si fa» (`HOWTO`) e delle azioni sul PC (`ACTIONS`); il 2026-11-19 (commit `846874e`) anche le regole del router e gli attrezzi usati da un solo pacchetto sono nei pacchetti.

## In numeri

| Cosa | In un pacchetto | Ancora nel nucleo | Note |
| --- | --- | --- | --- |
| Problemi del PC (controlli e guide) | **44 su 44** | 0 | le 5 guide sui file sono in `files` |
| Azioni sul PC (`pcdo`) | **31 su 31** | 0 | negli `ACTIONS` dei pacchetti; il nucleo tiene il motore (`pcdo.match`, `pcdo.ORDER`, `do_pc_do`) e gli attrezzi di Windows |
| Richieste (`do_`) | **48** (everyday 14, files 6, security 3, memory 4, conversation 5, documents 6, study 6, phone 2, pc 2) | 4 | tutte del nucleo per scelta: `do_fix_pc`, `do_pc_do`, `do_howto` (i motori), `do_undo_last` |
| Pulsanti (`act_`) | **66** (con le 31 azioni) | 13 | tutti del nucleo per scelta |
| Guide «come si fa» (`howto`) | **65 su 65** | 0 | i dati nei `HOWTO` dei pacchetti; il nucleo tiene il motore (`howto.ORDER`, `do_howto`) |
| Lavori automatici (`job_`) | **5 su 5** | 0 | `health_watch` è del pacchetto `pc` |
| Regole del router (`rule_`) | **31 su 36** | 5 | nel nucleo `undo` e i motori (`lesson`, `pc_do`, `fix_pc`, ripiego `howto`); l'ordine resta la lista unica `router.RULES` |
| Attrezzi usati da un solo pacchetto | **5 su 5** | 0 | `office`, `textdocs`, `review` in `documents`; `organize`, `winsearch` in `files` |

## Già nei pacchetti

| Pacchetto | Cosa fa |
| --- | --- |
| **everyday** · Quotidiano | ora, data, meteo, città, promemoria (crea, elenca, cancella), conto alla rovescia, calcoli, conversioni, apri un sito, cerca sul web, leggi la pagina, crea un file |
| **devices** · Periferiche | stampante (e «svuota la coda»), Bluetooth (e accendi/spegni), tastiera, mouse, senza fili, chiavetta USB, espelli, tasto Ins |
| **internet** · Internet | internet e Wi-Fi (e accendi/spegni), «qual è il mio IP», DNS, browser: zoom, pagina vecchia, un solo browser non va, avvisi, password, certificati |
| **audio_video** · Audio e video | audio, bilanciamento, microfono, webcam; volume, muto, musica (pausa, avanti, indietro) |
| **screen** · Schermo | schermo girato, risoluzione, luminosità (e alza/abbassa), secondo monitor, schermo nero, sfarfallii, finestre fuori schermo o bianche |
| **desktop** · Personalizzazione | barra delle applicazioni, menu Start, icone del desktop; screenshot, tema chiaro e scuro, mostra il desktop, apri un'app |
| **updates** · Aggiornamenti | Windows Update |
| **battery** · Batteria | batteria che non carica o dura poco; «quanta batteria ho?» |
| **pc** · PC e Windows | ora sbagliata, programma bloccato, avvio lento, disinstallare, lingua di un programma, password di Windows; «il PC è lento», «chiudi Spotify»; spegni, riavvia, sospendi, blocca, annulla lo spegnimento, svuota il cestino (con la conferma), «che PC ho?»; il lavoro `health_watch` (disco quasi pieno, memoria piena) |
| **files** · File e cartelle | trova un file, apri una cartella («apri i download»), «dov'è», «aprilo» / «il secondo», i pulsanti «Apri» e «Mostra», riordino delle cartelle, doppioni, spazio sul disco; guide: percorso lungo, file in uso, zip/rar, cestino, programma sbagliato; lavori automatici: elenco dei file, riordino di Download, ricerca dei doppioni; «Metti da parte i vecchi installer» |
| **security** · Sicurezza | link sospetti, file scaricati, «il PC è protetto?», «Mettilo da parte», Windows Defender; guardie: sorveglianza dei download e blocco ClickFix (con «Era mio, permettilo» e «ripristina») |
| **memory** · Memoria | ricordati di… (fatti, link, posti), «cosa sai di…» (anche per significato con l'IA), «Apri la memoria», «Salva come nota»; il magazzino `core/memory.py` resta nel nucleo |
| **conversation** · Conversazione | ciao, grazie, «come stai?», «aiuto» / «cosa sai fare?», la chiacchiera libera con l'IA |
| **documents** · Documenti | correggi o riscrivi un testo, il documento aperto (correggi, appunti in ordine, correzione mentre scrivi), correggi un file, «come si scrive», «scrivimi», Ctrl+Alt+D (dettatura) e Ctrl+Alt+C (correggi il testo selezionato); `office`, `textdocs` e `review` sono nella sua cartella; il motore della dettatura `audio/dictation.py` e gli attrezzi `docfix` (anche `files`) e `writing` (anche `everyday`) restano condivisi |
| **study** · Studio | trascrizione dal vivo di lezioni e riunioni (microfono, audio del PC o tutti e due), «ferma la trascrizione», riassunto con punti chiave e parole da sapere, «interrogami» con il giudizio delle risposte, «cosa vuol dire…»; il motore della trascrizione `audio/live.py` resta nel nucleo con il microfono |
| **phone** · Telefono | «carica su drive…» (e i pulsanti «Carica su Drive» e «Drive»), «manda al telefono…», «Collega Google Drive» e «Scollega», il lavoro che ogni minuto legge cosa manda il telefono; il trasporto `mingo/cloud/` (account Google, Drive, ponte con `REMOTE_INTENTS`) resta nel nucleo |

Guide «come si fa» (`HOWTO`): internet 11 (Wi-Fi, browser, schede, allegati), desktop 14 (screenshot, sfondo, tema, luce notturna, testo grande, finestre, tastiera, emoji, appunti, notifiche), pc 12 (installare e disinstallare, Gestione attività, blocca, password, utenti, modalità provvisoria, ripristino, versione, avvio, spegnimento programmato), files 9 (zip, rinomina, recupero, nascosti, estensioni, «apri con», backup, cestino), documents 7 (Word, PDF, Excel, dettatura), devices 6 (stampa, scanner, Bluetooth, chiavetta), screen 3 (registrare lo schermo, finestre affiancate, secondo schermo), audio_video 1 (condividere lo schermo in chiamata), updates 1, battery 1 (schermo e sospensione).

## Ancora nel nucleo, e dove andrebbe

Niente: tutte le funzioni sono in un pacchetto. Nel nucleo resta solo la macchina (sotto).

## Nel nucleo per scelta

Restano qui perché servono a tutto il resto:

- **Chat:** il pulsante `chat` (manda una frase a Mingo, lo usano «Fallo tu» e «Interrogami»), «Non ho capito» con gli esempi `HELP_EXAMPLES` (in `core/answer.py`).
- **Comandi di base:** annulla, «Intendi…?».
- **Motori:** il motore dei problemi (`do_fix_pc`, `problems.ORDER`), quello delle azioni (`do_pc_do`, `pcdo.match` e `pcdo.ORDER`) e quello delle guide «come si fa» (`do_howto`, `howto.ORDER`): i dati sono nei pacchetti.
- **Pulsanti generici:** apri impostazioni (`fix_settings`), apri uno strumento di Windows (`open_tool`: Pulizia disco per `files`, App di avvio e Gestione attività per `pc`), apri un indirizzo (`open_url`: lo mostrano `everyday`, `security` e `phone`), `pc_do` (fa un'azione da un pulsante), riavvia Esplora risorse (`restart_explorer`: lo mostrano le guide di `desktop` e `file_in_use` di `files`, e deve funzionare anche a `desktop` spento), copia testo, ultima risposta, annulla, chiudi una Novità. Ognuno serve a più pacchetti: in uno solo, a quel pacchetto spento smetterebbe anche per gli altri.
- **Attrezzi comuni in `mingo/tools/`:** `docfix` (`documents` e `files`), `writing` (`documents` e `everyday`), `security` (`security`, `everyday`, `files`, `memory`), `system` (`pc` e `files`), `finder` (nucleo e pacchetti).
- **Download dei modelli** IA e voce.
- **Voce:** isola, ascolto e lettura ad alta voce; il motore della dettatura (`audio/dictation.py`), e quello della trascrizione (`audio/live.py`), perché il microfono è uno solo: lo guardano anche l'ascolto, l'isola e le lezioni. Il nucleo chiede a `study` (`do_quiz_answer`) se una frase è la risposta a un'interrogazione aperta.

## Cosa manca, in ordine di grandezza

1. Niente da spostare. Restano da fare il catalogo per il modello (`FOR_AI`) e la pulizia di `fixit.py`/`pcguide.py` (docs/architettura-pacchetti.md, sezione 13).

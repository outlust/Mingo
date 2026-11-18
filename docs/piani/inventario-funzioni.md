# Inventario delle funzioni di Mingo: cosa è già in un pacchetto e cosa no

Controllato il 2026-11-18 sul codice (commit `2dd0b21`), non sui documenti: `do_`/`act_`/`job_` dell'Assistant e dei pacchetti, `problems.entries()`, `pcdo.RULES`, `howto`, i lavori di `engines/background.py`. Aggiornato dopo lo spostamento dei pacchetti `files`, `security`, `memory` e `conversation`.

## In numeri

| Cosa | In un pacchetto | Ancora nel nucleo | Note |
| --- | --- | --- | --- |
| Problemi del PC (controlli e guide) | **44 su 44** | 0 | le 5 guide sui file sono in `files` |
| Azioni sul PC (`pcdo`) | **16 su 31** | 15 | 5 restano nel nucleo apposta (spegni, riavvia, sospendi, blocca, annulla spegnimento) |
| Richieste (`do_`) | **32** (everyday 14, files 6, security 3, memory 4, conversation 5) | 19 | ~8 sono del nucleo per scelta |
| Pulsanti (`act_`) | **34** | 30 | |
| Guide «come si fa» (`howto`) | 0 su 65 | 65 | un solo file, va diviso per area |
| Lavori automatici (`job_`) | 3 su 5 | 2 | `health_watch` (→ pc) e `drive_bridge` (→ phone) |

## Già nei pacchetti

| Pacchetto | Cosa fa |
| --- | --- |
| **everyday** · Quotidiano | ora, data, meteo, città, promemoria (crea, elenca, cancella), conto alla rovescia, calcoli, conversioni, apri un sito, cerca sul web, leggi la pagina, crea un file |
| **devices** · Periferiche | stampante (e «svuota la coda»), Bluetooth (e accendi/spegni), tastiera, mouse, senza fili, chiavetta USB, espelli, tasto Ins |
| **internet** · Internet | internet e Wi-Fi (e accendi/spegni), DNS, browser: zoom, pagina vecchia, un solo browser non va, avvisi, password, certificati |
| **audio_video** · Audio e video | audio, bilanciamento, microfono, webcam; volume, muto, musica (pausa, avanti, indietro) |
| **screen** · Schermo | schermo girato, risoluzione, luminosità (e alza/abbassa), secondo monitor, schermo nero, sfarfallii, finestre fuori schermo o bianche |
| **desktop** · Personalizzazione | barra delle applicazioni, menu Start, icone del desktop |
| **updates** · Aggiornamenti | Windows Update |
| **battery** · Batteria | batteria che non carica o dura poco |
| **pc** · PC e Windows | ora sbagliata, programma bloccato, avvio lento, disinstallare, lingua di un programma, password di Windows |
| **files** · File e cartelle | trova un file, «dov'è», «aprilo» / «il secondo», i pulsanti «Apri» e «Mostra», riordino delle cartelle, doppioni, spazio sul disco; guide: percorso lungo, file in uso, zip/rar, cestino, programma sbagliato; lavori automatici: elenco dei file, riordino di Download, ricerca dei doppioni; «Metti da parte i vecchi installer» |
| **security** · Sicurezza | link sospetti, file scaricati, «il PC è protetto?», «Mettilo da parte», Windows Defender; guardie: sorveglianza dei download e blocco ClickFix (con «Era mio, permettilo» e «ripristina») |
| **memory** · Memoria | ricordati di… (fatti, link, posti), «cosa sai di…» (anche per significato con l'IA), «Apri la memoria», «Salva come nota»; il magazzino `core/memory.py` resta nel nucleo |
| **conversation** · Conversazione | ciao, grazie, «come stai?», «aiuto» / «cosa sai fare?», la chiacchiera libera con l'IA |

## Ancora nel nucleo, e dove andrebbe

| Funzione | Dove è oggi | Pacchetto previsto |
| --- | --- | --- |
| Correggi il documento, schema, correzione mentre scrivi | `do_doc_work`, `do_doc_live_stop`, `do_correct_file`, `act_doc_*`, `act_correct_*`, `act_apply_file_fix`, `tools/office.py`, `textdocs.py`, `docfix.py` | **documents** |
| Scrivi un testo, scrivi qui, come si scrive, dettatura | `do_write`, `do_type_here`, `do_spell`, `act_write`, `act_type_here`, `act_dictation_toggle`, `audio/dictation.py` | **documents** |
| Trascrizione delle lezioni, riassunto, interrogazione, spiegami | `do_live_start/stop/summary`, `do_quiz_start`, `do_explain`, `audio/live.py`, `tools/study.py` | **study** |
| Comandi dal telefono, manda al telefono, carica su Drive, account Google | `do_send_to_phone`, `do_drive_upload`, `act_google_*`, `job_drive_bridge`, `cloud/` | **phone** |
| PC lento, chiudi un programma | `do_performance`, `do_close_program`, `act_close_program`, `job_health_watch` | **pc** |
| Screenshot, tema chiaro/scuro, apri app o cartella, mostra il desktop, batteria %, IP, info del PC | `pcdo` + `Assistant._do_<azione>` | **desktop** / **pc** / **battery** |
| Guide «come si fa» (65) | `tools/howto.py` | divise per area tra i pacchetti |

## Nel nucleo per scelta

Restano qui perché servono a tutto il resto:

- **Chat:** il pulsante `chat` (manda una frase a Mingo, lo usano «Fallo tu» e «Interrogami»), «Non ho capito» con gli esempi `HELP_EXAMPLES` (in `core/answer.py`).
- **Comandi di base:** annulla, «Intendi…?».
- **Motori:** il motore dei problemi (`do_fix_pc`) e quello delle azioni (`do_pc_do`).
- **Azioni rischiose,** con la loro conferma: spegni, riavvia, sospendi, blocca, svuota cestino.
- **Pulsanti generici:** apri impostazioni, copia testo, ultima risposta.
- **Download dei modelli** IA e voce.
- **Voce:** isola, ascolto e lettura ad alta voce.

## Cosa manca, in ordine di grandezza

1. **documents**: è il più grande. Comprende `office.py` (~22 KB), `textdocs.py`, `docfix.py`, la dettatura e una decina di handler.
2. **study**: trascrizione dal vivo, quiz e riassunti.
3. **phone**: ponte Drive e Google.
4. **howto** e le azioni `pcdo` rimaste: vanno divise tra i pacchetti esistenti.

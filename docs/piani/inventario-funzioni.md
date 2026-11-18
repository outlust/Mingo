# Inventario delle funzioni di Mingo: cosa è già in un pacchetto e cosa no

Controllato il 2026-11-18 sul codice (commit `2dd0b21`), non sui documenti: `do_`/`act_`/`job_` dell'Assistant e dei pacchetti, `problems.entries()`, `pcdo.RULES`, `howto`, i lavori di `engines/background.py`.

## In numeri

| Cosa | In un pacchetto | Ancora nel nucleo | Note |
| --- | --- | --- | --- |
| Problemi del PC (controlli e guide) | **39 su 44** | 5 | i 5 rimasti sono sui file |
| Azioni sul PC (`pcdo`) | **16 su 31** | 15 | 5 restano nel nucleo apposta (spegni, riavvia, sospendi, blocca, annulla spegnimento) |
| Richieste (`do_`) | **14** (tutte di everyday) | 37 | ~12 sono del nucleo per scelta |
| Pulsanti (`act_`) | **25** | 41 | |
| Guide «come si fa» (`howto`) | 0 su 65 | 65 | un solo file, va diviso per area |
| Lavori automatici (`job_`) | 0 su 5 | 5 | |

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

## Ancora nel nucleo, e dove andrebbe

| Funzione | Dove è oggi | Pacchetto previsto |
| --- | --- | --- |
| Trova un file, «dov'è», apri il file mostrato | `do_find_file`, `do_where_is`, `do_open_shown`, `act_open_file`, `act_open_location` | nucleo (deciso: «non trovo il file» resta nel nucleo) |
| Riordina cartelle, doppioni, spazio sul disco | `do_organize`, `do_duplicates`, `do_space`, `act_organize_apply`, `act_dup_apply`, `job_tidy_downloads`, `job_duplicate_scan`, `job_index_refresh` | **files** |
| Guide sui file: percorso lungo, file in uso, zip/rar, cestino, programma sbagliato | `pcguide.GUIDES` | **files** |
| Link e file sospetti, protezione del PC, quarantena, Defender, ClickFix | `do_check_url`, `do_check_downloads`, `do_pc_security`, `act_quarantine_*`, `act_defender_scan`, `act_clickfix_allow` | **security** |
| Correggi il documento, schema, correzione mentre scrivi | `do_doc_work`, `do_doc_live_stop`, `do_correct_file`, `act_doc_*`, `act_correct_*`, `act_apply_file_fix`, `tools/office.py`, `textdocs.py`, `docfix.py` | **documents** |
| Scrivi un testo, scrivi qui, come si scrive, dettatura | `do_write`, `do_type_here`, `do_spell`, `act_write`, `act_type_here`, `act_dictation_toggle`, `audio/dictation.py` | **documents** |
| Trascrizione delle lezioni, riassunto, interrogazione, spiegami | `do_live_start/stop/summary`, `do_quiz_start`, `do_explain`, `audio/live.py`, `tools/study.py` | **study** |
| Comandi dal telefono, manda al telefono, carica su Drive, account Google | `do_send_to_phone`, `do_drive_upload`, `act_google_*`, `job_drive_bridge`, `cloud/` | **phone** |
| Ricordati di… (fatti, link, posti) | `do_remember_fact/link/place`, `do_recall`, `act_save_note`, `act_open_vault` | da decidere: everyday o nucleo |
| PC lento, chiudi un programma | `do_performance`, `do_close_program`, `act_close_program`, `job_health_watch` | **pc** |
| Screenshot, tema chiaro/scuro, apri app o cartella, mostra il desktop, batteria %, IP, info del PC | `pcdo` + `Assistant._do_<azione>` | **desktop** / **pc** / **battery** |
| Guide «come si fa» (65) | `tools/howto.py` | divise per area tra i pacchetti |

## Nel nucleo per scelta

Restano qui perché servono a tutto il resto:

- **Chat:** chat, saluti, aiuto, grazie.
- **Comandi di base:** annulla, «Intendi…?».
- **Motori:** il motore dei problemi (`do_fix_pc`) e quello delle azioni (`do_pc_do`).
- **Azioni rischiose,** con la loro conferma: spegni, riavvia, sospendi, blocca, svuota cestino.
- **Pulsanti generici:** apri impostazioni, copia testo, ultima risposta.
- **Download dei modelli** IA e voce.
- **Voce:** isola, ascolto e lettura ad alta voce.

## Cosa manca, in ordine di grandezza

1. **documents**: è il più grande. Comprende `office.py` (~22 KB), `textdocs.py`, `docfix.py`, la dettatura e una decina di handler.
2. **files**: riordino, doppioni, spazio, 5 guide e 3 lavori automatici.
3. **security**: 3 richieste, 5 pulsanti e la sorveglianza dei download.
4. **study**: trascrizione dal vivo, quiz e riassunti.
5. **phone**: ponte Drive e Google.
6. **howto** e le azioni `pcdo` rimaste: vanno divise tra i pacchetti esistenti.

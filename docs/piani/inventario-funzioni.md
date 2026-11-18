# Inventario delle funzioni di Mingo: cosa è già in un pacchetto e cosa no

Controllato il 2026-11-18 sul codice (commit `2dd0b21`), non sui documenti: `do_`/`act_`/`job_` dell'Assistant e dei pacchetti, `problems.entries()`, `pcdo.RULES`, `howto`, i lavori di `engines/background.py`. Aggiornato dopo lo spostamento dei pacchetti `files`, `security`, `memory`, `conversation`, `documents`, `study` e `phone`.

## In numeri

| Cosa | In un pacchetto | Ancora nel nucleo | Note |
| --- | --- | --- | --- |
| Problemi del PC (controlli e guide) | **44 su 44** | 0 | le 5 guide sui file sono in `files` |
| Azioni sul PC (`pcdo`) | **16 su 31** | 15 | 5 restano nel nucleo apposta (spegni, riavvia, sospendi, blocca, annulla spegnimento) |
| Richieste (`do_`) | **45** (everyday 14, files 6, security 3, memory 4, conversation 5, documents 6, study 5, phone 2) | 6 | ~8 sono del nucleo per scelta |
| Pulsanti (`act_`) | **48** | 16 | |
| Guide «come si fa» (`howto`) | **65 su 65** | 0 | i dati nei `HOWTO` dei pacchetti; il nucleo tiene il motore (`howto.ORDER`, `do_howto`) |
| Lavori automatici (`job_`) | 4 su 5 | 1 | `health_watch` (→ pc) |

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
| **documents** · Documenti | correggi o riscrivi un testo, il documento aperto (correggi, appunti in ordine, correzione mentre scrivi), correggi un file, «come si scrive», «scrivimi», Ctrl+Alt+D (dettatura) e Ctrl+Alt+C (correggi il testo selezionato); il motore della dettatura `audio/dictation.py` e gli attrezzi `office`, `textdocs`, `docfix`, `writing`, `review` restano condivisi |
| **study** · Studio | trascrizione dal vivo di lezioni e riunioni (microfono, audio del PC o tutti e due), «ferma la trascrizione», riassunto con punti chiave e parole da sapere, «interrogami» con il giudizio delle risposte, «cosa vuol dire…»; il motore della trascrizione `audio/live.py` resta nel nucleo con il microfono |
| **phone** · Telefono | «carica su drive…» (e i pulsanti «Carica su Drive» e «Drive»), «manda al telefono…», «Collega Google Drive» e «Scollega», il lavoro che ogni minuto legge cosa manda il telefono; il trasporto `mingo/cloud/` (account Google, Drive, ponte con `REMOTE_INTENTS`) resta nel nucleo |

Guide «come si fa» (`HOWTO`): internet 11 (Wi-Fi, browser, schede, allegati), desktop 14 (screenshot, sfondo, tema, luce notturna, testo grande, finestre, tastiera, emoji, appunti, notifiche), pc 12 (installare e disinstallare, Gestione attività, blocca, password, utenti, modalità provvisoria, ripristino, versione, avvio, spegnimento programmato), files 9 (zip, rinomina, recupero, nascosti, estensioni, «apri con», backup, cestino), documents 7 (Word, PDF, Excel, dettatura), devices 6 (stampa, scanner, Bluetooth, chiavetta), screen 3 (registrare lo schermo, finestre affiancate, secondo schermo), audio_video 1 (condividere lo schermo in chiamata), updates 1, battery 1 (schermo e sospensione).

## Ancora nel nucleo, e dove andrebbe

| Funzione | Dove è oggi | Pacchetto previsto |
| --- | --- | --- |
| PC lento, chiudi un programma | `do_performance`, `do_close_program`, `act_close_program`, `job_health_watch` | **pc** |
| Screenshot, tema chiaro/scuro, apri app o cartella, mostra il desktop, batteria %, IP, info del PC | `pcdo` + `Assistant._do_<azione>` | **desktop** / **pc** / **battery** |

## Nel nucleo per scelta

Restano qui perché servono a tutto il resto:

- **Chat:** il pulsante `chat` (manda una frase a Mingo, lo usano «Fallo tu» e «Interrogami»), «Non ho capito» con gli esempi `HELP_EXAMPLES` (in `core/answer.py`).
- **Comandi di base:** annulla, «Intendi…?».
- **Motori:** il motore dei problemi (`do_fix_pc`) e quello delle azioni (`do_pc_do`).
- **Azioni rischiose,** con la loro conferma: spegni, riavvia, sospendi, blocca, svuota cestino.
- **Pulsanti generici:** apri impostazioni, copia testo, ultima risposta.
- **Download dei modelli** IA e voce.
- **Voce:** isola, ascolto e lettura ad alta voce; il motore della dettatura (`audio/dictation.py`), e quello della trascrizione (`audio/live.py`), perché il microfono è uno solo: lo guardano anche l'ascolto, l'isola e le lezioni. Il nucleo chiede a `study` (`do_quiz_answer`) se una frase è la risposta a un'interrogazione aperta.

## Cosa manca, in ordine di grandezza

1. Le azioni `pcdo` rimaste: vanno divise tra i pacchetti esistenti.

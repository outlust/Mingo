# Analisi dei problemi del codice

Data: 2026-11-18. Fatta da tre agenti in parallelo (nucleo, regole e strumenti, sicurezza/voce/cloud) e ricontrollata a mano sui punti più gravi.

**Cosa fa il progetto:** Mingo è un assistente locale per Windows che capisce l'italiano prima con regole e poi con un piccolo LLM, e agisce su file, PC, documenti e voce. Carico considerato: una persona su un PC, anche da 4 GB di RAM.

**Riscrivere tutto? No.** Nessun problema viene dalla struttura: sono tutti controlli mancanti o regole troppo larghe, correggibili con poche righe ciascuno. Una riscrittura butterebbe via le migliaia di frasi già tarate nei corpora e le misure fatte su hardware vero (VAD, soglie RAM, gestione di Word). L'unico intervento strutturale utile è dividere `assistant.py` (2651 righe) per argomento, vedi in fondo.

Legenda: ✔ = riprodotto a mano eseguendo il codice; gli altri vengono dalla lettura del codice.

## Da correggere subito

1. **Dal telefono si può farsi mandare qualunque file del PC** (`cloud/bridge.py:25-26, 139-156`)
   - **Cos'è:** il ponte Drive esegue comandi arrivati dall'altro dispositivo; `drive_upload` è tra quelli ammessi.
   - **Problema:** «mandami carta identità» carica su Drive il primo file trovato e manda il link, senza chiedere niente sul PC. Chi ruba l'account Google può prendere i file uno a uno.
   - **Correzione:** togliere `drive_upload` da `REMOTE_INTENTS`; sul PC appare una Novità con il pulsante «Manda».
   - **Se non lo facciamo:** un account Google rubato diventa un furto di file locali.

2. **Siti truffa con il marchio nel sottodominio risultano «sicuri»** ✔ (`tools/security.py:115-121`)
   - **Cos'è:** il controllo dei siti cerca marchi imitati (poste, intesa…).
   - **Problema:** guarda solo il nome principale. `poste-verifica.netlify.app` e `secure-poste.evil.com` danno punteggio 0, cioè verde.
   - **Correzione:** spezzare anche i sottodomini su `-` e `_` e fare gli stessi controlli; aggiungere l'alias `bancaintesa`.
   - **Se non lo facciamo:** i siti di phishing più comuni (hosting gratuiti) passano come sicuri.

3. **Il blocco ClickFix si aggira in tre modi** ✔ (`tools/clickfix.py:25, 29, 61`)
   - **Cos'è:** blocca i comandi pericolosi che una pagina web fa incollare all'utente.
   - **Problema:** non riconosce `powershell -ec <base64>`, gli indirizzi senza `http://` con domini come `.info` o `.su`, e i testi oltre 8000 caratteri.
   - **Correzione:** regex `-e[a-z]*\s+[A-Za-z0-9+/=]{20,}`, dominio generico `\b[a-z0-9-]+\.[a-z]{2,24}/`, controllare i primi 200.000 caratteri invece di rinunciare; aggiungere le tre stringhe a `tests/test_clickfix.py`.
   - **Se non lo facciamo:** la protezione principale contro le truffe fallisce proprio sulle varianti più usate.

4. **La dettatura scrive e cancella nella finestra sbagliata** (`dictation.py:129-138`)
   - **Cos'è:** la dettatura scrive nella finestra in primo piano; «cancella» manda dei backspace.
   - **Problema:** se l'utente clicca un'altra finestra mentre parla, il testo va lì e «cancella» elimina il suo testo.
   - **Correzione:** ricordare la finestra all'avvio; se cambia, fermare la dettatura con un messaggio.
   - **Se non lo facciamo:** si perde testo in documenti o mail aperti.

5. **Un messaggio dal telefono entra nella memoria come un fatto detto dall'utente** (`cloud/bridge.py:126-128`)
   - **Cos'è:** i messaggi `memory` del ponte vengono salvati in `Memoria.md`.
   - **Problema:** finiscono tra «Ecco cosa ricordo» senza conferma, anche su più righe («IBAN commercialista: …»).
   - **Correzione:** una riga sola, con «(dall'altro dispositivo)», oppure Novità con pulsante «Salva».
   - **Se non lo facciamo:** un attaccante può far «ricordare» un IBAN falso.

6. **«Annulla» fallito viene segnato come fatto** ✔ (`actions.py:96-122`)
   - **Cos'è:** il registro delle azioni rimette a posto i file spostati.
   - **Problema:** se un file è aperto in Word lo spostamento fallisce, ma l'azione è segnata «annullata» e il pulsante sparisce. Per la quarantena, dopo 30 giorni il file va nel Cestino.
   - **Correzione:** salvare solo le operazioni fallite e segnare `undone = 1` solo se non ne resta nessuna.
   - **Se non lo facciamo:** si viola la regola «tutto si annulla».

7. **Impostazioni e memoria si possono perdere a uno spegnimento** ✔ (`config.py:202-208`, `memory.py:49-55`)
   - **Cos'è:** `settings.json` e `Memoria.md` vengono riscritti per intero a ogni salvataggio.
   - **Problema:** se il PC si spegne a metà il file resta vuoto. Le impostazioni rovinate tornano ai valori iniziali senza avviso.
   - **Correzione:** scrivere su `.tmp` e poi `os.replace`; in `Memory._append` aprire in modalità `"a"`; scrivere nel log se le impostazioni non si leggono.
   - **Se non lo facciamo:** l'utente perde città, profilo, cartelle e tutta la memoria.

8. **Un riordino interrotto non si può annullare** (`actions.py:126-155`, `tools/files.py:405-419`)
   - **Cos'è:** gli spostamenti di un riordino vengono registrati tutti alla fine.
   - **Problema:** se Mingo viene chiuso o il PC si spegne a metà di 800 file, quelli già spostati non hanno traccia.
   - **Correzione:** creare la riga all'inizio e aggiornarla ogni 50 spostamenti.
   - **Se non lo facciamo:** file spostati senza sapere dove.

9. **File grandi segnati come doppioni senza confrontarli tutti** (`tools/files.py:294-301`)
   - **Cos'è:** la ricerca dei doppioni confronta un'impronta dei file.
   - **Problema:** sopra 256 MB confronta solo pezzi campione. Due backup diversi della stessa dimensione risultano uguali; uno va in quarantena e poi nel Cestino.
   - **Correzione:** per quei gruppi non preselezionare niente da mettere da parte.
   - **Se non lo facciamo:** si può perdere un backup.

10. **Se l'IA si ferma durante un'interrogazione, la chat si blocca** ✔ (`assistant.py:501-502`)
    - **Cos'è:** durante il quiz ogni frase è una risposta, valutata dall'IA.
    - **Problema:** quella chiamata è fuori dal `try`; se llama-server si chiude (succede su 4 GB) ogni messaggio dà errore finché l'utente non scrive «basta».
    - **Correzione:** spostare il ramo del quiz dentro il `try` esistente.
    - **Se non lo facciamo:** Mingo sembra rotto.

11. **La correzione live in Word può scrivere nel punto sbagliato** (`office.py:165-170, 386-391, 510-514`)
    - **Cos'è:** Mingo corregge il documento mentre l'utente scrive.
    - **Problema:** controlla il testo, poi scrive più tardi; se nel frattempo l'utente digita, le posizioni sono sbagliate («la casa» → «lla cas»).
    - **Correzione:** prima di ogni modifica ricontrollare che il pezzo di testo sia ancora quello atteso, altrimenti saltare.
    - **Se non lo facciamo:** errori inseriti nel documento dell'utente.

12. **La correzione live dei file sovrascrive quello che non è ancora salvato** (`textdocs.py:24-30, 135-188`)
    - **Cos'è:** corregge i file .md/.txt aperti in un editor.
    - **Problema:** con Notepad++ o VS Code (che salvano solo con Ctrl+S) Mingo riscrive il file; l'editor chiede di ricaricare e il testo non salvato si perde.
    - **Correzione:** attivarla solo per gli editor che salvano da soli (Obsidian, Typora).
    - **Se non lo facciamo:** l'utente perde quello che ha scritto.

## Da correggere presto

13. **«Ripara il PC» scatta su frasi che non sono problemi** ✔ (`tools/fixit.py:47-116`, `router.py:337`)
    - **Cos'è:** le regole di fixit girano prima di quasi tutte le altre.
    - **Problema:** parole troppo generiche. «mi manca la pagina 3 del pdf» → problema internet; «quanto costano le cuffie bluetooth» → problema bluetooth; «mi serve un microfono nuovo» → microfono rotto.
    - **Correzione:** per mic, webcam e bluetooth chiedere anche un sintomo; togliere pagina/sito/google/youtube/euro/lettere; aggiungere queste frasi ai negativi di `packaging/fixit_corpus.py`.
    - **Se non lo facciamo:** risposte senza senso alle domande normali.

14. **Altre regole che capiscono male** ✔ (`router.py`)
    - **Cos'è:** regex del router.
    - **Problema:** «dove posso comprare una stampante» → cerca il file «posso comprare…»; «chiudi excel che si è bloccato» → cerca il programma «excel che si è bloccato»; «come funziona excel» → aiuto di Mingo invece della guida; «converti 30 mm in pollici» → non capita (`heard` toglie «mm»); «scatta una foto» → PC lento; «filetto» → cerca file; dopo un elenco, «apri la bolletta del 3 marzo» → apre il 3° file.
    - **Correzione:** una regex per caso (dettagli nel rapporto degli agenti: `dov['’ ]` obbligatorio, taglio su «che/perché», `m{3,}`, `\bfile\b`…) più queste frasi nei corpora.
    - **Se non lo facciamo:** l'utente vede Mingo sbagliare su frasi semplici.

15. **Ctrl+Alt+C perde gli appunti se l'IA dà errore** (`assistant.py:1955-1988`)
    - **Cos'è:** corregge il testo selezionato passando dagli appunti.
    - **Problema:** solo un tipo di errore è gestito; con timeout o rete giù gli appunti dell'utente non tornano e nessun messaggio appare.
    - **Correzione:** `try/finally` che rimette sempre gli appunti.
    - **Se non lo facciamo:** l'utente perde quello che aveva copiato.

16. **Su 4 GB voce e IA restano accese insieme** (`assistant.py:2021-2029`, `llm.py:29-37`)
    - **Cos'è:** i motori si spengono da soli dopo un po'.
    - **Problema:** dopo una domanda a voce Whisper resta acceso 120 s mentre parte l'LLM da 2,4 GB: il PC usa il disco come RAM. Non c'è un modello più piccolo dell'1.7B.
    - **Correzione:** sul profilo leggero spegnere Whisper subito dopo l'ascolto; vedi [pc-4gb.md](pc-4gb.md).
    - **Se non lo facciamo:** su 4 GB il PC si blocca.

17. **Chat e isola si rubano lo stato** (`assistant.py:680, 696, 2027-2031`)
    - **Cos'è:** `voice_mode` e `last_files` sono campi condivisi.
    - **Problema:** una domanda a voce dall'isola mentre si scrive in chat fa aprire Esplora file da solo; «apri il secondo» apre un file dell'altro elenco.
    - **Correzione:** passare `voice` come parametro invece che come campo.
    - **Se non lo facciamo:** comportamenti strani difficili da riprodurre.

18. **«Scarica il cervello» anche quando il problema è un altro** (`assistant.py:1860, 1868, 1915, 1951, 2096`)
    - **Cos'è:** il messaggio quando l'IA non è pronta.
    - **Problema:** se il modello c'è ma l'antivirus ha tolto `llama-server.exe`, il pulsante di download non fa niente. Lo stesso controllo è scritto 10 volte.
    - **Correzione:** un solo aiuto `_llm_needed()` che usa lo stato vero, al posto delle 10 copie.
    - **Se non lo facciamo:** l'utente resta bloccato senza capire perché.

19. **Le parole delle cartelle sono in 4 copie diverse** (`router.py:14`, `tools/compose.py:69`, `tools/finder.py:69`, `tools/pcdo.py:42`)
    - **Cos'è:** l'elenco «desktop, documenti, musica…».
    - **Problema:** le copie non coincidono: «crea un file nella cartella musica» lo crea sul Desktop.
    - **Correzione:** tenere `router.FOLDER_WORDS` e importarlo negli altri tre.
    - **Se non lo facciamo:** ogni correzione va fatta quattro volte.

20. **La build scarica i motori «ultima versione» senza controllare l'impronta** (`packaging/build.ps1:18-65`, `speech.py:318-344`)
    - **Cos'è:** llama.cpp, whisper.cpp e Piper vengono scaricati durante la build.
    - **Problema:** nessuna versione fissa e nessun SHA-256: ogni build può contenere un eseguibile diverso mai provato. Anche la voce Piper non ha impronta.
    - **Correzione:** fissare la versione e controllare l'hash con `Get-FileHash`; aggiungere `sha256` a `PIPER_VOICE`.
    - **Se non lo facciamo:** una release rotta o manomessa arriva agli utenti.

Lasciati fuori circa 20 problemi più piccoli: ponte Drive che perde un messaggio se la rete cade, due note nello stesso minuto che si sovrascrivono, pulizia del ponte che non cancella mai, trascrizione dell'audio del PC che può non fermarsi, proposte di correzione tenute in RAM senza limite, modello voce che non cambia dopo un cambio profilo, riordino per argomento con parole troppo generiche («ricetta» → Salute).

## Struttura

- **`assistant.py` (2651 righe)** fa una decina di lavori diversi. Si può dividere per argomento senza cambiare comportamento, perché i comandi vengono già chiamati per nome (`do_<intent>`, `act_<nome>`): file, memoria, protezione, riparazione PC, azioni sul PC, quotidiano, lezioni, documenti, voce/isola, cloud, motori. Va fatto solo dopo le correzioni sopra e con i test verdi.
- **`fixit.py`** non va ristrutturato: aggiungere un problema con sole istruzioni è già una riga in `pcguide.GUIDES`; quelli con controllo automatico richiedono codice comunque.
- **Test mancanti** sui punti a rischio: Annulla con file bloccato, quiz con IA spenta, impostazioni rovinate, `route_followup`, comandi remoti del ponte, le stringhe ClickFix sopra. I corpora hanno pochi esempi di frasi da **non** capire (32 in fixit).

**Verdetto:** il progetto sta in piedi; prima i punti 1-3 (sicurezza) e 6-8 (perdita di dati), poi gli altri.

**Non controllato:** test non eseguiti (pytest e spylls non installati su questo PC), problemi di thread e audio solo letti e non riprodotti, nessuna misura di RAM reale.

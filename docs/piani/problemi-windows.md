# I 1002 problemi di Windows: Mingo sistemista (2026-12-10)

L'utente ha dato la lista `Mingo_problemi_Windows.md` (sul desktop): **1002 problemi e richieste** che una famiglia fa su un PC Windows 10/11, in 42 categorie, ognuno con l'azione che Mingo deve saper proporre o fare. 345 sono facili [F], 441 medi [M] e 216 difficili [A]; 128 sono segnati come rischiosi [!]. La copia che Mingo legge è `mingo/data/problemi_windows.md`.

## Le decisioni dell'utente

- **Comandi da amministratore senza una domanda di Mingo.** La domanda è quella di Windows (il Controllo dell'account utente). Alla domanda «Ask, then do it / Only explain / Do it without asking» l'utente ha scelto la terza.
- **Le voci [!] restano con conferma**, come dice la legenda della lista: Mingo spiega cosa cambia e fa con un pulsante. Oggi sono «rimetti a nuovo la rete» e «rimetti a nuovo Windows Update».
- L'utente non ha scelto da dove partire. Prima è venuta la conoscenza di tutte le voci, poi le azioni vere, cominciando da quelle che un sistemista fa più spesso.

## Mingo conosce tutte le 1002 voci (`mingo/understanding/windows_kb.py`)

Quando nessuna azione di Mingo fa quello che è chiesto e l'IA risponde a parole, `do_chat` le passa le voci della lista più vicine alla richiesta come nota. Le voci portano la procedura vera: i menu di Windows 11 in italiano, i tasti, i comandi. Per una voce [!] la nota dice all'IA di chiedere conferma e consigliare un backup o un esperto. Se Mingo sa fare da sé la voce trovata (`DOES`, 35 voci), sotto la risposta compare un pulsante «Fallo tu: …» o «Controlla tu: …», che passa da `act_guess` e quindi impara la frase.

La ricerca va per parole e non usa l'IA: circa 2 ms a domanda.
- **Peso delle parole.** Ogni parola conta per quanto è rara nella lista. Pesa di più se è nel problema come lo dice la persona (×2), meno nella risposta (×0,8) e ancora meno nella categoria (×0,6).
- **Forme delle parole.** Contano come una sola parola:
  - i verbi coniugati: «formattarla», «formattato» e «formattare»;
  - i nomi presi dai verbi: «aggiornamento» e «aggiornare», «installazione» e «installare»;
  - i superlativi: «lentissimo» e «lento»;
  - le due grafie di «Wi-Fi» e «wifi».
- **Sinonimi.** Una tabella (`SAME`) di 28 righe raccoglie le parole di casa, letta nei due sensi: foto/immagine, capovolto/girato, addormentarsi/sospensione. Le righe non vengono dalle frasi di prova.
- **Lunghezza.** Fra due problemi trovati con le stesse parole vince quello descritto con meno parole.
- **Soglia.** La nota c'è solo se il primo problema ha almeno 15 punti e almeno 2 parole in comune con la richiesta. Gli altri problemi entrano se arrivano ad almeno il 60% del primo. Così per «devo formattarla» passano sia «Formattare una chiavetta» sia «Il PC chiede di formattare il disco → NON formattare».

### Misure

Ogni gruppo di frasi è stato scritto prima della modifica che misura, ed è stato misurato una volta sola. I file sono nella cartella temporanea della sessione, `scratchpad/kb/`.

| Gruppo | Versione misurata | Primo giusto | Fra i primi 3 |
|---|---|---|---|
| `domande.txt`, 60 frasi | la prima | 48/60 | 51/60 |
| `domande2.txt`, 40 frasi nuove | con le forme dei verbi | 25/40 | 28/40 |
| `domande3.txt`, 39 frasi nuove | con Wi-Fi, sinonimi e lunghezza | **30/39** | **33/39** |

- **Una voce mancata da me.** In `domande3.txt` una delle 9 frasi sbagliate sarebbe giusta: per «si è rovesciato il caffè sulla tastiera» la lista ha proprio la voce 965 («Ho rovesciato acqua o caffè sulla tastiera»), che io non avevo trovato quando ho cercato i numeri. Contandola si arriva a 31/39.
- **Frasi già viste.** Sui due primi gruppi, già usati per correggere, l'ultima versione fa 82/100 al primo posto e 91/100 fra i primi 3. Non è una misura pulita.
- **Domande che non riguardano il PC.** Su 21 domande di cultura, ricette e messaggi, una sola riceve la nota: «scrivimi due righe per disdire l'abbonamento della palestra» va su «Disdire o rinnovare l'abbonamento».

**Dove sbaglia ancora** (`domande3.txt`):
- **Parole diverse dalla lista:**
  - «stampa tutto a righe»: la lista dice «sbiadita»;
  - «cambio il nome al computer»: la lista dice «Rinominare»;
  - «l'account amministratore che non conosco»: la lista dice «sconosciuto», ed esce al terzo posto.
- **Conta il senso, non le parole:**
  - «la tastiera scrive numeri invece delle lettere»: la risposta è Bloc Num;
  - «l'audio va e viene»: la lista dice «a scatti».
- **Altri casi:**
  - «unire due pdf» trova prima «Unire due celle», poi «Unire più PDF»;
  - in «il disco D non si vede più», «compare» si riduce come un verbo in -are.

## Mingo lo fa davvero

| Azione | Voci della lista | Pacchetto | Amministratore | Come |
|---|---|---|---|---|
| `repair_system` («ripara i file di sistema») | 73, 855 (e il pulsante sotto le schermate blu) | pc | sì | DISM `Repair-WindowsImage -RestoreHealth` poi `sfc /scannow`, a parte: 10-30 minuti, la risposta arriva dopo. La frase finale di SFC è riportata com'è, nella lingua di Windows |
| `restore_point` | 1002 | pc | sì | accende la Protezione sistema su C: se è spenta, poi `Checkpoint-Computer`. Se ce n'è uno di meno di un giorno lo dice (Windows ne fa uno al giorno) |
| `memory_test` | 71 | pc | Windows lo chiede da sé | apre `mdsched.exe`: riavviare ora o al prossimo avvio lo sceglie la persona |
| `disk_health` («in che stato è il disco», «ho un ssd?») | 59, 70 | pc | no | `Get-PhysicalDisk`: SSD o meccanico, sano o no. Se un disco è in difficoltà dice di fare subito una copia |
| `crash_report`, problema `sudden_restart` («il pc si spegne da solo»), `blue_screen` del pacchetto screen | 13, 25, 26, 27, 78, 864 | pc (+ screen) | no | il registro di sistema degli ultimi 30 giorni: eventi 41, 1001 e 1074. Tipi: schermata blu con il codice spiegato (contata una volta), corrente, tasto tenuto premuto, spegnimento in sospensione, Windows Update, un programma. I pulsanti dipendono dal codice: riparare i file, test della memoria, salute del disco |
| `hibernation_off` / `hibernation_on` | 38, 100 | pc | sì | `powercfg /hibernate off/on` e quanto spazio ha liberato |
| `update_apps` («aggiorna tutti i programmi») | 481 | pc | lo chiedono i programmi | `winget upgrade --all --silent`, a parte. Elenca quali si sono aggiornati e quali no |
| `store_reset` | 504 | pc | no | `wsreset.exe` |
| `battery_health` | 784 | battery | no | `powercfg /batteryreport /xml`: quanta carica tiene rispetto a nuova e i cicli. Lo usa anche `fix_battery` |
| `network_reset` **[!]** | 300, 317 | internet | sì | pulsante, poi `netsh winsock reset`, `netsh int ip reset`, `ipconfig /flushdns`, «Riavvia adesso» |
| `update_reset` **[!]** | 482 | updates | sì | pulsante, poi ferma i servizi e rinomina `SoftwareDistribution` e `catroot2`, che restano come copia, e li fa ripartire. C'è anche il pulsante sotto «gli aggiornamenti sono bloccati» |
| servizio di stampa | 358, 359 | devices | sì | se è fermo lo fa ripartire; se la coda non si svuota, riavvia il servizio e cancella le stampe in sospeso |

- **I due attrezzi** sono in `mingo/tools/fixit.py`:
  - `elevated(script)` lancia PowerShell con `Start-Process -Verb RunAs`. Lo script viaggia codificato sulla riga di comando (`-EncodedCommand`) e mai in un file, che un altro programma potrebbe cambiare prima che giri come amministratore. Il risultato torna come JSON in un file temporaneo, che poi viene cancellato. Se la persona dice no a Windows, restituisce `None`.
  - `later(core, titolo, lavoro)` fa girare un lavoro lungo in un thread. La risposta arriva come evento `job_done`, mostrato in chat da `ui/app.js`, e come notifica. Lo stesso lavoro non parte due volte.
- **Regole.** Gli ordini sono `ACTIONS` dei pacchetti, nell'ordine unico `pcdo.ORDER`. Le descrizioni per l'IA che sceglie e per i pulsanti sono in `catalog.SAID`, perché il modello piccolo non conosce queste etichette.

### Cambiato apposta altrove

- **`tests/data/router_snapshot.json`.** Tre risposte cambiano, e prima erano `None`: «il computer si spegne da solo», «il pc si riavvia da solo» e «Il computer si spegne spegne da solo.» ora vanno a `fix_pc:sudden_restart`. Nessun'altra delle 2057 frasi cambia.
- **`tests/data/heard_snapshot.json`.** Le parole passano da 2328 a 2425: quelle nuove delle regole.
- **«è uscita la schermata blu» faceva uno screenshot**, per la parola «schermata». Adesso, se «schermata» è seguita da blu, nera, bianca, di errore o di blocco, non è una foto dello schermo. Tre test usavano proprio quell'errore come esempio di regole e modello piccolo in disaccordo: ora l'esempio è «non riesco a leggere, è tutto minuscolo», dove le regole capiscono la risoluzione e il modello il testo piccolo.

## Cosa resta

- **Prova sul PC vero.** Le azioni da amministratore non sono ancora state provate sul PC vero, con la domanda di Windows. Sono state provate solo la ricerca, la lettura degli eventi, dei dischi e della batteria (in sola lettura) e il viaggio dello script senza permessi. La prima prova consigliata è «crea un punto di ripristino», che non toglie niente.
- **Le altre voci.** Delle 1002 voci, 35 portano a un'azione. Le altre sono conoscenza: l'IA spiega la procedura della lista.
- **Il modello piccolo.** Non è stato riaddestrato. Le azioni nuove arrivano dalle regole, dal pulsante «Fallo tu» o da ciò che Mingo impara quando lo si preme.
- **Prossime azioni candidate:**
  - svuotare la cache DNS a comando (301);
  - pulizia di WinSxS con DISM (102);
  - riparare Office (510, 625, 921);
  - scansione offline di Defender (748; riavvia il PC);
  - `powercfg /lastwake` per «si accende da solo di notte» (8, 15);
  - impronta di un file (442);
  - log di Windows Update (487).

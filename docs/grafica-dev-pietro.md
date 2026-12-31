# Grafica di Mingo — dev/pietro

Base: `cc099c3`, versione Windows originale dopo il revert del precedente redesign Mac.

## Interfaccia

La barra mantiene le dimensioni originali (140 × 30, 470 × 30 quando mostra un messaggio), i pulsanti e le aree di interazione. La chat mantiene la larghezza di 640 px e il ridimensionamento già gestito dalla shell. Cambiano superfici, spaziature, colori, personaggio e schermata di benvenuto.

In **Impostazioni → Personalizza Mingo** sono disponibili:

- nome dell’utente, usato nel saluto iniziale;
- nome visualizzato dell’assistente (i comandi vocali restano gli stessi);
- sei palette: rosa, viola, blu, verde, ambra, corallo;
- tema scuro o chiaro;
- tre dimensioni del personaggio, senza ingrandire la barra;
- la voce con cui parla (`VOICES` in `mingo/audio/speech.py`), con «Ascolta» per sentirla; non compare dove la voce naturale non può funzionare;
- animazioni leggere attivabili. La UI web rispetta anche la preferenza di movimento ridotto del sistema.

Le preferenze si salvano nel consueto `settings.json`. La nuova API `/api/appearance` usa la medesima autenticazione delle API esistenti. Non introduce account, servizi esterni o dipendenze.

Le skin seguono gli identificatori delle azioni riconosciute dal router esistente, non una seconda interpretazione del testo. Rimangono visibili durante tutta l’attività e per **20 secondi dopo la sua conclusione**, poi torna la mascotte originale. Le azioni rispondono subito: questa permanenza riguarda solo la presentazione. Una nuova attività riconosciuta cambia direttamente travestimento, senza accodare quelli precedenti. Le azioni senza una skin corrispondente non prolungano il travestimento precedente. La skin `backup_dati` illustra memoria e recupero già esistenti: non aggiunge una funzione di backup. La palette ruota i colori dell’intero personaggio, accessori inclusi, allo stesso modo nella UI web e nella barra nativa Windows.

Il cambio dura 0,8 secondi: il personaggio precedente sfuma per 0,2 secondi e quello nuovo compare nei successivi 0,6. La chat aggiunge un lieve respiro di 4,8 secondi mentre il costume è visibile. La barra nativa resta aperta mentre mostra il travestimento, rispettando comunque la precedenza della chat e delle applicazioni a schermo intero. Terminato il ritorno al personaggio classico riprende la consueta scomparsa automatica. Disattivando le animazioni il cambio è immediato; nella UI web vale anche la preferenza di movimento ridotto del sistema.

`mingo/desktop/appearance.py` osserva le attività senza cambiarne argomenti, risultati, conferme o gestione degli errori. `visual_view()` aggiunge i dati grafici; `island_view()` conserva il contratto originale. Il renderer Windows usa gli stessi asset trasparenti della UI e mantiene invariati trascinamento, clic e comportamento delle finestre.

## Anteprima sul Mac

Anteprima offline, apribile con doppio clic e senza dipendenze aggiuntive:

```sh
.venv/bin/python packaging/build_ui_preview.py
open ui-preview/index.html
```

Usa HTML, CSS e JavaScript reali; il trasporto API è simulato e chiaramente dichiarato. Il selettore delle skin permette di ispezionare tutte le attività. Le preferenze di questa anteprima si salvano separatamente nel browser. Non è una prova delle integrazioni Windows.

Per usare le vere API con dati temporanei isolati, senza modelli o lavori automatici:

```sh
.venv/bin/python packaging/preview_ui.py
```

Aprire gli indirizzi Chat, Menu e Isola stampati dal comando. I dati temporanei vengono eliminati alla chiusura; le funzioni specifiche di Windows richiedono Windows. In questa sessione la sandbox impedisce l’apertura di porte locali e l’avvio del browser, perciò l’anteprima deve essere avviata dal terminale dell’utente.

## Asset

Le dieci immagini originali nella cartella sorella `skin mingo` restano intatte. Gli scontorni sono stati ottenuti con lo strumento integrato **imagegen**, una chiamata per immagine, con `transparent_background=true`, quindi ridimensionati a 384 × 384 ed esportati in WebP con alpha. I dieci asset finali in `mingo/ui/skins` pesano complessivamente circa 352 KiB e sono inclusi automaticamente dal packaging esistente dell’intera cartella UI.

Prompt comune (con la descrizione specifica del detective nella prima immagine):

> Use case: background-extraction. The supplied image is the edit target. Remove ONLY the pale background and floor shadow, including gaps between tentacles and accessories. Output a truly transparent RGBA cutout. Preserve the exact pink 3D Mingo mascot, every accessory, pose, proportions, texture and colours unchanged. Keep the entire figure and accessories with modest transparent padding. Small desktop UI sprite, no new elements, no text, no backdrop or painted checkerboard.

## Verifica

- Test su preferenze persistenti, validazione, autenticazione HTTP, sincronizzazione dei dati dell’isola, attività annidate e ripristino dopo errori.
- Tutti gli asset hanno alpha reale; rendering della barra nativa verificato con temi, palette, dimensioni e scale DPI differenti.
- Il test dell’area cliccabile «Leggi tutto» usa le misure effettive del font per funzionare anche sul Mac.
- Suite locale: 647 test superati, uno saltato; otto test che richiedono socket/processi esclusi e otto test del server HTTP non eseguibili per i permessi della sandbox. Il nuovo endpoint HTTP è anche verificato usando il vero handler con stream in memoria, senza aprire porte.
- Controllo sintattico JavaScript e `git diff --check`.
- Cambi di costume: test con orologio controllato per azioni rapide, lunghe e successive; fotogrammi della barra nativa, interruzione delle transizioni e precedenza della chat/fullscreen. `node --test tests/appearance_ui.test.cjs` controlla il codice JS reale con caricamenti e animazioni controllati (immagini lente, polling, ritorno al classico e movimento ridotto); viene eseguito anche in CI.

Da verificare su Windows prima del merge: avvio completo, WebView2, posizione chat/isola, menu ai diversi DPI, voce, attività lunghe e cambiamento delle skin durante le azioni reali. In questa sessione non è stato possibile eseguire QA nel browser. Lo sviluppo grafico è sul branch `dev/pietro`; il merge in `main` richiede il collaudo Windows.

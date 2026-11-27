# Alone rosa del monitor — UI e integrazione Windows

L'alone è collegato alla chat dell'app Windows tramite un renderer nativo. La prima build 40aa8c9 includeva soltanto la UI web: questo collegamento risolve l'assenza del bordo nell'EXE. Nessuna modifica al motore o ai personaggi.

## Comportamento concordato

- Alone rosa sfumato sui quattro bordi del **solo monitor della chat**. Nessuna velatura al centro.
- Visibile per tutto il tempo in cui il widget chat è aperto; spento quando resta soltanto la Dynamic Island. Non dipende dalla durata di una risposta o dal microfono.
- Movimento lento e continuo, discreto: ciclo nativo di 18 secondi (18/23 secondi nella simulazione CSS), solo nella famiglia del rosa. Apertura 560 ms, uscita 360 ms.
- Animazioni disabilitate nelle preferenze o movimento ridotto di sistema: alone statico e nessuna transizione.
- Geometria responsiva per monitor orizzontali, ultrawide e verticali. Gli angoli sono squadrati per default: il raggio opzionale è fornito dall'host, non dedotto dalla forma fisica del pannello.

## File e anteprima

- `mingo/desktop/screen_glow.py`: renderer Windows, gestione stato e collegamento alla chat.
- `mingo/ui/screen-glow.html`, `.css`, `.js`: superficie web di riferimento, inizialmente spenta.
- `mingo/ui/screen-glow-preview.html`, `.css`, `.js`: simulazione interattiva con chat/isola, cinque formati, sfondo chiaro e movimento ridotto. Aprire l'HTML direttamente nel browser, anche offline, oppure `/ui/screen-glow-preview.html` sul server Mingo. La chat mostrata è illustrativa; non invia comandi.
- `tests/screen_glow_ui.test.cjs`: ciclo di vita, preferenze, messaggi della sola anteprima, aggiornamenti rapidi e distruzione.

Il packaging include già tutta `mingo/ui/`. Nessuna libreria, font esterno, immagine nuova o connessione di rete aggiunta. L'anteprima gira su Mac; non verifica il comportamento delle finestre Windows.

## Collegamento Windows implementato

`mingo/app.py` collega `mingo/desktop/screen_glow.py` dopo la creazione dell'isola e ne distrugge le finestre all'uscita. Il listener di visibilità della chat viene composto con quello dell'isola, senza sostituirne il comportamento. L'alone parte spento e si attiva all'apertura effettiva della chat; non occorre aprire l'anteprima o attivare una nuova impostazione.

Il renderer crea quattro finestre native sottili, con alpha per pixel, `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST`. Non viene creata alcuna finestra sul centro dello schermo. Il passaggio dei clic è gestito a livello Win32, anche sui pixel rosa: [documentazione Microsoft sulle layered windows](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features#layered-windows).

Il monitor viene scelto dall'HWND della chat con `MonitorFromWindow`, usando il rettangolo completo `rcMonitor` e conservando le coordinate negative. La selezione di Windows segue l'area maggiore occupata dalla finestra: [MonitorFromWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-monitorfromwindow). Il thread usa coordinate fisiche e DPI per monitor; le strisce vengono ricollocate quando cambiano monitor, risoluzione o scala. Chat minimizzata, nascosta o su un altro desktop virtuale: alone nascosto; nessun disegno continuo mentre non è visibile.

Le immagini dei gradienti e i bitmap nativi sono riutilizzati. Il movimento è una variazione dolce di luminosità che passa da un lato all'altro in 18 secondi. Durante il movimento si aggiorna soltanto l'alpha globale dei bitmap, saltando i valori uguali: nessuna ricostruzione dei pixel a ogni fotogramma, nessun WebView aggiuntivo. Il timer viene arrestato dopo la chiusura. Con luce statica rimane solo un controllo di geometria/visibilità ogni 500 ms, senza ridisegno. La preferenza Mingo `appearance.animations` e [SPI_GETCLIENTAREAANIMATION](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-systemparametersinfow) disattivano il movimento e le dissolvenze.

I file `screen-glow.html/css/js` restano una superficie web di riferimento e alimentano l'anteprima. Il loro controller `MingoScreenGlow.setState({widgetOpen, enabled, animations, cornerRadius})` è indipendente dal renderer nativo: non viene caricato in una WebView di produzione. Il raggio degli angoli è un parametro dell'anteprima; il renderer Windows segue il rettangolo del monitor, senza tentare di dedurre cornici o curvature fisiche.

## Verifiche

Eseguire `node --test tests/*_ui.test.cjs` e la suite Python. Il workflow include entrambi i file di test della UI e `tests/test_screen_glow.py` nella suite Python. Dopo l’avvio del vero EXE, `packaging/screen_glow_check.py` controlla quattro bordi visibili, stili che lasciano passare i clic, assenza di focus rubato, differenza nei pixel catturati, riapertura rapida e spegnimento al ritorno all’isola. Il controllo gira fuori dai mock Windows di pytest e blocca la release se fallisce.

Provare 16:9, 16:10, 21:9, 32:9, verticale e 4K; DPI 100/125/150/200%; due monitor con scale diverse e uno a coordinate negative. Aprire/chiudere rapidamente, cambiare monitor a chat aperta, scollegarlo, minimizzare, uscire dall'app e tornare all'isola. Verificare clic/scroll/trascinamento su tutti i bordi, tastiera/focus e taskbar. Con animazioni disabilitate o movimento ridotto: luce statica, nessuna pulsazione. Con chat chiusa: nessun alone, timer o rendering continuo dell'overlay.

# Alone rosa del monitor — UI e integrazione Windows

La UI è pronta come superficie indipendente; **l'effetto sul desktop richiede ancora il collegamento nativo di Marco**. Non è inserita nella finestra chat: quella finestra copre solo una parte dello schermo. Nessuna modifica al motore o ai personaggi.

## Comportamento concordato

- Alone rosa sfumato sui quattro bordi del **solo monitor della chat**. Nessuna velatura al centro.
- Visibile per tutto il tempo in cui il widget chat è aperto; spento quando resta soltanto la Dynamic Island. Non dipende dalla durata di una risposta o dal microfono.
- Movimento lento e continuo, discreto: due cicli di 18 e 23 secondi, solo nella famiglia del rosa. Apertura 560 ms, uscita 360 ms.
- Animazioni disabilitate nelle preferenze o movimento ridotto di sistema: alone statico e nessuna transizione. `enabled: false` spegne anche la luce statica.
- Geometria responsiva per monitor orizzontali, ultrawide e verticali. Gli angoli sono squadrati per default: il raggio opzionale è fornito dall'host, non dedotto dalla forma fisica del pannello.

## File e anteprima

- `mingo/ui/screen-glow.html`, `.css`, `.js`: superficie trasparente di produzione, inizialmente spenta.
- `mingo/ui/screen-glow-preview.html`, `.css`, `.js`: simulazione interattiva con chat/isola, cinque formati, sfondo chiaro e movimento ridotto. Aprire l'HTML direttamente nel browser, anche offline, oppure `/ui/screen-glow-preview.html` sul server Mingo. La chat mostrata è illustrativa; non invia comandi.
- `tests/screen_glow_ui.test.cjs`: ciclo di vita, preferenze, messaggi della sola anteprima, aggiornamenti rapidi e distruzione.

Il packaging include già tutta `mingo/ui/`. Nessuna libreria, font esterno, immagine nuova o connessione di rete aggiunta. L'anteprima gira su Mac; non verifica il comportamento delle finestre Windows.

## Contratto per l'host

Caricare `/ui/screen-glow.html` in una superficie nativa indipendente, trasparente e senza focus. Dopo il caricamento del documento chiamare via bridge/evaluate-js:

```js
window.MingoScreenGlow.setState({
  widgetOpen: true,   // visibilità effettiva della chat
  enabled: true,     // false = spegnimento completo/fallback dell'host
  animations: true,  // usare la preferenza appearance.animations esistente
  cornerRadius: 0    // CSS px, opzionale, intervallo 0–80
});

// Ritorno all'isola / chat nascosta
window.MingoScreenGlow.setState({ widgetOpen: false });

// Uscita definitiva; ricaricare il documento per creare un nuovo controller
window.MingoScreenGlow.destroy();
```

Gli aggiornamenti sono parziali; i campi sconosciuti e i valori di tipo errato sono ignorati. `getState()` restituisce una copia con `visible`, `motion` (preferenza effettiva) e `destroyed`. Le animazioni CSS girano solo con `visible` e movimento consentito. Non ci sono polling, timer o loop JS.

La modalità `?preview=1` abilita esclusivamente lo scambio di messaggi con il frame genitore dell'anteprima. **Non usarla in produzione** e non usare il protocollo dell'anteprima come API nativa.

## Collegamento proposto a Marco

1. In `mingo/desktop/shell.py`, `Panel._open()` / `_hide()` notificano già `on_visible`. La barra nativa e l'isola web usano quella callback: comporre i listener, senza sovrascrivere quello dell'isola. Inizializzare l'alone spento e sincronizzare lo stato corrente anche se il documento finisce di caricarsi dopo l'apertura/chiusura della chat.
2. Selezionare il monitor dall'HWND della chat con `MonitorFromWindow(..., MONITOR_DEFAULTTONEAREST)`: Windows sceglie quello con la maggiore area di intersezione. Coprire `GetMonitorInfo(...).rcMonitor`, incluso il bordo sotto la taskbar, conservando coordinate negative. Non usare `rcWork`, che descrive l'area di lavoro. Vedi [MonitorFromWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-monitorfromwindow) e [MONITORINFO](https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-monitorinfo).
3. Gestire spostamenti della chat, connessione/rimozione monitor, rotazione, risoluzione e DPI. Quando cambia monitor, spegnere/nascondere la vecchia superficie, riposizionare e sincronizzare la nuova: non lasciare due aloni. Separare coordinate native e CSS px; aggiornare la geometria con la DPI awareness del processo. [WM_DPICHANGED](https://learn.microsoft.com/en-us/windows/win32/hidpi/wm-dpichanged) segnala anche il passaggio tra monitor con DPI diversi.
4. La superficie deve avere alpha reale, essere decorativa, non attivabile, esclusa da taskbar/Alt-Tab e lasciare passare **tutti** gli input anche sui pixel rosa. `pointer-events: none` vale solo per il DOM. Per un renderer Win32 layered, Microsoft documenta `WS_EX_TRANSPARENT` per il passaggio dei clic alle finestre sottostanti; verificare il percorso di compositing effettivo se si usa WebView2, senza presumere che un flag basti per ogni host. Riferimenti: [layered windows e hit testing](https://learn.microsoft.com/en-us/windows/win32/winmsg/window-features#layered-windows), [stili estesi](https://learn.microsoft.com/en-us/windows/win32/winmsg/extended-window-styles).
5. Alla chiusura inviare `widgetOpen: false`. L'host può aspettare al massimo 360 ms per l'uscita prima di nascondere la finestra, cancellando quell'attesa se arriva una riapertura. Con movimento ridotto, errore, minimizzazione o uscita dell'app nascondere subito. Non ritardare mai la chiusura della chat. Chiudere l'overlay all'uscita dell'app e sospenderlo se la chat non è effettivamente visibile sul desktop corrente.
6. Conservare i comportamenti esistenti dell'isola e delle app a schermo intero. Se il renderer disponibile non supporta trasparenza e input passante, tenere l'effetto disabilitato anziché mostrare una finestra opaca o intercettare clic.

Le CSS animano esclusivamente trasformazioni/opacità di strisce sottili e usano gradienti statici; non ci sono blur animati o canvas. Questo limita il lavoro grafico, ma consumo GPU, RAM del WebView e gestione DPI vanno misurati sul renderer Windows reale, soprattutto su 4K. L'HTML è anche una specifica visiva se Marco preferisce un renderer nativo senza WebView aggiuntiva.

## Verifica prima dell'attivazione Windows

Eseguire `node --test tests/*_ui.test.cjs` e la suite Python. Il workflow include entrambi i file di test della UI.

Provare 16:9, 16:10, 21:9, 32:9, verticale e 4K; DPI 100/125/150/200%; due monitor con scale diverse e uno a coordinate negative. Aprire/chiudere rapidamente, cambiare monitor a chat aperta, scollegarlo, minimizzare, uscire dall'app e tornare all'isola. Verificare clic/scroll/trascinamento su tutti i bordi, tastiera/focus e taskbar. Con animazioni disabilitate o movimento ridotto: luce statica, nessuna pulsazione. Con chat chiusa: nessun alone, timer o rendering continuo dell'overlay.

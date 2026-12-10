# Transizioni di Mingo

La presentazione segue la funzione già esposta da `visual_view().skin`: ricerca,
sicurezza, organizzazione, diagnostica, prestazioni, modifiche, backup, pulizia,
screenshot e trasferimento. Operazioni e durata di permanenza dei ruoli restano
quelle del motore.

Ogni outfit ha una vestizione reversibile di 36 fotogrammi RGBA a 256 px, senza
audio, salvata in un atlante WebP lossless. Il primo fotogramma è lo stesso
standard per tutti; l'ultimo coincide visivamente con il relativo ritratto.
Dieci tracce coprono i 110 passaggi distinti fra standard e dieci funzioni:
uscita del ruolo precedente fino a 960 ms, ingresso del successivo 1440 ms.
Una nuova funzione interrompe il cambio dalla posa visibile, senza accodare
funzioni ormai superate. Il polling dello stesso ruolo non riavvia l'animazione.

La chat usa `costume-player.js` e un canvas nel contenitore dell'immagine. Canvas,
immagine, accessori e movimento condividono la misura corrente, compresi il
passaggio dalla schermata iniziale alla conversazione e i 46 px della chat
compatta. Il personaggio rimane fermo a riposo e durante ascolto/lavoro, come su main;
il video del gesto è conservato fra gli asset ma non viene riprodotto.
L'isola Windows campiona gli stessi atlanti con `costume_frames.py` e li scala
nei suoi 20/24/28 px, applicando poi il DPI del monitor. L'isola web usa il player.

All'apertura Mingo entra in 440 ms; alla chiusura esce in 360 ms, conservando
l'outfit. `Bar` rinvia la chiusura effettiva mediante un timer cancellabile:
riaprire la chat invalida una chiusura precedente. Preferenza animazioni spenta
o movimento ridotto nella WebView producono passaggi immediati. Le notifiche di
visibilità della chat fermano le vestizioni nascoste. Un atlante mancante lascia
visibile il ritratto del ruolo, con lo standard come ultimo fallback.

## Sorgenti e rigenerazione

Gli atlanti a parti e i prompt sono in `packaging/mascot/costume_sources/`.
Gli outfit originali in `mingo/ui/skins/` sono conservati. Con Pillow disponibile:

```sh
python packaging/mascot/build_costumes.py
python packaging/build_ui_preview.py
```

Il primo comando scrive asset e manifest in `mingo/ui/costumes/`, inclusi sguardo
e gesto normalizzati; genera anche `ui-preview/all-costumes.png`. Il secondo
produce `ui-preview/index.html`: selettore dei dieci ruoli, apertura/chiusura,
chat normale/compatta e preferenze. L'anteprima simula le risposte; non esegue
operazioni sul computer. Tutti gli asset runtime sono inclusi dalla directory
UI già prevista nello spec PyInstaller.

## Verifiche

```sh
node --test tests/*_ui.test.cjs
python -m pytest -q tests/test_costume_frames.py tests/test_appearance.py \
  tests/test_island.py tests/test_macos.py tests/test_screen_glow.py
```

Le prove coprono combinazioni di ruolo, raccordi e alpha, decodifica ritardata o
fallita, interruzioni, movimento disattivato, visibilità della chat, riapertura
rapida e dimensioni/DPI dell'isola. Il confronto dei raccordi ignora solo i
valori RGB invisibili sotto alpha zero, che il codec WebP può riscrivere.
I test del renderer nativo sono prove Pillow, non screenshot del desktop.
Il collaudo visivo interattivo nella WebView e su Windows resta distinto da
questi controlli automatici; questa modifica non genera un nuovo installer.

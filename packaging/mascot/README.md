# Mingo standard

Gli asset correnti derivano da `mingo_standard_front.png` e dal video fornito
`mingo_explain.mp4`. Gli originali restano nella cartella locale `skin mingo`,
esterna al repository. I travestimenti in `mingo/ui/skins/` non vengono modificati.

Per rigenerare, con Pillow e ffmpeg disponibili:

```sh
python packaging/mascot/build_standard.py \
  --portrait '../skin mingo/mingo_standard_front.png' \
  --video '../skin mingo/mingo_explain.mp4' \
  --out /tmp/mingo-standard --inspect ui-preview
```

Il comando prepara gli asset in una cartella separata. Dopo aver ispezionato le
tavole di controllo, copiare i quattro file in `mingo/ui/`:

- `mingo.png`: ritratto trasparente, usato anche da tray, tutorial e fallback.
- `mingo.webp`: lo stesso ritratto statico; il lieve movimento a riposo è CSS,
  soltanto nella chat.
- `mingo-gaze.png`: griglia 5×5, celle 96×96, compatibile con isola nativa e web;
  centro neutro quando le animazioni sono disattivate.
- `mingo-explain.webp`: gesto senza audio, con alpha, ricavato da 1,8–4,8 s del
  video. Riproduzione rallentata, ciclo di circa 5,3 s con raccordo finale.

La maschera del video è specifica per il personaggio rosa su questo sfondo;
un nuovo filmato richiede una nuova verifica del ritaglio. Non è un algoritmo
generico di rimozione dello sfondo.

Rigenerare anche `packaging/mingo.ico` dal nuovo PNG (taglie 16, 24, 32, 48, 64,
128 e 256). `make_mascot.py` e `mascot-source.jpg` conservano la vecchia pipeline:
non usarli per rigenerare lo standard attuale.

`appearance.js` mantiene il personaggio fermo a riposo e gestisce l’ingresso e
l’uscita brevi della chat. Le vestizioni dei dieci ruoli sono in
`build_costumes.py`: vedere [transizioni-costumi.md](../../docs/transizioni-costumi.md).
I gesti del video rimangono disponibili come sorgenti, ma non vengono riprodotti
durante ascolto/lavoro. Le durate dei ruoli rimangono quelle del motore.

Per l'anteprima interattiva offline: `python packaging/build_ui_preview.py`,
quindi aprire `ui-preview/index.html` in un browser. Chat, personalizzazione e
sguardo usano la UI reale; risposte e operazioni sul PC sono simulate.

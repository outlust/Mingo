# Piano: Mingo su un PC da 4 GB

Stato: **proposta, da decidere** (2026-11-18). Niente è ancora implementato.

L'idea «prima il codice, poi l'LLM» è già l'architettura di Mingo (vedi [../flusso-richiesta.md](../flusso-richiesta.md)). Su 4 GB il problema è un altro: quando le regole non bastano, l'unico modello disponibile chiede da solo 2,4 GB.

## Cosa succede oggi su un PC da 4 GB

Dal codice, non misurato:

- profilo «leggero» (`machine.py`: RAM sotto 7,5 GB) → LLM small, Whisper small, LLM spento dopo 120 s;
- non esiste un modello sotto Qwen3-1.7B: il controllo sulla RAM libera (`llm.py`, `usable_model`) scende solo dal large al small, mai più in basso;
- Windows 11 usa già circa 2–2,5 GB (stima); con WebView2 e Python, i 2,4 GB del modello spingono il PC a usare il disco come RAM, cioè a «bloccarsi»;
- LLM e Whisper possono essere accesi insieme.

## Proposta, in ordine di guadagno e sforzo

1. **Misurare prima.** Mingo su una macchina virtuale da 4 GB: RAM di picco con LLM spento, con Whisper, con LLM.
2. **Modalità «solo regole» sotto ~5 GB di RAM totale.** L'LLM non parte da solo; per le frasi non capite Mingo mostra gli esempi (`_not_understood`) e offre «prova con l'IA» come scelta esplicita.
3. **Allargare la base «problema noto → soluzione».** Si aggiunge in `tools/fixit.py` (controllo + riparazione), `tools/pcguide.py` (guide del team) e `tools/howto.py`, con altri problemi comuni e altri modi di dirli; si misura con `packaging/fixit_corpus.py` e `heldout_corpus.py`.
4. **Un modello più piccolo solo per scegliere l'azione.** Per 33 azioni potrebbe bastare un modello da ~0,6B (~0,5 GB su disco, stima). Da provare con `packaging/intent_bench.py` prima di adottarlo.
5. **Mai due motori insieme** quando la RAM è poca: spegnere Whisper prima di avviare l'LLM e viceversa.

Senza LLM su 4 GB restano fuori: chat libera, riassunti, interrogazioni, riscritture. Funziona tutto il resto: file, PC, sicurezza, correzione con regole, dettatura.

## Decisione aperta

Sui PC da 4 GB: IA spenta finché l'utente non la chiede (punto 2), oppure prima provare il modello di routing piccolo (punto 4)?

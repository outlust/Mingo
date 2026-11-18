# Idea: modelli piccoli e specifici al posto dell'LLM generale

Stato: **idea da valutare** (2026-11-18). Niente è implementato.

## Per chi

Mingo è per persone anziane che sanno poco di computer, con PC molto vecchi: 4 GB di RAM o meno, CPU di 10 anni fa, spesso disco meccanico. Su questi PC l'LLM generale di oggi (Qwen3-1.7B, circa 2,4 GB di RAM) è troppo pesante o troppo lento, e potrebbe non partire per niente.

## Il problema

- Le regole capiscono le frasi comuni, ma quelle dette in modo diverso finiscono all'LLM.
- L'LLM chiede 2,4 GB, si carica in decine di secondi da un disco meccanico e genera lentamente su una CPU vecchia.
- I motori recenti di llama.cpp sono ottimizzati per le istruzioni AVX2, che le CPU precedenti al 2013 circa non hanno. La build (`packaging/build.ps1:21`) scarica sempre l'ultima versione e Mingo non controlla mai la CPU. **Da verificare** se la build scelga da sola la variante giusta per CPU vecchie.

## L'idea

Per scegliere l'azione non serve un modello che sa scrivere: basta uno che **classifica** la frase tra le circa 33 azioni. E Mingo ha già i dati per addestrarlo: i corpora in `packaging/*_corpus.py` generano milioni di frasi italiane già etichettate con l'azione giusta.

Tre livelli, dal più leggero:

| Livello | Cos'è | Peso (stima) | Per cosa |
| --- | --- | --- | --- |
| 1. Classificatore minuscolo | modello classico (n-grammi di caratteri + naive Bayes o regressione logistica) addestrato sui corpora | pochi MB, millisecondi, qualsiasi CPU | scegliere l'azione quando le regole non bastano |
| 2. LLM piccolissimo addestrato su Mingo | fine-tuning di un modello da ~0,6B sulle frasi dei corpora | ~0,5 GB | frasi strane che il classificatore sbaglia |
| 3. LLM generale (quello di oggi) | Qwen3, facoltativo | 2,4 GB | chat libera, riassunti, studio, solo sui PC che lo reggono |

Flusso proposto:

```mermaid
flowchart LR
    F[Frase] --> R{Regole}
    R -- capita --> A[Azione]
    R -- no --> C{Classificatore<br/>abbastanza sicuro?}
    C -- sì --> A
    C -- no --> L{LLM presente?}
    L -- sì --> A
    L -- no --> E[Esempi di frasi da provare]
```

Così, su un PC vecchio e senza IA, Mingo capisce comunque quasi tutto.

## Cosa va misurato

1. Quante frasi «non capite» dalle regole il classificatore recupera, su frasi mai viste (`heldout_corpus.py`) e su frasi scritte in modo diverso.
2. Quante ne sbaglia: un'azione sbagliata è peggio di un «non ho capito», quindi serve una soglia di sicurezza.
3. Dimensione, tempo di risposta e RAM del classificatore.
4. Gli stessi numeri per un LLM piccolo (0,6B) rispetto a quello di oggi (1.7B).
5. Se i motori di llama.cpp partono su CPU senza AVX2.

## Vincoli

- Codice semplice, leggibile dagli studenti; possibilmente nessuna dipendenza nuova a runtime.
- L'addestramento è uno script in `packaging/`, come gli altri corpora; il modello addestrato è un file piccolo dentro l'installer.
- Le regole restano il primo passo: il classificatore non le sostituisce.
- Il classificatore diventa un pezzo del nucleo, usato da tutti i pacchetti (vedi [pacchetti.md](pacchetti.md)).

## Valutazione

I risultati vanno nella sezione qui sotto.

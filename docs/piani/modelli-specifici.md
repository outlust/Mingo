# Idea: modelli piccoli e specifici al posto dell'LLM generale

Stato: **valutata** (2026-11-18), vedi sotto. Niente è implementato.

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

## Valutazione (2026-11-18)

**In breve:** conviene costruire il **classificatore minuscolo in puro Python (naive Bayes)**, da usare solo quando le regole non capiscono, con soglia 0,8 e senza mai fargli fare azioni rischiose. Pesa 228 KB, occupa +6,6 MB di RAM e risponde in 1,6 ms a frase. Sulle 20.000 frasi di prova recupera 2 frasi in più delle regole e non aggiunge nessuna azione sbagliata. Il guadagno misurato è **piccolo**. Va costruito perché costa quasi niente e gira su qualsiasi PC. Gli LLM generali (0,6B e 1.7B) usati come oggi come instradatori sbagliano troppo: 1.7B azzecca 61 frasi su 200.

### Su che cosa abbiamo misurato

- **Frasi di addestramento:** 123.248, generate dai corpora di `packaging/` con semi fissi. Nessun testo, una volta normalizzato, compare anche tra le frasi di prova.
- **Frasi di prova (heldout):** 20.000, prese da `heldout_corpus.py`.
  - 17.118 chiedono un'azione precisa.
  - 2.882 sono del tipo «non devi fare X» (per esempio «non spegnere»).
- **Frasi perse:** sono le 25 frasi di prova che le regole sbagliano (6) o non capiscono (19).
- **Problema principale:** le regole sono già state corrette proprio su `heldout_corpus` (commit ccbc5ab, f45b6b3, ee163b9) e ne azzeccano il 99,875%. Quindi questa prova non dice quanto le regole sbaglino su frasi davvero nuove. Inoltre 25 frasi perse sono troppo poche per trarre conclusioni.
- **Dove:** su questo PC di sviluppo, non su un PC vecchio (vedi *Limiti*).

### Confronto

Le prime tre righe sono misurate su tutte le 20.000 frasi di prova. Una frase «non devi fare X» conta come giusta se il sistema non fa X. Le righe degli LLM sono misurate **da soli, senza regole davanti**, su un campione di 200 frasi di prova (`random.Random(42)`) e sulle 25 frasi perse. Per questo non sono direttamente confrontabili con le prime tre.

| Opzione | Prova: giuste / sbagliate / non capite | Frasi perse recuperate (su 25) | Peso | Tempo per frase | RAM |
|---|---|---|---|---|---|
| Solo regole | 19.975 / 6 / 19 su 20.000 | – | 0 | non misurato a parte (la pulizia del testo da sola ≈ 0,9 ms) | – |
| Regole + classificatore puro Python (NB, T=50, soglia 0,8, con blocco azioni rischiose) | 19.977 / 6 / 17 su 20.000 | 2 giuste, 0 sbagliate | 228 KB (json.gz) | 1,6 ms | +6,6 MB |
| Stesso, senza blocco azioni rischiose | 19.979 / 6 / 15 su 20.000 | 4 giuste (2 sono spegni/sospendi, che perdono il ritardo «tra mezz'ora») | 228 KB | 1,6 ms | +6,6 MB |
| Regole + scikit-learn (tetto: LinearSVC con classe «niente», senza soglia) | 19.989 / 10 / 1 su 20.000 | +14 giuste e +4 sbagliate sulle frasi lasciate dalle regole | 23 MB (pickle) | ≈ 0,1 ms | non misurata |
| LLM Qwen3-0.6B da solo | 42 / 154 / 4 su 200 | 1 giusta, 22 sbagliate, 2 non capite | 397 MB (file) | mediana 1,29 s (2,08 s su CPU vecchia simulata) | 933 MB (725 MB simulata) |
| LLM Qwen3-1.7B da solo | 61 / 66 / 73 su 200 | 7 giuste, 9 sbagliate, 9 non capite | 1.107 MB (file) | mediana 1,38 s (3,60 s su CPU vecchia simulata) | 2.076 MB (1.426 MB simulata) |

Cosa si legge nella tabella:

- **Il classificatore da solo non sostituisce le regole.** Senza regole davanti azzecca l'azione esatta nel 79,3% dei casi (NB) e scikit-learn arriva all'80,3%. Gran parte dello scarto viene da 30 problemi del PC (fix_pc) che compaiono nelle frasi di prova ma mai nell'addestramento. Sulle sole etichette viste in addestramento: NB 91,1%, scikit-learn 92,2%.
- **NB è già vicino al tetto di scikit-learn.** Quindi scikit-learn, o una regressione logistica più grossa (4,3 MB su disco, +125 MB di RAM, circa 1 punto in più), non vale una dipendenza in più.
- **Il tetto di scikit-learn funziona come ripiego solo con una classe «niente» addestrata.** Senza quella classe esegue un'azione vietata su circa 1.000 delle 1.804 frasi «non devi fare X» che le regole lasciano giustamente stare. Esempio: «non spegnere il computer» farebbe spegnere il computer.
- **Gli LLM, chiamati come li chiama Mingo oggi, sbagliano soprattutto per come è fatto il collegamento, non per lentezza.**
  - 9 intent del router (pc_do, howto e altri) non sono in `LLM_INTENTS`. Già questo rende impossibili 72 delle 200 frasi di prova.
  - Per il modello 1.7B, 73 risposte «non capite» sono fix_pc con un argomento che `fixit.match` non riconosce, e quindi vengono scartate.
  - Il modello 0.6B ignora le istruzioni e risponde quasi a caso.
  - Il modello 0.6B **addestrato su Mingo** (livello 2 dell'idea) non è stato provato: abbiamo misurato solo il modello base.

### Soglia di sicurezza: 0,8

Il classificatore assegna a ogni frase una «sicurezza», da 0 a 1. Agisce solo se la sicurezza è almeno 0,8; altrimenti Mingo risponde «non ho capito».

**Perché 0,8:** un'azione sbagliata, come spegnere il PC mentre la persona voleva spegnere la musica, costa molto più di un «non ho capito». Lo si vede da quante azioni sbagliate aggiunge ogni soglia:

| Soglia | Azioni sbagliate in più rispetto alle sole regole (NB, calcolo severo: fare qualsiasi cosa su una frase «non devi fare X» conta come errore) |
|---|---|
| 0,5 | +341 |
| 0,7 | +57 |
| 0,8 | 0 |
| 0,95 | 0, ma recupera meno frasi |

Sotto 0,7 il classificatore aggiunge centinaia di azioni sbagliate, per esempio «riavvia chrome» diventa riavvio del PC e «spegni la musica» diventa spegnimento. Da 0,8 in su ne aggiunge 0.

Tre avvertenze:

- **La sicurezza va «calmata».** Il naive Bayes puro è troppo sicuro di sé: a soglia 0,99 sbaglia ancora 2.911 frasi. Per questo i punteggi vengono divisi per una «temperatura» T=50 prima di trasformarli in sicurezza.
- **Blocco fisso:** in più alla soglia, il classificatore non può mai spegnere, riavviare, sospendere, bloccare il PC o svuotare il cestino. Queste azioni passano solo dalle regole.
- **Numeri ottimisti:** T e la soglia sono stati scelti sulle stesse frasi su cui sono stati misurati. Vanno ricontrollati su frasi nuove (passo 1 del piano).

### CPU vecchie

- **Cosa supportano i programmi di oggi.** I programmi che `packaging/build.ps1` scarica non richiedono AVX2.
  - **llama.cpp b12503:** contiene 14 varianti `ggml-cpu-*.dll`.
  - **whisper.cpp b5454:** ne contiene 9.
  - In entrambi, all'avvio viene caricata la variante migliore che la CPU regge, fino a `ggml-cpu-x64.dll` (solo SSE2).
  - **Piper (onnxruntime 1.14.1):** controlla la CPU all'avvio e ripiega su SSE2.
  - Questo è dedotto dal codice sorgente e da un'analisi dei file. **Non è stato provato su una CPU vera senza AVX.**
- **Cosa resta da proteggere.** `build.ps1` oggi copia tutte le DLL accanto agli eseguibili. Se qualcuno restringe quei filtri di copia, i PC vecchi smettono di funzionare.
- **Cosa Mingo deve controllare.** Oggi Mingo non guarda mai la CPU. Bastano due righe con `ctypes`:

  ```python
  has = ctypes.windll.kernel32.IsProcessorFeaturePresent
  avx2, avx = bool(has(40)), bool(has(39))  # winnt.h: PF_AVX2_INSTRUCTIONS_AVAILABLE=40, PF_AVX_INSTRUCTIONS_AVAILABLE=39
  ```

  - **Senza AVX2:** `Machine.tier()` restituisce «leggero», cioè IA e voce piccole. Quanto sia più lento senza AVX2 non è stato misurato.
  - **Senza AVX** (CPU di prima del 2011): l'IA resta disponibile, ma Mingo avvisa una volta che sarà lenta e lascia decidere alla misura di velocità che esiste già.
- **Cosa fa Mingo quando l'IA non può partire.**
  - Se un motore muore con codice `0xC000001D` (istruzione non permessa), `engine.py` deve sollevare `EngineUnavailable("cpu")` e non «crashed». Mingo allora dice «Questo processore è troppo vecchio per l'IA: uso solo i comandi semplici». Oggi `llm.py:95` darebbe la colpa alla memoria.
  - Regole e classificatore non usano l'IA: funzionano comunque.

### Piano concreto

1. **Frasi nuove per la prova.** Scrivere a mano almeno 300 frasi, con molte persone diverse se possibile. Vanno in un file congelato, per esempio `packaging/frasi_nuove.py`, e **le regole non si correggono mai su di esse**. Solo così si misura il recupero vero. Lo si fa prima di tutto il resto.
2. **Script di addestramento** `packaging/train_classifier.py`:
   - riusa la generazione di `eval-out/make_data.py`, cioè i corpora con semi fissi;
   - aggiunge una classe «niente» fatta solo con le frasi che vogliono davvero dire «non fare niente», cioè quelle con `!` di `heldout_corpus` e `simple_corpus`. Le altre frasi negative dei corpora sono spesso azioni vere di altro tipo;
   - addestra il naive Bayes;
   - scrive `mingo/data/classifier.json.gz`;
   - stampa giuste / sbagliate / non capite su heldout e su frasi nuove, come fanno gli altri corpora. Dura circa 3 minuti.
3. **Il pezzo nel nucleo** `mingo/classifier.py`, puro Python, circa 150 righe, partendo da `eval-out/nb/tiny.py`:
   - carica il file solo la prima volta che serve;
   - `predict(text)` restituisce (etichetta, sicurezza);
   - pulisce il testo come il router: `normalize(clean(heard.swaps(heard.fix(t))))`;
   - ha in fondo un controllo con `assert`.
4. **Collegamento** in `assistant.handle`, tra `router.route()` e `_llm_route()`:
   - agisce solo con sicurezza ≥ 0,8, etichetta diversa da «niente» e azione non nella lista bloccata;
   - per le azioni che hanno bisogno di argomenti (ritardi, nomi di file, volume) non agisce direttamente. Mostra invece la proposta come pulsante nel messaggio «Non ho capito», per esempio «Forse intendevi: Metti in ordine la scrivania», usando i `chips` che `_not_understood` già usa.
5. **Pacchetti.**
   - Ogni etichetta corrisponde a un `do_*` di un pacchetto. Se il pacchetto è spento, la sua etichetta viene ignorata.
   - Lo schema del README di ogni pacchetto, alla voce «Uso dell'IA», deve dire quali intent può dare il classificatore.
6. **Installer.**
   - Aggiungere `mingo/data/classifier.json.gz` (228 KB) ai `datas` di `mingo.spec`.
   - In `build.ps1`, un commento che vieti di restringere la copia delle `ggml-cpu-*.dll`.
7. **CPU.**
   - Controllo AVX/AVX2 in `machine.py`, che porta al livello «leggero».
   - Codice `0xC000001D` in `engine.py`, che porta a `EngineUnavailable("cpu")`.
   - Il messaggio chiaro in `llm.py`.
8. **Test** in `tests/test_classifier.py`:
   - il file si carica;
   - una manciata di frasi note dà l'etichetta giusta;
   - «non spegnere il computer» e «spegni la musica» non spengono mai il PC;
   - il blocco delle azioni rischiose tiene.
9. **Riaddestramento.**
   - Il file del modello salva un'impronta (hash) dei corpora e di `router.py`. Un test fallisce se l'impronta non corrisponde più, e chi ha cambiato regole o corpora rilancia `python packaging/train_classifier.py`.
   - In CI, aggiungere lo script ai `paths` di `build.yml`, come per gli altri corpora. Il workflow controlla che il classificatore non aggiunga azioni sbagliate rispetto alle sole regole.
10. **Separato dal classificatore:** per l'LLM che resta sui PC che lo reggono, aggiungere a `LLM_INTENTS` gli intent mancanti (pc_do, howto, …) e far accettare a `intent_from_llm` i fix_pc con argomento non riconosciuto. Il fine-tuning del 0.6B si valuta solo dopo il passo 1.

### Limiti della valutazione

- **Questo PC non è un PC vecchio.** È un i7-11800H con 32 GB di RAM.
  - La «CPU vecchia» è solo una simulazione: stesso processore, solo la DLL AVX senza AVX2 e 2 thread. I suoi numeri sono ottimisti.
  - Il tempo del classificatore su un PC da 4 GB è una **stima** (sotto i 20 ms), non una misura.
  - Non sono stati misurati: avvio a freddo da disco meccanico, mancanza di memoria con 4 GB, avvio vero dei motori su una CPU senza AVX o AVX2, velocità senza AVX2.
- **Le frasi sono sintetiche.**
  - Sia addestramento sia prova vengono dai corpora del progetto.
  - Il «rumore vocale» (per esempio «niente» in mezzo alla frase) potrebbe essere artificiale e non è stato confrontato con utenti veri.
- **La prova favorisce le regole.** Le regole sono state corrette proprio su `heldout_corpus`, e la soglia e T sono state scelte sulle stesse frasi di prova. Il +2 / +4 è il caso migliore, non una stima del guadagno reale.
- **Pochi numeri sulle frasi perse:** 25 frasi non bastano per classificare le opzioni.
- **LLM:** una sola esecuzione per modello su un campione di 200 frasi. Non sono stati misurati come ripiego dietro le regole su tutte le 20.000 frasi. Il 0.6B addestrato su Mingo non è stato provato.
- **Classificatore puro Python:** la classe «niente» non è stata addestrata. Il tetto di scikit-learn dice che serve, ma il suo effetto sul NB non è misurato.
- **CPU:** il supporto a CPU senza AVX2 è dedotto da sorgenti e analisi dei file. Il sorgente di ONNX Runtime letto è il master di un fork, non la versione 1.14.1.
- **Non provati:** riduzione dei pesi della regressione logistica, n-grammi di parole, altri iperparametri.

---
Non ho verificato nulla in più rispetto ai quattro rapporti: i numeri vengono da lì, e i pesi dei file GGUF li ho letti dalle dimensioni dei file. Il file `docs/piani/modelli-specifici.md` esiste solo nel repo principale, non nel worktree; non l'ho modificato. Il piano si basa sul dato più debole (+2 frasi), quindi il passo 1 (frasi nuove) decide se il resto vale la pena.

## Decisione (2026-11-18)

Per **capire** la persona Mingo usa due livelli, su qualsiasi PC:

1. **Regole** (regex, pulizia della frase): le frasi dirette, istantanee.
2. **Modello minuscolo addestrato** (pochi MB, classifica la frase in un problema, non scrive): le frasi lunghe, raccontate, vaghe. Agisce solo se è sicuro e mai per le azioni rischiose; se è poco sicuro propone il problema come pulsante («Intendi: aggiornare Windows?»).

L'LLM (chat libera, riassunti, studio) si decide più avanti.

I dati per addestrare il modello minuscolo: un modello grande genera, **una volta sola sul PC di sviluppo**, migliaia di frasi realistiche da persone anziane per ogni problema; si aggiungono le frasi dei corpora e, appena possibile, frasi vere. La prova si fa su frasi mai viste, scritte a parte.

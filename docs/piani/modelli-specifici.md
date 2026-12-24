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
3. **Il pezzo nel nucleo** `mingo/understanding/classifier.py`, puro Python, circa 150 righe, partendo da `eval-out/nb/tiny.py`:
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

## Valutazione dei modelli minuscoli (2026-11-18)

**Da costruire: regole + embedding statici con regressione logistica, in puro Python.** Fra i tre modelli è quello che recupera più frasi senza nuove dipendenze. Sulle 500 frasi di prova «da anziani» le risposte giuste passano da 303 (solo regole) a **372 (+69)**, con **7 azioni sbagliate in più**, nessuna rischiosa. Il modello pesa **1,3 MB** e risponde in **3,7 ms** a frase (5,6 ms su 1 core). Non servono librerie nuove: basta la libreria standard di Python. Con soglia 0,99 le azioni sbagliate scendono a 2 e le frasi recuperate a +43. Tutti i numeri sono misurati sul PC di sviluppo, tranne quelli segnati come stima.

### Come è stata fatta la prova

- **Insieme di prova:** 500 frasi in `elder_test.jsonl`, mai usate per addestrare né per tarare la soglia, tranne dove è scritto. Di queste, 80 sono «niente» (Mingo non deve fare nulla) e 40 sono segnate come ambigue. Coprono 106 delle 187 etichette.
- **Come gira la catena:**
  - Prima rispondono le regole (`router.route()` del worktree congelato).
  - Il modello entra solo quando le regole non rispondono.
  - Il modello non agisce mai sulle etichette rischiose: spegni, riavvia, sospendi, blocca, svuota cestino, Wi-Fi spento, Bluetooth spento. Non agisce neanche su «niente» né sotto la soglia. In questi casi Mingo chiede con i pulsanti («non capita»).
  - Se una frase «niente» viene lasciata stare, conta come giusta.
- **«Azioni sbagliate»:** sono la somma di quelle delle regole (44, sempre le stesse) e di quelle del modello.
- **Che cosa vuol dire «PC vecchio simulato»:** lo stesso processore moderno (i7-11800H, 32 GB), con il programma bloccato su 1 core. La CPU non è rallentata e i file erano già in memoria. Non è un PC vecchio vero.

| | Solo regole | Regole + naive Bayes | **Regole + embedding statici** | Regole + encoder (MiniLM ridotto) |
|---|---|---|---|---|
| Giuste (su 500) | 303 | 357 | **372** | 397 |
| Azioni sbagliate (regole + modello) | 44 + 0 | 44 + 5 | **44 + 7** | 44 + 13 |
| Non capite → pulsanti | 153 | 94 | **77** | 46 |
| Soglia | – | 0,95 (scelta sul 10% dell'addestramento) | **0,95 (scelta sul 10% dell'addestramento)** | 0,95 (scelta guardando la prova: ottimista) |
| Con soglia 0,99 (scelta dopo aver visto la prova) | – | 345 / 44+2 / 109 | 346 / 44+2 / 108 | 344 / 44+9 / 103 |
| Peso del modello | 0 | 522 KB | **1,3 MB** | 25,6 MB + 0,7 MB tokenizer |
| Tempo a frase, PC normale | non misurato | 1,7 ms | **3,7 ms** | 2,5 ms |
| Tempo a frase, PC vecchio simulato (1 core) | non misurato | 1,75 ms | **5,6 ms** | 3,1 ms |
| Tempo a frase, CPU vera di 10 anni fa (**stima**) | – | 5–9 ms | **15–25 ms** | non stimato |
| RAM in più | 0 | +11 MB | **+2 MB** | +85 MB |
| Cosa serve per farlo girare | niente | niente (libreria standard) | **niente (libreria standard)**; con numpy è più veloce, ma non serve | onnxruntime + numpy + tokenizers, circa 118 MB installati |
| Tempo di addestramento | – | 141 s | pochi minuti, più un download una tantum (vedi sotto) | 166 min |

Il modello da solo, senza regole, sulle 500 frasi:

- naive Bayes: 375 giuste (75,0%), 16 su 40 le ambigue;
- embedding statici: 413 giuste (82,6%), 17 su 40 le ambigue;
- encoder: 439 giuste (87,8%), 17 su 40 le ambigue.

Nessun modello arriva a «zero azioni sbagliate» con una soglia che lo lasci ancora agire. L'encoder ci arriva solo a 0,999, ma lì non agisce mai.

**Perché gli embedding statici e non gli altri due:**

- **Contro il naive Bayes:** con soglia 0,95 recuperano 15 frasi in più (+69 contro +54), con 2 azioni sbagliate in più. A 0,99 i due sono pari (+43 contro +42, 2 sbagliate a testa). Il naive Bayes resta la riserva più semplice.
- **Contro l'encoder:** l'encoder capisce di più (+94), ma sbaglia di più (13 azioni) e la sua soglia è stata scelta guardando la prova. Soprattutto vuole circa 118 MB di librerie e numpy, che Mingo oggi evita apposta, e +85 MB di RAM. Su un PC da 4 GB non vale la pena.
- **Cosa sono e da dove vengono:**
  - Il modello di base è `minishlab/blink-multilingual-64M` (licenza MIT), da cui si tengono solo le 3.949 parole che compaiono nelle frasi di addestramento, in int8.
  - Il tokenizer è riscritto in puro Python, `m2v.py`, 112 righe. Dà lo stesso risultato della libreria: coseno minimo 0,99999976 su 3.000 frasi.
  - Tenere tutto il vocabolario non serve: 411/500 contro 413/500, e costerebbe fino a +245 MB di RAM.

### Le 3 frasi d'esempio

Le regole non rispondono su nessuna delle tre. Nessuno dei tre modelli dà la risposta giusta come prima scelta, ma con soglia 0,95 nessuno agisce: Mingo chiede con i pulsanti.

| Frase (etichetta giusta) | Naive Bayes | Embedding statici | Encoder |
|---|---|---|---|
| «mio nipote mi ha detto di aggiornare ma non so come» (`howto:update`) | `howto:close_frozen` 0,585 → chiede | `niente` 0,838 → chiede | `fix_pc:updates` 0,938 → chiede (a 0,90 agirebbe, sbagliando) |
| «non riesco più a vedere le foto che mi ha mandato mia figlia» (`find_file`) | `fix_pc:archive` 0,885 → chiede | `fix_pc:webcam` 0,865 → chiede | `fix_pc:usb` 0,472 → chiede |
| «quando accendo mi esce una scritta strana e non capisco» (`fix_pc:updates`, ambigua) | `fix_pc:keyboard` 0,707 → chiede | `fix_pc:keyboard` 0,942 → chiede (a 0,90 agirebbe, sbagliando) | `fix_pc:boot_slow` 0,618 → chiede |

Per queste frasi oggi aiuta solo la soglia alta, non il modello. Quanto spesso l'etichetta giusta compare fra i primi 3 pulsanti è stato misurato solo per l'encoder: 26 volte su 45 frasi non capite. Per gli embedding statici non è misurato.

### Come sono stati fatti i dati

- **Etichette (187):**
  - 42 problemi del PC (`fix_pc:`);
  - 31 azioni (`pc_do:`);
  - 64 guide «come si fa» (`howto:`);
  - 48 altri intent di `route()`;
  - `niente`.
  - Le rischiose sono 7. Wi-Fi spento e Bluetooth spento le abbiamo aggiunte noi: chi li spegne per errore può restare senza internet o senza mouse e tastiera Bluetooth.
- **`corpus_train.jsonl`, 99.876 frasi:**
  - Vengono dai generatori dei corpora in `packaging/`, con gli stessi semi di `eval-out/make_data.py`: 88.583 frasi.
  - Altre 9.645 sono varianti con «rumore vocale» delle frasi di ogni etichetta.
  - Il resto sono frasi «niente» e poche frasi scritte a mano.
  - Ogni etichetta ha al massimo 1.680 frasi.
  - Le frasi presenti nel vecchio heldout da 20.000 sono state tolte.
- **`elder_train.jsonl`, 5.369 frasi «da anziani»:**
  - Le ha scritte una volta sola un modello grande (Claude) sul PC di sviluppo, da 20 a circa 40 per etichetta.
  - Ci sono frasi dirette, frasi cortesi, racconti («mio nipote mi ha detto…»), errori di voce e di battitura («uai fai», «stampamte»).
  - `niente` ne ha 333: negazioni, chiacchiere, comandi di casa che sembrano comandi per il PC.
- **`elder_test.jsonl`, 500 frasi:**
  - Le ha scritte a mano un'altra sessione dello stesso tipo di modello, senza leggere `elder_train`.
  - 37 frasi corte («alza il volume», «grazie», «boh») compaiono uguali anche in `corpus_train`. Senza di loro, il modello a embedding da solo fa 377 su 463 (81,4%).
- **Rischio principale:** addestramento e prova sono stati scritti dallo stesso tipo di modello. Lo stile può somigliarsi più di quanto si somiglierebbero frasi di persone vere, quindi i numeri possono essere migliori di quelli reali. Nessuna frase viene da un utente anziano vero, e nessuno ha ricontrollato le etichette.
- **Buchi nei dati:**
  - Nei corpora, 66 etichette poggiano su 1–5 frasi di partenza, gonfiate con il rumore vocale. Fra queste ci sono 25 dei 42 problemi del PC.
  - `howto:close_frozen` non ha nessuna frase dai corpora.
  - In `elder_train`, 57 etichette hanno solo 20–24 frasi.

### Piano

Sostituisce i passi 2–4 del «Piano concreto» qui sopra, quelli che parlavano di naive Bayes con soglia 0,8. Il passo 1 (frasi nuove congelate) resta valido ed è il passo 9 qui sotto.

1. **Correggere prima le regole sbagliate trovate dalla prova.** Il modello non può rimediare ai 44 errori delle regole, perché entra solo quando le regole tacciono.
   - Frasi che fanno partire un'azione rischiosa:
     - «metti a dormire il bambino» e «metti a dormire il cane» → sospendi;
     - «la televisione ha detto spegni il computer» → spegni;
     - «dove si svuota il cestino» → svuota il cestino;
     - «quale tasto blocca il computer» → blocca.
   - Negazioni lette come richieste:
     - «non alzare il volume» → alza il volume;
     - «non svuotare il cestino» → `fix_pc:recycle_bin`;
     - «non abbassare la luminosità» → `fix_pc:brightness`;
     - «non spegnere il wifi» → `fix_pc:internet`.
   - Poi si lanciano i corpora in `packaging/` e si confrontano «SBAGLIATA» e «non capita» con prima.
2. **Etichette = problemi e funzioni dei pacchetti.**
   - Ogni voce di `PROBLEMS` di un pacchetto problema diventa l'etichetta `fix_pc:<id>`.
   - Le scelte di `FOR_AI` e gli intent dei pacchetti extra diventano le altre etichette.
   - L'elenco si costruisce dai pacchetti, come il catalogo per il modello (`architettura-pacchetti.md`, sezione 8). Non si scrive a mano.
   - L'elenco delle etichette rischiose sta nel nucleo, non nel modello.
   - Le coppie che neanche le regole distinguono vanno unite o tolte:
     - `howto:close_frozen` / `fix_pc:frozen_app`;
     - `howto:zoom_page` / `fix_pc:browser_zoom`;
     - `howto:update` / `fix_pc:updates`;
     - `remember_place` / `remember_fact`.
3. **Frasi per l'addestramento, in testo semplice.**
   - Le frasi «da anziani» vanno in `packaging/frasi_modello/<pacchetto>.txt`, nel formato di `elder_src`: una riga `## etichetta`, poi una frase per riga.
   - Gli `esempi` di ogni voce di `PROBLEMS` si aggiungono da soli.
   - Prima di addestrare, ogni etichetta deve avere almeno 25 frasi vere. Vanno riempite per prime le 66 etichette «sottili» e `howto:close_frozen`.
4. **Script di addestramento `packaging/train_classifier.py`.** Si parte da `Mingo-valutazione-modello/embedding-statici/train.py` e `build_data.py` (cartella accanto al repo, solo sul PC di Marco).
   - Genera i corpora con semi fissi e legge `frasi_modello/`.
   - Scarica una volta il modello di base (256 MB, MIT) e tiene solo le parole usate.
   - Addestra la regressione logistica e sceglie la soglia sul 10% tenuto da parte.
   - Scrive `mingo/data/classifier/` (`model.json`, `emb.i8`, `w.f32`, `b.f32`, in tutto circa 1,3 MB), con dentro un'impronta (hash) delle etichette e delle frasi.
   - Alla fine stampa giuste / sbagliate / non capite sulle frasi di prova congelate.
   - model2vec e scikit-learn servono solo qui. Vanno in un `requirements-train.txt` a parte, non in quello di Mingo.
5. **Il pezzo nel nucleo `mingo/understanding/classifier.py`.**
   - Si parte da `m2v.py`: tokenizer, embedding, `predict()`, circa 110 righe in puro Python, senza numpy.
   - Carica i file solo la prima volta che servono.
   - `predict(testo)` restituisce le prime etichette con la loro sicurezza.
   - Ha in fondo un controllo con `assert`.
6. **Collegamento in `assistant.handle`, dopo `router.route()` e prima di `_llm_route()`.**
   - Il modello agisce solo se:
     - la sicurezza è almeno 0,95;
     - l'etichetta non è `niente` e non è rischiosa;
     - il pacchetto è acceso;
     - l'azione non ha bisogno di argomenti (volume a un numero, nome di un file o di un programma, ritardi).
   - In tutti gli altri casi Mingo mostra «Non ho capito» con le prime 3 proposte come pulsanti, usando i `chips` di `_not_understood` («Intendi: aggiornare Windows?»). Fra le proposte non ci sono le rischiose né `niente`.
   - Le etichette dei pacchetti spenti si ignorano.
7. **Installer.** Aggiungere `mingo/data/classifier/` ai `datas` di `mingo.spec`. Non serve nessuna libreria nuova.
8. **Test in `tests/test_classifier.py`.**
   - Il modello si carica senza numpy e senza moduli solo-Windows: la CI gira su Ubuntu.
   - Una manciata di frasi note dà l'etichetta giusta.
   - «non spegnere il computer», «metti a dormire il bambino» e «spegni la luce in cucina» non fanno mai partire un'azione rischiosa.
   - Il blocco delle rischiose tiene.
   - L'elenco delle etichette del modello coincide con quello costruito dai pacchetti. Se no, il test fallisce e dice di riaddestrare.
9. **Prova congelata.**
   - Le 500 frasi di `elder_test` vanno in `packaging/frasi_prova_anziani.txt`. Non si usano mai per addestrare né per correggere le regole.
   - `packaging/classifier_bench.py` stampa la tabella di questa sezione, così si vede subito se un nuovo addestramento peggiora.
10. **Riaddestramento quando cambiano i pacchetti.**
    - Chi aggiunge o toglie un problema, una funzione o un pacchetto aggiunge le frasi in `frasi_modello/` e rilancia `python packaging/train_classifier.py`.
    - Il test del passo 8 lo ricorda.
    - L'addestramento non gira in CI, perché deve scaricare il modello di base. La CI controlla solo l'impronta e le etichette.
11. **Raccogliere frasi vere.**
    - Il modo più rapido: far dire a 10–15 anziani veri (parenti, volontari) i loro problemi e trascriverli. La metà va in addestramento, l'altra metà nella prova congelata.
    - Dentro Mingo, niente telemetria. Si può aggiungere un salvataggio **locale e spento di default** delle frasi non capite, che un familiare manda a mano. **Da decidere con Marco.**
12. **Documenti.** Aggiornare `docs/architettura-pacchetti.md` (sezione 8: il classificatore usa le etichette dei pacchetti), il README dei pacchetti (quali etichette dà il classificatore) e la sezione «Come è fatto» del README.

### Limiti

- **Frasi non vere.**
  - Addestramento e prova sono stati scritti dallo stesso tipo di modello grande. Le etichette sono di un solo autore e nessuno le ha ricontrollate.
  - Alcuni «errori» sono discutibili, perché certe etichette si sovrappongono: `performance` / `boot_slow`, `find_file` / `where_is`, `audio` / `volume_up`.
  - Con persone vere aspettarsi più azioni sbagliate (**stima**).
- **La prova copre poco.** Ci sono 106 etichette su 187, poche frasi per etichetta (da 1 a 22) e solo 40 ambigue. Le guide rare, `doc_work` e `live_*` non sono provate.
- **Le soglie:**
  - Per naive Bayes ed embedding, 0,95 è un ripiego: nessuna soglia dava zero errori sul 10% tenuto da parte.
  - Le righe con 0,97–0,99 e la soglia dell'encoder sono state scelte dopo aver visto la prova, quindi sono ottimiste.
- **Le negazioni.** Sul vecchio heldout, il modello a embedding da solo sceglie l'azione vietata in 826 frasi «non fare X» su 2.882. Le regole davanti e il blocco delle rischiose sono indispensabili. Quante di queste 826 passino la soglia non è misurato.
- **Il modello a embedding provato:**
  - è addestrato sul 90% dei dati, non sul 100%;
  - non usa la pulizia del testo di `heard.fix`;
  - non è mai stato confrontato con il naive Bayes con la stessa soglia scelta allo stesso modo.
- **Il PC vecchio non è stato provato.** Mancano l'avvio a freddo da disco meccanico, una CPU vecchia vera e un PC da 4 GB. I tempi «vecchio PC» sono una simulazione (1 core dello stesso processore) o una stima.
- **Le regole.** I 44 errori delle regole restano finché non si correggono (Piano, passo 1). Quanto tempo ci mettono le regole a frase non è stato misurato qui.
- **L'encoder.** I tempi di addestramento (166 min) hanno una causa non chiarita. Una sola epoca (circa 18 min) probabilmente basterebbe, ma è una stima: non è stato provato.

## Riaddestramento sulle frasi di tutti i giorni (2026-11-29)

Lo script di addestramento ora è nel repository: `packaging/train_classifier.py`. Impara da `packaging/data/frasi_di_tutti.txt`, circa 1.100 frasi scritte come le dice chi sa poco di computer, divise per etichetta, e dai corpora etichettati con le risposte delle regole. Oltre ai vettori delle parole legge anche le radici delle parole («scott-» per «scotta» e «scottava»). Riceve la frase già tradotta da `plain.py`. Conosce 214 etichette, contro le 187 di prima: tra queste i problemi e le guide aggiunti dopo il primo addestramento.

Le prove sono due gruppi di 60 frasi nuove, scritte prima dell'addestramento e mai messe nei dati:

- il gruppo 5, usato anche per scegliere come addestrare;
- il gruppo 6, guardato una volta sola.

| | Giuste in automatico | Col pulsante «Intendi…?» giusto | Perse | Sbagliate |
|---|---|---|---|---|
| Gruppo 5, modello vecchio | 47 | 1 | 6 | 6 |
| Gruppo 5, modello nuovo | 43 | 8 | 3 | 6 |
| Gruppo 6, modello vecchio | 46 | 1 | 4 | 9 |
| Gruppo 6, modello nuovo | 41 | 7 | 3 | 9 (8 con il blocco degli ordini negati) |

Il modello da solo, senza regole, sul gruppo 6:

- **vecchio:** prima scelta giusta 46, giusta tra le prime 3 in 49 casi, sicuro e sbagliato 6 volte;
- **nuovo:** prima scelta giusta 42, giusta tra le prime 3 in 55 casi, sicuro e sbagliato 3 volte.

Cosa si legge:

- **Il modello nuovo agisce da solo meno spesso, ma sbaglia meno quando è sicuro.** In più propone molto più spesso il pulsante giusto.
- **Quasi tutti gli errori che restano sono delle regole**, che rispondono prima del modello (per esempio «schermata blu» letta come screenshot). Un modello di riserva non li può correggere.
- **Il limite è nei vettori delle parole:** spezzano le parole italiane in pezzi senza significato («sile·n·zio»). Sulle frasi messe da parte la prima scelta è giusta circa una volta su due. Servirebbero molte più frasi per etichetta, oppure un modello che conosca l'italiano (l'IA grande).

## Il dubbio tra regole e modello e le scelte ricordate (2026-11-30)

Le regole rispondono per prime, quindi il modello non poteva correggere i loro errori. Ora, se il modello è sicuro di un'altra cosa, Mingo chiede con due pulsanti invece di eseguire la risposta delle regole (`classifier.doubts`, `Assistant._doubt`). E quando la persona sceglie un pulsante, Mingo lo ricorda per le stesse parole (`mingo/understanding/learned.py`).

Il criterio: prima scelta del modello ≥ 0,5 e almeno 10 volte più probabile della risposta delle regole, frase di almeno 3 parole. È stato scelto guardando i gruppi 5, 6 e 7, quindi questi numeri non sono una prova pulita. Il gruppo 7 (60 frasi nuove) è stato scritto prima del codice; il primo criterio provato (≥ 0,9 e regole < 0,03) lì non è mai scattato.

| | Risposte sbagliate | Domande in più dove le regole avevano ragione |
|---|---|---|
| Gruppi 5 + 6 + 7, senza il dubbio | 17 | — |
| Gruppi 5 + 6 + 7, con il dubbio | 12 | 3 (su circa 115), sempre con il pulsante giusto |
| Le 2.032 frasi della fotografia del router | — | 3, tutte con un dubbio sensato (scritte piccole o risoluzione, icone) |

Nello stesso passo: «non riesco a leggere», «non le leggo» vanno ora alle scritte piccole come «non ci vedo» (la vista, non la risoluzione).

Cosa resta:

- **Il dubbio scatta solo se il modello è abbastanza sicuro e la sua scelta si può eseguire.** Dei 10 errori delle regole rimasti (senza le frasi da non eseguire), in 7 la prima scelta del modello era giusta. Però era troppo incerta, oppure era un'azione che chiede un dettaglio: «apri la cartella con le cose scaricate» (quale cartella) e «dove ho messo la lettera» (cosa cercare). Il modello non sa darlo.
- **Le scelte ricordate non si possono misurare con frasi scritte a tavolino:** servono le frasi vere di chi usa Mingo.

## Le regole o l'IA? (2026-12-03)

La domanda: togliere le regole a parole chiave e far decidere tutto all'IA (Qwen3-4B, 2-3 secondi), tenendo le regole solo per i comandi corti. Misurato su 273 frasi: i gruppi 5, 6, 7 (problemi del PC) e il gruppo 8 (96 frasi di tutti i giorni, scritte prima di guardare i risultati).

| Come decide Mingo | Giuste | Sbagliate | Chiede | Non capite |
|---|---|---|---|---|
| Prima: regole, poi l'IA | 196 | 50 | 9 | 18 |
| L'IA decide le frasi lunghe (più di 4 parole) | 154 | 101 | 0 | 18 |
| L'IA da sola | 140 | 100 | 0 | 33 |

L'IA da sola sbaglia un'azione una volta su tre: «zittisci il computer» → chiudere un programma, «apri youtube» → cercare un file, «chi ha scritto i promessi sposi» → le cose ricordate. Le regole restano quindi il primo passo. Le correzioni fatte:

- **Le domande per sapere vanno all'IA che risponde** (`router.ASKS_OPINION`): «è vero che…», «che differenza c'è tra…», «conviene…». Di queste prendono solo le regole della conversazione, della memoria, di ogni giorno e dello studio. Prima «spiegami la differenza tra ram e disco» apriva il controllo della velocità del PC.
- **«traduci…: testo»:** il testo dopo i due punti non si legge come un comando («dove si trova la stazione» cercava un file).
- **«ricordami cosa ti avevo detto…»** è una domanda (recall), non una cosa da salvare.
- **«come si scrive qual è»** va allo spelling prima dei problemi della tastiera.
- **La descrizione di `chat` per l'IA:** prima «nessuna delle precedenti», ora cosa vuol dire (cultura generale, consigli, scrivere, tradurre…).
- **L'azione scelta dall'IA si esegue solo se il modello piccolo la ha tra le sue prime 3** (`Assistant._check_ai`). Altrimenti Mingo chiede, con «Nessuna: rispondimi e basta». E un ordine di non fare («non abbassare il volume») non esegue mai niente.

| Sulle stesse 273 frasi | Giuste | Azioni sbagliate eseguite | Chiede | Non capite |
|---|---|---|---|---|
| Prima | 196 | 50 | 9 | 18 |
| Regole corrette + IA nuova | 208 | 44 | 10 | 11 |
| + controllo dell'IA con il modello piccolo | 209 | 14 + 8 risposte dell'IA al posto di un'azione | 22 (+ 9 senza il pulsante giusto) | 11 |

Nessuna delle 2.032 frasi della fotografia del router cambia risposta.

## I comandi semplici: quasi mai sbagliati (2026-12-03)

L'obiettivo: alza il volume, luminosità, screenshot, blocca, spegni, apri un programma… Mingo li deve fare giusti, oppure chiedere, mai sbagliare.

| Cosa non andava | Esempio | Ora |
|---|---|---|
| Le regole conoscevano frasi intere, non i pezzi | «diminuisci la luce dello schermo», «puoi alzare la voce del computer», «è troppo forte, abbassa» | `pcdo._frame`: verbo (alza/aumenta/abbassa/riduci… o più/meno) + cosa (volume, audio, suono, luce, luminosità…) |
| Gli errori di battitura | «alsa il volume», «blocca il compiuter», «svuota il cestinno» | `pcdo._typo_fixed`: solo verso le parole dei comandi, mai una parola italiana vera (`tools/italian`), solo se l'altra metà dell'ordine è scritta giusta |
| Il dubbio del modello piccolo su ordini chiari | «diminuisci l'audio» → «intendi un problema dell'audio?» | `pcdo.is_order`: un ordine detto chiaramente non si mette in dubbio |
| L'IA e il modello piccolo ingannati dal verbo | «abbassa la serranda», «alza la cornetta» → abbassa/alza il volume | un'azione sul PC si esegue solo se la riconoscono le regole; se la vede solo l'IA, Mingo chiede |
| Qualcun altro che fa la cosa | «il vicino alza sempre la musica» | `pcdo._SOMEONE_DOES` |
| Un altro apparecchio | «il volume del telefono è basso» → il problema audio del PC | `problems._OTHER_DEVICE` (non l'hotspot del telefono né il televisore come schermo) |
| «non svuotarlo», «attivami» | «non svuotarlo il cestino» → problema del cestino | il «non» con «-arlo», e «-mi» tolto dal verbo |

Misure (per i gruppi 10 e 11 le frasi sono servite anche a correggere: il numero vero è quello del gruppo 12, scritto dopo e misurato una volta prima dei ritocchi):

| Gruppo | Prima | Dopo |
|---|---|---|
| 10: 150 comandi semplici | 130 giuste, 5 sbagliate, 15 chiede o non capisce | 147 giuste, 0 sbagliate |
| 11: 76 comandi e frasi trabocchetto | 70 giuste, 4 sbagliate (solo regole) | 74 giuste, 2 sbagliate innocue |
| 12: 60 nuove (40 comandi, 20 trabocchetti) | solo regole: 54 giuste, 3 sbagliate | con l'IA: 56 giuste, 1 sbagliata innocua, 2 domande, 1 non capita |
| 5-9: 330 frasi di ogni tipo | 253 giuste, 18 sbagliate | 257 giuste, 14 sbagliate |

Le sbagliate innocue: «chiudi la porta» (Mingo risponde che non c'è nessun programma aperto con quel nome), «apri il cancello» (cerca un file). Le 2.032 frasi della fotografia del router non cambiano.

## La tabella dei comandi del PC (2026-12-03)

Prima ogni azione del PC aveva la sua lista di frasi (le regex `ACTIONS` dei pacchetti): «abbassa la luminosità» sì, «riduci la luce dello schermo» no. Ora c'è anche una tabella unica in `mingo/tools/pcdo.py`, provata dopo le liste:

- `_VERBS`: i tipi di verbo e le loro parole (accendi/attiva/abilita… = on, spegni/disattiva/stacca… = off, riavvia/riaccendi = restart, metti in pausa/stoppa = pause…);
- `_THINGS`: le cose, nell'ordine in cui si provano, e cosa fa a ciascuna ogni tipo di verbo (wifi: on → wifi_on, off → wifi_off; pc: shut → shutdown, restart → restart, lock → lock…);
- il verbo deve essere all'inizio, la cosa subito dopo (in mezzo solo parole vuote: «subito», «un po'», «tutto»…), e dopo la cosa solo una coda innocua («per favore», «tra 10 minuti», «che mi allontano»). Così «spegni la luce del computer», «apri word della tesi», «metti a dormire il bambino» non sono ordini per il PC;
- `_SAID_ALONE` e `_ALONE`: le richieste senza verbo («prossimo brano», «quanta carica ho?») e in una parola («spegniti»).

Le liste restano davanti alla tabella perché sono verificate sulle 2.032 frasi della fotografia del router: nessuna cambia. Un nuovo modo di dire un comando è una parola in più nella tabella. Velocità: 0,2 ms a richiesta.

Sono stati corretti nello stesso passo, per tutte le azioni del PC:

- un'opinione o una domanda non è un ordine («mi piace la modalità scura», «la modalità scura fa bene agli occhi?»): prima metteva il tema scuro;
- un ordine per un altro apparecchio non è per il PC («metti in pausa il film in tv», «alza il volume della radio»);
- «spegni» il PC solo con spegni/arresta/chiudi («stacca il computer» è staccare la spina), «tutto» si riduce a icona solo con «riduci a icona/minimizza» («abbassa tutto» non è il desktop);
- «ferma spotify» resta «chiudi Spotify», come voleva tests/test_skills.py.

| Gruppo | Prima | Dopo |
|---|---|---|
| 13: 138 frasi, tutte le 30 azioni + trabocchetti (scritte prima del codice; usate poi per due ritocchi) | 103 giuste, 11 sbagliate, 24 non capite | 133 giuste, 4 sbagliate, 1 non capita |
| 14: 90 frasi scritte dopo la tabella, misurate una volta | 79 giuste, 8 sbagliate, 3 non capite | 86 giuste (con la domanda alla risposta dell'IA), 4 sbagliate |
| 135 frasi trabocchetto con i verbi dei comandi | — | nessuna diventa un'azione del PC |
| Gruppi 10-14 insieme (514 frasi) | — | 498 giuste, 5 non capite, 11 sbagliate: 10 innocue (una ricerca di file, «non trovo nessun programma "porta"») e uno screenshot |

Quello che resta: oggetti di casa presi per file o programmi («apri il garage» cerca un file, «chiudi il gas» cerca un programma aperto con quel nome).

## La forma della richiesta (2026-12-03)

Gli errori che restavano non dipendevano da cosa si chiede, ma da come lo si chiede. Le regole dei pacchetti conoscono l'ordine all'imperativo («cerca la bolletta»). Il modo gentile, la domanda o il desiderio cadevano invece una volta su due: «potresti cercarmi la bolletta?», «mi trovi la bolletta?», «vorrei che mi trovassi la bolletta», «ho bisogno di trovare la bolletta», «cercare la bolletta». Sul gruppo 15, solo regole:

| Forma | Giuste prima |
|---|---|
| ordine diretto | 53 su 59 |
| puoi / potresti / riusciresti… | 21 su 45 |
| vorrei / ho bisogno di / devo… | 15 su 38 |
| «mi trovi…?», «me la apri…?» | 8 su 13 |

Invece di aggiungere le varianti in ogni regex di ogni pacchetto, c'è un passo unico prima delle regole, `mingo/understanding/asking.py`.

- **`as_order`** riscrive il modo di chiedere come l'ordine che le regole conoscono. Esempi: «potresti cercarmi la bolletta?» → «cerca la bolletta», «me la apri la cartella?» → «apri la cartella», «vorrei che ti ricordassi che…» → «ricordati che…», «non voglio che apri word» → «non aprire word». Cambia solo il modo di chiedere: quello che si chiede (il nome di un file, un fatto) resta com'è stato detto.
- **Come sono fatti i verbi:** ogni verbo è una riga in `VERBS` (infinito e imperativo). Da questi si costruiscono le altre forme: cercarmi, cerchi, cercheresti, cercassi…
- **Cosa resta com'è:**
  - una domanda per sapere («devo spegnere il computer ogni sera?»);
  - un racconto («devo mandare la foto ma non so come si fa»);
  - cosa sa fare Mingo («sai aprire i pdf?»);
  - «ti ricordi…?»;
  - l'aiuto per farlo da sé («mi aiuti a…», cioè la guida).
- **`router.route` prova prima l'ordine, poi la frase com'è.** Se l'ordine non porta a niente, nulla cambia rispetto a prima. Fa eccezione la richiesta che è una lezione: «voglio togliere quel programma» resta la guida, non diventa «togli».
- **Un ordine di non fare** («non aprire word», «non devi alzare il volume», «non voglio che fai uno screenshot») non esegue niente (`asking.says_not` → `dont_act`). Prima queste frasi andavano all'IA, o facevano proprio l'azione. Fa eccezione solo «non dire…»: «non dire niente a nessuno, il codice è 4581» è un fatto da ricordare.
- **Le parole di cortesia all'inizio** («per piacere», «gentilmente», «buongiorno caro,») ora si tolgono tutte (`router.POLITE_START`).
- **Due richieste in una frase** (`asking.splits`, `router.route_many`, `Assistant._run_many`): ogni pezzo viene capito da solo e le risposte si uniscono in una (`answer.together`). Esempi: «apri spotify e alza il volume», «che ore sono e che tempo fa?», «spegni il wifi e il bluetooth» (il verbo detto una volta vale per tutti e due). La frase si divide solo se:
  - il primo pezzo è una richiesta che finisce lì (un'azione, una domanda con la sua risposta: `ENDS_THERE`);
  - un pezzo detto senza verbo è dello stesso tipo del primo;
  - un'azione del PC dentro una frase lunga è detta come ordine (`pcdo.is_order`);
  - il secondo pezzo è una richiesta vera (non in `NOT_ASKED`): non un saluto, un «non fare», né «scrivi ciao». «Scrivi ciao» scrive nella finestra che c'era davanti, e subito dopo «apri chrome» è ancora quella di prima, magari un documento.

  Restano intere, ad esempio:
  - «ricordami di comprare il pane e il latte»;
  - «cerca il file di mario e luigi»;
  - «metti in ordine il desktop e i download»;
  - «fai uno screenshot e mandalo sul telefono»: il «-lo» si appoggia al primo pezzo;
  - «spegni il bluetooth e il wifi non va»;
  - «è comparsa una schermata blu, poi riavvia»;
  - «apri chrome e scrivi ciao»: apre solo Chrome, come prima.

  Una richiesta ripetuta si esegue una volta sola: «metti in pausa la musica e il video» premuto due volte farebbe ripartire la musica. Con due conferme («sì vai») nella stessa risposta, «sì» non preme nessuno dei due pulsanti. Il «poi», l'«anche» che uniscono le richieste non fanno pensare alla conversazione (`asking.unjoined`): prima, dopo una prima risposta, «quanto fa 12 diviso 4 e poi quanto fa 7 per 8» andava all'IA con la conversazione e tornava «Non ho capito il calcolo».

Misure. Le frasi sono state scritte prima del codice. Il gruppo 15 è servito anche a correggere. Il numero vero è quello del gruppo 16, misurato una volta sola a lavoro finito.

Cosa vuol dire «prima»: senza il nuovo passo. I piccoli ritocchi alle regole fatti nello stesso lavoro ci sono già e valgono 2 frasi sul gruppo 15:
- «cerca chi ha vinto…» è una ricerca su internet (`everyday.rule_web_question`, provata dopo i controlli del PC: «cerca cosa rallenta il computer» resta il controllo di Mingo);
- «è meglio…?» è una domanda per l'IA;
- «ritrova»;
- le parole di cortesia.

Per il percorso intero, la risposta dell'IA (Qwen3-4B) è stata raccolta una volta per ogni frase. Le risposte sono le stesse prima e dopo.

| Gruppo | Prima | Dopo |
|---|---|---|
| 15: 204 frasi di ogni forma (usate anche per correggere), solo regole | 127 giuste, 57 non capite, 14 sbagliate, 6 a metà | 181 giuste, 17 non capite, 5 sbagliate, 1 a metà |
| 15, regole + IA | 160 giuste, 33 sbagliate, 6 a metà, 5 non capite | 188 giuste, 13 sbagliate, 1 a metà, 2 non capite |
| **16: 123 frasi nuove, misurate una volta**, solo regole | 64 giuste, 38 non capite, 14 sbagliate, 7 a metà | 99 giuste, 19 non capite, 5 sbagliate |
| **16, regole + IA** | 86 giuste, 29 sbagliate, 7 a metà, 1 non capita | **110 giuste, 13 sbagliate** |
| 5-15: 1.054 frasi, solo regole, con e senza il nuovo passo | 870 giuste, 46 sbagliate, 132 non capite | 920 giuste, 37 sbagliate, 91 non capite; nessuna peggiora |

Dettagli sulle misure:
- Nel percorso intero l'azione scelta dall'IA è contata come eseguita. Nel Mingo vero `_check_ai` chiede quando il modello piccolo non è d'accordo, quindi alcune delle sbagliate diventano domande.
- Fotografia del router (2.057 frasi + 50 seguiti): cambiano solo «non alzare il volume» e «non mi bloccare lo schermo», che prima andavano all'IA e ora non fanno niente.
- Le parole che `heard` legge dalle regole passano da 2.267 a 2.271. Tra le nuove: «cortesia» e «gentilmente».
- Dopo le misure, una revisione del codice ha trovato e corretto tre casi, ciascuno con il suo test in `tests/test_asking.py`: «non voglio che fai uno screenshot» faceva lo screenshot; «cerca cosa rallenta il computer» andava su internet; «apri chrome e scrivi ciao» scriveva nella finestra di prima. La fotografia del router non cambia.
- Velocità: `as_order` + `splits` sotto 1 ms a frase. Una frase doppia costa 1-2 ms. Una frase da 8 pezzi costa 26 ms. Oltre 40 parole la frase non si divide, perché è un testo dettato.

Quello che resta, sul gruppo 16:
- un pronome che si appoggia a un pezzo prima («mia nipote mi ha mandato la ricetta, me la cerchi?»);
- un errore di battitura nel verbo del modo di chiedere («puoi acendere il wifi»);
- un desiderio su una cosa invece di un ordine («desidero che il volume sia più basso»);
- l'IA che usa le cose ricordate per domande di cultura generale («quanti anni ha il papa», «chi ha scritto i promessi sposi»).

Restano anche buchi di singole regole, lasciati apposta perché il lavoro era sul modo di chiedere. Esempi: «annulla l'ultima cosa che hai fatto», «tutto quello che dice il professore», «mandami sul cellulare…».

## L'IA legge le richieste, le parole chiave sono una scorciatoia (2026-12-08)

La decisione: capire deve essere compito dell'IA, non delle frasi già scritte. Se una richiesta è detta in un modo nuovo, Mingo non deve sbagliare. Le parole chiave servono solo a fare prima. Il tempo accettato è 2-3 secondi. Le risposte scritte (guide, controlli del PC) restano come sono.

Come funziona: passo 6b di [flusso-richiesta.md](../flusso-richiesta.md).

- Le regole decidono da sole solo quando la frase non si legge in altro modo:
  - un ordine del PC detto chiaro;
  - 3 parole o meno;
  - «non fare»;
  - un testo da correggere.
- Per il resto l'IA (Qwen3-4B Instruct 2507) sceglie un numero da un elenco corto:
  - la lettura delle regole;
  - fino a 3 ipotesi del modello minuscolo;
  - «rispondere a parole»;
  - 0, nessuna.

  Nelle frasi di prova la risposta giusta è in questo elenco 96 volte su 100 (1.072 frasi dei gruppi 5-16). Il modello minuscolo da solo ci arriva 79 volte su 100.
- L'IA non scrive: si legge solo il primo token della sua risposta e quanto è sicura (logprobs).

Le misure sono state fatte su:
- **Sviluppo:** 74 frasi nuove, scritte per questo lavoro e usate per correggere.
- **Gruppi 5-8:** 276 frasi, usate anche loro per correggere.
- **Prova chiusa:** 132 frasi nuove, scritte prima e misurate una volta sola a lavoro finito.

Il PC di prova: Windows, 14 thread, 8 usati dall'IA.

| Versione | Sviluppo (74) | Gruppi 5-8 (276) |
|---|---|---|
| Prima: regole, poi l'IA solo se non capiscono | 65 giuste, 5 sbagliate, 2 non capite | 213 giuste, 16 sbagliate, 20 chiede con il pulsante giusto, 16 non capite, 7 a parole invece di un'azione |
| IA in due domande: prima «strumento o parole?», poi il numero | 61 giuste, 10 a parole invece di un'azione | 232 giuste, 13 sbagliate, 24 a parole invece di un'azione |
| **IA in una domanda, «rispondere a parole» come ultima scelta (tenuta)** | **67 giuste, 3 sbagliate, 3 chiede giusto, 0 non capite** | **237 giuste, 24 sbagliate, 6 chiede giusto, 1 non capita** |

**Prova chiusa (132 frasi, una volta sola):**

| | Giuste | Sbagliate | Chiede giusto | Non capite | A parole invece di un'azione |
|---|---|---|---|---|---|
| Prima | 106 | 10 | 5 | 7 | 2 |
| Adesso | **115** | 11 | 3 | 1 | 1 |

Delle 132 frasi, 14 migliorano e 5 peggiorano.

- **Migliorano:**
  - le domande di cultura generale, che prima l'IA mandava ai ricordi («chi ha inventato la radio?», «quanti anni ha il papa?»);
  - diversi problemi del PC detti in modo nuovo («sento un ronzio strano dentro il pc», «la ventola fa un casino e il computer scotta»).
- **Peggiorano:**
  - tre casi in cui l'IA sceglie un'azione vicina a quella che le regole avevano già letto giusta: «passare da una finestra all'altra» → navigazione in incognito; «come si cambia la password» → problema della password; «le lettere dopo spariscono» → tastiera;
  - «annulla quello che hai appena fatto»: Mingo chiede invece di annullare;
  - una data storica, a cui l'IA risponde a parole.

Velocità sulla prova chiusa: mediana 1,65 s, 9 su 10 sotto 2,03 s. Quando l'IA dice «nessuna» (circa 2 volte su 100), Mingo fa la domanda di prima, con tutte le azioni. Quella domanda è lunga e può costare fino a 18 s se il server l'ha tolta dalla memoria.

Cosa è stato provato e scartato:
- **«Tipo» A/B in una domanda a parte.** L'IA mandava a parole troppe cose: il meteo, le conversioni, le truffe, il «come si fa».
- **La lista di quello che Mingo sa fare solo con le sue azioni** (ora, meteo, file, ricordi) nelle istruzioni. Sistemava il meteo ma rovinava altre frasi: 301 giuste contro 306.
- **Un peso in più alla lettura delle regole.** Solo 4 frasi su 350. Quando l'IA va contro le regole è quasi sempre sicurissima: e^7-e^18 volte.
- **«0» all'inizio o tolto.** Peggio.

Due ritocchi tenuti:
- **La spiegazione di «rispondere a parole» sta nelle istruzioni, non nell'elenco.** Le istruzioni il server le ha già lette, quindi l'elenco si accorcia di circa 35 token, cioè 0,6 s in meno a richiesta. Sui gruppi 5-8 e sullo sviluppo le giuste sono anche di più: 310 contro 306, e 32 sbagliate contro 36. È una simulazione sulle probabilità registrate, fatta insieme alle due descrizioni corrette qui sotto.
- **Due descrizioni delle azioni sono state corrette:** `space` dice anche «vedere quanto spazio c'è»; `calc` dice «più, meno, per, diviso, percentuali», così le conversioni vanno a `convert`.

Il modello piccolo (Qwen3-1.7B, sui PC fino a 11,5 GB di RAM) risponde spesso «0», e allora Mingo fa come prima. Misurato con il percorso intero, stesse frasi, stesso server (`-c 4096`):

| Modello piccolo | Sviluppo (74) | Gruppi 5-8 (276) | Tempo (mediana) |
|---|---|---|---|
| Modo di prima | 62 giuste, 5 sbagliate, 3 non capite | 210 giuste, 21 sbagliate, 22 non capite | 0,01 s |
| IA che sceglie | 63 giuste, 4 sbagliate, 3 non capite | 217 giuste, 18 sbagliate, 19 non capite | 0,7 s |
| IA che sceglie, senza «0» | 47 giuste, 22 a parole invece di un'azione | non misurato | 0,6 s |

Guadagna 8 frasi su 350 per 0,7 s in più su questo PC veloce. Sui PC deboli, dove si usa il modello piccolo, l'attesa sarebbe di qualche secondo. Lì quindi resta il modo di prima, senza aspettare l'IA: `LocalLLM.status()["chooses"]`. Per accenderla anche lì basta togliere quella condizione.

Memoria: llama-server tiene in RAM le richieste già lette, fino a 8 GB se non gli si dice niente. Il server di prova è arrivato a 7,3 GB dopo poche centinaia di richieste. Ora Mingo lo avvia con `--cache-ram 256`.

Cosa resta:
- frasi su cose che non sono il PC lette come problemi del PC: «il telefono non si carica» → batteria, «la caffettiera perde acqua»;
- azioni vicine scelte con sicurezza: microfono e audio, tastiera e lingua della tastiera;
- spegnere e sospendere detti in modo nuovo: queste azioni non sono mai tra le scelte dell'IA, perché sono rischiose.

### Riaddestramento del modello minuscolo sul surriscaldamento (2026-12-08)

Il modello minuscolo leggeva il surriscaldamento come lentezza o come informazioni sul PC:
- «il pc scotta» → informazioni sul PC;
- «la ventola va a mille» → velocità del PC;
- «il computer è rovente» → velocità del PC.

Sono state aggiunte 13 frasi a `fix_pc:overheat` in `packaging/data/frasi_di_tutti.txt`. Nessuna è uguale a una frase delle prove. Poi il modello è stato riaddestrato con `packaging/train_classifier.py`, sui vettori di minishlab/blink-multilingual-64M (revisione be0565f, licenza MIT).

| Misura | Prima | Dopo |
|---|---|---|
| Prova a parte, scritta prima di aggiungere le frasi (17: 8 surriscaldamento, 5 lentezza, 4 rumori) | prima scelta giusta 9 (surriscaldamento 2 su 8), tra le prime 3 14 | 13 (surriscaldamento 6 su 8), tra le prime 3 16; lentezza e rumori uguali |
| Sviluppo e gruppi 5-16 (1.072 frasi), modello da solo | prima scelta 79,5%, prime 3 91,2%, regole o prime 3 95,8%; sicuro e sbagliato 9 | 79,9%, 91,1%, 95,8%; sicuro e sbagliato 13 |
| Gli «Intendi…?» del dubbio (`classifier.doubts`), stesse frasi | 46 | 46 |
| Prova chiusa (132), IA grande che sceglie | 115 giuste, 11 sbagliate | 114 giuste, 12 sbagliate |
| Prova chiusa (132), modello piccolo, modo di prima | 105 giuste, 8 sbagliate | 106 giuste, 9 sbagliate |

Alcune cose cambiano.

**La temperatura** scelta dall'addestramento passa da 0,65 a 0,60, quindi il modello è più sicuro di sé:
- le risposte «sicure» (≥ 0,95) e giuste passano da 406 a 472;
- le sicure e sbagliate passano da 9 a 13. In tutte e 4 le nuove le regole hanno già la risposta giusta, oppure la frase contiene due richieste. Il modello da solo agisce solo quando le regole non capiscono.

**I dubbi:**
- spariscono due dubbi sbagliati sul surriscaldamento («il computer scotta e la ventola va a tutta forza»);
- ne compaiono due nuovi, anche loro sbagliati: «iberna il computer» (le regole: sospendi) e «come sta la batteria» (le regole: livello della batteria).

La prova chiusa qui non è più chiusa: era già stata usata per la decisione sopra. Serve solo a vedere che il riaddestramento non la peggiora. L'unica frase che cambia è «la mia stampante vecchia l'ho buttata», che adesso finisce nella guida della stampante.

### L'IA si accende mentre scrivi (2026-12-08)

L'IA si spegne dopo 10 minuti senza richieste, per lasciare la memoria al PC. La prima richiesta dopo una pausa aspettava che si accendesse e leggesse le sue istruzioni. Ora l'IA grande si accende appena si comincia a scrivere nella chat o si preme il microfono (`Assistant.warm_ai`, `/api/warm`). Se è già accesa, il conto dei 10 minuti riparte. Quella piccola, sui PC deboli, non si accende in anticipo: lì le richieste non la aspettano.

Misurato con il motore vero (`LocalLLM`, gli stessi parametri di Mingo), 3 frasi:

| Prima richiesta dopo una pausa | Attesa |
|---|---|
| IA spenta | 6,7-7,3 s |
| IA accesa mentre scrivi, invio dopo 2 s | 4,6-5,1 s |
| invio dopo 4 s | 3,3-3,7 s |
| invio dopo 8 s | 1,3-1,7 s, come con l'IA già accesa |

Il rovescio: chi scrive o parla per un comando sicuro («alza il volume») accende l'IA anche se non serve. Resta accesa 10 minuti, solo sui PC con più di 11,5 GB. Misurata appena accesa: 4,7 GB di memoria in uso, di cui 2,5 GB sono il file del modello letto dal disco (2,5 GB privati).

### Le trappole: «spegni il gas» non è il PC (2026-12-08)

Le prove di prima avevano poche frasi che non riguardano il PC. Nei gruppi 9-16 ce ne sono molte: «spegni il gas», «blocca la porta», «la batteria della macchina è scarica». Sulle 121 frasi di quei gruppi che le regole non leggono, l'IA che sceglie sempre faceva peggio del modo di prima: 46 giuste contro 61, 41 sbagliate contro 24. Era sicurissima anche quando sbagliava: «blocca la porta» → «un programma è bloccato», al 99,6%.

Guardando frase per frase le 482 frasi di prima, quando le regole hanno una lettura l'IA che la cambia peggiora più di quanto migliora: 9 frasi migliorano, 18 peggiorano. Quasi tutte sono azioni vicine: microfono e audio, tastiera e lingua della tastiera, «passare da una finestra all'altra» → navigazione in incognito.

Tre cambi:
- **«PC:» davanti alle letture che riguardano il computer** (`catalog.choice`): i suoi problemi, i suoi comandi, le guide tranne quelle sulle truffe, la pulizia. Le istruzioni dicono che vanno bene solo se la richiesta parla del computer, anche quando le parole sono le stesse.
- **Regole e modello minuscolo d'accordo: niente IA** (`Assistant._sure`). Se il modello minuscolo, leggendo tutta la frase, trova la stessa cosa delle regole, Mingo agisce subito. Non vale per i comandi del PC, dove i verbi ingannano tutti e due («abbassa la serranda»): lì decide l'IA.
- **«A parole» e «nessuna»** (`Assistant._choose`):
  - se le regole hanno letto un'azione, «a parole» non la scavalca: nei 4 casi misurati (meteo, truffe al telefono) avevano ragione le regole;
  - se le regole non leggono niente, «nessuna» vuol dire rispondere a parole. Prima partiva la domanda con tutte le azioni, che costava fino a 17 s e su 34 frasi ne ha capite 19, contro 31 rispondendo a parole.

Provati e scartati, sulle 121 frasi senza lettura e sulla prova di prima:
- la regola «solo cose del PC» scritta nelle istruzioni, senza «PC:» nell'elenco: le trappole migliorano (83-85 giuste), ma il meteo, i ricordi e il riassunto della lezione finiscono a parole;
- l'IA solo quando le regole non leggono niente: 526 giuste su 603;
- chiedere ogni volta che l'IA e le regole non sono d'accordo: 485 giuste e 67 domande con il pulsante giusto, cioè una domanda ogni 8 richieste.

**603 frasi** (sviluppo 74, prova di prima 132, gruppi 5-8 276, gruppi 9-16 senza lettura 121), codice vero:

| Versione | Giuste | Chiede giusto | Sbagliate | Chiede senza | Non capite | A parole invece |
|---|---|---|---|---|---|---|
| Modo di prima | 450 | 29 | 56 | 13 | 43 | 12 |
| IA che sceglie sempre (commit e6a19c0) | 464 | 14 | 81 | 31 | 8 | 5 |
| **Adesso** | **538** | 9 | **31** | 6 | 0 | 19 |

Su queste frasi sono state scelte le modifiche, quindi non bastano. La prova vera sono **80 frasi nuove** (`trappole.txt`): 40 che non riguardano il PC («chiudi il cancello del giardino», «il campanello non suona») e 40 richieste vere dette in modo nuovo. Sono state scritte prima di provare le varianti, nessuna è uguale a una frase già usata, e sono state misurate una volta sola:

| | Giuste | Sbagliate | Non capite | Trappole giuste (su 40) | Richieste vere giuste (su 40) |
|---|---|---|---|---|---|
| Modo di prima | 45 | 20 | 12 | 10 | 36 |
| IA che sceglie sempre | 41 | 34 | 2 | 6 | 36 |
| **Adesso** | **63** | **16** | 0 | **25** | **38** |

Tempi:
- sulle frasi di prima: metà delle richieste in 0,02 s, 9 su 10 sotto 2,2 s, perché l'IA serve solo quando regole e modello minuscolo non sono d'accordo;
- sulle frasi che le regole non leggono: mediana 1,65 s;
- la domanda lenta con tutte le azioni non è partita in nessuna delle 683 frasi.

La scorciatoia nuova (regole e modello minuscolo d'accordo) ha deciso 251 richieste vere e ne ha sbagliate 3.

Cosa resta:
- **15 trappole su 40 fanno ancora partire un'azione.**
  - 6 passano dalla scorciatoia, dove regole e modello minuscolo cadono sulla stessa parola: «il cellulare non prende il wifi di casa» → il controllo di internet, «il campanello non suona» → l'audio.
  - 1 passa dagli ordini del PC: «svuota il secchio della differenziata».
  - Queste 7 il modo di prima le sbagliava allo stesso modo.
  - Le altre 8 le decide l'IA. In 7 casi sceglie la lettura sbagliata delle regole, che è sempre la prima dell'elenco.
- Queste azioni sono guide e controlli, o chiudere un programma che non c'è. «Svuota il secchio» chiede conferma prima di svuotare il cestino.
- **A parole invece di un'azione:** 19 su 603. Per esempio «la stampante stampa tutto a righe» o «mettilo a dormire il computer»: sospendere è rischioso e non è mai tra le scelte dell'IA.

## Il contesto, tutte le azioni per l'IA, e una domanda quando non è sicura (2026-12-24)

Cosa non andava, visto nel codice e su frasi nuove scritte prima di cambiare qualcosa:
- l'IA che sceglie vedeva 38 delle 63 azioni: mancavano per esempio la città del meteo, il controllo dei link, la privacy, «cosa hai fatto», svuotare una cartella. Il modello minuscolo conosceva 40 tipi di azione: quando le regole leggevano male, l'azione giusta non era tra le scelte dell'IA;
- 4 descrizioni dicevano un'altra cosa: «riassumere una pagina» sembrava leggere lo schermo, «mandare al telefono» un file (è un messaggio scritto: i file passano da Drive);
- una richiesta che continua quella di prima («e domani?», «ancora», «anche excel», «no, intendevo il desktop») veniva letta da sola;
- sotto 0,9 di sicurezza l'IA indovinava, e sbagliava.

Cambi:
- **11 azioni in più per l'IA** (SKILLS dei pacchetti) e 4 descrizioni corrette (`catalog.SAID`);
- **modello minuscolo riaddestrato** con 20 azioni nuove: 234 etichette invece di 214, circa 250 frasi nuove in `frasi_di_tutti.txt` (nessuna uguale o quasi uguale a una frase di prova);
- **le regole** che leggevano male: un link dopo i due punti, «tieni questo indirizzo», «le foto ripetute», la città del meteo, il documento aperto «che ho aperto in word», «più gentile», «cerca di…», «scrivere parlando», «posso aprire questo link?», «ti ricordi quando…», «rimetti i file come prima», «c'è un file che si chiama lettera…», il modo di riscrivere letto nel testo incollato invece che nella richiesta; dopo la prova finale, «fammi un riassunto di questa pagina» e «voglio dettare un testo»;
- **il contesto** ([flusso-richiesta.md](../flusso-richiesta.md), passo 4d): l'IA riscrive la richiesta intera con gli ultimi scambi, poi Mingo la capisce come sempre;
- **una domanda invece di un'azione sbagliata** (passo 6b): quando l'IA è sicura meno di 0,9, e quando il modello minuscolo è sicuro (≥ 0,9) di un'altra azione rispetto a quella dell'IA (non per i comandi del PC, non quando l'IA risponde a parole o tiene la lettura delle regole);
- senza IA il modello minuscolo non mette in dubbio quello che le regole leggono da un indirizzo web (`classifier.ON_A_LINK`);
- «fallo tu» dopo una guida fa la cosa; dopo un'azione già fatta lo dice, invece di rispondere «non posso toccare il PC».

Misure con l'IA vera (Qwen3-4B), codice vero, in una cartella di prova. Le frasi di sviluppo sono servite a scegliere i cambi; quelle di prova sono state misurate una volta sola, alla fine:

| | Sviluppo (161) | 424 frasi di dicembre | Dialoghi di sviluppo (32 turni) | **Prova (155)** | **Dialoghi di prova (24 turni)** |
|---|---|---|---|---|---|
| Prima | 137 giuste, 22 sbagliate, 2 domande | 407 / 9 / 8 | 23 | 134 giuste, 21 sbagliate | 17 |
| **Adesso** | **152 / 6 / 3** | **407 / 8 / 9** | **31** | **142 giuste, 9 sbagliate, 4 domande** | **21** |

Nessuna frase è peggiorata, su nessun insieme. Delle domande, quelle con l'azione giusta tra i pulsanti: 3 su 3, 8 su 9, 2 su 4. Nei dialoghi un turno di meteo conta solo se arriva il meteo (non «mi serve la città»), un conto se il numero è giusto.

Provati e scartati:
- chiedere ogni volta che il modello minuscolo è sicuro di altro: sulle 424 frasi l'IA aveva ragione 5 volte su 5, quasi sempre trappole sui comandi del PC («il computer si riavvia continuamente» → riavvia);
- chiedere anche quando l'IA risponde a parole: «dove era nato?» dopo Garibaldi diventava «Intendi: dove ho messo un file?»;
- chiedere quando l'IA scavalca le regole con un'ipotesi debole del modello minuscolo: 3 errori in meno, ma 4-5 risposte buone diventavano domande («il computer si blocca», «dove trovo il tasto per spegnere»);
- una regola per «cartella clinica»: il modello minuscolo e l'IA sceglievano comunque di creare la cartella.

Cosa resta:
- l'IA da 4B a volte sceglie male anche con la lettura giusta per prima nell'elenco: «ti ricordi quando è il compleanno di Luca?» → ricordare un fatto; «rimetti i file come erano prima» → la guida su come annullare; «cosa ti ricordi del veterinario?», «chi può vedere quello che ti scrivo?» → a parole;
- nella prova: «cambia la città del meteo con Napoli», «voglio il meteo di Palermo d'ora in poi» → il meteo invece della città; «guarda su google quando apre l'ufficio postale», «scrivi quello che dice il professore» → a parole; «fai ripartire» dopo la musica in pausa non si appoggia alla conversazione; «e per 2?» dopo «100 meno 35» faceva 30 (dopo la prova le istruzioni hanno un esempio con il risultato di prima: «e diviso 2?» → «quanto fa 84 diviso 2?»);
- le correzioni fatte dopo la prova finale non sono misurate su frasi nuove.

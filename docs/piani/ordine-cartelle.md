# Mettere in ordine nelle cartelle della persona

Stato: **fatto** (2026-12-09). Codice: `mingo/packages/files/user_style.py` (legge le cartelle), `organize.py` (`user_place`, sceglie), `__init__.py` (`_style_question`, le domande della prima volta).

## Il problema

Chiesto «metti in ordine il desktop», Mingo voleva mettere tutti e 9 i file in una cartella nuova «Scuola e corsi», accanto alla cartella «scuola › 1 anno › biologia, matematica» che la persona si era appena fatta. Tre motivi:
- guardava solo le cartelle principali, e solo quelle con dei file dentro: «scuola» era vuota, «1 anno» e «biologia» erano troppo in basso;
- confrontava le parole esatte: «Ricette» e «ricetta» erano parole diverse, quindi «ricetta tiramisù» finiva in «Salute»;
- l'IA metteva in una categoria anche le note e le liste: «fiture mingo da aggiugnere.md» finiva in «Scuola e corsi».

## Come guarda adesso

Come una persona, un piano alla volta, per non girare tutto il disco:
1. **i nomi delle cartelle principali** di Documenti, Desktop e Immagini, anche vuote: «Ricette» per «ricetta tiramisù», «Auto» per «bollo auto». Singolare e plurale sono la stessa parola (`user_style.words`). Se due nomi vanno bene, decide l'argomento: «ricetta medica» va in «Medico», non in «Ricette»;
2. **nel dubbio, quello che c'è dentro**, solo il primo strato: «Casa» contiene la cartella «Bollette», «Lavoretti» contiene «ripetizioni marzo» e «ripetizioni aprile». Una parola sola in un file solo non basta («appunti latino» non dice che anche «appunti» va lì);
3. **l'argomento nel nome della cartella**: «scuola» per gli appunti; se non c'è, una parola dell'argomento («Università», «Medico»);
4. poi **scende solo nella cartella scelta** e ripete 1 e 2, leggendo anche il testo del file: «scuola › 1 anno › biologia». Se nessuna sottocartella va bene, il file resta lì, con due eccezioni (decise con l'utente il 2026-12-09):
   - **l'ultimo anno**: se la cartella non ha file sciolti e contiene una serie di anni o classi («1 anno», «2 anno»; «Primo_anno»; «Terza», «Quarta»; semestri), il file va nell'ultimo: chi ha solo «1 anno» è al primo anno, chi ha anche «2 anno» è al secondo (`_latest`). Non per gli anni come «2023» (una bolletta vecchia finirebbe nell'ultimo) e non per una cartella qualsiasi: «Lavoro» con dentro solo «Archivio» non porta in «Archivio»;
   - **la materia che manca**: se le sottocartelle sono quasi tutte materie («biologia», «matematica») e il nome del file, o se no il testo, nomina un'altra materia sola, Mingo fa la sua cartella accanto, nello stesso stile: «tema storia» → «scuola › 1 anno › storia» (`_missing_subject`, `SUBJECTS`: materie di scuola e università). «Annulla» la toglie.

Non sono cartelle della persona: quelle dei programmi (codice, impostazioni, collegamenti), quelle che fa Windows («Screenshot», «Rullino»), «temp», «backup» e le «Nuova cartella». Quello che la persona ha insegnato («ricorda che le bollette sono in …») vale prima di tutto.

## La ricognizione: come la persona tiene ogni cartella

Chiesto dall'utente il 2026-12-09: Mingo deve capire da solo come sono divise le cartelle, non sentirselo spiegare caso per caso. `recon.py`: la prima volta che Mingo entra in una cartella della persona e i nomi non bastano, l'IA guarda il nome, le cartelle dentro e qualche file, e dice di che argomento è, come sono divise le cartelle dentro (materia, cliente, viaggio, persona…) e, se sono periodi, qual è quello di adesso. Mingo lo scrive in `Ordine.md`, nella sua memoria (`Documenti\Mingo`), e le volte dopo non lo richiede finché le cartelle dentro non cambiano; la persona può correggere la riga. Poi:
- **periodi**: se le cartelle dentro hanno un numero («1 anno», «2 anno»; «2025», «2026») e l'IA dice che sono periodi, le cose nuove vanno in quello di adesso, prima di guardare i nomi: con «2 anno», «appunti biologia» va nel secondo anno e non in «1 anno › biologia». Senza l'IA, una serie di anni scolastici porta all'ultimo (`_latest`);
- **cartelle divise per qualcosa**: se nessun nome va bene, l'IA dice di quale materia, cliente, fornitore è il file, e Mingo lo mette lì o fa la cartella nuova accanto alle altre, scritta come loro («storia» accanto a «biologia», «Kerakoll» accanto a «Mapei»); «nessuna» → il file resta nella cartella sopra;
- **due cartelle per lo stesso argomento** («Scuola Rodari» e «Corsi aggiornamento», tutte e due «Scuola e corsi»): decide quello che c'è nel testo del file, invece di fare una cartella nuova «Scuola e corsi» accanto.

Provato e tolto: un anno nuovo ancora vuoto tenuto come quello prima («2 anno» per materia come «1 anno»). L'IA ha risposto «1 anno» e Mingo avrebbe fatto «2 anno › 1 anno».

## Le domande della prima volta

La prima volta che si chiede di mettere in ordine, Mingo chiede, una domanda alla volta e solo quando serve:
- «Hai già delle cartelle tue: … Quando un file è proprio di una di queste, lo metto lì dentro?», se ne ha;
- «I file sparsi sul desktop che non vanno in una tua cartella, dove li metto?» (sul desktop in cartelle, o in Documenti), quando si riordina il desktop.

Le risposte restano in `Settings.tidy_style`; «Cambia come ordino» nell'anteprima le rifà. Nell'anteprima ogni gruppo ha una × a destra (idea dell'utente, 2026-12-09): «questo no», quei file restano dove sono e «Metti in ordine» sposta gli altri (`act_organize_drop`). Il riordino automatico di Download non chiede mai: usa le risposte, se ci sono.

## L'IA

Fa una cosa sola: dice di cosa parla un documento che nome e parole non riconoscono (`_ask_ai`). Non sceglie più la cartella: provata a scegliere tra le cartelle della persona, prendeva quasi sempre la prima dell'elenco e non diceva mai «nessuna» (14 errori su 44, fino a 47 s). Per essere veloce:
- **si ricorda cosa ha detto di ogni file**, finché il file non cambia (`_AI_SAID`): rifare il piano, per esempio dopo «Cambia come ordino», non le chiede niente;
- **lo stesso documento in un altro formato va con lui**: «tema storia.pdf» e «.txt» seguono «tema storia.docx», con una domanda sola;
- **non le chiede mai dei file di testo semplice** (.txt, .md): quasi sempre sono appunti scritti a mano. Vanno in una cartella solo se le loro parole dicono cosa sono. Su note e liste l'IA sbagliava tutte le volte, ed era sicura al 96-100% («lista spesa» → Acquisti, «password wifi» → Casa);
- **con l'IA, due parole di un argomento nel testo non bastano più**, ne servono tre: «appunti» e «lezione» in una lista di frasi di prova la facevano finire in «Scuola e corsi».

## Le misure

Quattro persone inventate (`scratchpad/ordine/prova_ordine.py`), con dove va ogni file scritto prima di cambiare il codice: una studentessa universitaria («Università › Analisi 1, Fisica generale, Tesi»), una famiglia («Casa › Bollette, Condominio», «Auto», «Medico», «Ricette», «Manuali», e due cartelle di programmi), una persona senza cartelle e uno studente («scuola › 1 anno, 2 anno › chimica, inglese»). Mingo prepara il piano con il codice vero e l'IA vera, poi lo applica e preme «annulla».

| | Giuste su 44 | Sbagliate | Tempo del piano (4 persone) |
|---|---|---|---|
| Prima | 18 | 26 | 24,5 + 5,8 + 2,1 + 8,2 s |
| Con l'IA che sceglie la cartella | 30 | 14 | 47 + 20,8 + 2,3 + 25,9 s |
| **Adesso** | **42** | 1 | **5,9 + 2,7 + 0,0 + 2,7 s** |

- Le quattro persone sono servite anche a decidere le modifiche (per esempio togliere l'IA dalla scelta della cartella): non sono una prova indipendente. La prova vera è il desktop di una persona vera.
- Il 5,9 s comprende l'accensione dell'IA.
- «Annulla» ha sempre rimesso tutto com'era, file per file.
- L'unico errore: «scan0003.pdf», l'avviso della TARI, va in «Bollette» e non in «Casa». Uno che resta invece di andare: «verifica latino versione.pdf».

**Su persone mai viste: 21 giuste su 41.** Dopo la prova sul desktop vero ho scritto altre tre persone, con dove va ogni file deciso prima di far girare Mingo, e le ho misurate una volta sola senza ritoccare niente (`scratchpad/ordine/nuove_persone.py`): un impiegato («Lavoro › Clienti › Rossi Srl», «Personale › Banca, Salute, Documenti», «Bills» in inglese), una pensionata con le cartelle sul desktop («Pensione», «Medicine e visite», «Nipoti»), uno studente di ingegneria («UNI › Primo_anno › Analisi_1, Fisica_1, Chimica», «Erasmus», «Lavoro_Bar»). Le 20 sbagliate, per causa:
- 10: la cartella giusta è uno o due piani sotto una cartella principale il cui nome non dice niente («Personale», «UNI»), o l'indizio è nel testo («pensione», «Erasmus») mentre al primo piano Mingo confronta solo i nomi. L'argomento cerca la cartella solo al primo piano.
- 2: la regola «una sola sottocartella, scendi lì»: l'orario del secondo anno in «Primo_anno».
- 2: l'argomento preso largo: il CV in «Lavoro_Bar», una lettera al Comune in «Condominio».
- 3, c'erano già prima: le parole del nome decidono anche per foto e note («foto … scuola» in «Scuola e corsi», «todo_esami.md» in «Salute») e «fornitura» porta un contratto in «Bollette».
- 1: cartella con il nome in inglese («Bills»). 1: una parola con due significati («ricetta pressione» in «Ricette della nonna»). 1: l'IA sbaglia argomento (un datasheet in «Acquisti e garanzie»).

Queste tre persone ora sono viste anch'esse: dopo una correzione serve un altro gruppo, scritto prima.

**La ricognizione, su persone mai viste: 20 giuste su 37 (senza: 18).** Il quarto gruppo (una maestra con «Scuola Rodari › Classe 3B, Classe 4B», un architetto con «Progetti › 2025, 2026 › Casa Neri», una famiglia con «Figli › Marco, Giulia», «Viaggi › 2024 Sicilia, 2025 Portogallo», «Bollette › Luce, Gas, Acqua»), scritto prima del codice (`scratchpad/ordine/gruppo4.py`), misurato una volta con e una volta senza la ricognizione:
- guadagna 4: il negozio nell'anno di adesso, la fattura in «2026», un fornitore nuovo nella sua cartella nuova, la carta d'imbarco per Lisbona in «2025 Portogallo»;
- perde 2: un F24 in «Fatture emesse › 2026», l'hotel a Parigi in «2025 Portogallo» invece di un viaggio nuovo;
- costa tempo: 52 + 31 + 21 s contro 24 + 7 + 5 s, accensione dell'IA compresa;
- 5 errori della maestra venivano da due cartelle per lo stesso argomento: dopo la misura decide il testo del file (non misurato su persone nuove); 4 dalla struttura profonda («Casa Neri» sotto «Progetti › 2026»: la parola «casa» porta a «Casa»); 3 dalle parole chiave e dall'ispettore («patente» → Auto, una fattura TIM → Lavoro); 1 era un'attesa mia sbagliata (sul desktop le foto restano in «Desktop › Foto»).

Sul desktop vero, su copie e con l'IA vera (scuola › 1 anno › biologia, matematica e «2 anno» vuota): i 7 file di scuola in «scuola › 2 anno», le due note restano, la foto in «Desktop › Foto»; 27 s.

Le istruzioni dell'IA per note e documenti, provate su 20 file nuovi scritti prima delle prove (8 note e liste, 12 documenti con nomi che non dicono niente):

| Istruzioni | File nuovi giusti | Mediana |
|---|---|---|
| Adesso (`AI_SYSTEM`) | 17 su 20 | 2,8 s |
| «Nota o lista personale» come prima scelta | 16 su 20 | 3,0 s |

Le tre sbagliate sono tutte note: due in .txt («password wifi» → Casa, «numeri utili» → Auto e trasporti) e una in Word («regali natale.docx» → Acquisti). Da qui la regola sui file di testo; la nota in Word resta un errore possibile.

Sul desktop vero, solo il piano: guardare le cartelle principali con il loro primo strato richiede 7 ms, tutto il piano senza l'IA 0,22 s. Con il codice di prima il piano aveva richiesto 37 s, quasi tutti per 4 domande all'IA. Adesso le domande all'IA sono una: «tema storia.docx».

## I nomi più in basso (2026-12-10)

Metà degli errori sulle persone mai viste veniva da cartelle giuste due o tre piani sotto una cartella principale dal nome generico. Ora Mingo legge anche **i nomi delle cartelle più in basso**, fino a tre piani sotto le principali e al massimo 400 cartelle, solo i nomi: è quello che fa una persona che conosce le sue cartelle (`organize._below_by_name`, `UserOrderProfile.below`). Ci va dritto se una cartella là sotto ha in comune con il nome del file più parole di ogni cartella principale, e se è una sola (o una dentro l'altra):
- «offerta Bianchi» → «Lavoro › Clienti › Bianchi Spa»;
- «planimetria Casa Neri» → «Progetti › 2026 › Casa Neri», non «Casa»;
- «Fisica1_cinematica» → «UNI › Primo_anno › Fisica_1».

Ci sono quattro eccezioni:
- le parole dei periodi non contano: «orario secondo anno» non è per «Primo_anno»;
- non entra in un periodo passato: con «2 anno», «appunti biologia» va nel secondo anno, non in «1 anno › biologia»;
- se il file e la cartella hanno ciascuno un nome che l'altro non ha, non ci va: «rilievo Villa Rossi» non va in «Villa Bianchi»;
- una parola corta conta solo scritta uguale: «Luca» non è la cartella «Luce».

Le parole si leggono meglio:
- «Fisica1» è «fisica»;
- «4B» resta una parola sola (la classe);
- singolare e plurale valgono anche per le parole di 4 lettere: «gita» e «Gite».

Misure, con l'IA vera:

| Gruppo | Prima | Adesso |
|---|---|---|
| Persone del 9 dicembre (già viste) | 23 su 41 | 26 su 41 |
| Gruppo 4 (già visto) | 22 su 37 | 26 su 37 |
| **Gruppo 5, scritto prima del codice e misurato una volta** (`scratchpad/ordine/gruppo5.py`: infermiera, fotografo, liceale, pensionato con cartelle «Cose mie», «Varie») | **24 su 35** | **26 su 35** |

Nel gruppo 5 nessun file che prima andava bene ora sbaglia, e «Annulla» ha rimesso tutto com'era. Sui gruppi già visti c'è stato un errore nuovo, «certificato medico Luca» in «Bollette › Luce», corretto con la regola delle parole corte. Con le stesse frasi di prova, le foto vanno in «Immagini › Foto» (scelta del 9 dicembre): i due gruppi vecchi le aspettavano in «Immagini › 2026» e le contano sbagliate, sia prima sia adesso.

Gli errori che restano nel gruppo 5:
- 4 sono documenti di un argomento: quando la cartella della persona non ha nel nome né la parola del file né quella dell'argomento, vanno nella cartella dell'argomento in Documenti. Esempi: «Kant», «essay Shakespeare» e «appunti chimica» vanno in «Documenti › Scuola e corsi» invece che in «Liceo › 4 anno»; «polizza auto» va in «Auto e trasporti» invece che in «Famiglia › Assicurazioni»;
- 2 sono parole di altri: «IKEA» è il nome di una cartella in «Lavoro»; «Gallo» porta il preventivo tra le foto del battesimo invece che in «Amministrazione › Preventivi».

## Cosa resta

- Un documento in .txt o .md senza parole chiare resta dov'è: niente IA per quei file.
- Il nome di una cartella più in basso vince anche quando il tipo di file dice altro: il PDF del preventivo «Gallo» va tra le foto «Battesimo Gallo». Un nome scritto tutto in minuscolo non fa vedere i nomi propri: «rilievo villa rossi.pdf» andrebbe in «Villa Bianchi».
- Una cartella principale con il nome di una parola dell'argomento può prendere un argomento più largo: una «Condominio» in Documenti riceverebbe anche la TARI.
- Le cartelle dei programmi senza file al primo strato («League of Legends», «PowerShell») sembrano della persona: non ricevono niente se il nome non c'entra, ma compaiono nella domanda della prima volta, dopo le altre.

## Creare le cartelle su richiesta (2026-12-09)

«Ora dentro 2 anno crea cartelle per ogni materia» prima finiva all'IA come chiacchiera (istruzioni su come creare una cartella). Ora `files/folders.py`: la cartella si trova per nome tra quelle della persona (Desktop, Documenti, Immagini, Download, fino a 4 livelli; se ce ne sono più con lo stesso nome chiede quale), «per ogni X» propone le cartelle di quel tipo che ha già accanto (quelle in «1 anno») e, con l'IA, quelle che servono per i file dentro. Ogni proposta ha la ×; «Crea le cartelle» le fa, «Annulla» le toglie se vuote. Come è divisa la cartella va in `Ordine.md`, così il riordino dopo lo sa.

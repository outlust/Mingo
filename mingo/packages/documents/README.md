# Documenti

## Cosa fa

Aiuta a scrivere bene, nella chat e dentro i programmi di Windows:

- **un testo incollato nella chat** («correggi questo testo: …», «rendi formale: …», «semplifica…», «riassumi…»): lo riscrive con l'IA e mostra le differenze;
- **il documento aperto** («correggi il documento che ho aperto», «correggi gli errori del file», «sistemami gli appunti», «correzione live»): trova la finestra su cui stavi lavorando, l'ultima usata per prima in qualunque programma (Word, Obsidian, Blocco note…; un browser o una chat in fondo), chiede prima di toccarla, poi corregge, trasforma gli appunti in appunti ordinati da studiare, oppure corregge ogni frase mentre scrivi;
- **un file** («correggi il file relazione.docx», «correggi l'excel delle spese»): Word, Excel (il testo delle celle, non numeri e formule), PowerPoint, LibreOffice (Writer, Calc, Impress), Markdown o testo; mostra le correzioni e le applica solo col pulsante, con «Annulla». Un **PDF** non si cambia: il testo (righe riunite in paragrafi) corretto va in un file Word nuovo «nome (corretto).docx» nella stessa cartella; un PDF scansionato o con password lo dice (`docfix.NoText`);
- **le presentazioni** (`slides.py`, il PowerPoint della persona): «fai partire la presentazione della tesi», «prossima slide», «vai alla slide 5», «chiudi la presentazione»; a tutto schermo bastano «avanti» e «indietro» (`rule_slides`, `do_slides`, `do_show_slides`);
- **una parola** («come si scrive Chanel?», «scrivimi Chanel»): la compita lettera per lettera o la scrive dove stavi scrivendo;
- le due **scorciatoie** di Windows: Ctrl+Alt+D (dettatura nel programma davanti) e Ctrl+Alt+C (corregge il testo selezionato in qualsiasi programma);
- la **scheda «Mingo» in Word**: Correggi, Schematizza (chiede prima di riscrivere), Correggimi mentre scrivo / Smetti di correggere, Chiedi a Mingo (apre la chat su quel documento: per mezz'ora «correggilo», «correggi», «fammi lo schema» lavorano lì, a meno che tu non nomini un altro file; `act_doc_from_word`). Lavora sul documento in primo piano, senza la domanda «Vuoi modificare…?»: il pulsante premuto in quel documento è già la risposta. La risposta di Mingo compare nella barra di stato di Word; se Mingo è spento, Word lo dice.

È un pacchetto **extra** (regole, `do_`, `act_`). Prima tutto questo era in `assistant.py`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

Guide «come si fa» (`HOWTO`, 8): `page_numbers`, `toc`, `save_pdf` (anche «come si fa il pdf e come lo mando per email?»: dice pure come allegarlo), `excel_sum`, `excel_average`, `excel_percent`, `excel_freeze`, `dictation`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «correggi questo testo: …», «rendi formale: …», «semplifica: …», «riassumi: …» | `write` | «Ecco qui:» con il testo nuovo, le differenze e «Salva come nota» |
| «correggi un testo» (senza testo) | `write` | l'editor nella chat, dove incollarlo |
| «correggi il documento che ho aperto», «correggi il file aperto», «rileggi il testo che sto scrivendo» | `doc_work` (`correct`) | «Vuoi modificare «…»?» con «Sì, vai» e gli altri documenti aperti |
| «sistemami gli appunti», «schematizza questo documento», «modifica il file facendo degli appunti», «riordina il documento in punti» | `doc_work` (`outline`) | come sopra, per gli appunti da studiare («appunti» detto così non nomina un file: passa dopo i documenti aperti; «il file appunti» sì) |
| «correggilo», «correggi» | `doc_work` (`correct`) | il documento davanti (o quello da cui hai premuto «Chiedi a Mingo») |
| «correzione live», «correggimi mentre scrivo» | `doc_work` (`live`) | come sopra, solo Word e gli editor che ricaricano il file |
| «ferma la correzione» | `doc_live_stop` | spegne la correzione mentre scrivi |
| «correggi il file relazione», «correggi tesi.docx», «correggi il pdf del verbale», «controlla gli errori nella presentazione vendite» | `correct_file` | le correzioni da applicare, oppure «Quale documento correggo?». Senza un nome vero («correggi gli errori del file», «…del file aperto») è il documento davanti; un nome che non trova («dai una controllata agli errori» → «controllata») lo dice e propone il documento davanti |
| «come si scrive Chanel?» | `spell` | «Si scrive «Chanel»: C - H - A - N - E - L.» con «Scrivilo dove stavo scrivendo» |
| «scrivimi Chanel», «digita Chanel», «scrivi qui "d'accordo"», «scrivi la frase "a me piace"» | `type_here` | «Scritto: «Chanel».» (la parola va nella finestra di prima; tra virgolette va com'è, l'apostrofo di «po'» resta) |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «scrivimi una mail per chiedere le ferie» | non è una parola da scrivere: `rule_type_here` scarta le frasi con articoli e «mail», «messaggio», «lettera»… (nessuna regola la prende: va all'IA, se c'è) |
| «crea un file sul desktop chiamato spesa» | `create_file` di `everyday` (viene prima in `RULES`) |
| «trova il file relazione» | `find_file` di `files`: solo «correggi» porta qui |
| «la tastiera scrive lettere sbagliate», «le lettere si cancellano mentre scrivo» | problemi del pacchetto `devices` (`rule_fix_pc` viene prima) |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`); `router.RULES` le mette in ordine, segnate `"documents"`:

- `rule_type_here` e `rule_spell` subito dopo i motori del nucleo (`rule_fix_pc`) e prima di `rule_documents`;
- `rule_documents` (il documento aperto, gli appunti, la correzione live e il suo «ferma»), prima di `rule_study`;
- `rule_correct_file` e `rule_write` verso la fine, dopo `rule_performance` e prima di `rule_find_file`.

## Intent e pulsanti

- `do_write`, `do_doc_work`, `do_doc_live_stop`, `do_correct_file`, `do_spell`, `do_type_here`, `do_dictation(stop)`: «detta nel documento», «avvia la dettatura», «scrivi quello che dico» la accendono, «fine dettatura», «basta dettatura» la spengono (come Ctrl+Alt+D, tornando nel programma usato per ultimo; `rule_dictation`, prima di `rule_type_here`).
- Il testo dopo i due punti («correggi questo testo: …») è preso com'era scritto: la pulizia della voce (`heard.py`) serve a capire la richiesta, non tocca il testo da correggere. Il router prova `rule_write` per prima quando la richiesta comincia con «correggi/semplifica/riassumi… :», così le parole del testo non fanno partire altre regole.
- `act_write`: il pulsante dell'editor della chat («Correggi», «Formale»…).
- `act_doc_pick`: trova il documento aperto e chiede (anche dal menu: «Correggi il file aperto», «Correggi e schematizza», «Correzione live»). `act_doc_run`: «Sì, vai» / «No, «…»». `act_doc_live_stop`: «Ferma la correzione live».
- `act_correct_file`: «Correggi questo» (anche dalla ricerca dei file di `files`) e «Riprova»; `act_apply_file_fix`: «Applica le correzioni al file».
- `act_type_here`: «Scrivilo dove stavo scrivendo».
- `act_dictation_toggle`: Ctrl+Alt+D. `act_correct_selection`: Ctrl+Alt+C. Le scorciatoie (`app.py`) passano da `core.act`, quindi da `packages.find`: a pacchetto spento dicono che è spento.

Usa i pulsanti del nucleo `copy_text` («Copia»), `undo` («Annulla») e quelli di altri pacchetti `open_file` (`files`) e `save_note` (`memory`): se quel pacchetto è spento, il pulsante lo dice.

## Uso dell'IA

- `write`, Ctrl+Alt+C, «sistemami gli appunti» e il documento aperto chiedono l'IA: se non c'è rispondono con il pulsante per scaricarla (`core.llm_missing`). `correct_file` la accende (`ensure_running`).
- La correzione di documenti e file usa `fix(core, testo)`: di base solo le correzioni sicure senza IA (`review.sure_fix`, misurate su 10 000 frasi); con «Correzione anche con l'IA» accesa in Impostazioni anche il modello (`review.fix`). L'impostazione è `Settings.ai_correction` e resta nella pagina del nucleo: non è una guardia.
- `spell` e `type_here` non usano l'IA. Il ripiego IA del router può scegliere `write`, `doc_correct` e `doc_outline` (`router.LLM_INTENTS`), che diventano `write` e `doc_work`.

## Strumenti offerti

Li usa la trascrizione dal vivo del pacchetto `study`, per scrivere nel documento su cui stai lavorando.

| Nome | Firma | Cosa restituisce |
|---|---|---|
| `places_to_write` | `(core)` | i documenti in cui la trascrizione può scrivere, il più probabile per primo (al massimo 4): quello aperto in Word, la nota aperta in Obsidian, Typora o MarkText, il file aperto nel Blocco note (scheda davanti), il file appena nominato, i documenti cambiati negli ultimi due giorni (`_likely_documents`, modo `"transcribe"`). Guarda prima le finestre usate da quando Mingo è partito, poi le altre aperte (`winsys.open_windows`). Ognuno è `{"kind": "word", "name", "hwnd", "title"}`, `{"kind": "notepad", "name", "hwnd", "title", "program"}` oppure `{"kind": "file", "name", "where", "path", "program"}`. Lascia fuori i file aperti in un programma che non li ricarica (VS Code, Notepad++): le righe non si vedrebbero e salvando sparirebbero. |
| `writer_for` | `(core, place)` | lo «scrittore» di `writers.py` per quel documento; `ValueError` se il file non c'è più o non è Word, Markdown o testo |

Gli scrittori (`writers.py`) aggiungono in fondo, senza toccare il resto, nel formato del tipo di file:

- **Word aperto**: tramite Word, in sottofondo. Un titolo in stile «Titolo 2», una riga grigia in corsivo, poi un paragrafo per frase con il minuto in grigio. Il paragrafo in cui stai scrivendo non viene mai riempito.
- **.md**: `## titolo`, la nota in corsivo e ogni frase con `**[mm:ss]**`.
- **.txt**: `=== titolo ===` e una riga per frase con `[mm:ss]`. La codifica (UTF-8 o quella vecchia del Blocco note) e gli a capo restano quelli del file.
- **Blocco note aperto**: dentro la sua casella di testo, con i messaggi standard di Windows (`winsys.editor_box`, `box_append`), senza prendere la tastiera: il cursore e la selezione restano dove erano. Le righe come in un .txt. Solo nella scheda davanti: con un'altra scheda davanti aspettano. Il file lo salvi tu.
- **.docx chiuso**: i paragrafi entrano in `document.xml` prima delle impostazioni di pagina, con lo stile «heading 2» del file («Titolo2» nei file italiani). Se il file nel frattempo viene aperto in Word, Mingo continua tramite Word.

In una riunione (microfono e audio del PC insieme) ogni frase dice chi parla: «Io:» o «Altri:» in grassetto. I segni messi durante la lezione:

| | Word aperto | .docx chiuso | .md | .txt |
|---|---|---|---|---|
| «Importante» | ⭐ e evidenziato in giallo | ⭐ e evidenziato in giallo | `⭐ **[mm:ss]** …` | `(!) [mm:ss] …` |
| «Non ho capito» | ❓ e evidenziato in azzurro | ❓ e evidenziato in azzurro | `❓ **[mm:ss]** …` | `(?) [mm:ss] …` |
| segno su una frase già scritta | cercata dalla fine per il minuto | ❓/⭐ davanti al paragrafo | davanti alla riga se il file non è stato toccato da altri; se no una riga sotto: «⭐ *Importante: la frase delle 12:34*» | come .md |
| foto della slide | dentro il documento, larga quanto la pagina | dentro il file (`word/media/mingo-N.png`) | in «<nota> - immagini» accanto alla nota, con il link | il percorso della foto |

Per i file su disco Mingo scrive solo quando il file è fermo da 2 secondi, così non si scontra con il salvataggio dell'editor.

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo: `core.llm`, `core.llm_missing()`, `core.settings`, `core.events`, `core.notify`, `core.log`, `core.index`, `core.roots()`, `core.make_plan()` / `core.take_plan()`, `core.state`, e per le finestre e la voce `core.foreground` (la finestra usata per ultima), `core.dictation`, `core.whisper`, `core.recorder`. Suoi, nella cartella del pacchetto: `office.py` (Word e gli altri programmi), `textdocs.py` (gli editor che ricaricano il file), `review.py` (la correzione e lo schema degli appunti). Attrezzi comuni, che restano in `mingo/tools/` perché li usano anche altri: `docfix.py` (i file; lo usa anche `files` per «Correggi»), `writing.py` (anche `everyday`), `files.is_allowed`, `desktop/winsys.py`. Il motore della dettatura, `audio/dictation.py`, resta nel nucleo con il microfono: lo guardano anche l'ascolto, l'isola e la trascrizione delle lezioni.

## Impostazioni e lavori automatici

Nessuna impostazione sì/no del pacchetto (`SETTINGS = {}`): «Correzione anche con l'IA» è di `Settings.ai_correction`. Nessun lavoro automatico (`JOBS = {}`).

All'avvio (`start`) Mingo mette la scheda in Word (`word_tab.install`): copia `word/Mingo.dotm` nella cartella di avvio di Word (`%APPDATA%\Microsoft\Word\STARTUP`), dove Word lo carica a ogni apertura con le macro considerate attendibili. Solo se Word c'è, e solo se il file è cambiato; con Word aperto il modello è in uso e si aggiorna al prossimo avvio. Il disinstallatore lo toglie.

La scheda è fatta da `word/ribbon.xml` (i pulsanti) e `word/mingo.bas` (le macro: leggono porta e chiave della sessione da `instance.json` e chiamano `/api/action` con `doc_run` o `doc_live_stop`, oppure `/api/bar` per aprire la chat). `Mingo.dotm` si ricostruisce con `python packaging/make_word_tab.py` (serve Word: non è nella build della CI) e si mette nel commit.

Lo stato sta in `core.state["documents"]`: `live_fix` (la correzione mentre scrivi accesa) e `busy` (un documento in lavorazione). Il nucleo li legge per l'isola («Correggo mentre scrivi…», «Lavoro sul documento…») e per la pagina iniziale (`live_fix_status`).

## Novità ed eventi

Nessuna Novità. Eventi nella chat: `doc_info` (avanzamento e correzioni live), `doc_done` (la risposta finale di un lavoro lungo), `doc_live` (correzione live accesa o spenta). Le notifiche di Windows: «Documento sistemato», «Correzione live accesa/finita», «Concetto corretto», «Testo corretto», «Niente da correggere», «Prima scarico la voce».

## Cosa si può annullare

- File corretti (`correct_file`, e i file Markdown/testo aperti in Obsidian, Typora, MarkText): passano da `core.log` (`docfix`), con il pulsante «Annulla».
- In Word e negli altri programmi: Ctrl+Z nel programma (in Word un paragrafo alla volta; gli appunti ordinati in un colpo solo). Il testo di prima degli appunti si salva anche in `originali` nei dati di Mingo, con «Apri il testo originale».
- Ctrl+Alt+C: Ctrl+Z nel programma; gli appunti di Windows tornano com'erano.

## Telefono

Niente: nessuno di questi intent è in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`). Dal telefono si risponde «Questo lo posso fare solo dal PC».

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_assistant.py tests/test_review.py tests/test_docfix.py tests/test_dictation.py tests/test_textdocs.py tests/test_live.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`test_the_documents_package_switched_off` (in `tests/test_problems.py`) prova le frasi e i pulsanti (anche Ctrl+Alt+D e Ctrl+Alt+C) con il pacchetto spento. I test non toccano mai Windows davvero: appunti, tasti e finestre sono finti. Su Windows: `packaging/windows_check.py` prova Word e il Blocco note (`office.py`).

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografia del router identica; parole di `heard` invariate.

## Limiti noti

- Il menu dell'app mostra «Correggi il file aperto», «Correggi e schematizza» e «Correzione live» anche a pacchetto spento: premuti, dicono che è spento.
- La dettatura (Ctrl+Alt+D) e la correzione del testo selezionato funzionano solo su Windows; la correzione live solo in Word e negli editor che ricaricano il file da soli.
- Un solo documento alla volta (`busy`) e una sola correzione live.
- Un file Word aperto in Word è bloccato: chiesto per nome («schematizza il file guidof»), Mingo lo cambia dentro Word (`_held_open`, `office.Target.path`). Se lo blocca un altro programma, chiede di chiuderlo.
- Lo schema degli appunti tiene il loro ordine e i blocchi separati da una riga vuota; la prima riga corta («rivoluzione francese») resta il titolo in cima, le righe «- …» dopo una riga che finisce con «:» sono i suoi dettagli. L'IA sceglie solo i gruppi dentro un blocco e i titoli (fatti di parole degli appunti, una nuova al massimo); una riga senza un titolo suo va con quelle prima. Le abbreviazioni sicure («nn», «xké», «cmq», «x» prima di un articolo o di un verbo) si sciolgono anche senza IA.
- La scheda in Word compare alla prima apertura di Word dopo che Mingo l'ha messa; con Word già aperto, va chiuso e riaperto.

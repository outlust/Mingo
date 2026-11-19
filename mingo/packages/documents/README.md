# Documenti

## Cosa fa

Aiuta a scrivere bene, nella chat e dentro i programmi di Windows:

- **un testo incollato nella chat** («correggi questo testo: …», «rendi formale: …», «semplifica…», «riassumi…»): lo riscrive con l'IA e mostra le differenze;
- **il documento aperto** («correggi il documento che ho aperto», «sistemami gli appunti», «correzione live»): trova la finestra su cui stavi lavorando (Word, Obsidian, Blocco note…), chiede prima di toccarla, poi corregge, trasforma gli appunti in appunti ordinati da studiare, oppure corregge ogni frase mentre scrivi;
- **un file** («correggi il file relazione.docx»): Word, LibreOffice, PowerPoint, Markdown o testo; mostra le correzioni e le applica solo col pulsante, con «Annulla»;
- **una parola** («come si scrive Chanel?», «scrivimi Chanel»): la compita lettera per lettera o la scrive dove stavi scrivendo;
- le due **scorciatoie** di Windows: Ctrl+Alt+D (dettatura nel programma davanti) e Ctrl+Alt+C (corregge il testo selezionato in qualsiasi programma).

È un pacchetto **extra** (regole, `do_`, `act_`). Prima tutto questo era in `assistant.py`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

Guide «come si fa» (`HOWTO`, 8): `page_numbers`, `toc`, `save_pdf` (anche «come si fa il pdf e come lo mando per email?»: dice pure come allegarlo), `excel_sum`, `excel_average`, `excel_percent`, `excel_freeze`, `dictation`. Sono i dati: le trova e le risponde il nucleo (`mingo/tools/howto.py`, nell'ordine unico `howto.ORDER`, e `do_howto`); a pacchetto spento Mingo dice che è spento.

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «correggi questo testo: …», «rendi formale: …», «semplifica: …», «riassumi: …» | `write` | «Ecco qui:» con il testo nuovo, le differenze e «Salva come nota» |
| «correggi un testo» (senza testo) | `write` | l'editor nella chat, dove incollarlo |
| «correggi il documento che ho aperto», «correggi il file aperto», «rileggi il testo che sto scrivendo» | `doc_work` (`correct`) | «Vuoi modificare «…»?» con «Sì, vai» e gli altri documenti aperti |
| «sistemami gli appunti», «schematizza questo documento» | `doc_work` (`outline`) | come sopra, per gli appunti da studiare |
| «correzione live», «correggimi mentre scrivo» | `doc_work` (`live`) | come sopra, solo Word e gli editor che ricaricano il file |
| «ferma la correzione» | `doc_live_stop` | spegne la correzione mentre scrivi |
| «correggi il file relazione», «correggi tesi.docx» | `correct_file` | le correzioni da applicare, oppure «Quale documento correggo?» |
| «come si scrive Chanel?» | `spell` | «Si scrive «Chanel»: C - H - A - N - E - L.» con «Scrivilo dove stavo scrivendo» |
| «scrivimi Chanel», «digita Chanel» | `type_here` | «Scritto: «Chanel».» (la parola va nella finestra di prima) |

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

- `do_write`, `do_doc_work`, `do_doc_live_stop`, `do_correct_file`, `do_spell`, `do_type_here`.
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

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo: `core.llm`, `core.llm_missing()`, `core.settings`, `core.events`, `core.notify`, `core.log`, `core.index`, `core.roots()`, `core.make_plan()` / `core.take_plan()`, `core.state`, e per le finestre e la voce `core.foreground` (la finestra usata per ultima), `core.dictation`, `core.whisper`, `core.recorder`. Suoi, nella cartella del pacchetto: `office.py` (Word e gli altri programmi), `textdocs.py` (gli editor che ricaricano il file), `review.py` (la correzione e lo schema degli appunti). Attrezzi comuni, che restano in `mingo/tools/` perché li usano anche altri: `docfix.py` (i file; lo usa anche `files` per «Correggi»), `writing.py` (anche `everyday`), `files.is_allowed`, `desktop/winsys.py`. Il motore della dettatura, `audio/dictation.py`, resta nel nucleo con il microfono: lo guardano anche l'ascolto, l'isola e la trascrizione delle lezioni.

## Impostazioni e lavori automatici

Nessuna impostazione sì/no del pacchetto (`SETTINGS = {}`): «Correzione anche con l'IA» è di `Settings.ai_correction`. Nessun lavoro automatico (`JOBS = {}`).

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

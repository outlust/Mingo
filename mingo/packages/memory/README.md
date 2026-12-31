# Memoria

## Cosa fa

Si ricorda quello che la persona gli chiede di ricordare e lo ritrova quando lo chiede:

- un **fatto** («ricordati che il commercialista si chiama Rossi»);
- un **link** («ricordati il link della banca www.…»), solo se non sembra un sito truffa;
- il **posto** di una cosa («ricordati che le fatture sono in Documenti»): poi la ricerca dei file guarda lì per primo;
- «**cosa sai** del commercialista?» cerca fra fatti, posti e link, anche con parole un po' diverse e, se l'IA è accesa, per significato;
- i pulsanti «Apri la memoria» e «Salva come nota» (usato da «scrivi un testo» e dal riassunto di una pagina).

È un pacchetto **extra** (regole, `do_`, `act_`). Il magazzino, `mingo/core/memory.py` (`core.memory`: file Markdown che si aprono con Obsidian), resta nel nucleo: lo leggono anche la ricerca dei file, il riordino e il ponte del telefono. Prima tutto questo era in `assistant.py`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «ricordati che il commercialista si chiama Rossi», «segnati che…», «memorizza…» | `remember_fact` | «Me lo segno: «…».» con «Apri la memoria» |
| «ricordami di chiamare Luca», «ricordami che devo pagare la bolletta» (una cosa da fare, senza l'ora: `TO_DO`) | `remember_fact` | come sopra, e «Quando te lo ricordo?»: con «alle 15» diventa anche un promemoria (`act_reminder_when` di `everyday`). Dal telefono non lo chiede |
| «il numero del dottor Rossi è 035 223344, tienilo a mente» («ricordatelo», «segnatelo» in fondo) | `remember_fact` | come sopra. PIN e password (con numeri, o «non te lo dico») **non** si salvano: «PIN e password non li scrivo…» |
| «ricordati che le fatture sono in Documenti», «ricorda che i contratti sono in C:\Lavoro» | `remember_place` | «Fatto! Mi ricorderò che…» (avvisa se la cartella non esiste) |
| «ricordati il link della banca www.bancaditalia.it», «salva il sito …» | `remember_link` | «Salvato il link «…».», oppure «Non salvo questo link: sembra un sito truffa.» |
| «cosa sai del commercialista?», «cosa ti avevo detto sul ragioniere?», «cosa ti avevo detto per giovedì?», «qual era il numero del dottore che ti avevo detto» | `recall` | «Ecco cosa ricordo:» con l'elenco, oppure «Non ho niente in memoria su «…».» |
| «dove ho messo gli occhiali?», «dove ho messo la chiave della cantina?» (senza parole da file) | `recall` (`where`) | prima la memoria; se non c'è, la ricerca dei file di `files`; se non trova niente, «Non me l'hai detto…» |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «ricordami tra 10 minuti di togliere la pasta» | `reminder` di `everyday`: con un'ora è un promemoria (`rule_everyday` viene prima) |
| «dove ho messo le bollette», «dove ho messo le foto di Natale» | `where_is` di `files` (ci sono parole da file, `FILE_WORDS`), che legge i posti ricordati da qui |
| «questo sito è sicuro? www.…» | `check_url` di `security` |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`, con `PATH_RE` e `_after`); `router.RULES` le mette in ordine, segnate `"memory"`, in quest'ordine: `rule_remember_place`, `rule_remember_link`, `rule_remember_fact`, `rule_recall`. Stanno dopo `rule_everyday` (i promemoria con l'ora) e le regole del telefono, e prima di `rule_where_is` (`files`) e dei link (`security`, `everyday`).

## Intent e pulsanti

- `do_remember_fact`, `do_remember_place`, `do_remember_link`, `do_recall`.
- `act_open_vault`: «Apri la memoria» (anche nel menu dell'app). Apre la cartella della memoria con il pulsante `open_location` del pacchetto `files` (`core.act`): spento `files`, dice che quello è spento.
- `act_save_note`: «Salva come nota» / «Salva il riassunto», mostrato da `act_write` del pacchetto `documents` e da `read_page` di `everyday`. Risponde con «Mostra» (`open_location`).

## Uso dell'IA

Facoltativa. `do_recall` cerca prima con le parole (`memory.recall`, poi `recall_loose`); solo se non trova niente e l'IA è già pronta chiede al modello quali righe rispondono alla domanda (`RECALL_SYSTEM`, JSON vincolato `RECALL_SCHEMA`, al massimo 5 righe, mostrate come le ha scritte la persona). Senza IA risponde con quello che trova a parole. Il ripiego IA del router può scegliere `recall`, `remember_fact` e `remember_place` (`router.LLM_INTENTS`).

## Strumenti offerti

Nessuno (`TOOLS = {}`). Gli altri leggono la memoria da `core.memory`, che è del nucleo.

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`); il pulsante `open_location` di `files` si chiama come azione (`core.act`). Dal nucleo: `core.memory`, `core.llm`, `core.index` (rifà l'elenco dei file dopo un posto nuovo), `core.resolve_folder()`, `core.act()`. Attrezzi comuni: `tools/security.py` (`check_url`), `tools/browser.py` (`normalize_url`, `find_url`, `URL_RE`), `core/memory.py` (`normalize`); dal router `FOLDER_WORDS` e `find_folder_word` (li usa anche il ripiego IA).

## Impostazioni e lavori automatici

Nessuna impostazione (`SETTINGS = {}`) e nessun lavoro automatico (`JOBS = {}`).

## Novità ed eventi

Nessuna. (La Novità «Ho imparato dall'altro dispositivo» la aggiunge il ponte del telefono, `cloud/bridge.py`, scrivendo direttamente in `core.memory`.)

## Cosa si può annullare

Niente da annullare: non sposta né cancella file. Scrive solo nella cartella della memoria (Markdown), che la persona può aprire e correggere a mano con «Apri la memoria».

## Telefono

Dal telefono si chiedono `recall` e `remember_fact` (in `REMOTE_INTENTS`, `mingo/cloud/bridge.py`): passano dalle regole e da `packages.find` come dal PC; spento il pacchetto, il telefono riceve «Questo è nel pacchetto Memoria, spento…». I messaggi di tipo `memory` e `note` del ponte scrivono invece in `core.memory` direttamente, anche a pacchetto spento.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_assistant.py tests/test_router.py tests/test_files_and_undo.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`test_the_memory_package_switched_off` (in `tests/test_problems.py`) prova le quattro frasi e i due pulsanti con il pacchetto spento; `test_memory_finds_by_meaning` (`tests/test_assistant.py`) la ricerca per significato con un'IA finta. Nessun check su Windows: non c'è niente di solo Windows.

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografia del router identica; `heard` impara una parola in più, «memory» (il nome del pacchetto in `router.RULES`).

## Limiti noti

- Spento il pacchetto, il ponte del telefono continua a salvare note e fatti in memoria (non passa dalle regole).
- «Apri la memoria» e «Mostra» dipendono dal pacchetto `files`.
- Il menu dell'app mostra «Apri la memoria (Obsidian)» anche a pacchetto spento: premuto, dice che è spento.

# Conversazione

## Cosa fa

Le parole di cortesia e le due chiacchiere:

- risponde a «**ciao**», «**grazie**», «**come stai?**» con una frase breve e qualche esempio da cliccare;
- «**aiuto**» / «cosa sai fare?» mostra l'elenco delle cose che Mingo sa fare (`HELP_EXAMPLES`);
- la **chiacchiera libera con l'IA** (`chat`): quando l'IA è accesa e la frase non è un comando, risponde come un amico esperto di computer, in poche frasi (ancora più brevi se la domanda è a voce).

È un pacchetto **extra** (regole, `do_`). Prima tutto questo era in `assistant.py`. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

Restano nel **nucleo**, anche a pacchetto spento: «Non ho capito bene» con i pulsanti «Intendi…?» (`_not_understood`, `act_guess`), il pulsante `chat` (`act_chat`: è il modo in cui i pulsanti come «Fallo tu» e «Interrogami» mandano una frase a Mingo, che la capisce come se l'avessi scritta), «Leggi tutto» dell'isola (`act_last_answer`, mostra la risposta intera di qualunque pacchetto) e «Copia» (`act_copy_text`, usato da «scrivi qui»). L'elenco `HELP_EXAMPLES` è in `mingo/core/answer.py`, perché lo usa anche «Non ho capito».

## Frasi che capisce

| Frase | Intent | Risposta |
|---|---|---|
| «ciao», «buongiorno», «salve mingo» | `greeting` | «Ciao! Sono qui. Dimmi cosa ti serve, a voce o scrivendo.» con 6 esempi |
| «buonanotte mingo, vado a dormire», «ciao, a domani» | `greeting` (`night`) | «Buonanotte! Riposa bene…»: un saluto, **non** sospende il PC |
| «grazie», «grazie mille», «perfetto», «bravo», «grazie Mingo sei stato bravissimo», «ok», «sei bravo», «sei proprio gentile» | `thanks` | «Di niente! Se ti serve altro, sono qui.» |
| «come stai?», «come va», «tutto bene?», «buongiorno caro, come stai oggi?» | `how_are_you` | «Tutto bene, grazie! Il tuo PC è tranquillo e io sono pronto. Cosa facciamo?» con 4 esempi |
| «cosa hai fatto oggi?», «che novità ci sono?», «cosa hai fatto mentre ero via?» | `what_i_did` | «Ecco cosa ho fatto ultimamente:» con le azioni della settimana (dal registro `core.log`, con «Annulla» dove si può ancora) e gli avvisi delle Novità; se non c'è niente, «In questi giorni non ho fatto niente da solo…» |
| «aiuto» (da solo o all'inizio), «cosa sai fare?», «come funziona» | `help` | «Ecco cosa so fare…» con l'elenco completo |
| «non svuotare il cestino», «il wifi non lo staccare», «lascialo acceso», «ma adesso no» | `dont_act` | «Va bene, non tocco niente.» (sul cestino o sul cancellare anche «Io non cancello mai niente senza chiedertelo.»): nessun controllo, nessuna azione |
| «la lavatrice fa un rumore strano», «sai cucinare la pasta e fagioli?» (senza IA, nessuna regola li prende) | nessuno: `do_smalltalk`, chiamato dal nucleo prima di «Non ho capito» | «Io mi occupo del computer, per questo non posso aiutarti. Se ti serve qualcosa sul PC, dimmelo!» (con «Che bella notizia!» davanti per «contenta», «felice»). Una buona notizia («mio nipote si è laureato!», «si sposa», «è nato») ha invece sempre «Che bella notizia! Complimenti!», anche se è corta. Per il resto solo se il modellino dice `niente`, la frase ha almeno 6 parole e nessuna parola del PC, e non sembra un seguito («sì vai», «e poi?») |
| «ma i miei dati li mandi a qualcuno?», «mandi tutto su internet?», «mi spii?» | `privacy` (`rule_privacy`, prima dell'IA; quello che sfugge lo prende ancora `do_smalltalk`) | «No: tutto resta sul tuo computer, non mando niente in giro…» |
| «chi era Garibaldi?», «dammi una ricetta per la torta» (solo con l'IA) | `chat` | la risposta dell'IA |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «ciao, trovami il pdf del contratto» | `find_file` di `files`: `rule_greeting` vuole il saluto da solo (`fullmatch`) |
| «grazie, ora metti in ordine Download» | `organize` di `files` |
| «…me le spieghi così lo aiuto?» | non è `help`: «aiuto» conta solo all'inizio |
| «cosa vuol dire RAM» | `explain` (studio), non la chiacchiera |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`); `router.RULES` le mette in ordine, segnate `"conversation"`: `rule_greeting`, `rule_thanks`, `rule_how_are_you`, `rule_what_i_did` sono subito dopo `rule_undo`, in cima (sono frasi intere, `fullmatch`); `rule_help` sta dopo le regole di `documents` e `study` e prima di `rule_everyday`. `rule_dont_act` sta subito dopo `rule_pc_do` (che tiene «non spegnere il computer» = annulla lo spegnimento programmato) e prima di `rule_fix_pc`, che altrimenti vedrebbe «cestino» o «wifi» e partirebbe col controllo. `chat` non ha una regola: lo sceglie solo il ripiego IA del router («nessuna delle precedenti»), oppure `intent_from_llm` quando «write» non ha un testo da correggere.

## Intent e pulsanti

- `do_greeting`, `do_thanks`, `do_how_are_you`, `do_what_i_did`, `do_help`, `do_chat(text)`. Per `chat` il nucleo passa la frase intera (`handle`).
- Nessun pulsante suo. Gli esempi cliccabili (`chips`) mandano la frase come se l'avessi scritta.

## Uso dell'IA

Solo `do_chat`, e solo quando il ripiego IA del router è acceso e ha scelto `chat` (`CHAT_SYSTEM` + `CHAT_LIVE` con data, ora e città; a voce al massimo 160 token, sennò 400; temperatura 0.4). Senza IA non arriva mai qui: Mingo dice «Non ho capito bene» (nucleo). Saluti, grazie, «come stai» e «aiuto» non usano l'IA. `packaging/brain_bench.py` misura le risposte con lo stesso `CHAT_SYSTEM`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Dal nucleo: `core.llm`, `core.settings.city`, `core.voice_mode`; da `mingo.core.answer`: `reply`, `say_date`, `HELP_EXAMPLES`.

## Impostazioni e lavori automatici

Nessuna impostazione (`SETTINGS = {}`) e nessun lavoro automatico (`JOBS = {}`).

## Novità ed eventi

Nessuna.

## Cosa si può annullare

Niente da annullare: risponde soltanto, non tocca file né impostazioni.

## Telefono

Dal telefono si chiedono `help` e `greeting` (in `REMOTE_INTENTS`, `mingo/cloud/bridge.py`): passano dalle regole e da `packages.find` come dal PC; spento il pacchetto, il telefono riceve «Questo è nel pacchetto Conversazione, spento…».

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_problems.py tests/test_assistant.py tests/test_router.py tests/test_packages.py
python packaging/intent_corpus.py
python packaging/fixit_corpus.py
```

`test_the_conversation_package_switched_off` (in `tests/test_problems.py`) prova le quattro frasi, la chiacchiera con un'IA finta e che «Non ho capito bene» resti del nucleo; `test_long_answers_said_short_and_read_whole` (`tests/test_assistant.py`) la risposta breve a voce e «Leggi tutto». Nessun check su Windows: non c'è niente di solo Windows.

Ultima misura (2026-11-18, spostamento nel pacchetto): `intent_corpus` e `fixit_corpus` danno un'uscita identica a prima, riga per riga; fotografia del router identica; `heard` impara una parola in più, «conversation» (il nome del pacchetto in `router.RULES`).

## Limiti noti

- Spento il pacchetto, quando l'IA sceglie «chiacchiera» Mingo dice che il pacchetto è spento invece di «Non ho capito bene».
- Gli esempi di «aiuto» (`HELP_EXAMPLES`) sono scritti a mano e nominano funzioni di altri pacchetti: se uno di quelli è spento, l'esempio cliccato dice che è spento.
- I pulsanti «Fallo tu» e «Interrogami» passano dal pulsante `chat` del nucleo, che funziona anche a pacchetto spento.

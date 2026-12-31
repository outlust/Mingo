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
| «buonanotte mingo, vado a dormire», «vado a letto, a domani» | `greeting` (`night`) | «Buonanotte! Riposa bene…»: un saluto, **non** sospende il PC e non è un impegno in agenda |
| «ciao, a domani», «a dopo mingo» | `greeting` (`bye`) | «A presto! Io resto qui se ti serve qualcosa.» |
| «grazie», «grazie mille», «perfetto», «bravo», «grazie Mingo sei stato bravissimo», «ok», «sei bravo», «sei proprio gentile» | `thanks` | «Di niente! Se ti serve altro, sono qui.» |
| «come stai?», «come va», «tutto bene?», «buongiorno caro, come stai oggi?» | `how_are_you` | «Tutto bene, grazie! Il tuo PC è tranquillo e io sono pronto. Cosa facciamo?» con 4 esempi |
| «cosa hai fatto oggi?», «che novità ci sono?», «cosa hai fatto mentre ero via?» | `what_i_did` | «Ecco cosa ho fatto ultimamente:» con le azioni della settimana (dal registro `core.log`, con «Annulla» dove si può ancora) e gli avvisi delle Novità; se non c'è niente, «In questi giorni non ho fatto niente da solo…» |
| «cambia voce», «che voci hai?», «usa la voce di Fabio», «vorrei una voce più allegra» | `use_voice` (`rule_voice`: ogni parola dev'essere una di quelle con cui si parla della voce di Mingo, così «la mia voce non si sente» e «cambia la voce totale nella tabella» restano fuori) | con un nome, o con com'è la voce, la cambia subito, come la scelta in «Personalizza Mingo»; senza, dice quali ci sono e chiede quale |
| «leggimi le risposte ad alta voce», «smetti di parlare», «rispondi solo per iscritto» | `speak_answers` (`rule_speak_answers`: anche qui ogni parola dev'essere una di quelle, così «leggimi il file» e «parla più piano» restano fuori; detto in altri modi, «d'ora in poi niente voce», lo sceglie l'IA: `catalog.OWN`) | accende o spegne «Leggi le risposte ad alta voce» delle impostazioni, con il pulsante per tornare indietro |
| «chiamami signora», «chiamami Anna», «non chiamarmi signore», «come mi chiami?» | `call_me` (`rule_call_me`) | «Va bene, da adesso ti chiamo signora.», o come ti chiama adesso. È il titolo che Mingo dice a voce e nell'isola, lo stesso campo di «Personalizza Mingo» |
| «aiuto» (da solo o all'inizio), «cosa sai fare?», «come funziona» (da solo o di Mingo: «come funziona lo spid?» è una domanda come le altre) | `help` | «Ecco cosa so fare…» con l'elenco completo |
| «non svuotare il cestino», «il wifi non lo staccare», «lascialo acceso», «ma adesso no» | `dont_act` | «Va bene, non tocco niente.» (sul cestino o sul cancellare anche «Io non cancello mai niente senza chiedertelo.»): nessun controllo, nessuna azione |
| «la lavatrice fa un rumore strano», «sai cucinare la pasta e fagioli?» (senza IA, nessuna regola li prende) | nessuno: `do_smalltalk`, chiamato dal nucleo prima di «Non ho capito» | «Io mi occupo del computer, per questo non posso aiutarti. Se ti serve qualcosa sul PC, dimmelo!» (con «Che bella notizia!» davanti per «contenta», «felice»). Una buona notizia («mio nipote si è laureato!», «si sposa», «è nato») ha invece sempre «Che bella notizia! Complimenti!», anche se è corta. Per il resto solo se il modellino dice `niente`, la frase ha almeno 6 parole e nessuna parola del PC, e non sembra un seguito («sì vai», «e poi?») |
| «ma i miei dati li mandi a qualcuno?», «mandi tutto su internet?», «mi spii?» | `privacy` (`rule_privacy`, prima dell'IA; quello che sfugge lo prende ancora `do_smalltalk`) | «No: tutto resta sul tuo computer, non mando niente in giro…», con le due eccezioni chieste dalla persona (il meteo, le domande cercate su DuckDuckGo) e dove si spegne la ricerca; poi il microfono: «lo accendo solo quando me lo chiedi tu» o, con «Ascolta sempre» acceso, che adesso ascolta anche chi è con te, che cosa ne fa e come farlo smettere |
| «chi era Garibaldi?», «dammi una ricetta per la torta» (solo con l'IA) | `chat` | la risposta dell'IA |
| «quanto costa il passaporto?», «chi ha vinto lo scudetto quest'anno?» (solo con l'IA) | `chat` | la risposta da internet, con le pagine (`wants_internet`, poi `web_answer`) |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «ciao, trovami il pdf del contratto» | `find_file` di `files`: `rule_greeting` vuole il saluto da solo (`fullmatch`) |
| «grazie, ora metti in ordine Download» | `organize` di `files` |
| «…me le spieghi così lo aiuto?» | non è `help`: «aiuto» conta solo all'inizio |
| «cosa vuol dire RAM» | `explain` (studio), non la chiacchiera |
| «chiamami un taxi», «chiamami domani alle cinque», «chiama Anna» | non `call_me`: non dicono un nome con cui essere chiamati (`_wants_to_be_called`) |

## Regole e posizione in RULES

Le regole sono in `__init__.py` (le regex di prima, spostate da `router.py`); `router.RULES` le mette in ordine, segnate `"conversation"`: `rule_greeting`, `rule_thanks`, `rule_how_are_you`, `rule_what_i_did` sono subito dopo `rule_undo`, in cima (sono frasi intere, `fullmatch`); `rule_help` sta dopo le regole di `documents` e `study` e prima di `rule_everyday`. `rule_dont_act` sta subito dopo `rule_pc_do` (che tiene «non spegnere il computer» = annulla lo spegnimento programmato) e prima di `rule_fix_pc`, che altrimenti vedrebbe «cestino» o «wifi» e partirebbe col controllo. `rule_call_me` sta subito dopo `rule_privacy`: prende solo un titolo o un nome detto da solo. `chat` non ha una regola: lo sceglie solo il ripiego IA del router («nessuna delle precedenti»), oppure `intent_from_llm` quando «write» non ha un testo da correggere.

## Intent e pulsanti

- `do_greeting`, `do_thanks`, `do_how_are_you`, `do_what_i_did`, `do_use_voice(name)`, `do_speak_answers(on)`, `do_call_me(name)`, `do_help`, `do_chat(text)`. Per `chat` il nucleo passa la frase intera (`handle`). Se l'IA ha scritto una mail o una lettera (`LETTER`), sotto c'è «È solo il testo: non l'ho mandato a nessuno» (`NOT_SENT`).
- `use_voice`: «Usa», accanto a ogni voce. «Ascolta» (`hear_voice`) è del nucleo, come la scelta nelle impostazioni. Gli esempi cliccabili (`chips`) mandano la frase come se l'avessi scritta.

## Uso dell'IA

Solo `do_chat`, e solo quando il ripiego IA del router è acceso e ha scelto `chat` (`CHAT_SYSTEM` + `CHAT_LIVE` con data, ora e città, al massimo 400 token; a chi parla a voce `CHAT_ALOUD`, istruzioni sue per una o due frasi, al massimo 160 token; temperatura 0.4). Le istruzioni non cambiano mai (`INSTRUCTIONS`): il modello le tiene già lette sul disco, quello che cambia (`CHAT_LIVE`) sta nella richiesta. Se la domanda parla di ascoltare o di quello che si dice («lo sai cosa dico a mio marito?»), nella richiesta c'è anche se il microfono è acceso o spento adesso (`EAR_ON`, `EAR_OFF`, `EAR_LIVE`), con gli stessi fatti di `do_privacy`: l'IA da sola se li inventava.

**Prima cerca su internet** (2026-12-24, richiesta dell'utente): «quanto costa il passaporto?», «chi ha vinto lo scudetto?», «a che ora chiudono le poste il sabato?» hanno la risposta su internet, e l'IA del PC a memoria la sbaglia o non la sa. `wants_internet` chiede all'IA un solo token (`WEB_JUDGE`: 1 se chiede un'informazione sul mondo, 0 se è un saluto, una chiacchiera, un'opinione, un consiglio, un testo da scrivere, un conto o un aiuto sul computer), circa 0,4 secondi. Con 1 risponde lo strumento `web_answer` del pacchetto `everyday` (la ricerca su DuckDuckGo e una risposta breve con le pagine: vedi il suo README). Non chiede e non cerca quando:
- l'impostazione «Cerca su internet le risposte alle domande» è spenta;
- la richiesta ha un'aggiunta (`addons`: una mail da scrivere, una formula di Excel) o è un problema dei 1002 di Windows che Mingo controlla o fa da sé (`windows_kb.action`, il pulsante «Fallo tu»). Una procedura vicina della lista non basta: «quando inizia l'ora legale?» somiglia a «Mettere l'ora legale», «qual è il numero verde dell'INPS?» a «Scaricare il 730 o i documenti dell'INPS», e senza internet l'IA rispondeva a memoria, sbagliando;
- chiede di dire di più («dimmi di più su Garibaldi», «spiegami meglio», `MORE`): la risposta da internet è di una frase, l'IA la racconta intera con la conversazione;
- la richiesta ha una parola del computer (`COMPUTER`: computer, pc, file, cartella, wifi, stampante…): quelle domande le sa Mingo. Non `PC_WORDS`, che ha anche «documenti», «scritto», «posta» («che documenti servono per il passaporto?» va su internet).

Se internet non risponde o la ricerca non trova niente, risponde l'IA come prima; se l'IA non riesce a dire sì o no, anche. Senza IA non arriva mai qui: Mingo dice «Non ho capito bene» (nucleo). Saluti, grazie, «come stai» e «aiuto» non usano l'IA. `packaging/brain_bench.py` misura le risposte con lo stesso `CHAT_SYSTEM`.

## Strumenti offerti

Nessuno (`TOOLS = {}`).

## Strumenti usati

`web_answer` e `listening` del pacchetto `everyday` (`USES = ["web_answer", "listening"]`), con `core.tool`: a pacchetto spento risponde l'IA come prima, e `do_privacy` sa che nessuno ascolta la stanza. Dal nucleo: `core.llm`, `core.settings.city`, `core.voice_mode`; da `mingo.core.answer`: `reply`, `say_date`, `HELP_EXAMPLES`.

## Impostazioni e lavori automatici

`SETTINGS = {"web_answers": "Cerca su internet le risposte alle domande"}`, acceso di solito (`DEFAULT_JOBS` in `mingo/core/config.py`): spento, la chiacchiera non cerca più da sola; «cerca su internet…» cerca lo stesso, perché è chiesto.

`JOBS = {"read_ahead": ...}`, ogni ora, solo col PC a riposo: `job_read_ahead` fa leggere all'IA grande le sue istruzioni e le tiene sul disco (`LocalLLM.keep_read`), circa 45 secondi una volta sola per PC e dopo un aggiornamento che le cambia. Prima lo faceva solo dopo la prima risposta: le prime domande aspettavano anche 40 secondi. Se sono già lette l'IA non si accende.

## Novità ed eventi

Nessuna.

## Cosa si può annullare

Niente da annullare: risponde soltanto e non tocca file. La voce cambiata a parole si rimette allo stesso modo.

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

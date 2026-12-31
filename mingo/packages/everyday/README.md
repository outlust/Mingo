# Quotidiano

## Cosa fa

Risponde alle domande di tutti i giorni che non riguardano il PC: che ore sono, che giorno è, quanto manca a una festa, che tempo fa, calcoli e conversioni.
Mette promemoria e timer che suonano anche dopo un riavvio.
Tiene l'agenda: gli appuntamenti detti a parole («segna dal dentista martedì alle 10»), sul PC o, se la persona lo collega, nel calendario Google o Outlook del telefono; un avviso sul PC prima che comincino (`agenda.py`).
Se la persona lo accende («Ascolta sempre», spento di solito), sente quello che si dice nella stanza e, quando qualcuno prende un appuntamento a voce («sì, domani alle 5 ci vediamo»), chiede nell'isola «Segno in agenda: Incontro, domani alle 17:00?»; offre anche di ricordare una cosa o di guardare un problema del PC e, a chi lo vuole e in quel momento è solo, risponde alle domande dette ad alta voce (vedi [Ascolta sempre](#ascolta-sempre)).
Crea un file nuovo con le parole dettate e apre, cerca o riassume pagine web.

È il primo pacchetto spostato: è l'esempio da copiare. Il contratto è in [docs/pacchetti.md](../../../docs/pacchetti.md).

«cerca … su youtube / amazon / ebay / maps / wikipedia», «apri youtube e cerca …», «metti un video di …» aprono la ricerca di quel sito (`rule_search_there`); «cerca un ristorante a Padova», «trova una farmacia aperta» sono cose da internet, non file (`rule_out_there`).

## Frasi che capisce

| Frase | Intent |
|---|---|
| «che ore sono» | `time` |
| «che giorno è oggi», «quanti ne abbiamo oggi», «oggi è martedì o mercoledì?» | `date` |
| «quanti giorni mancano a Natale» | `countdown` |
| «quanto fa 12 per 7», «il 20% di 350» | `calc` |
| «10 miglia in km» | `convert` |
| «abito a Bologna» | `set_city` |
| «che tempo fa domani a Milano» | `weather` |
| «ricordami tra 10 minuti di togliere la pasta», «timer di 5 minuti», «ricordami dopo cena la pastiglia» (alle 21; dopo pranzo alle 14) | `reminder` |
| «mi ricordi tutti i giorni alle 9 di prendere la pastiglia» (ogni giorno), «domani alle 10 ho il dottore, me lo ricordi un'ora prima?», «giovedì alle dieci e mezza…», «ricordami domani di chiamare il nipote» / «il 3 dicembre pago la luce, me lo ricordi?» (giorno senza ora: alle 9) | `reminder` |
| «quali promemoria ho» | `reminders_list` |
| «segna dal dentista martedì alle 10», «metti in agenda la cena con Luca sabato alle 8» (alle 20: è una cena), «ho il dottore giovedì alle 15», «domani alle 10 ho il dottore, me lo ricordi un'ora prima?», «domani devo andare dal medico alle 10», «fissa un appuntamento col commercialista», «metti in agenda il dentista» (chiede per quando), «questa sera cena con Luca», «martedì alle 9 viene il tecnico» (senza «segna» né «ho») | `agenda_add` |
| «che impegni ho domani?», «cosa ho in programma questa settimana?», «sono libero sabato sera?», «cosa devo fare oggi?» (anche i promemoria di quel giorno), «il weekend ho qualcosa?», «com'è messa la mia settimana?», «che cosa ho a febbraio?», «quando ho il dentista?», «a che ora è la riunione?», «ho il dentista domani?» («Domani no: è sabato…») | `agenda_list` |
| «sposta il dentista a giovedì», «anticipa la riunione alle 9», «rimanda la cena di sabato a domenica», «la riunione slitta alle 18», «il notaio non è più il 5 ma il 7», «la festa la facciamo sabato invece di domenica», «posticipa di un'ora la riunione delle 10», «spostalo alle 11» (quello appena detto o trovato) | `agenda_move` |
| «cancella la cena di sabato», «togli il dentista dall'agenda», «cancellalo» (quello appena detto) — con il pulsante «Rimettilo» | `agenda_cancel` |
| «collega il calendario di Google», «mi colleghi outlook?», «voglio usare il calendario di google» | `calendar_connect` |
| «ascolta sempre», «smetti di ascoltarmi», «mi stai ascoltando?» (risponde sempre il vero) | `listen` |
| «cosa hai sentito?», «mi hai sentito?», «hai sentito quello che ho detto?» (le frasi degli ultimi due minuti) | `overheard` |
| «annulla il timer», «togli il promemoria della torta» (solo quello: se non è chiaro quale, chiede), «annulla tutti i promemoria» | `reminders_cancel` |
| «crea un file sul desktop chiamato spesa e dentro scrivi latte e pane» | `create_file` |
| «crea un file word chiamato appunti», «nuovo file word appunti», «creami un docx appunti» | `create_file` (un vero file Word, .docx) |
| «cerca su internet orari farmacia» | `web_search` |
| «cerca chi ha vinto lo scudetto», «cerca quando apre la posta» (una domanda per sapere, non sui propri file) | `web_search` |
| «apri www.comune.bologna.it» | `open_site` |
| «riassumi www.ilpost.it/…» | `read_page` |

## Frasi che NON deve prendere

| Frase | Dove deve finire |
|---|---|
| «trova la foto della pioggia» | `find_file` (nucleo): `rule_everyday` si ferma se la frase comincia con trova, cerca, apri o dove |
| «cerca il pdf della banca» | `find_file` (nucleo): senza «su internet» non è una ricerca sul web |
| «cerca dove ho messo la bolletta» | `where_is` (nucleo): «ho», «mio», «mi» dicono che è una cosa della persona |
| «cerca cosa rallenta il computer», «cerca quale cartella occupa più spazio» | `performance`, `space`: `rule_web_question` viene dopo i controlli del PC |
| «questo sito è sicuro? poste-ita1iane.com» | `check_url` (sicurezza): `rule_url_check` viene prima di `rule_url_open` |
| «ricordati che le fatture sono in Documenti» | `remember_place` (pacchetto `memory`): «ricordati» senza un'ora non è un promemoria |
| «dove ho messo il contratto» | `where_is` (nucleo) |
| «ricordami domani alle 9 di chiamare Luca», «ricordami che devo chiamare Luca alle 9» | `reminder`: una cosa da fare all'ora detta, non un appuntamento |
| «segnati che il dottore riceve il martedì», «segnati che la caldaia va revisionata a ottobre» | `remember_fact` (pacchetto `memory`): ogni settimana, o un mese senza giorno, non è un appuntamento |
| «segna la ricetta della cena», «segna la cena è costata 40 euro» | `remember_fact`; «segna la cena da Paolo», che è solo il nome di un appuntamento, è `agenda_add` e Mingo chiede il giorno |
| «cancella i file di ieri», «sposta i file sul desktop», «cancella la cronologia di oggi», «ho un problema col pc da martedì» | non l'agenda: file, browser e problemi hanno le loro regole (`_NOT_AGENDA`, `_PAST`) |
| «apri il calendario» | `pc_do` (nucleo): apre l'app Calendario di Windows |
| «mia figlia ascolta sempre la radio», «ascolta la lezione», «mio marito non mi ascolta mai» | non `listen`: accende e spegne solo se la richiesta non dice altro |
| «hai sentito che ha vinto la Juve?», «cosa hai capito?», «cosa ho detto prima?» | non `overheard`: una notizia, o la conversazione nella chat |
| «scrivi a Luca che ci vediamo domani alle 5», «traduci: ho una visita giovedì alle 10» | non l'agenda: le parole sono per un altro (`_TO_SOMEONE`) |
| «che ore sono?» / «a che ora apre la posta?» | `time` solo la prima: «a che ora…» chiede quando succede una cosa, non l'ora di adesso |
| «quando è la festa della mamma?», «cosa c'è stasera in tv?», «cosa ho fatto oggi?», «cosa c'è da mangiare stasera?» | non l'agenda: una festa di tutti, la televisione, il passato, una cosa da fare che non è un impegno |

## Regole e posizione in RULES

Le regole sono in `__init__.py`; l'ordine lo decide solo la lista `RULES` di `mingo/understanding/router.py`.

| Regola | Posizione | Perché lì |
|---|---|---|
| `rule_create_file` | subito dopo annulla e saluti, prima di tutte le altre | il testo da scrivere nel file può dire qualsiasi cosa («crea nota.txt e scrivi non mi va internet») |
| `rule_listen` | dopo `rule_privacy` | «smetti di ascoltare» è anche di `rule_study` (`live_stop`) e «hai il microfono acceso?» dei problemi del PC; con una lezione in corso `do_listen` ferma quella |
| `rule_agenda` | subito prima di `rule_everyday` | «ricordami che giovedì alle 15 ho il dentista» è un appuntamento con il suo avviso, non un promemoria all'ora del dentista; «segna dal dentista martedì» prima di `remember_fact` |
| `rule_everyday` | dopo studio e aiuto, prima di telefono e dei ricordi | «ricordami tra 10 minuti…» è un promemoria, non un ricordo da salvare |
| `rule_url_open` | tra `rule_url_check` e `rule_url_any` (sicurezza) | prima si controlla se un sito è sicuro, poi si apre o si riassume; un indirizzo da solo si controlla |
| `rule_web_search` | dopo le regole degli indirizzi, prima del riordino | «cerca su internet…» non deve finire nella ricerca dei file, che è l'ultima regola |
| `rule_web_question` | dopo i controlli del PC e la scrittura, subito prima di `rule_find_file` | «cerca chi ha vinto…» va su internet e non tra i file, ma «cerca cosa rallenta il computer» resta il controllo di Mingo |

Le regole ricevono `(raw, n, said, original)`: la frase pulita, normalizzata, come è stata detta e come è arrivata.

## Ascolta sempre

Il microfono resta aperto (`mingo/audio/ambient.py`), Silero trova la voce, Parakeet scrive ogni frase e `overheard.appointment` cerca un accordo nelle frasi degli ultimi 2 minuti (`WINDOW`). Una risposta corta («alle sei», «sì») il riconoscitore la rilegge dopo le frasi appena dette (`ambient.SHORT`), perché da sola la scrive in un'altra lingua; alla finestra vanno solo le parole nuove. Per lo stesso motivo la risposta a una domanda di Mingo si legge dopo quella domanda (`Speaker.just_said`), e l'inizio di ogni frase, che può essere una chiamata, dopo «Ehi Mingo, che ore sono?» detto dalla voce di Mingo (`mingo/audio/ehi_mingo.wav`): così il nome si capisce anche dall'altra parte della stanza. Le ore che il riconoscitore scrive a modo suo («alle 6-10», «12.3 quarti», «a luna») tornano come sono state dette, «alle 6 meno 10», in tutto quello che Mingo capisce a voce (`voice.hours_as_said`). In `__init__.py`, sotto «what is said in the room»:

- **Che cosa è un accordo**: qualcuno propone o annuncia un incontro ancora da venire e nessuno lo disdice. Basta l'ora quando si dice che ci si vede («ci vediamo alle 15 al bar», «passo a prenderti alle sei», «alle otto ho il dentista»): è oggi, o domani se è già passata. La domanda dice sempre il giorno, così chi non è d'accordo lo vede. Un'ora da sola («il treno delle 7», «chiudono alle 20») non basta. Vale l'ultima parola: «veramente è alle quattro e mezza», «lo sposto alle cinque», «ho sbagliato, volevo dire venerdì» cambiano l'accordo; «siamo al completo», «domani non c'è» lo tolgono.
- **La domanda** arriva dopo 5 secondi di calma (`CALM`: le correzioni arrivano subito, «anzi, alle sei»), al massimo 30 se continuano a parlare (`PATIENCE`). Sta nell'isola con «Sì» e «No» per 30 secondi da quando si vede (se la chat è aperta sopra l'isola, aspetta) e nelle Novità del menu per chi non c'era; risposto in un posto, sparisce dall'altro. Giorno e ora si leggono sempre: si accorcia il titolo. Se nell'isola c'è già la domanda di una richiesta («Spengo il PC?») o chi parla sta parlando con Mingo, aspetta: un «sì» vale per una domanda sola. Con altre persone è solo scritta: una voce in mezzo a una conversazione disturba. A chi è solo la dice anche a voce, e per 30 secondi (`REPLY`) bastano «sì» o «no» detti a voce, da soli: qualsiasi altra frase non è una risposta e non diventa mai un ordine.
- **«Sì»** è un appuntamento come quelli chiesti a parole (`_write_down`, la stessa strada di `do_agenda_add`): sul PC o nel calendario collegato, con l'avviso e «Annulla». **«No»**: parlarne ancora non basta per richiederlo, nemmeno se poi cambia ora; ridirlo da capo, giorno e ora compresi, sì (`_from_scratch`), al massimo altre due volte (`AGAIN`).
- **Una domanda sola** per incontro (`_Room.asked`): lo stesso accordo torna a ogni frase finché sta nei 2 minuti, e si riconosce dall'ora. Se l'ora cambia la domanda si aggiorna; se era già segnato chiede «Sposto in agenda: Cena da Marco, a domani alle 21:00?»; se lo disdicono la domanda sparisce; se in agenda c'è già qualcosa di quel genere a quell'ora non chiede e lo dice, «È già in agenda: …» (per un «Incontro» senza nome basta qualcosa che comincia a quell'ora). Una domanda scaduta senza risposta torna se lo ridicono.
- **Offerte, solo scritte** (`_offer`), buone anche con altre persone: «devo ricordarmi di comprare il latte», «domani devo chiamare l'idraulico» → «Ti ricordo, signore: chiamare l'idraulico, domani alle 9:00?» (senza un giorno: oggi alle 18, o domani alle 9 se è tardi); «non si sente niente», «questo computer è lentissimo», «non trovo più il file della tesi» → «Vuoi che ci guardi io, signore?». Il problema lo riconosce il giro di sempre (`router`), ma parte solo dopo il «Sì» (`act_meant`). Una volta all'ora per la stessa cosa, e mai sopra un'altra domanda. Non per il telefono, la lavatrice, il computer di un altro o quello che è successo ieri (`aloud.complaint`).
- **Domande dette ad alta voce a nessuno** (`_chime_in`, `aloud.py`; impostazione `chime_in`, spenta di solito): risponde da solo, a voce e nell'isola, se tutte queste cose sono vere:
  1. chi parla è solo (`Ambient.alone()` è `True`, non «non lo so») e nell'ultimo minuto non ha parlato a qualcuno, nemmeno al telefono (`aloud.to_someone`). Solo vuol dire: negli ultimi 3 minuti si è sentita soltanto la voce che ha detto «Hey Mingo», e nessun altro programma usa il microfono o fa sentire qualcosa (una chiamata, un video, la musica). Finché nessuno lo ha chiamato con «Hey Mingo», o dopo una frase di meno di un secondo, è «non lo so» (`mingo/audio/voices.py`; su Mac sempre);
  2. la domanda è generale: non per qualcuno («a che ora arrivi?»), non su di sé («dove ho messo le chiavi?»), non un modo di dire («chi me lo fa fare?»), niente salute e niente futuro. Prima le regole, poi un'occhiata dell'IA grande (un token). Ora, data, conti e meteo non hanno bisogno né dell'IA né della ricerca. Le aperture che sono per forza domande («quanto è alto…», «chi ha inventato…», `_SURELY`) valgono anche con un punto in fondo: il riconoscitore lo mette a una domanda su sei;
  3. **non nomina nessuno** (`aloud.somebody`): nomi e cognomi non vanno mai su internet da soli, nemmeno di persone famose, perché l'IA di questo PC non sa distinguerle dalle altre. Una maiuscola passa solo se è di un luogo o di una cosa nota (`CITIES`, `PLACES`) e la frase ne parla come di un luogo: «quanti abitanti ha Ferrara?» sì, «quanti anni ha Ferrara?» no. Una parola in piccolo che il vocabolario non conosce ferma la domanda: è un cognome scritto male («l'idraulico turri»). Per sapere quanti anni ha un cantante basta chiederlo: «Hey Mingo, …»;
  4. la risposta è sicura: `web_answer(sure=True)` tace se le pagine non la dicono o se c'è un numero che nelle pagine non c'è.

  Al massimo una al minuto (`OFTEN`), mai sopra una voce. Mentre cerca, l'isola scrive «Cerco: …»: è tutto quello che esce dal PC. «Zitto», «basta», «non ce l'avevo con te» subito dopo: per un'ora non parla per primo (`HUSHED`); la seconda volta nello stesso giorno chiede se spegnere l'impostazione.
- **«Cosa hai sentito?»** (`do_overheard`) mostra le frasi ancora in memoria, per chi si chiede se Mingo sente bene.
- **Tace e lascia il microfono** mentre si parla a Mingo, si detta, c'è una lezione o Mingo legge ad alta voce (`_mic_taken`), e riprende da solo. Le frasi di meno di 2 minuti prima restano, quelle più vecchie no.
- **Si vede sempre che ascolta**: un orecchio rosso nell'isola (un clic e smette); con l'isola nascosta, un puntino rosso in alto al centro dello schermo; «Ti ascolto, e chi è con te» con «Smetti» nel menu. Dove il segno non si può vedere (un film a schermo intero, il PC bloccato, nessuna isola) il microfono resta chiuso.
- **Niente di quello che sente si salva**: audio e parole solo in memoria, mai su disco né nel log; su internet va solo la domanda generale di chi è solo, se ha acceso `chime_in`; l'impronta delle voci (solo con `chime_in`) sparisce quando smette di ascoltare; anche la domanda nelle Novità è `private` (non va in `news.json`). Spento, dimentica tutto subito. Lo prova `test_what_was_said_is_in_no_file_and_not_in_the_log`.

## Intent e pulsanti

- `do_time`, `do_date`, `do_countdown`, `do_calc`, `do_convert`, `do_set_city`, `do_weather`
- `do_reminder`, `do_reminders_list`, `do_reminders_cancel`
- `do_create_file`, che usa `_fill_info` per riempire «scrivicela tu»
- `do_web_search`, `do_open_site`, `do_read_page`
- `act_reminder_when`: la risposta a «Quando te lo ricordo?» («alle sei», «fra mezz'ora»), chiesto da `do_reminder` senza ora e da `do_remember_fact` di `memory`.
- `act_reminder_cancel`: il pulsante «Annulla» sotto un promemoria, mostrato da `do_reminder` e `do_reminders_list`; `act_reminder_restore`: «Rimettilo», subito dopo.
- `do_just_said`: quello che l'IA ha letto in una frase detta subito dopo (`after.py`); `act_just_said`: il «Sì» quando Mingo chiede prima («Sposto «Dentista» a giovedì alle 10:00?»).
- `do_listen` e il suo pulsante `act_listen` («Ascolta sempre», «Smetti di ascoltare»); `do_overheard` («cosa hai sentito?»).
- `do_agenda_add`, `do_agenda_list`, `do_agenda_move`, `do_agenda_cancel`, `do_calendar_connect`.
- I pulsanti dell'agenda: `act_agenda_delete` («Annulla» subito dopo averlo segnato, «Cancella» negli elenchi), `act_agenda_restore` («Rimettilo»), `act_agenda_move_to` («Sposta questo» quando i nomi sono più di uno, e «Annulla» dello spostamento), `act_agenda_when` (la risposta a «Per quando lo segno?»), `act_calendar_connect` / `act_calendar_disconnect` (anche dalla riga «Calendario» delle impostazioni).
- «Sì» e «No» della domanda di «Ascolta sempre»: `act_overheard_yes`, `act_overheard_no` (`id` della domanda; se non c'è più, «Questa domanda non c'è più.»). Quelli delle offerte sono `act_meant` (nucleo) e `act_overheard_no`; `act_chime_in` risponde a «Vuoi che non parli più per primo?».

Tutti ricevono il nucleo (`core`) come primo argomento. I pulsanti che il pacchetto mostra ma che sono di altri: `open_file` e `open_location` (file creato, pacchetto `files`), `open_url` (sito, nucleo), `save_note` (riassunto di una pagina, pacchetto `memory`).

## Uso dell'IA

- Le voci `time`, `date`, `countdown`, `weather`, `reminder`, `calc`, `convert`, `create_file` e `web_search` sono nel prompt fisso del ripiego IA (`LLM_INTENTS` e `LLM_SYSTEM` in `router.py`, nel nucleo).
- `do_read_page` usa l'IA per il riassunto: senza modello `handle` risponde che l'IA non c'è.
- **Risposte da internet** (`web_answer`, in `__init__.py`, con `web.py`): `do_web_search` («cerca su internet…», «cerca su google…», «cerca chi ha vinto…») non apre più il browser ma risponde nella chat. Gli stessi passi li usa la chiacchiera di `conversation` per le domande sul mondo (strumento `web_answer`):
  1. dalla domanda si tolgono i nomi della persona e dei suoi cari, codice fiscale, IBAN, carte, indirizzi email, il suo numero di telefono, il numero civico di chi dice dove abita, la targa, le password dette e il giorno di nascita (resta l'anno) (`web.outgoing`); con «cerca su internet…» no: l'ha chiesto con quelle parole. Poi `browser.search` legge la pagina di DuckDuckGo senza JavaScript (`lite.duckduckgo.com`, poi `html.duckduckgo.com` se la prima rifiuta: dopo molte ricerche in un minuto risponde con un controllo per robot). Nessuna chiave, nessun account. Google non si può leggere: senza JavaScript non mostra i risultati. Le pubblicità restano fuori;
  2. i siti che `security.check_url` dà come truffa restano fuori;
  3. `web.best` sceglie dai primi 8 risultati le frasi che hanno più parole della domanda, al massimo 90 parole: l'IA di questo PC legge circa 55 pezzi di parola al secondo, e tutta la pagina dei risultati (circa 650) chiedeva 13-23 secondi;
  4. l'IA risponde in una o due frasi, solo con quelle frasi (`web.SYSTEM`, con la data di oggi; 90 token, temperatura 0.1);
  5. sotto la risposta: «Da internet» con le pagine da cui vengono le frasi (al massimo 3, ognuna col pulsante «Apri») e il pulsante «Cerca su Google» (o il motore del tuo browser) per la ricerca intera.
  
  Senza IA (non scaricata o non ancora accesa) risponde con le frasi stesse, «Ecco cosa dice internet:». Se la ricerca non trova niente o non risponde, `do_web_search` apre il browser come prima.
- `_fill_info` chiede all'IA solo le informazioni che non sa da sé (meteo, ora e data le sa), e solo se il modello è già pronto. Senza modello la frase resta come è stata detta.
- `SKILLS` dà all'IA che sceglie le azioni dell'agenda (`agenda_add`, `agenda_list`, `agenda_move`, `agenda_cancel`, `calendar_connect`), per le frasi che le regole non leggono («il 3 gennaio alle 16 parrucchiere»).
- «Ascolta sempre»: prima di chiedere, se c'è l'IA grande, `overheard.agreed` le fa dare un'occhiata alle ultime frasi (un solo token, una volta per incontro); se dice che non è un accordo Mingo non chiede. E dove le regole non trovano niente ma si è sentita un'ora (`overheard.when_told`), dopo la stessa calma l'IA legge lei le ultime frasi (`overheard.read`): sceglie un numero, copia le parole che dicono quando e il codice calcola il giorno e l'ora; una proposta ancora senza risposta la rilegge con la risposta. Non lo fa se il PC è già impegnato (`background.pc_is_busy`) né dopo tre domande sue senza un «Sì» (`DOUBTS`). Senza IA, o con quella piccola dei PC deboli, valgono le regole. Per le domande dette ad alta voce è il contrario: senza l'IA grande Mingo non cerca niente su internet (`aloud.general`).
- **Quello che si dice subito dopo** un appuntamento, un promemoria o un timer (`follows`, `after.py`): quando le regole di `goes_on` non bastano («ha dato buca», «lunedì la banca è chiusa, quindi martedì», «scrivici che devo portare le analisi») l'IA grande dice con un numero che cosa vuole la persona (spostare, togliere, aggiungere, sapere, essere avvisata prima, cambiare il nome, ripetere ogni giorno, niente) e copia le parole che dicono quando. Contano solo le parole dette davvero, e la data la calcola `after.new_time` da quella di prima. Se è poco sicura, o la frase è una domanda, chiede prima. Senza l'IA grande restano le regole.
- Le istruzioni di questi sguardi non cambiano mai (`INSTRUCTIONS`): il modello le tiene già lette sul disco, senza le parole di nessuno.
- Tutto il resto funziona senza IA, agenda compresa: le frasi solite le leggono le regole, subito.

## Strumenti offerti

| Nome | Riceve | Restituisce | Chi lo usa |
|---|---|---|---|
| `meteo` | `(core, city)` | la temperatura di adesso in °C, intera; `None` se non si riesce a leggere (niente internet, città sconosciuta) | crea file (`_fill_info`), con `core.tool("meteo")` |
| `calendar_status` | `(core)` | quale calendario si può collegare (`google`, `outlook`), quale è collegato, l'accesso in corso, l'errore | la riga «Calendario» delle impostazioni (`Assistant.settings_view`) |
| `listening` | `(core)` | `"on"` se il microfono è aperto su quello che si dice nella stanza, `"lost"` se dovrebbe ma il microfono non risponde, `""` se è chiuso | l'isola e il menu (`Assistant.listening`) |
| `expect` | `(core, seconds)` | `True` se la prossima frase detta nella stanza, entro questi secondi da quando Mingo ha finito di parlare, è la risposta a Mingo senza «Hey Mingo»; `False` se l'orecchio è chiuso | il nucleo, dopo una domanda di Mingo a voce (`Assistant._listen_on`). Le domande che Mingo fa per primo no: lì valgono solo «sì», «no» e «zitto» (`_to_mingo`), il resto non è per lui |
| `web_answer` | `(core, question, sure=False)` | la risposta da internet (testo, pagine «Da internet», «Cerca su…»); `None` se la ricerca non trova niente e, con `sure`, se le pagine non danno la risposta; un errore di rete (`OSError`) se internet non risponde | la chiacchiera (`conversation.do_chat`), con `core.tool("web_answer")` |

## Strumenti usati

Nessuno di altri pacchetti (`USES = []`). Crea file chiede il suo `meteo` con `core.tool("meteo")` e non importandolo: se un giorno crea file diventa un pacchetto a parte, funziona uguale. Se lo strumento manca, il file si crea lo stesso, senza temperatura.

## Impostazioni e lavori automatici

- `SETTINGS = {"always_listen": "Ascolta sempre (anche chi è con te)…"}`, **spento** di solito (`DEFAULT_JOBS` in `mingo/core/config.py`): la persona lo accende sapendo che ascolta anche gli altri. Se manca il riconoscitore lo scarica, e comincia quando è arrivato. `"chime_in"`, **spento** anche lui: la domanda detta ad alta voce va su internet, e l'etichetta lo dice.
- La città è un testo, non un sì/no, quindi resta in `Settings.city` (si imposta con «abito a Bologna»). `do_web_search` legge `Settings.search_engine`.
- `JOBS = {"agenda": ...}` ogni minuto: gli avvisi dell'agenda (un'ora prima, o quanto ha detto la persona; un giorno intero alle 9; le cose da fare, «devo pagare…», all'ora detta) e, con un calendario collegato, manda quello che aspetta (detto senza internet) e rilegge i prossimi due giorni ogni 10 minuti. Dimentica anche le parole sentite più di 2 minuti prima e le domande la cui ora è passata.
- `start(core)` fa partire il controllo dei promemoria (un thread che guarda ogni secondo) e, se «Ascolta sempre» è acceso, l'ascolto. Lo chiama `Assistant.start_background`, e di nuovo l'impostazione quando cambia. `stop(core)` chiude il microfono.
- Lo stato (la cache del meteo, i promemoria, l'agenda e gli account dei calendari, la stanza che ascolta) sta in `core.state["everyday"]`: lo crea `state(core)` la prima volta che serve. L'agenda sul PC è `agenda.json`, i promemoria `reminders.json` (`config.Kept`): un file tenuto fermo da un altro programma (antivirus, copia di sicurezza) non è un file vuoto, non ci si scrive sopra, e quello detto intanto ci va appena si apre, dicendolo a chi l'ha chiesto; uno rovinato resta da parte come `.broken.json`. I token dei calendari sono cifrati con DPAPI (`google_calendar_token.bin`, `microsoft_token.bin`).

## Novità ed eventi

- Un promemoria che suona manda `core.notify(titolo, testo)`, l'evento `{"type": "reminder", "text": ...}` e, se `speak_replies` è acceso, lo dice a voce.
- Un promemoria scaduto mentre Mingo era spento suona al riavvio con «(mentre Mingo era spento)».
- L'avviso di un appuntamento manda `core.notify("Agenda", …)` e lo stesso evento `reminder`; una volta sola, anche dopo un riavvio. Non arriva se l'appuntamento è già cominciato o se è stato segnato quando l'ora dell'avviso era già passata.
- La domanda di «Ascolta sempre», con «Sì» e «No» (mai su disco: al riavvio non c'è più).
- Una Novità: «Il calendario del telefono si è scollegato» (il token è scaduto o revocato), con il pulsante «Ricollega».

## Cosa si può annullare

- Il pacchetto non sposta e non cancella file. Crea file non scrive mai sopra un file che c'è già: aggiunge « (2)» al nome. Il file creato non passa da `ActionLog`, quindi «annulla» non lo toglie.
- Promemoria e timer si annullano con il pulsante «Annulla» o con «annulla il timer»; «Rimettilo» li fa tornare, se l'ora non è già passata.
- Un appuntamento segnato si toglie con «Annulla»; uno cancellato torna con «Rimettilo», o dicendo «annulla» o «no, rimettilo» subito dopo; uno spostato torna dov'era con «Annulla».
- Si toglie e si sposta subito solo l'appuntamento detto (`agenda.exactly`: il giorno, l'ora e le persone nominate). «Cancella la cena con Franco» quando c'è solo «Cena da Marta» chiede: «Proprio così non lo trovo. In agenda c'è **Cena da Marta**, … Lo tolgo?».
- «facciamo un'ora dopo», «facciamo alle 19», «anche giovedì», «me lo ricordi il giorno prima?», «cancella la piscina» (quando in agenda c'è «Piscina»), «l'hanno spostata a giovedì», «l'hanno annullata», «quella sera cena con Anna» (lo stesso giorno), e dopo un promemoria «facciamo alle 10», «aggiungi 5 minuti»: subito, senza IA (`goes_on`). «Ricordamelo anche il giorno prima» aggiunge un promemoria: un appuntamento ha un avviso solo.
- «no, alle 16», «anzi domenica» subito dopo averlo segnato: l'IA riscrive la richiesta intera con la conversazione (`context.CORRECTS`) e, se è lo stesso appuntamento detto meno di 10 minuti prima con un altro giorno o un'altra ora, Mingo lo corregge invece di segnarne un secondo («Ho corretto: **Dentista**, domani alle 16:00.», con «Annulla»). Senza un «no» o un «anzi» nelle parole della persona sono due appuntamenti («segna piscina lunedì alle 18», «segna piscina giovedì alle 18»): Mingo lo dice, con il pulsante per togliere il primo.

## Telefono

Nessun intent di questo pacchetto è in `REMOTE_INTENTS` (`mingo/cloud/bridge.py`): dal telefono non si chiedono.

L'agenda arriva sul telefono collegando il suo calendario (riga «Calendario» delle impostazioni, o «collega il calendario di Google»): Google Calendar (`GoogleCalendar` in `mingo/cloud/google.py`, permesso `calendar.events.owned`, accesso e token suoi, separati da Drive) oppure Outlook (`OutlookCalendar` in `mingo/cloud/microsoft.py`, Microsoft Graph, permesso `Calendars.ReadWrite`). L'avviso detto (o, se la persona non ha detto niente, quello di un'ora prima) va anche nel calendario: il telefono suona insieme al PC (`agenda.outgoing`); per un giorno intero l'avviso lo dà il PC alle 9. Uno alla volta: collegandone uno, gli appuntamenti dell'altro tornano prima sul PC e poi vanno nel nuovo. Collegato, gli appuntamenti stanno nel calendario e non sul PC (niente doppioni); scollegandolo, i prossimi 180 giorni tornano sul PC. Servono gli id delle app: `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` e `MICROSOFT_CLIENT_ID` tra i segreti del repository (li scrive `packaging/build.ps1`); senza, la riga dice che non sono ancora attivi.

## Test, corpus e check su Windows

```
python -m pytest -q tests/test_everyday.py tests/test_agenda.py tests/test_ambient.py tests/test_overheard.py tests/test_after.py tests/test_aloud.py tests/test_room.py tests/test_assistant.py tests/test_packages.py tests/test_snapshot_router.py tests/test_snapshot_heard.py
python packaging/intent_corpus.py
python packaging/create_corpus.py
python packaging/skills_corpus.py
python packaging/live_check.py       # meteo vero, serve internet
```

Ultima misura (2026-11-18, spostamento nel pacchetto, numeri identici a prima):

- `intent_corpus`: 10000 richieste, capite 9992 (99.9%), AZIONE SBAGLIATA 0, non capite 8.
- `create_corpus`: 49739/50000 giuste (99.5%); i 261 errori sono tutti «testo … invece di …» (il testo del file preso un po' diverso).
- `skills_corpus`: 50000/50000 giuste (100.0%).

Se la console di Windows non è UTF-8 i corpora si fermano su «→»: prima `set PYTHONIOENCODING=utf-8`. Il pacchetto non ha check solo Windows.

## Limiti noti

- Il meteo serve internet (Open-Meteo, senza account: manda solo il nome della città).
- Le risposte da internet mandano la domanda a DuckDuckGo (solo la domanda). Se DuckDuckGo cambia la sua pagina, `browser.search_results` non trova più i risultati e Mingo apre il browser come prima: lo dice `tests/test_web.py` solo sulle pagine copiate lì, non su quella vera.
- L'IA legge solo poche frasi dei risultati, non le pagine intere: una domanda che ha la risposta in fondo a una pagina può avere come risposta «i risultati non bastano». Con «Apri» si legge la pagina.
- I promemoria suonano solo con Mingo acceso; quelli scaduti suonano al riavvio.
- Le regole girano anche col pacchetto spento: la frase arriva qui e `handle` risponde che il pacchetto è spento.
- Il riassunto di una pagina che chiede di accedere o è fatta solo di effetti non riesce.
- Domande ad alta voce: un cognome che è anche un luogo o una cosa («Dove si trova Battaglia?») può passare per il luogo; un nome proprio che non è nell'elenco («Zanzibar») resta senza risposta.
- «Ascolta sempre» sente quello che arriva al microfono predefinito di Windows, anche le casse del PC (un video in una finestra). Un appuntamento già segnato e poi disdetto a voce resta in agenda: non propone di toglierlo. Le domande senza risposta si perdono chiudendo Mingo o spegnendo l'ascolto, perché non si salvano.
- Non apre mai il microfono delle cuffie Bluetooth: Windows passerebbe la loro musica alla qualità di una telefonata. Con le cuffie accese usa il microfono del PC (`ambient.microphone`); se non ce n'è un altro non ascolta: il puntino è grigio e il menu dice «Nessun microfono da usare». Solo Windows: sul Mac apre il microfono scelto nel sistema.
- Mentre ascolta il microfono è in uso: Windows mostra la sua icona, e il PC potrebbe non sospendersi da solo (non provato: lo dice `powercfg /requests`, da amministratore).
- Sul Mac, e su Windows se l'isola nativa non parte, il segno è l'isola intera invece del puntino, e con la chat aperta sopra non ascolta; lì il PC bloccato non si riconosce. Mai provato su un Mac vero né con un microfono vero staccato e riattaccato.
- L'agenda non sa ancora gli appuntamenti che si ripetono («ogni lunedì alle 9»): lo dice e chiede un giorno preciso.
- Del calendario Google legge e scrive solo quello principale; i calendari condivisi da altri non li vede. Il calendario di iCloud (iPhone) non c'è.
- Google chiede la sua verifica per il permesso del calendario: finché manca, chi si collega vede «app non verificata» e possono collegarsi al massimo 100 persone di prova.

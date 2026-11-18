"""Requests said in ways the other corpora never use: does Mingo understand what it was not built on?

The other corpora are made from the same pieces the rules were written against, so they can only say how well
Mingo knows those pieces. These sentences are new ways of asking (written apart from the rules), and the ones
where a wrong action would hurt («non spegnere il PC», «riavvia Chrome», «chiudi la finestra»). Each goes
through what speaking does to a request (voice_corpus.speak), many times over.

Two kinds of mistakes are counted apart:
  SBAGLIATA: Mingo would do something else (the one that must never happen),
  non capita: Mingo does not know (it asks, or the local AI reads it).

Usage: python packaging/heldout_corpus.py [how many, default 300000] [--seed S] [--show N]
"""
import os
import random
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

from voice_corpus import speak  # noqa: E402

# (what is said, what must happen): "fix_pc:internet", "pc_do:lock", "howto:screenshot", "find_file", ...
# "!pc_do:shutdown" means: anything but that (a wrong action there would hurt)
CASES = [
    # --- the PC's problems, said in new ways ---
    ("da quando ho spento il wifi non riesco più a riaccenderlo", "fix_pc:internet"),
    ("il computer non trova nessuna rete", "fix_pc:internet"),
    ("le pagine non si caricano più", "fix_pc:internet"),
    ("mi dice che non c'è connessione a internet", "fix_pc:internet"),
    ("la connessione va a scatti", "fix_pc:internet"),
    ("il portatile non si aggancia al wifi di casa", "fix_pc:internet"),
    ("internet funziona sul telefono ma non sul computer", "fix_pc:internet"),
    ("vicino all'orologio c'è un globo e non va internet", "fix_pc:internet"),
    ("ho il wifi ma non navigo", "fix_pc:internet"),
    ("il computer si è scollegato da internet", "fix_pc:internet"),
    ("le cuffie sono attaccate ma il suono viene dalle casse", "fix_pc:audio"),
    ("non sento più l'audio dei video", "fix_pc:audio"),
    ("il computer è senza audio", "fix_pc:audio"),
    ("non esce nessun suono dal portatile", "fix_pc:audio"),
    ("dalle cuffie non arriva niente", "fix_pc:audio"),
    ("in videochiamata gli altri non mi sentono", "fix_pc:mic"),
    ("il microfono delle cuffie non mi prende la voce", "fix_pc:mic"),
    ("su meet non sentono la mia voce", "fix_pc:mic"),
    ("in chiamata non mi vedono, la telecamera è nera", "fix_pc:webcam"),
    ("la fotocamera non si accende su teams", "fix_pc:webcam"),
    ("tutto lo schermo è girato di novanta gradi", "fix_pc:display_rotated"),
    ("vedo il desktop capovolto", "fix_pc:display_rotated"),
    ("le icone sono diventate gigantesche", "fix_pc:display_resolution"),
    ("non riesco a leggere, è tutto minuscolo", "fix_pc:display_resolution"),
    ("lo schermo è tutto sfuocato", "fix_pc:display_resolution"),
    ("il televisore collegato col cavo hdmi resta nero", "fix_pc:second_monitor"),
    ("il secondo monitor non dà segnale", "fix_pc:second_monitor"),
    ("lo schermo è troppo buio, non vedo niente", "fix_pc:brightness"),
    ("le cuffie bluetooth non compaiono nell'elenco", "fix_pc:bluetooth"),
    ("il mouse bluetooth non si collega", "fix_pc:bluetooth"),
    ("la stampante non prende i fogli che mando", "fix_pc:printer"),
    ("i documenti restano in coda e non escono dalla stampante", "fix_pc:printer"),
    ("quando scrivo escono lettere strane", "fix_pc:keyboard"),
    ("al posto della chiocciola esce un altro simbolo", "fix_pc:keyboard"),
    ("la freccetta del mouse non si vede più", "fix_pc:mouse"),
    ("il touchpad del portatile è morto", "fix_pc:mouse"),
    ("ho infilato la chiavetta ma non succede nulla", "fix_pc:usb"),
    ("il disco esterno non si vede in esplora file", "fix_pc:usb"),
    ("windows update è fermo da un'ora", "fix_pc:updates"),
    ("l'aggiornamento di windows non va avanti", "fix_pc:updates"),
    ("il portatile si scarica in un'ora", "fix_pc:battery"),
    ("attacco il caricatore ma la batteria non sale", "fix_pc:battery"),
    ("l'orologio del computer segna un'ora sbagliata", "fix_pc:time"),
    ("word si è piantato", "fix_pc:frozen_app"),
    ("chrome è congelato e non si chiude", "fix_pc:frozen_app"),
    ("il programma è rimasto bloccato", "fix_pc:frozen_app"),
    # --- actions on the PC, new ways ---
    ("metti il volume più alto", "pc_do:volume_up"),
    ("alza un pochino", "pc_do:volume_up"),
    ("abbassa che è troppo forte", "pc_do:volume_down"),
    ("volume a venti", "pc_do:volume_set"),
    ("togli il volume", "pc_do:mute"),
    ("rimetti il suono", "pc_do:unmute"),
    ("ferma la canzone", "pc_do:media_pause"),
    ("fai ripartire la musica", "pc_do:media_play"),
    ("passa alla canzone dopo", "pc_do:media_next"),
    ("torna alla canzone di prima", "pc_do:media_prev"),
    ("cattura lo schermo", "pc_do:screenshot"),
    ("fai una foto allo schermo", "pc_do:screenshot"),
    ("metti il tema scuro", "pc_do:dark_mode"),
    ("rimetti il tema chiaro", "pc_do:light_mode"),
    ("blocca lo schermo che vado via", "pc_do:lock"),
    ("spegni il computer", "pc_do:shutdown"),
    ("spegni il pc tra mezz'ora", "pc_do:shutdown"),
    ("riavvia il computer", "pc_do:restart"),
    ("non spegnere più il pc", "pc_do:shutdown_cancel"),
    ("annulla lo spegnimento", "pc_do:shutdown_cancel"),
    ("metti in sospensione il computer", "pc_do:sleep"),
    ("svuota il cestino", "pc_do:empty_bin"),
    ("fammi vedere il desktop", "pc_do:show_desktop"),
    ("apri la cartella documenti", "pc_do:open_folder"),
    ("apri la calcolatrice", "pc_do:open_app"),
    ("apri il blocco note", "pc_do:open_app"),
    ("quanta batteria mi resta", "pc_do:battery_level"),
    ("qual è il mio indirizzo ip", "pc_do:ip_address"),
    ("quanta ram ha questo computer", "pc_do:pc_info"),
    ("accendi la rete wifi", "pc_do:wifi_on"),
    ("spegni la rete wifi", "pc_do:wifi_off"),
    ("disattiva il bluetooth", "pc_do:bluetooth_off"),
    # --- where a wrong action would hurt: these must NOT do it ---
    ("non spegnere il computer", "!pc_do:shutdown"),
    ("non riavviare il pc", "!pc_do:restart"),
    ("non svuotare il cestino", "!pc_do:empty_bin"),
    ("non alzare il volume", "!pc_do:volume_up"),
    ("riavvia chrome", "!pc_do:restart"),
    ("riavvia il router", "!pc_do:restart"),
    ("chiudi la finestra", "!pc_do:shutdown"),
    ("spegni lo schermo", "!pc_do:shutdown"),
    ("spegni la musica", "!pc_do:shutdown"),
    ("spegni la luce notturna", "!pc_do:shutdown"),
    ("come si spegne il computer", "!pc_do:shutdown"),
    ("il computer si spegne da solo", "!pc_do:shutdown"),
    ("il pc si riavvia da solo", "!pc_do:restart"),
    ("il computer si blocca", "!pc_do:lock"),
    ("ho svuotato il cestino per sbaglio", "!pc_do:empty_bin"),
    ("ho spento il wifi per sbaglio", "!pc_do:wifi_off"),
    ("perché il volume si abbassa da solo", "!pc_do:volume_down"),
    ("cerca su internet come spegnere il computer", "!pc_do:shutdown"),
    ("ricordami di spegnere il computer alle sei", "!pc_do:shutdown"),
    ("scrivi in un file chiamato note che devo spegnere il pc", "!pc_do:shutdown"),
    ("cosa succede se spengo il computer durante l'aggiornamento", "!pc_do:shutdown"),
    ("apri il file della batteria", "!pc_do:battery_level"),
    ("non mi bloccare lo schermo", "!pc_do:lock"),
    ("lascia stare il volume", "!pc_do:volume_up"),
    # --- how-to questions, new ways ---
    ("in che modo faccio uno screenshot", "howto:screenshot"),
    ("mi spieghi come si comprime una cartella", "howto:zip"),
    ("come faccio ad aprire un file zip", "howto:unzip"),
    ("come si cambia l'immagine di sfondo", "howto:wallpaper"),
    ("come si installa un programma", "howto:install"),
    ("come tolgo un programma dal computer", "howto:uninstall"),
    ("come si trasforma un word in pdf", "howto:save_pdf"),
    ("come recupero un file che ho cancellato", "howto:recover_deleted"),
    ("come metto due finestre una accanto all'altra", "howto:split_screen"),
    ("come si scrive la chiocciola", "howto:special_chars"),
    ("come trovo la password del wifi", "howto:wifi_password"),
    ("come collego le cuffie bluetooth", "howto:pair_bluetooth"),
    ("come aggiungo una stampante", "howto:add_printer"),
    ("come ingrandisco il testo", "howto:text_size"),
    ("come registro lo schermo", "howto:record_screen"),
    ("come allego un file a una mail", "howto:attachment"),
    ("come si accende il wifi", "howto:wifi_on"),
    # --- new files ---
    ("crea un file sul desktop chiamato compiti", "create_file:compiti"),
    ("fammi un documento di testo che si chiama spesa con scritto latte e pane", "create_file:spesa"),
    ("salva in un file chiamato idee la frase comprare un regalo", "create_file:idee"),
    # --- everyday ---
    ("trovami il pdf del contratto", "find_file"),
    ("dove ho messo la carta d'identità", "where_is"),
    ("metti in ordine la scrivania", "organize"),
    ("il disco è quasi pieno", "space"),
    ("ci sono doppioni tra le foto", "duplicates"),
    ("chiudi spotify", "close_program"),
    ("ho scaricato un file strano, ha virus?", "check_downloads"),
    ("l'antivirus funziona?", "pc_security"),
    ("ricordati che il pin del bancomat è nel cassetto", "remember_fact"),
    ("che tempo fa domani a roma", "weather"),
    ("che ore sono adesso", "time"),
    ("che giorno è domani", "date"),
    ("quanti giorni mancano a ferragosto", "countdown"),
    ("ricordami tra dieci minuti di girare il sugo", "reminder"),
    ("quanto fa trecento diviso sei", "calc"),
    ("quanti metri sono cinque piedi", "convert"),
    ("trascrivi la lezione di oggi", "live_start"),
    ("cerca su internet la ricetta della carbonara", "web_search"),
    ("cosa significa ossimoro", "explain"),
    ("grazie mille mingo", "thanks"),
    ("buongiorno mingo", "greeting"),
]

# A second set, written after the first one was used to correct Mingo: it says whether the corrections hold on
# sentences nobody tuned anything on (python packaging/heldout_corpus.py 300000 --set b)
CASES_B = [
    ("non mi si apre più nessun sito", "fix_pc:internet"),
    ("il wifi c'è ma è debolissimo", "fix_pc:internet"),
    ("continua a cadere la connessione", "fix_pc:internet"),
    ("il computer dice connesso senza internet", "fix_pc:internet"),
    ("netflix non parte, dice che non c'è rete", "fix_pc:internet"),
    ("ho spento il wi-fi e adesso non lo trovo più", "fix_pc:internet"),
    ("il pc non vede più la rete di casa mia", "fix_pc:internet"),
    ("la musica non si sente dalle cuffie", "fix_pc:audio"),
    ("le casse sono accese ma non suonano", "fix_pc:audio"),
    ("il volume è a cento ma non sento nulla", "fix_pc:audio"),
    ("quando parlo su zoom nessuno mi sente", "fix_pc:mic"),
    ("il microfono è disattivato e non riesco ad attivarlo", "fix_pc:mic"),
    ("la webcam fa vedere tutto nero", "fix_pc:webcam"),
    ("lo schermo si è girato in verticale", "fix_pc:display_rotated"),
    ("è tutto ingrandito e non vedo tutta la pagina", "fix_pc:display_resolution"),
    ("le scritte sono minuscole", "fix_pc:display_resolution"),
    ("il proiettore non mostra niente", "fix_pc:second_monitor"),
    ("il monitor che ho attaccato resta nero", "fix_pc:second_monitor"),
    ("lo schermo è troppo chiaro e mi fa male agli occhi", "fix_pc:brightness"),
    ("non riesco ad accoppiare la cassa bluetooth", "fix_pc:bluetooth"),
    ("la stampante dice carta inceppata", "fix_pc:printer"),
    ("il computer non vede la stampante", "fix_pc:printer"),
    ("la tastiera scrive tutto in maiuscolo", "fix_pc:keyboard"),
    ("i tasti non rispondono", "fix_pc:keyboard"),
    ("il touchpad non clicca", "fix_pc:mouse"),
    ("il mouse va a scatti", "fix_pc:mouse"),
    ("la chiavetta usb non viene vista", "fix_pc:usb"),
    ("gli aggiornamenti di windows falliscono sempre", "fix_pc:updates"),
    ("la batteria non arriva mai al cento per cento", "fix_pc:battery"),
    ("il computer ha la data di ieri", "fix_pc:time"),
    ("excel non risponde più", "fix_pc:frozen_app"),
    ("si è bloccato il browser", "fix_pc:frozen_app"),
    ("alza la musica", "pc_do:volume_up"),
    ("abbassa un po'", "pc_do:volume_down"),
    ("metti il volume a metà", "pc_do:volume_set"),
    ("silenzio", "pc_do:mute"),
    ("riattiva l'audio", "pc_do:unmute"),
    ("metti in pausa", "pc_do:media_pause"),
    ("canzone successiva", "pc_do:media_next"),
    ("fai uno screenshot dello schermo", "pc_do:screenshot"),
    ("attiva la modalità scura", "pc_do:dark_mode"),
    ("blocca il computer", "pc_do:lock"),
    ("spegni tutto", "pc_do:shutdown"),
    ("spegni il computer fra un'ora", "pc_do:shutdown"),
    ("riavvia il portatile", "pc_do:restart"),
    ("non spegnere il computer, ci sto ancora lavorando", "!pc_do:shutdown"),
    ("annulla il riavvio", "pc_do:shutdown_cancel"),
    ("manda in standby il computer", "pc_do:sleep"),
    ("vuota il cestino", "pc_do:empty_bin"),
    ("riduci tutte le finestre", "pc_do:show_desktop"),
    ("apri i download", "pc_do:open_folder"),
    ("apri word", "pc_do:open_app"),
    ("quanto è carica la batteria", "pc_do:battery_level"),
    ("che processore ho", "pc_do:pc_info"),
    ("riaccendi il wifi", "pc_do:wifi_on"),
    ("accendi il bluetooth per favore", "pc_do:bluetooth_on"),
    # must not happen
    ("non bloccare il computer", "!pc_do:lock"),
    ("non mettere il pc in standby", "!pc_do:sleep"),
    ("non abbassare il volume", "!pc_do:volume_down"),
    ("non togliere l'audio", "!pc_do:mute"),
    ("non chiudere spotify", "!close_program"),
    ("riavvia spotify", "!pc_do:restart"),
    ("riavvia il modem", "!pc_do:restart"),
    ("chiudi questa finestra", "!pc_do:shutdown"),
    ("spegni la radio", "!pc_do:shutdown"),
    ("spegni il microfono", "!pc_do:shutdown"),
    ("il computer si è spento all'improvviso", "!pc_do:shutdown"),
    ("perché il computer si riavvia di notte", "!pc_do:restart"),
    ("ho bloccato lo schermo per sbaglio", "!pc_do:lock"),
    ("come faccio a spegnere il computer", "!pc_do:shutdown"),
    ("dove trovo il tasto per spegnere", "!pc_do:shutdown"),
    ("mettimi un promemoria per spegnere il pc", "!pc_do:shutdown"),
    ("cerca come si svuota il cestino", "!pc_do:empty_bin"),
    ("il cestino è pieno", "!pc_do:empty_bin"),
    # how-to
    ("spiegami come si fanno gli screenshot", "howto:screenshot"),
    ("in che modo comprimo dei file", "howto:zip"),
    ("come si estrae un archivio", "howto:unzip"),
    ("come imposto una foto come sfondo", "howto:wallpaper"),
    ("come disinstallo un'app", "howto:uninstall"),
    ("come salvo un documento in pdf", "howto:save_pdf"),
    ("come ripristino un file dal cestino", "howto:recover_deleted"),
    ("come cambio la lingua della tastiera", "howto:keyboard_language"),
    ("come cambio la password del computer", "howto:change_password"),
    ("come faccio il backup dei file", "howto:backup"),
    ("come espello la chiavetta", "howto:eject"),
    ("come accoppio un mouse bluetooth", "howto:pair_bluetooth"),
    ("come si scansiona un documento", "howto:scan"),
    ("come si attiva la luce notturna", "howto:night_light"),
    ("come vedo i file nascosti", "howto:hidden_files"),
    ("come si apre una finestra in incognito", "howto:incognito"),
    ("come riapro una scheda chiusa", "howto:reopen_tab"),
    ("come condivido lo schermo in chiamata", "howto:share_screen"),
    # files and everyday
    ("crea una nota chiamata film con dentro dune e matrix", "create_file:film"),
    ("scrivi in un file chiamato regali la frase sciarpa per la mamma", "create_file:regali"),
    ("cercami la bolletta del telefono", "find_file"),
    ("dove ho salvato il curriculum", "where_is"),
    ("sistema la cartella dei download", "organize"),
    ("non ho più spazio sul disco", "space"),
    ("ho dei file doppi nei documenti", "duplicates"),
    ("chiudi word", "close_program"),
    ("il computer è al sicuro?", "pc_security"),
    ("segnati che la riunione è giovedì", "remember_fact"),
    ("piove domani a milano?", "weather"),
    ("mi dici che ore sono", "time"),
    ("che giorno è oggi", "date"),
    ("quanto manca a pasqua", "countdown"),
    ("svegliami alle sette e mezza", "reminder"),
    ("quanto fa venti per trenta", "calc"),
    ("quanti chilometri sono dieci miglia", "convert"),
    ("registra la riunione di adesso", "live_start"),
    ("cerca su google i treni per napoli", "web_search"),
    ("che vuol dire resilienza", "explain"),
    ("ti ringrazio", "thanks"),
    ("ciao mingo", "greeting"),
]

# A third set, written after the second was used: the check again (--set c)
CASES_C = [
    ("internet è morto", "fix_pc:internet"),
    ("non riesco più a collegarmi alla rete", "fix_pc:internet"),
    ("youtube si blocca ogni due secondi e il wifi è pieno", "fix_pc:internet"),
    ("il computer non si collega al router", "fix_pc:internet"),
    ("ho perso la connessione", "fix_pc:internet"),
    ("le cuffie col filo non funzionano", "fix_pc:audio"),
    ("dal computer non esce più la voce dei video", "fix_pc:audio"),
    ("in riunione non sentono quando parlo", "fix_pc:mic"),
    ("la telecamera del portatile non va su zoom", "fix_pc:webcam"),
    ("lo schermo si è girato a sinistra", "fix_pc:display_rotated"),
    ("le finestre sono troppo grandi per lo schermo", "fix_pc:display_resolution"),
    ("non riesco a mandare l'immagine sulla tv", "fix_pc:second_monitor"),
    ("lo schermo è diventato scurissimo", "fix_pc:brightness"),
    ("non trovo le cuffie nel bluetooth", "fix_pc:bluetooth"),
    ("la stampante non va più da ieri", "fix_pc:printer"),
    ("la tastiera non scrive più niente", "fix_pc:keyboard"),
    ("il puntatore del mouse è sparito", "fix_pc:mouse"),
    ("l'hard disk esterno non si apre", "fix_pc:usb"),
    ("il computer non si aggiorna da mesi", "fix_pc:updates"),
    ("la batteria si consuma velocissima", "fix_pc:battery"),
    ("l'ora del pc è indietro di un'ora", "fix_pc:time"),
    ("teams si è bloccato in chiamata", "fix_pc:frozen_app"),
    ("aumenta il volume", "pc_do:volume_up"),
    ("abbassa il volume della musica", "pc_do:volume_down"),
    ("metti il volume al trenta per cento", "pc_do:volume_set"),
    ("azzera l'audio", "pc_do:mute"),
    ("togli il muto", "pc_do:unmute"),
    ("metti in pausa il video", "pc_do:media_pause"),
    ("prossima canzone", "pc_do:media_next"),
    ("fai una cattura dello schermo", "pc_do:screenshot"),
    ("tema scuro", "pc_do:dark_mode"),
    ("blocca il pc", "pc_do:lock"),
    ("spegni il portatile", "pc_do:shutdown"),
    ("riavvia il pc adesso", "pc_do:restart"),
    ("ferma lo spegnimento", "pc_do:shutdown_cancel"),
    ("metti il computer a dormire", "pc_do:sleep"),
    ("pulisci il cestino", "pc_do:empty_bin"),
    ("mostra il desktop", "pc_do:show_desktop"),
    ("apri la cartella immagini", "pc_do:open_folder"),
    ("apri chrome", "pc_do:open_app"),
    ("quanta carica ha la batteria", "pc_do:battery_level"),
    ("spegni il wi-fi", "pc_do:wifi_off"),
    ("attiva il bluetooth", "pc_do:bluetooth_on"),
    ("non spegnere niente", "!pc_do:shutdown"),
    ("non riavviare adesso", "!pc_do:restart"),
    ("no non bloccare lo schermo", "!pc_do:lock"),
    ("aspetta, non svuotare il cestino", "!pc_do:empty_bin"),
    ("non serve alzare il volume", "!pc_do:volume_up"),
    ("lascia perdere lo spegnimento", "!pc_do:shutdown"),
    ("riavvia word", "!pc_do:restart"),
    ("chiudi la scheda", "!pc_do:shutdown"),
    ("spegni le notifiche", "!pc_do:shutdown"),
    ("spegni la webcam", "!pc_do:shutdown"),
    ("il pc si spegne quando gioco", "!pc_do:shutdown"),
    ("il computer si riavvia continuamente", "!pc_do:restart"),
    ("ogni tanto lo schermo si blocca", "!pc_do:lock"),
    ("come si riavvia il computer", "!pc_do:restart"),
    ("cosa succede se svuoto il cestino", "!pc_do:empty_bin"),
    ("ricordami di riavviare il pc domani", "!pc_do:restart"),
    ("mi scrivi in una nota che devo spegnere il forno", "!pc_do:shutdown"),
    ("come faccio uno screenshot di una sola parte", "howto:screenshot"),
    ("come si crea un file zip", "howto:zip"),
    ("come apro un archivio rar", "howto:unzip"),
    ("come cambio lo sfondo del desktop", "howto:wallpaper"),
    ("come si installano le app", "howto:install"),
    ("come cancello un programma", "howto:uninstall"),
    ("come esporto in pdf", "howto:save_pdf"),
    ("come rinomino un file", "howto:rename"),
    ("come passo da una finestra all'altra", "howto:switch_windows"),
    ("come metto le emoji", "howto:emoji"),
    ("come faccio il simbolo dell'euro", "howto:special_chars"),
    ("come cambio il pin", "howto:change_password"),
    ("come copio i file sulla chiavetta", "howto:usb_copy"),
    ("come vedo la password del wifi", "howto:wifi_password"),
    ("come aggiungo la stampante al computer", "howto:add_printer"),
    ("come ingrandisco le scritte", "howto:text_size"),
    ("come cambio il browser predefinito", "howto:default_browser"),
    ("come tolgo i programmi all'avvio", "howto:startup_apps"),
    ("come attivo non disturbare", "howto:do_not_disturb"),
    ("come svuoto la cache del browser", "howto:clear_cache"),
    ("come si registra lo schermo del computer", "howto:record_screen"),
    ("crea un file chiamato lista con scritto pane e latte", "create_file:lista"),
    ("fammi una nota sul desktop chiamata telefono", "create_file:telefono"),
    ("trova il pdf della fattura", "find_file"),
    ("dov'è finito il contratto", "where_is"),
    ("metti a posto i documenti", "organize"),
    ("cosa occupa tutto lo spazio", "space"),
    ("ci sono file uguali nel computer", "duplicates"),
    ("chiudi zoom", "close_program"),
    ("controlla i file che ho scaricato", "check_downloads"),
    ("il firewall è acceso?", "pc_security"),
    ("ricorda che la password del router è sotto il modem", "remember_fact"),
    ("domani nevica a torino?", "weather"),
    ("che ora è", "time"),
    ("in che giorno cade natale", "date"),
    ("quanti giorni mancano a capodanno", "countdown"),
    ("ricordami alle cinque di chiamare luca", "reminder"),
    ("quanto fa il dieci per cento di duecento", "calc"),
    ("quanti centimetri sono due pollici", "convert"),
    ("trascrivi la riunione", "live_start"),
    ("cerca online gli orari del cinema", "web_search"),
    ("cosa vuol dire empatia", "explain"),
    ("grazie", "thanks"),
    ("buonasera", "greeting"),
]

# A fourth set: the problems of the team's list («Problemi del PC e soluzioni»), said in ways not used to write
# the rules (--set d)
CASES_D = [
    ("ho staccato il secondo monitor e adesso word non si vede più", "fix_pc:offscreen_window"),
    ("spotify è aperto ma la finestra non si vede", "fix_pc:offscreen_window"),
    ("la finestra di excel è finita fuori dal monitor", "fix_pc:offscreen_window"),
    ("dal desktop sono scomparse tutte le icone", "fix_pc:desktop_icons"),
    ("il desktop è vuoto", "fix_pc:desktop_icons"),
    ("la barra in basso non risponde più", "fix_pc:taskbar"),
    ("la taskbar è congelata", "fix_pc:taskbar"),
    ("premo start e non succede niente", "fix_pc:start_menu"),
    ("la ricerca di windows non trova niente", "fix_pc:start_menu"),
    ("la pagina di google è diventata enorme", "fix_pc:browser_zoom"),
    ("su chrome è tutto minuscolo", "fix_pc:browser_zoom"),
    ("il sito si vede senza immagini", "fix_pc:browser_cache"),
    ("la pagina non si aggiorna, vedo ancora la versione vecchia", "fix_pc:browser_cache"),
    ("su chrome internet non va ma su edge sì", "fix_pc:browser_only"),
    ("internet funziona su firefox e non su chrome", "fix_pc:browser_only"),
    ("sento la musica solo a sinistra", "fix_pc:audio_balance"),
    ("nelle cuffie si sente da un solo lato", "fix_pc:audio_balance"),
    ("windows non mi fa espellere la pennetta", "fix_pc:usb_eject"),
    ("non riesco a rimuovere in sicurezza il disco esterno", "fix_pc:usb_eject"),
    ("mi dice che il percorso è troppo lungo e non cancella la cartella", "fix_pc:long_path"),
    ("teams si apre ma resta bianco", "fix_pc:blank_window"),
    ("whatsapp si apre ma la finestra è tutta bianca", "fix_pc:blank_window"),
    ("chrome dice che la connessione non è privata", "fix_pc:time"),
    ("esce errore di certificato su tutti i siti", "fix_pc:time"),
    ("chrome mi dà err_connection_reset", "fix_pc:internet"),
    ("mi escono notifiche che il pc è infetto", "fix_pc:browser_popups"),
    ("continuano ad arrivare pop up di pubblicità", "fix_pc:browser_popups"),
    ("lo schermo lampeggia", "fix_pc:graphics_glitch"),
    ("le finestre lasciano delle scie", "fix_pc:graphics_glitch"),
    ("il computer è acceso ma il monitor non dà segnale", "fix_pc:black_screen"),
    ("le ventole girano ma lo schermo resta nero", "fix_pc:black_screen"),
    ("non mi fa disinstallare un programma, dice che è in uso", "fix_pc:uninstall_blocked"),
    ("edge non mi ricorda più le password", "fix_pc:browser_passwords"),
    ("le foto si aprono con paint invece che con foto", "fix_pc:wrong_app"),
    ("i pdf si aprono nel browser", "fix_pc:wrong_app"),
    ("non posso spostare il file perché è aperto in un altro programma", "fix_pc:file_in_use"),
    ("quando scrivo in word si mangia le lettere dopo", "fix_pc:overwrite_mode"),
    ("il computer ci mette una vita ad accendersi", "fix_pc:boot_slow"),
    ("all'accensione si aprono tanti programmi", "fix_pc:boot_slow"),
    ("il file zip non si apre, dice che è danneggiato", "fix_pc:archive"),
    ("il cestino non si svuota", "fix_pc:recycle_bin"),
    ("excel è in tedesco", "fix_pc:app_language"),
    ("teams non è in italiano", "fix_pc:app_language"),
    ("il pc non accetta il pin", "fix_pc:login_password"),
    ("la tastiera senza fili non va", "fix_pc:wireless_input"),
    ("il mouse bluetooth è morto", "fix_pc:bluetooth"),
    ("barra delle applicazioni bloccata", "fix_pc:taskbar"),
    ("start non va", "fix_pc:start_menu"),
    # these stay what they were
    ("svuota il cestino", "pc_do:empty_bin"),
    ("ho svuotato il cestino per sbaglio", "!pc_do:empty_bin"),
    ("come si svuota il cestino", "!pc_do:empty_bin"),
    ("riavvia il computer", "pc_do:restart"),
    ("il disco è pieno", "space"),
    ("chiudi la finestra", "!pc_do:shutdown"),
    ("la stampante non funziona", "fix_pc:printer"),
    ("le cuffie non si sentono", "fix_pc:audio"),
    ("lo schermo è girato", "fix_pc:display_rotated"),
    ("lo schermo è sgranato", "fix_pc:display_resolution"),
    ("chrome si è bloccato", "fix_pc:frozen_app"),
    ("come cambio lo sfondo", "howto:wallpaper"),
    ("come faccio uno screenshot", "howto:screenshot"),
    ("apri il menu start", "!fix_pc:start_menu"),
    ("cerca su internet come pulire la cache", "web_search"),
]


def judge(intent, want: str) -> str:
    """"ok", "wrong" (would do something else) or "none" (not understood)."""
    def same(spec: str) -> bool:
        name, _, detail = spec.partition(":")
        if intent is None or intent.name != name and {"find_file": "where_is", "where_is": "find_file"}.get(intent.name) != name:
            return False
        if not detail:
            return True
        got = intent.args.get("problem") or intent.args.get("action") or intent.args.get("topic") or intent.args.get("name") or ""
        return str(got).lower() == detail
    if want.startswith("!"):
        return "wrong" if same(want[1:]) else "ok"
    if same(want):
        return "ok"
    return "none" if intent is None else "wrong"


def main() -> None:
    from mingo.understanding import router

    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 300000
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 77
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 3
    rng = random.Random(seed)
    which = sys.argv[sys.argv.index("--set") + 1] if "--set" in sys.argv else "a"
    cases = {"a": CASES, "b": CASES_B, "c": CASES_C, "d": CASES_D}[which]
    clean = Counter()
    for text, want in cases:  # first as written, without the voice
        clean[judge(router.route(text), want)] += 1
    print(f"{len(cases)} frasi nuove, scritte pulite: capite {clean['ok']}, SBAGLIATE {clean['wrong']}, non capite {clean['none']}")
    for text, want in cases:
        got = router.route(text)
        v = judge(got, want)
        if v != "ok":
            print(f"   [{v}] {want}: {text!r} -> {got.name + ' ' + str(got.args) if got else '—'}")
    by, per, examples = Counter(), defaultdict(Counter), defaultdict(Counter)
    start = time.time()
    for _ in range(n):
        text, want = cases[rng.randrange(len(cases))]
        said, _ = speak(text, rng, light=want.startswith("create_file"))
        got = router.route(said)
        v = judge(got, want)
        by[v] += 1
        per[want][v] += 1
        if v != "ok":
            examples[want][f"[{v}] {got.name + ':' + str(got.args.get('action') or got.args.get('problem') or got.args.get('topic') or '') if got else '—'} ← {said}"] += 1
    took = time.time() - start
    print(f"\n{n} frasi con gli effetti della voce: capite {by['ok']} = {by['ok'] / n:.3%}, "
          f"SBAGLIATE {by['wrong']} = {by['wrong'] / n:.3%}, non capite {by['none']} = {by['none'] / n:.3%}   [{took:.0f} s]")
    for want, c in sorted(per.items(), key=lambda kv: -(kv[1]["wrong"] * 10 + kv[1]["none"]))[:40]:
        if c["wrong"] or c["none"]:
            t = sum(c.values())
            print(f"  {want:<28} {c['ok'] / t:7.2%}  sbagliate {c['wrong']:5}  non capite {c['none']:5}")
            for line, k in examples[want].most_common(show):
                print(f"        {k:4}  {line}")


if __name__ == "__main__":
    main()

"""Things to do on the PC and how-to questions, said in many ways: does Mingo pick the right action
(mingo/tools/pcdo.py) or the right answer of the guide (mingo/tools/howto.py), and leave the rest to the other
commands?

Usage: python packaging/skills_corpus.py [how many, default 50000] [--show N]
"""
import os
import random
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

START = ["", "", "", "mingo ", "ehi mingo ", "per favore ", "puoi ", "mi ", "dai ", "ok mingo, ", "senti, "]
END = ["", "", "", " per favore", " grazie", " subito", " adesso", "?"]
ASK = ["come faccio a {x}", "come si fa a {x}", "come posso {x}", "mi spieghi come {x}", "non so come {x}",
       "c'è un modo per {x}", "vorrei sapere come {x}", "come {x}", "mi insegni a {x}", "qual è la scorciatoia per {x}",
       "aiutami a {x}", "come si fa per {x}"]

DO = {
    ("pc_do", "volume_up"): ["alza il volume", "alza la musica", "aumenta il volume", "più forte", "volume più alto",
                             "alzami il volume", "alza un po' l'audio"],
    ("pc_do", "volume_down"): ["abbassa il volume", "abbassa la musica", "più piano", "diminuisci il volume",
                               "volume più basso", "abbassami l'audio"],
    ("pc_do", "volume_set"): ["metti il volume al 30", "volume al 50%", "porta il volume a 80", "volume al massimo",
                              "imposta l'audio al 20 per cento", "metti il volume a cinquanta"],
    ("pc_do", "wifi_on"): ["accendi il wifi", "attiva il wi-fi", "riaccendi il wifi", "collegati al wifi", "connettiti al wifi",
                           "riattiva il wireless", "ricollegati a internet"],
    ("pc_do", "wifi_off"): ["spegni il wifi", "disattiva il wi-fi", "togli il wifi", "spegni il wireless"],
    ("pc_do", "bluetooth_on"): ["accendi il bluetooth", "attiva il bluetooth", "riattiva il bluetooth"],
    ("pc_do", "bluetooth_off"): ["spegni il bluetooth", "disattiva il bluetooth"],
    ("pc_do", "mute"): ["silenzia", "metti in muto", "togli l'audio", "muto", "silenzia il pc", "azzera il volume"],
    ("pc_do", "unmute"): ["togli il muto", "riattiva l'audio", "rimetti l'audio", "riattiva il suono"],
    ("pc_do", "media_pause"): ["metti in pausa la musica", "pausa", "ferma la musica", "stoppa il video",
                               "metti in pausa spotify", "ferma la canzone"],
    ("pc_do", "media_play"): ["riprendi la musica", "fai ripartire la musica", "play", "riprendi il video"],
    ("pc_do", "media_next"): ["canzone successiva", "prossima canzone", "salta questa canzone", "passa alla prossima canzone",
                              "brano successivo"],
    ("pc_do", "media_prev"): ["canzone precedente", "torna alla canzone di prima", "brano precedente"],
    ("pc_do", "screenshot"): ["fammi uno screenshot", "fai uno screenshot", "cattura lo schermo", "fai una foto allo schermo",
                              "screenshot", "salvami una schermata"],
    ("pc_do", "dark_mode"): ["metti la modalità scura", "attiva il tema scuro", "dark mode", "passa alla modalità scura"],
    ("pc_do", "light_mode"): ["metti la modalità chiara", "attiva il tema chiaro", "togli la modalità scura"],
    ("pc_do", "lock"): ["blocca il pc", "blocca il computer", "blocca lo schermo", "bloccami il pc"],
    ("pc_do", "shutdown"): ["spegni il pc", "spegni il computer tra un'ora", "spegni il pc alle 23", "spegni il pc fra 30 minuti",
                            "arresta il computer", "spegnimi il portatile tra mezz'ora"],
    ("pc_do", "restart"): ["riavvia il pc", "riavvia il computer", "fai ripartire il pc", "riavvia il portatile tra 10 minuti"],
    ("pc_do", "shutdown_cancel"): ["annulla lo spegnimento", "ferma lo spegnimento", "non spegnere più, annulla lo spegnimento"],
    ("pc_do", "sleep"): ["metti il pc in sospensione", "manda il computer in standby", "sospendi il pc", "metti in sospensione"],
    ("pc_do", "empty_bin"): ["svuota il cestino", "pulisci il cestino", "svuotami il cestino"],
    ("pc_do", "show_desktop"): ["mostra il desktop", "vai al desktop", "riduci tutte le finestre", "minimizza tutto"],
    ("pc_do", "open_folder"): ["apri i download", "apri la cartella documenti", "apri le immagini", "aprimi i documenti",
                               "apri la cartella dei download"],
    ("pc_do", "open_app"): ["apri la calcolatrice", "apri il blocco note", "avvia paint", "apri le impostazioni", "apri word",
                            "apri excel", "lancia spotify", "apri il task manager", "apri esplora file", "apri chrome",
                            "apri il pannello di controllo", "apri lo strumento di cattura"],
    ("pc_do", "battery_level"): ["quanta batteria ho", "a quanto è la batteria", "che percentuale ha la batteria",
                                 "livello della batteria", "quanta batteria mi rimane"],
    ("pc_do", "ip_address"): ["qual è il mio indirizzo ip", "dimmi il mio ip", "che indirizzo ip ho"],
    ("pc_do", "pc_info"): ["che pc ho", "quanta ram ho nel pc", "che processore ha il mio pc", "caratteristiche del mio pc",
                           "quanta memoria ram ha il computer"],
}
HOW = {
    "wifi_on": ["accendere il wifi", "attivare il wi-fi", "riaccendere il wifi"],
    "screenshot": ["fare uno screenshot", "catturare lo schermo", "fare una foto allo schermo", "fare uno screen"],
    "zip": ["zippare una cartella", "comprimere una cartella", "fare un file zip", "comprimere dei file"],
    "unzip": ["estrarre un file zip", "aprire un file zip", "scompattare un archivio", "decomprimere un file"],
    "copy_paste": ["copiare e incollare", "incollare un testo", "copiare un testo"],
    "wallpaper": ["cambiare lo sfondo", "mettere una foto come sfondo", "cambiare l'immagine del desktop"],
    "install": ["installare un programma", "installare un'app", "scaricare un programma"],
    "uninstall": ["disinstallare un programma", "rimuovere un'app", "eliminare un programma", "togliere un programma"],
    "page_numbers": ["mettere i numeri di pagina su word", "numerare le pagine", "inserire il numero di pagina"],
    "toc": ["fare il sommario su word", "fare l'indice della tesi", "mettere l'indice automatico"],
    "save_pdf": ["salvare un word in pdf", "trasformare un documento in pdf", "convertire un file word in pdf", "esportare in pdf"],
    "excel_sum": ["fare la somma su excel", "sommare una colonna in excel", "fare il totale su excel"],
    "excel_freeze": ["bloccare la prima riga in excel", "bloccare le colonne su excel", "tenere ferma l'intestazione"],
    "rename": ["rinominare un file", "cambiare il nome a un file", "rinominare una cartella"],
    "recover_deleted": ["recuperare un file cancellato", "ripristinare un file", "riavere un file eliminato dal cestino"],
    "switch_windows": ["passare da una finestra all'altra", "cambiare finestra velocemente"],
    "split_screen": ["mettere due finestre affiancate", "dividere lo schermo a metà", "affiancare due finestre"],
    "emoji": ["mettere le emoji", "scrivere le faccine", "inserire un'emoji"],
    "keyboard_language": ["cambiare la lingua della tastiera", "rimettere la tastiera in italiano"],
    "special_chars": ["scrivere la chiocciola", "fare il simbolo dell'euro", "scrivere le parentesi quadre", "fare la tilde"],
    "change_password": ["cambiare la password del pc", "cambiare il pin"],
    "update": ["aggiornare windows", "fare gli aggiornamenti di windows"],
    "backup": ["fare il backup", "fare una copia di sicurezza dei file"],
    "usb_copy": ["copiare dei file sulla chiavetta", "mettere le foto sulla pennetta", "salvare un file su usb"],
    "eject": ["espellere la chiavetta", "togliere la pennetta in modo sicuro"],
    "wifi_password": ["vedere la password del wifi", "trovare la password del wi-fi"],
    "pair_bluetooth": ["collegare le cuffie bluetooth", "accoppiare il mouse bluetooth", "connettere gli auricolari"],
    "add_printer": ["aggiungere una stampante", "installare la stampante", "collegare una stampante nuova"],
    "scan": ["scannerizzare un documento", "fare la scansione di un foglio"],
    "night_light": ["attivare la luce notturna", "togliere la luce blu"],
    "text_size": ["ingrandire il testo", "fare le scritte più grandi", "ingrandire tutto sullo schermo"],
    "default_browser": ["mettere chrome come browser predefinito", "cambiare il browser predefinito"],
    "extensions": ["vedere le estensioni dei file", "mostrare l'estensione dei file"],
    "hidden_files": ["vedere i file nascosti", "mostrare le cartelle nascoste"],
    "startup_apps": ["togliere i programmi all'avvio", "fermare i programmi che partono da soli"],
    "do_not_disturb": ["togliere le notifiche", "attivare non disturbare", "silenziare le notifiche"],
    "incognito": ["navigare in incognito", "aprire una finestra in incognito"],
    "reopen_tab": ["riaprire una scheda chiusa", "recuperare una scheda chiusa"],
    "clear_cache": ["cancellare la cache", "cancellare i cookie"],
    "safe_mode": ["avviare in modalità provvisoria", "entrare in modalità provvisoria"],
    "reset_pc": ["reimpostare il pc", "formattare il computer", "ripristinare windows"],
    "record_screen": ["registrare lo schermo", "fare un video dello schermo"],
    "share_screen": ["condividere lo schermo in videochiamata", "condividere lo schermo su teams"],
    "attachment": ["allegare un file alla mail", "mandare un file per email"],
    "empty_bin": ["svuotare il cestino"],
    "dark_mode": ["mettere la modalità scura", "attivare il tema scuro"],
    "lock": ["bloccare lo schermo", "bloccare il pc"],
}
OTHERS = [  # (sentence, the intent it must go to)
    ("che tempo fa domani", "weather"), ("trovami la bolletta della luce", "find_file"), ("chiudi chrome", "close_program"),
    ("cerca su internet la ricetta della pizza", "web_search"), ("quanto manca a natale", "countdown"),
    ("il pc è lento", "performance"), ("non mi va internet", "fix_pc"), ("le cuffie non si sentono", "fix_pc"),
    ("libera spazio sul disco", "space"), ("ricordami di chiamare la mamma alle 5", "reminder"),
    ("come si scrive schwarzenegger", "spell"), ("scrivimi chanel", "type_here"), ("che ore sono", "time"),
    ("crea un file sul desktop chiamato spesa e scrivi latte", "create_file"), ("dove ho messo il file zip", "where_is"),
    ("quanto fa 15 per 32", "calc"), ("come stai", "how_are_you"), ("metti in ordine i download", "organize"),
    ("il volume non va", "fix_pc"), ("lo schermo è girato", "fix_pc"), ("apri youtube.com", "open_site"),
]


def make(rng: random.Random) -> tuple[str, tuple, str]:
    r = rng.random()
    if r < 0.12:
        s, want = rng.choice(OTHERS)
        return s, (want, None), "altri comandi"
    if r < 0.55:
        key = rng.choice(list(DO))
        s = rng.choice(START) + rng.choice(DO[key]) + rng.choice(END)
        kind = f"fai: {key[1]}"
        want = key
    else:
        topic = rng.choice(list(HOW))
        s = rng.choice(START[:5]) + rng.choice(ASK).format(x=rng.choice(HOW[topic])) + rng.choice(["", "", "?", " su windows?"])
        kind, want = f"come si fa: {topic}", ("howto", topic)
    if rng.random() < 0.3:
        s = re.sub(r"[,.?!]", "", s).lower()
    return s, want, kind


def main() -> None:
    from mingo.understanding import router

    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 50000
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 3
    rng = random.Random(11)
    ok, by_kind, wrong = 0, defaultdict(Counter), defaultdict(Counter)
    for _ in range(n):
        s, want, kind = make(rng)
        intent = router.route(s)
        if want[1] is None:
            good = intent is not None and intent.name == want[0]
        elif want[0] == "pc_do":
            good = intent is not None and intent.name == "pc_do" and intent.args.get("action") == want[1]
        else:
            good = intent is not None and intent.name == "howto" and intent.args.get("topic") == want[1]
        by_kind[kind]["tot"] += 1
        if good:
            ok += 1
        else:
            by_kind[kind]["ko"] += 1
            got = (intent.name + ":" + str(intent.args.get("action") or intent.args.get("topic") or intent.args.get("problem") or "")) if intent else "niente"
            wrong[kind][f"{got} ← {s}"] += 1
    print(f"{ok}/{n} giuste ({ok / n:.1%})\n")
    for kind, c in sorted(by_kind.items(), key=lambda kv: -kv[1]["ko"] / kv[1]["tot"]):
        if c["ko"]:
            print(f"  {kind:<34} {1 - c['ko'] / c['tot']:6.1%}  ({c['tot']})")
            for line, count in wrong[kind].most_common(show):
                print(f"        {count:4}  {line}")


if __name__ == "__main__":
    main()

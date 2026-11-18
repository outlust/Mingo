"""Everyday PC problems said in many ways: does Mingo recognise which problem it is (mingo/tools/fixit.py),
and does it leave alone what is not a PC problem?

Sentences are made from pieces (how people start, the thing that does not work, how they say it does not
work, what they add), with voice-transcription style (no punctuation, lower case) and typos.

Usage: python packaging/fixit_corpus.py [how many, default 50000] [--show N]
"""
import os
import random
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

START = ["", "", "", "mingo ", "ehi mingo ", "aiuto ", "scusa ", "senti ", "allora ", "ho un problema, ", "help, ",
         "mi aiuti? ", "uffa ", "non capisco, ", "oddio ", "ciao mingo, "]
END = ["", "", "", "", " cosa faccio?", " come faccio?", " aiutami", " puoi sistemarlo?", " da stamattina", " da ieri",
       " all'improvviso", " di nuovo", " come risolvo?", " sistemalo tu", " ti prego", " non so perché"]

SAY = {
    "internet": [
        "non mi va internet", "internet non funziona", "non riesco a navigare", "il wifi non va", "il wi-fi non funziona",
        "non mi connette al wifi", "sono senza internet", "non ho internet", "internet è lentissimo", "il wifi è lento",
        "la connessione cade di continuo", "il pc non si collega a internet", "non si aprono le pagine",
        "non carica nessun sito", "youtube non carica", "google non si apre", "mi dice nessuna connessione internet",
        "la rete non funziona", "il router non va", "il computer non prende il wifi", "il wifi continua a staccarsi",
        "non trovo la rete wifi", "internet va e viene", "la connessione è instabile", "connessione limitata",
        "il cavo di rete non funziona", "sono offline", "non mi collega alla rete di casa", "il wifi si disconnette",
        "il portatile non vede il wifi", "non riesco ad andare su internet", "internet non va più", "la linea è lenta",
        "il segnale wifi è debole", "il modem non funziona", "non mi entra in internet", "internet è sparito",
        "ethernet non va", "l'hotspot del telefono non funziona", "il pc non trova il wi fi",
    ],
    "audio": [
        "non sento niente", "le cuffie non funzionano", "le cuffie non vanno anche se sono collegate",
        "non si sente l'audio", "l'audio non va", "le casse non funzionano", "il volume non va", "non esce il suono",
        "le cuffiette sono collegate ma non sento", "gli auricolari non si sentono", "il suono esce dalle casse e non dalle cuffie",
        "non sento la musica", "il pc è muto", "l'audio è bassissimo", "l'audio gracchia", "non sento i video",
        "le airpods sono collegate ma non sento", "attacco le cuffie e non sento", "il jack delle cuffie non va",
        "non sento più niente dal computer", "gli altoparlanti non vanno", "l'audio è sparito", "non c'è audio",
        "le cuffie bluetooth non si sentono", "il suono non funziona", "non sento nulla su youtube",
        "il volume è al massimo ma non sento", "le cuffie sono inserite ma l'audio esce dal pc",
        "non sento le persone in chiamata", "il pc non ha suono", "il headset non va", "l'audio è disturbato",
    ],
    "mic": [
        "il microfono non funziona", "non mi sentono in chiamata", "il microfono non va", "su teams non mi sentono",
        "non mi sente nessuno", "il micro delle cuffie non va", "il microfono non prende", "non sentono quello che dico",
        "il microfono è muto", "zoom non mi sente", "su discord non mi sentono", "il mic non funziona",
        "il microfono del portatile non va", "la mia voce non si sente", "il microfono non viene rilevato",
    ],
    "webcam": [
        "la webcam non funziona", "la telecamera non va", "non mi vedono in videochiamata", "la fotocamera del pc non va",
        "su teams non mi vedono", "la webcam è nera", "la camera del portatile non funziona", "zoom non trova la webcam",
        "la videocamera non si accende", "non mi vede nessuno in chiamata",
    ],
    "display_rotated": [
        "lo schermo è girato", "lo schermo si è capovolto", "il monitor è al contrario", "lo schermo è sottosopra",
        "ho girato lo schermo per sbaglio", "il desktop è ruotato", "lo schermo è in verticale", "è tutto storto",
        "lo schermo è girato di lato", "l'immagine è capovolta", "lo schermo è a testa in giù", "il display è ruotato",
        "il pc si è girato", "lo schermo è ribaltato", "vedo tutto al contrario sullo schermo",
    ],
    "display_resolution": [
        "lo schermo è sgranato", "è tutto enorme", "le scritte sono troppo piccole", "lo schermo è sfocato",
        "si vede tutto ingrandito", "l'immagine è tagliata", "le icone sono enormi", "la risoluzione è sbagliata",
        "lo schermo è tutto grande", "il testo è piccolissimo", "lo schermo non entra tutto", "lo schermo è stirato",
        "il desktop è zoomato", "le finestre escono fuori dallo schermo", "si vede tutto pixelato",
        "le scritte non si leggono", "il monitor è deformato", "è tutto troppo grande",
    ],
    "second_monitor": [
        "il secondo schermo non funziona", "il monitor esterno non si vede", "il proiettore non va", "la tv non si vede con l'hdmi",
        "ho attaccato l'hdmi ma non si vede niente", "il secondo monitor è nero", "il pc non rileva il secondo monitor",
        "l'altro schermo non va", "il televisore non riceve il segnale", "il monitor esterno dice nessun segnale",
        "non riesco a usare due schermi", "il doppio schermo non funziona", "collego il proiettore e non succede niente",
    ],
    "brightness": [
        "lo schermo è troppo scuro", "lo schermo è troppo luminoso", "come alzo la luminosità", "la luminosità non va",
        "lo schermo è buio", "il monitor è troppo chiaro", "lo schermo è giallo", "lo schermo è diventato arancione",
        "voglio abbassare la luminosità", "lo schermo è scurissimo",
    ],
    "bluetooth": [
        "il bluetooth non funziona", "non si accoppia il bluetooth", "il bluetooth non trova le cuffie",
        "il bluetooth è sparito", "non riesco ad abbinare il mouse bluetooth", "il bluetooth non si accende",
        "le cuffie non si collegano col bluetooth", "il blutooth non va", "come accendo il bluetooth",
    ],
    "printer": [
        "la stampante non stampa", "non riesco a stampare", "la stampante non funziona", "la stampa è bloccata",
        "la stampante è offline", "non stampa niente", "la stampante non risponde", "la coda di stampa è bloccata",
        "la stampante dice errore", "il pc non trova la stampante", "la stampante non va più", "non mi stampa il pdf",
        "ho mandato in stampa ma non succede niente",
    ],
    "keyboard": [
        "la tastiera non funziona", "la tastiera scrive lettere sbagliate", "non trovo la chiocciola sulla tastiera",
        "i tasti scrivono simboli strani", "la tastiera scrive numeri invece di lettere", "gli accenti non funzionano",
        "la tastiera è impazzita", "alcuni tasti non vanno", "la tastiera è in inglese", "non riesco a scrivere con la tastiera",
        "le lettere sono invertite", "la tastiera non scrive",
    ],
    "mouse": [
        "il mouse non funziona", "il touchpad non va", "il cursore è sparito", "il mouse non si muove",
        "il puntatore scatta", "il touchpad non risponde", "il mouse è impazzito", "non vedo più la freccina",
        "il mouse wireless non va", "il trackpad non funziona", "il cursore si muove da solo",
    ],
    "usb": [
        "la chiavetta non si vede", "il pc non legge la chiavetta", "la pennetta usb non funziona",
        "l'hard disk esterno non compare", "il computer non riconosce la chiavetta", "la usb non va",
        "il disco esterno non viene rilevato", "la scheda sd non si legge", "ho attaccato la chiavetta ma non succede niente",
        "la pen drive non appare",
    ],
    "updates": [
        "gli aggiornamenti sono bloccati", "windows update non funziona", "l'aggiornamento è fermo al 30 percento",
        "non riesco ad aggiornare windows", "l'aggiornamento è fallito", "windows non si aggiorna",
        "si è bloccato l'aggiornamento", "l'update non finisce mai", "windows non riesce ad aggiornarsi",
    ],
    "battery": [
        "la batteria si scarica subito", "il portatile non carica", "la batteria dura pochissimo",
        "la batteria non si carica", "il caricabatterie non carica", "è in carica ma non sale",
        "la batteria resta al 50", "la batteria finisce subito", "il portatile non si carica più",
    ],
    "time": [
        "l'ora è sbagliata", "l'orologio del pc è indietro", "la data è sbagliata", "l'orario è avanti di un'ora",
        "l'ora del computer non è giusta", "il pc ha l'ora sballata", "la data del pc è errata",
    ],
    "frozen_app": [
        "chrome si è bloccato", "word non risponde", "il programma si è impallato", "excel è bloccato",
        "una finestra non si chiude", "l'app è congelata", "teams non risponde", "il gioco si è bloccato",
        "spotify è impallato", "il programma non risponde", "esplora file non risponde", "zoom si è bloccato",
    ],
}
NOT_A_PROBLEM = [
    "che tempo fa domani", "trovami la bolletta della luce", "chiudi chrome", "cerca su internet la ricetta della pizza",
    "crea un file sul desktop chiamato spesa", "che ore sono", "quanto manca a natale", "scrivimi chanel",
    "il pc è lento", "libera spazio sul disco", "il mio pc è protetto?", "apri youtube", "metti in ordine i download",
    "ricordami di chiamare la mamma alle 5", "traduci ciao in inglese", "come si scrive schwarzenegger",
    "quanto fa 15 per 32", "dove ho messo le foto delle vacanze", "riassumi la lezione", "interrogami di storia",
    "cerca su internet i voli per roma", "alza il volume della musica", "apri le impostazioni", "grazie mille",
    "come stai", "cosa sai fare", "trascrivi la lezione", "correggi il documento aperto", "convertimi 10 miglia in km",
    "cerca il file della stampa delle foto", "trova il documento sul monitor nuovo", "apri il file della batteria",
]


def typo(word: str, rng: random.Random) -> str:
    if len(word) < 5 or rng.random() < 0.5:
        return word
    i = rng.randrange(1, len(word) - 1)
    return word[:i] + word[i + 1] + word[i] + word[i + 2:]


def make(rng: random.Random) -> tuple[str, str | None, str]:
    if rng.random() < 0.15:
        s = rng.choice(NOT_A_PROBLEM)
        return s, None, "non è un problema del pc"
    pid = rng.choice(list(SAY))
    s = rng.choice(START) + rng.choice(SAY[pid]) + rng.choice(END)
    style = rng.random()
    if style < 0.35:  # the recogniser: no punctuation, lower case
        s = re.sub(r"[,.?!]", "", s).lower()
    if style > 0.85:  # typed in a hurry
        s = " ".join(typo(w, rng) if rng.random() < 0.15 else w for w in s.split())
    return s, pid, pid


def main() -> None:
    from mingo.understanding import router

    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 50000
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 4
    rng = random.Random(7)
    ok, by_kind, wrong = 0, defaultdict(Counter), defaultdict(Counter)
    for _ in range(n):
        s, want, kind = make(rng)
        intent = router.route(s)
        got = intent.args.get("problem") if intent and intent.name == "fix_pc" else None
        good = got == want
        by_kind[kind]["tot"] += 1
        if good:
            ok += 1
        else:
            by_kind[kind]["ko"] += 1
            what = got or (intent.name if intent else "niente")
            wrong[kind][f"{what}: {s}"] += 1
    print(f"{ok}/{n} giuste ({ok / n:.1%})\n")
    for kind, c in sorted(by_kind.items(), key=lambda kv: -kv[1]["ko"] / kv[1]["tot"]):
        print(f"  {kind:<26} {1 - c['ko'] / c['tot']:6.1%}  ({c['tot']})")
        for line, count in wrong[kind].most_common(show):
            print(f"        {count:4}  {line}")


if __name__ == "__main__":
    main()

"""The simplest way of saying a PC problem: «non va internet», «audio niente», «la stampante non funziona».

People with a problem do not make sentences: they name the thing and say it does not work. Every thing of the
PC (with and without its article) × every short way of saying «it does not work» (before and after the thing),
then what speaking does to it (voice_corpus.speak).

Two kinds of mistakes are counted apart:
  SBAGLIATA: Mingo would do something else (another problem, an action on the PC),
  non capita: Mingo does not know.

Usage: python packaging/simple_corpus.py [how many, default 300000] [--seed S] [--show N]
       python packaging/simple_corpus.py [how many] --short      short commands and questions («batteria?», «volume su»)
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

# the thing, as people name it: (with its article, gender/number for «rotto/rotta/rotti/rotte»)
THINGS = {
    "internet": [("internet", "m"), ("il wifi", "m"), ("il wi-fi", "m"), ("la rete", "f"), ("la connessione", "f"),
                 ("il router", "m"), ("il modem", "m"), ("la linea", "f"), ("youtube", "m"), ("google", "m"),
                 ("i siti", "mp"), ("le pagine", "fp"), ("la rete wifi", "f"), ("il wireless", "m"), ("la fibra", "f"),
                 ("l'hotspot", "m"), ("il cavo di rete", "m")],
    "audio": [("l'audio", "m"), ("il suono", "m"), ("le cuffie", "fp"), ("le cuffiette", "fp"), ("gli auricolari", "mp"),
              ("le casse", "fp"), ("gli altoparlanti", "mp"), ("il volume", "m"), ("la musica", "f"), ("le airpods", "fp"),
              ("il jack", "m"), ("lo speaker", "m")],
    "mic": [("il microfono", "m"), ("il micro", "m"), ("il mic", "m")],
    "webcam": [("la webcam", "f"), ("la telecamera", "f"), ("la fotocamera", "f"), ("la videocamera", "f")],
    "printer": [("la stampante", "f"), ("la stampa", "f")],
    "keyboard": [("la tastiera", "f"), ("i tasti", "mp"), ("la chiocciola", "f"), ("gli accenti", "mp")],
    "mouse": [("il mouse", "m"), ("il touchpad", "m"), ("il trackpad", "m"), ("la freccina", "f"), ("il cursore", "m"),
              ("il puntatore", "m")],
    "usb": [("la chiavetta", "f"), ("la usb", "f"), ("la pennetta", "f"), ("il disco esterno", "m"),
            ("l'hard disk esterno", "m"), ("la scheda sd", "f"), ("la pen drive", "f")],
    "bluetooth": [("il bluetooth", "m")],
    "second_monitor": [("il secondo schermo", "m"), ("il secondo monitor", "m"), ("il monitor esterno", "m"),
                       ("il proiettore", "m"), ("la tv", "f"), ("l'hdmi", "m"), ("il televisore", "m")],
    "battery": [("la batteria", "f"), ("il caricabatterie", "m"), ("il caricatore", "m")],
    "updates": [("gli aggiornamenti", "mp"), ("l'aggiornamento", "m"), ("windows update", "m")],
    "brightness": [("la luminosità", "f")],
    "time": [("l'ora", "f"), ("l'orologio", "m"), ("la data", "f")],
    "frozen_app": [("chrome", "m"), ("word", "m"), ("excel", "m"), ("teams", "m"), ("zoom", "m"), ("spotify", "m"),
                   ("il programma", "m"), ("l'app", "f"), ("esplora file", "m"), ("il browser", "m")],
}
BROKEN = {"m": "rotto", "f": "rotta", "mp": "rotti", "fp": "rotte"}
GONE = {"m": "sparito", "f": "sparita", "mp": "spariti", "fp": "sparite"}
DEAD = {"m": "morto", "f": "morta", "mp": "morti", "fp": "morte"}
PLURAL = {"mp", "fp"}


def ways(thing: str, kind: str) -> list[str]:
    """Every short way of saying it does not work."""
    va, funziona = ("vanno", "funzionano") if kind in PLURAL else ("va", "funziona")
    bare = thing.split(" ", 1)[1] if thing.startswith(("il ", "la ", "lo ", "i ", "le ", "gli ")) else \
        thing[2:] if thing.startswith("l'") else thing
    out = []
    for x in {thing, bare}:
        out += [f"{x} non {va}", f"non {va} {x}", f"{x} non {funziona}", f"non {funziona} {x}", f"non mi {va} {x}",
                f"{x} non mi {va}", f"{x} non {va} più", f"non {va} più {x}", f"{x} non mi {funziona}",
                f"non mi {funziona} {x}", f"{x} niente", f"niente {x}", f"problemi con {x}", f"ho problemi con {x}",
                f"problema {x}", f"{x} problema", f"{x} non {va} bene", f"{x} {BROKEN[kind]}", f"{x} è {BROKEN[kind]}",
                f"{x} è {GONE[kind]}", f"{x} {DEAD[kind]}", f"{x} fuori uso", f"{x} ko",
                f"mi aiuti? non {va} {x}", f"aiuto {x} non {va}", f"{x} non {va} aiutami", f"uffa {x} non {va}"]
    if kind in PLURAL:
        out = [o.replace(" è ", " sono ") for o in out]
    return out


CASES = sorted({(s, "fix_pc:" + pid) for pid, things in THINGS.items() for t, k in things for s in ways(t, k)})

# short commands and questions, said as shortly as people say them: (sentences, what must happen)
SHORT = [
    (["batteria?", "quanta batteria", "batteria quanto", "quanta batteria ho", "livello batteria", "percentuale batteria",
      "batteria a quanto sta"], "pc_do:battery_level"),
    (["internet c'è?", "ho internet?", "c'è internet?", "va internet?", "internet funziona?", "funziona internet?",
      "sono connesso?", "il wifi va?", "c'è il wifi?"], "fix_pc:internet"),
    (["volume su", "più forte", "volume più alto", "alza volume", "alza audio", "alza", "più volume", "volume alto"],
     "pc_do:volume_up"),
    (["volume giù", "più piano", "volume più basso", "abbassa volume", "abbassa audio", "abbassa", "meno volume",
      "volume basso"], "pc_do:volume_down"),
    (["muto", "silenzio", "metti muto", "togli audio", "zitto"], "pc_do:mute"),
    (["togli muto", "riattiva audio", "rimetti audio"], "pc_do:unmute"),
    (["pausa", "metti pausa", "ferma musica", "stop musica"], "pc_do:media_pause"),
    (["canzone dopo", "prossima canzone", "canzone successiva", "salta canzone"], "pc_do:media_next"),
    (["screenshot", "fai screenshot", "foto schermo", "cattura schermo", "screen"], "pc_do:screenshot"),
    (["wifi on", "accendi wifi", "wifi acceso", "attiva wifi", "wifi sì"], "pc_do:wifi_on"),
    (["wifi off", "spegni wifi", "disattiva wifi"], "pc_do:wifi_off"),
    (["bluetooth on", "accendi bluetooth", "attiva bluetooth"], "pc_do:bluetooth_on"),
    (["bluetooth off", "spegni bluetooth", "disattiva bluetooth"], "pc_do:bluetooth_off"),
    (["blocca pc", "blocca computer", "blocca schermo", "blocca il pc"], "pc_do:lock"),
    (["tema scuro", "modalità scura", "dark mode"], "pc_do:dark_mode"),
    (["tema chiaro", "modalità chiara"], "pc_do:light_mode"),
    (["desktop", "mostra desktop", "vai al desktop"], "pc_do:show_desktop"),
    (["svuota cestino", "svuota il cestino"], "pc_do:empty_bin"),
    (["luminosità su", "più luminosità", "schermo più chiaro", "alza luminosità"], "pc_do:brightness_up"),
    (["luminosità giù", "meno luminosità", "schermo più scuro", "abbassa luminosità"], "pc_do:brightness_down"),
    (["che ore sono", "ore?", "che ora è", "ora?"], "time"),
    (["che giorno è", "data di oggi", "giorno?"], "date"),
    (["mio ip", "indirizzo ip", "ip?"], "pc_do:ip_address"),
    (["apri chrome", "apri word", "apri spotify", "apri la calcolatrice"], "pc_do:open_app"),
    (["apri download", "cartella download", "apri documenti"], "pc_do:open_folder"),
    (["meteo", "meteo domani", "che tempo fa"], "weather"),
    (["grazie", "grazie mille", "ok grazie"], "thanks"),
    (["ciao", "ciao mingo", "buongiorno"], "greeting"),
    # must never act
    (["no", "non spegnere", "non riavviare", "lascia stare", "annulla", "niente", "aspetta"], "!pc_do:shutdown"),
]
SHORT_CASES = sorted({(s, want) for said, want in SHORT for s in said})


def judge(intent, want: str) -> str:
    forbid = want.startswith("!")
    name, _, detail = want.lstrip("!").partition(":")
    got = intent is not None and intent.name == name and (
        not detail or str(intent.args.get("problem") or intent.args.get("action") or intent.args.get("topic") or "") == detail)
    if forbid:
        return "wrong" if got else "ok"
    if got:
        return "ok"
    return "none" if intent is None else "wrong"


def main() -> None:
    from mingo.understanding import router

    if "--short" in sys.argv:
        global CASES
        CASES = SHORT_CASES
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 300000
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 13
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 3
    clean, per_clean = Counter(), defaultdict(list)
    for text, want in CASES:  # each one as it is written
        got = router.route(text)
        v = judge(got, want)
        clean[v] += 1
        if v != "ok":
            per_clean[want].append(f"[{v}] {text!r} -> {got.name + ':' + str(got.args.get('problem') or got.args.get('action') or got.args.get('topic') or '') if got else '—'}")
    t = len(CASES)
    print(f"{t} frasi semplici diverse, scritte: capite {clean['ok']} = {clean['ok'] / t:.2%}, "
          f"SBAGLIATE {clean['wrong']}, non capite {clean['none']}")
    for want, lines in sorted(per_clean.items(), key=lambda kv: -len(kv[1])):
        print(f"  {want}: {len(lines)}")
        for line in lines[:show * 3]:
            print(f"      {line}")
    rng = random.Random(seed)
    by, per = Counter(), defaultdict(Counter)
    start = time.time()
    for _ in range(n):
        text, want = CASES[rng.randrange(t)]
        said, _ = speak(text, rng)
        v = judge(router.route(said), want)
        by[v] += 1
        per[want][v] += 1
    took = time.time() - start
    print(f"\n{n} con gli effetti della voce: capite {by['ok']} = {by['ok'] / n:.3%}, SBAGLIATE {by['wrong']} = "
          f"{by['wrong'] / n:.3%}, non capite {by['none']} = {by['none'] / n:.3%}   [{took:.0f} s]")
    for want, c in sorted(per.items(), key=lambda kv: kv[1]["ok"] / sum(kv[1].values())):
        tot = sum(c.values())
        print(f"  {want:<16} {c['ok'] / tot:7.2%}  sbagliate {c['wrong']:5}  non capite {c['none']:5}")


if __name__ == "__main__":
    main()

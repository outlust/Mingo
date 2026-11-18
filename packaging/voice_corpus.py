"""100 000 requests to Mingo as the voice recogniser writes them: does Mingo understand what is asked?

Every kind of request Mingo knows (PC problems, actions on the PC, how-to questions, new files, files, reminders,
weather, lessons, ...) comes from the other corpora; then each request goes through what speaking does to it:
fillers («ehm», «cioè», «tipo»), words said twice, English words written as heard («uai fai», «blu tut»), numbers
in letters («tra dieci minuti»), the recogniser's punctuation and capitals (or none), apostrophes and accents lost.

They are built from patterns, not said by real people: they measure how well Mingo holds up when the same request
changes form. Each request has the action it must start (and, where it matters, the problem/action/topic).

Usage: python packaging/voice_corpus.py [how many, default 100000] [--show N] [--seed S]
"""
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

import create_corpus  # noqa: E402
import fixit_corpus  # noqa: E402
import intent_corpus  # noqa: E402
import skills_corpus  # noqa: E402

# English and technical words as an Italian recogniser may write them (heard, not typed)
HEARD = {
    "wifi": ["wi-fi", "wi fi", "uai fai", "wai fai", "wifai", "uifi", "wi-fi"],
    "wi-fi": ["wifi", "wi fi", "uai fai", "wai fai", "uai-fai"],
    "bluetooth": ["blu tut", "bluetut", "blutut", "blue tooth", "blutooth", "bluetooth"],
    "webcam": ["web cam", "uebcam", "web-cam"],
    "youtube": ["you tube", "iutub", "youtub"],
    "teams": ["tims", "team", "tiims"],
    "zoom": ["zum"],
    "chrome": ["crome", "crom", "google chrome"],
    "spotify": ["spotifai", "spotifi"],
    "excel": ["excell", "ex cel"],
    "word": ["uord", "word"],
    "discord": ["discor", "discord"],
    "router": ["ruter", "rauter", "rooter"],
    "mouse": ["maus", "mause"],
    "touchpad": ["tach pad", "touch pad", "tacpad"],
    "airpods": ["air pods", "erpods", "airpod"],
    "screenshot": ["screen shot", "scrinsciot", "screenshot"],
    "download": ["daunload", "down load", "downlod"],
    "desktop": ["desk top", "destop", "desctop"],
    "hdmi": ["acca di emme i", "h d m i"],
    "pdf": ["pi di effe", "p d f"],
    "usb": ["u s b", "iu es bi"],
    "online": ["on line"],
    "offline": ["off line"],
    "hotspot": ["hot spot"],
    "headset": ["edset", "head set"],
    "windows": ["uindous", "windos"],
    "update": ["apdeit"],
    "mingo": ["mingo", "mingo", "mingo", "bingo", "minco", "mingò", "mango"],
    "email": ["e-mail", "imeil", "mail"],
    "password": ["pass word", "pasword"],
}
FILLERS = ["ehm", "eh", "cioè", "tipo", "allora", "praticamente", "mmm", "niente", "boh", "ecco", "insomma", "dunque"]
# in the middle of a request: the sounds, and the words people use as one (the others come with a pause: «allora,»)
MID_FILLERS = ["ehm", "eh", "mmm", "cioè", "tipo", "praticamente", "diciamo", "ehm,", "cioè,", "allora,", "niente,",
               "ecco,", "boh,", "insomma,", "dunque,", "allora...", "ecco..."]
NUMBERS = {"1": "uno", "2": "due", "3": "tre", "4": "quattro", "5": "cinque", "6": "sei", "7": "sette", "8": "otto",
           "9": "nove", "10": "dieci", "12": "dodici", "15": "quindici", "18": "diciotto", "20": "venti", "30": "trenta",
           "32": "trentadue", "37": "trentasette", "50": "cinquanta", "80": "ottanta", "100": "cento"}
APOSTROPHE = [("l'", ["l ", "l'"]), ("c'è", ["c è", "ce", "c'è"]), ("dov'è", ["dove", "dov è", "dov e"]),
              ("un'", ["un ", "un'"]), ("all'", ["all ", "all'"]), ("dell'", ["dell ", "dell'"]),
              ("cos'è", ["cos è", "cosa è", "cose"])]

# More ways of saying what the people who tried Mingo said (the Wi-Fi switched off was not understood)
EXTRA_PC_PROBLEMS = {
    "internet": ["il wifi è spento", "il wi-fi è spento e non si accende", "non si accende il wifi", "ho spento il wifi per sbaglio",
                 "il wifi è disattivato", "la rete wifi non compare", "non vedo più le reti wifi", "il pc non si connette",
                 "non riesco a connettermi", "non mi connetto", "il computer non si collega", "non c'è connessione",
                 "manca la connessione", "non ho campo sul pc", "è saltato internet", "mi è caduta la linea",
                 "il wifi non mi funziona", "non mi funziona internet", "non va la rete", "non mi prende la rete",
                 "il computer è offline", "il wifi c'è ma internet no", "sono connesso ma non va niente",
                 "il simbolo del wifi ha una croce", "c'è il mappamondo al posto del wifi", "il wifi è grigio",
                 "è attiva la modalità aereo e non la tolgo", "il portatile è in modalità aereo",
                 "non trovo la mia rete", "il pc non vede la rete di casa", "internet non va sul computer",
                 "la connessione non funziona", "non si connette a niente", "non navigo"],
    "audio": ["non si sente niente dal computer", "il computer non fa più rumore", "il pc non suona", "non escono i suoni",
              "la musica non si sente", "non funziona l'audio", "non va l'audio del pc", "non sento le cuffie"],
    "display_rotated": ["lo schermo si è girato da solo", "ho lo schermo storto", "lo schermo è girato al contrario"],
    "mouse": ["la freccina non si muove", "il mouse non va più", "non mi funziona il mouse"],
    "printer": ["non mi stampa", "non riesco a stampare niente", "la stampante non mi stampa"],
    "bluetooth": ["non va il bluetooth", "il bluetooth non mi funziona", "non trovo il bluetooth"],
}


def heard(s: str, rng: random.Random) -> str:
    """What the recogniser may write for what was said."""
    words = s.split()
    out = []
    for w in words:
        core = w.lower().strip(",.?!")
        tail = w[len(w.rstrip(",.?!")):]
        if core in HEARD and rng.random() < 0.5:
            w = rng.choice(HEARD[core]) + tail
        elif core in NUMBERS and rng.random() < 0.6:
            w = NUMBERS[core] + tail
        out.append(w)
    s = " ".join(out)
    for a, ways in APOSTROPHE:
        if a in s.lower() and rng.random() < 0.4:
            s = re.sub(re.escape(a), rng.choice(ways), s, count=1, flags=re.I)
    if rng.random() < 0.3:  # "è" heard or written as "e"
        s = s.replace(" è ", " e ")
    return s


def speak(s: str, rng: random.Random, light: bool = False) -> tuple[str, str]:
    """(the request as the recogniser writes it, what changed). light: the words of the request stay as they are."""
    kinds = []
    if not light:
        words = s.split()
        if len(words) > 2 and rng.random() < 0.25:  # a filler in the middle
            i = rng.randrange(1, len(words))
            words.insert(i, rng.choice(MID_FILLERS))
            kinds.append("intercalare")
        if len(words) > 2 and rng.random() < 0.15:  # a word said twice
            i = rng.randrange(0, len(words) - 1)
            words.insert(i, words[i])
            kinds.append("ripetizione")
        s = " ".join(words)
        s, before = heard(s, rng), s
        if s != before:
            kinds.append("parole sentite")
    if rng.random() < 0.35:
        s = rng.choice(FILLERS) + rng.choice([" ", ", ", "... "]) + s
        kinds.append("intercalare iniziale")
    style = rng.random()
    if style < 0.4:  # the recogniser without punctuation
        s = re.sub(r"[,?!;:«»\"]|\.(?=\s|$)", "", s).lower()  # «test.md» stays: a dot inside a word is said
        kinds.append("senza punteggiatura")
    elif style < 0.8:  # Whisper's way: a capital and a full stop (or a question mark)
        s = s[:1].upper() + s[1:]
        if not s.endswith(("?", "!", ".")):
            s += "?" if re.match(r"(come|cosa|che|quanto|quanti|dove|dov|perché|perche|chi|qual)", s, re.I) else "."
        kinds.append("maiuscola e punto")
    s = re.sub(r"\s+", " ", s).strip()
    return s, "+".join(kinds) or "pulita"


def requests(rng: random.Random):
    """(request, the action it must start, its detail or None, family)."""
    r = rng.random()
    if r < 0.30:
        if rng.random() < 0.25:
            pid = rng.choice(list(EXTRA_PC_PROBLEMS))
            s = rng.choice(fixit_corpus.START) + rng.choice(EXTRA_PC_PROBLEMS[pid]) + rng.choice(fixit_corpus.END)
            return s, "fix_pc", pid, "problema del pc"
        s, want, _ = fixit_corpus.make(rng)
        return (s, "fix_pc", want, "problema del pc") if want else (s, "!fix_pc", None, "non è un problema")
    if r < 0.55:
        s, (name, detail), _ = skills_corpus.make(rng)
        family = {"pc_do": "azione sul pc", "howto": "come si fa"}.get(name, "altri comandi")
        return s, name, detail, family
    if r < 0.65:
        s, want, _ = create_corpus.make(rng)
        return (s, "create_file", want["name"], "nuovo file") if want else (s, "!create_file", None, "non è un file")
    case = intent_cases[rng.randrange(len(intent_cases))]
    return case["text"], case["intent"], case["arg"], "richieste di tutti i giorni"


intent_cases = intent_corpus.generate(20000, seed=21)


def judge(intent, want: str, detail, said: str) -> bool:
    if want.startswith("!"):
        return not (intent and intent.name == want[1:])
    if intent is None:
        return False
    same = {"find_file": "where_is", "where_is": "find_file"}
    if intent.name != want and same.get(intent.name) != want:
        return False
    if detail is None:
        return True
    if want == "fix_pc":
        return intent.args.get("problem") == detail
    if want == "pc_do":
        return intent.args.get("action") == detail
    if want == "howto":
        return intent.args.get("topic") == detail
    if want == "create_file":
        return create_corpus.norm(intent.args.get("name", "")) == create_corpus.norm(detail)
    return intent_corpus.judge(None, {"intent": want, "arg": detail, "text": said}, intent) == "ok"


def main() -> None:
    from mingo.understanding import router

    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 100000
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 4
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 5
    rng = random.Random(seed)
    ok, fam, noise, wrong = 0, defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    start = time.time()
    for _ in range(n):
        s, want, detail, family = requests(rng)
        # a new file keeps its words (they go in the file): only how it is said around them changes
        said, how = speak(s, rng, light=family in ("nuovo file", "non è un file"))
        intent = router.route(said)
        good = judge(intent, want, detail, said)
        key = f"{want}:{detail}" if want in ("fix_pc", "pc_do", "howto") else want
        fam[family]["tot"] += 1
        for k in how.split("+"):
            noise[k]["tot"] += 1
        if good:
            ok += 1
            continue
        fam[family]["ko"] += 1
        for k in how.split("+"):
            noise[k]["ko"] += 1
        got = (intent.name + ":" + str(intent.args.get("problem") or intent.args.get("action") or intent.args.get("topic") or "")
               ) if intent else "niente"
        wrong[key][f"{got} ← {said}"] += 1
    took = time.time() - start
    print(f"{ok}/{n} capite ({ok / n:.2%})   [{took:.0f} s, {took / n * 1000:.2f} ms a frase]\n")
    print("per tipo di richiesta:")
    for family, c in sorted(fam.items(), key=lambda kv: -kv[1]["ko"] / kv[1]["tot"]):
        print(f"  {family:<30} {1 - c['ko'] / c['tot']:7.2%}  ({c['tot']})")
    print("\nper effetto della voce:")
    for k, c in sorted(noise.items(), key=lambda kv: -kv[1]["ko"] / kv[1]["tot"]):
        print(f"  {k:<30} {1 - c['ko'] / c['tot']:7.2%}  ({c['tot']})")
    print("\nle richieste capite peggio:")
    for key, c in sorted(wrong.items(), key=lambda kv: -sum(kv[1].values()))[:40]:
        print(f"  {key}  — {sum(c.values())} sbagliate")
        for line, count in c.most_common(show):
            print(f"        {count:4}  {line}")


if __name__ == "__main__":
    main()

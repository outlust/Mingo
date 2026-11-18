"""10 000 requests to Mingo, made by combining many everyday ways of asking the same thing (polite, hurried,
with typos, without accents, as questions), each with the action it must start.

They are built from patterns, not said by real people: they measure how well Mingo holds up when the same request
changes form. Rules on all of them; with a model, the AI on what the rules miss (a sample, it takes seconds each).

Usage: python packaging/intent_corpus.py [n]                                           rules only
       python packaging/intent_corpus.py <n> <llama-server> <model.gguf> <shard> <shards> <max>   + the AI
"""
import collections
import json
import os
import random
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")

PLEASE_BEFORE = ["", "", "", "mingo, ", "mingo ", "per favore ", "scusa, ", "ehi mingo, ", "senti, ", "dai, "]
PLEASE_AFTER = ["", "", "", " per favore", " grazie", " subito", " please", "!", "?"]

THINGS = ["la bolletta della luce", "la bolletta del gas", "il contratto d'affitto", "la fattura di amazon",
          "il pdf della banca", "la foto del passaporto", "la carta d'identità", "il curriculum", "la tesina di storia",
          "il cedolino di gennaio", "la busta paga di marzo", "la ricevuta dell'assicurazione", "il preventivo del bagno",
          "il referto delle analisi", "la garanzia della lavatrice", "l'estratto conto", "il modulo dell'iscrizione",
          "la presentazione per lunedì", "il file excel delle spese", "le foto di natale", "il biglietto del treno",
          "la multa", "il certificato medico", "il 730", "l'isee", "la relazione di laboratorio",
          "il verbale della riunione", "la scansione del codice fiscale", "le slide del corso", "la ricetta medica"]
FIND = ["trovami {x}", "cerca {x}", "cercami {x}", "trova {x}", "mi trovi {x}", "mi cerchi {x}", "recuperami {x}",
        "ritrovami {x}", "fammi vedere {x}", "mostrami {x}", "apri {x}", "aprimi {x}", "non trovo più {x}",
        "non trovo {x}", "mi serve {x}", "ho bisogno del file con {x}", "che fine ha fatto {x}",
        "c'è da qualche parte {x}", "riesci a trovare {x}", "puoi cercare {x}", "devo ritrovare {x}"]
WHERE = ["dov'è {x}", "dove ho messo {x}", "dove si trova {x}", "dov'è finita {x}", "dove sta {x}", "dove ho salvato {x}"]
FOLDERS = ["i download", "la cartella download", "il desktop", "la scrivania", "i documenti", "le immagini",
           "la cartella scaricati", "le foto"]
ORGANIZE = ["metti in ordine {f}", "riordina {f}", "sistema {f}", "sistemami {f}", "organizza {f}",
            "fai ordine in {f}", "fai un po' di ordine nel{f2}", "metti a posto {f}", "pulisci {f}"]
SPACE = ["il disco è pieno", "ho finito lo spazio", "non ho più spazio sul pc", "libera spazio", "libera un po' di spazio",
         "cosa occupa più spazio", "quali file sono più pesanti", "fai pulizia sul disco", "il pc dice che lo spazio è finito",
         "devo liberare spazio"]
SLOW = ["il computer è lento", "il pc va lentissimo", "perché il pc è così lento", "il portatile rallenta",
        "il computer si blocca", "la ventola fa rumore", "cosa sta rallentando il pc", "velocizza il computer",
        "il pc scatta", "quali programmi pesano di più sulla ram"]
DUPES = ["ci sono file doppi", "trova i doppioni", "cerca i file duplicati", "ho delle copie uguali dei file",
         "trova i doppioni nelle foto", "elimina i duplicati"]
PROGRAMS = ["chrome", "spotify", "word", "excel", "teams", "zoom", "edge", "firefox", "steam", "discord"]
CLOSE = ["chiudi {p}", "termina {p}", "chiudimi {p}", "ferma {p}"]
DOWNLOADS = ["controlla i file scaricati", "controlla i download", "verifica i file scaricati",
             "scansiona i download", "ho scaricato un file, ha virus?", "controlla se ci sono virus nei download"]
SECURITY = ["il mio pc è protetto", "il computer è al sicuro", "ho l'antivirus attivo", "l'antivirus è acceso",
            "controlla la sicurezza del pc", "il firewall è attivo", "il pc è sicuro", "l'antivirus è aggiornato"]
FACTS = [("il dentista è il dottor bianchi", "dentista"), ("la password del wifi è sul frigo", "wifi"),
         ("il codice del cancello è 4512", "cancello"), ("luca è allergico alle noci", "luca"),
         ("la caldaia va revisionata a ottobre", "caldaia"), ("il meccanico si chiama gino", "meccanico")]
REMEMBER = ["ricordati che {x}", "ricorda che {x}", "segnati che {x}", "memorizza che {x}", "tieni a mente che {x}"]
RECALL = ["cosa sai del {w}", "cosa ricordi del {w}", "cosa ti avevo detto sul {w}", "cosa ti ho detto del {w}",
          "cosa hai salvato sul {w}"]
SEARCHES = [("gli orari della farmacia", "farmacia"), ("la ricetta del tiramisù", "tiramisù"),
            ("il numero della guardia medica", "guardia"), ("come si fa il pane", "pane"),
            ("le offerte per la lavatrice", "lavatrice"), ("i treni per milano", "treni")]
WEB = ["cerca su internet {x}", "cerca online {x}", "cerca sul web {x}", "cerca su google {x}", "googla {x}"]
TOWNS = ["milano", "roma", "napoli", "torino", "bologna", "firenze", "bari", "palermo"]
WEATHER = ["che tempo fa a {t}", "piove a {t}", "domani piove a {t}", "che tempo farà domani a {t}", "meteo {t}",
           "serve l'ombrello oggi", "fa freddo a {t}", "nevica a {t}"]
TIME = ["che ore sono", "che ora è", "mi dici l'ora"]
DATE = ["che giorno è oggi", "che data è oggi", "in che giorno cade natale", "che giorno della settimana è il 2 giugno"]
COUNTDOWN = ["quanto manca a natale", "quanti giorni mancano a pasqua", "quanto manca a capodanno",
             "quanti giorni mancano al 15 agosto"]
REMINDER = ["ricordami tra 10 minuti di togliere la pasta", "ricordami alle 18 di chiamare la mamma",
            "svegliami alle 7", "tra mezz'ora ricordami la lavatrice", "metti un timer di 5 minuti",
            "ricordami domani alle 9 di pagare la bolletta"]
CALC = ["quanto fa 37 per 12", "quanto fa il 22% di 150", "quanto fa 15 diviso 4", "quanto fa 1250 meno 380",
        "calcola il 10 per cento di 80"]
CONVERT = ["quanti centimetri sono 3 pollici", "quanti chili sono 5 libbre", "converti 10 miglia in chilometri",
           "quanti gradi celsius sono 100 fahrenheit"]
LIVE = ["trascrivi la lezione", "registra la riunione", "trascrivi la call", "prendi appunti della lezione",
        "avvia la trascrizione", "ascolta la lezione e scrivi tutto"]
LIVE_STOP = ["ferma la trascrizione", "basta trascrivere", "smetti di registrare la lezione", "termina la trascrizione"]
SUMMARY = ["fammi il riassunto della lezione", "riassumi la riunione", "i punti chiave della lezione",
           "fammi una sintesi della lezione"]
QUIZ = ["interrogami", "fammi delle domande sulla lezione", "simula un'interrogazione", "mettimi alla prova"]
TERMS = ["fotosintesi", "inflazione", "resilienza", "entropia", "democrazia", "metafora"]
EXPLAIN = ["cosa vuol dire {w}", "cosa significa {w}", "spiegami cos'è {w}", "che significa {w}"]
DOCS = ["correggi il documento che ho aperto", "correggi il file aperto", "controlla gli errori nel documento aperto",
        "schematizza i miei appunti", "fai lo schema del documento aperto", "correggi la tesina che ho aperto"]
GREET = ["ciao", "ciao mingo", "buongiorno", "buonasera", "ehi"]
THANKS = ["grazie", "grazie mille", "ti ringrazio", "perfetto grazie", "grazie tante"]
HELP = ["cosa sai fare", "aiuto", "cosa puoi fare", "come funzioni"]


def strip_accents(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def typo(s: str, rng: random.Random) -> str:
    words = s.split()
    long = [i for i, w in enumerate(words) if len(w) >= 6 and w.isalpha()]
    if not long:
        return s
    i = rng.choice(long)
    w = words[i]
    j = rng.randrange(1, len(w) - 1)
    words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def generate(n: int = 10000, seed: int = 9) -> list[dict]:
    rng = random.Random(seed)

    def thing():
        x = rng.choice(THINGS)
        return x, re.sub(r"^(il|la|le|i|gli|l')\s*", "", x).split()[0]

    makers = [
        (14, lambda: (lambda x: (rng.choice(FIND).format(x=x[0]), "find_file", x[1]))(thing())),
        (5, lambda: (lambda x: (rng.choice(WHERE).format(x=x[0]), "where_is", x[1]))(thing())),
        (5, lambda: (lambda f: (rng.choice(ORGANIZE).format(f=f, f2=" " + f), "organize", None))(rng.choice(FOLDERS))),
        (4, lambda: (rng.choice(SPACE), "space", None)),
        (4, lambda: (rng.choice(SLOW), "performance", None)),
        (3, lambda: (rng.choice(DUPES), "duplicates", None)),
        (3, lambda: (lambda p: (rng.choice(CLOSE).format(p=p), "close_program", p))(rng.choice(PROGRAMS))),
        (3, lambda: (rng.choice(DOWNLOADS), "check_downloads", None)),
        (3, lambda: (rng.choice(SECURITY), "pc_security", None)),
        (4, lambda: (lambda f: (rng.choice(REMEMBER).format(x=f[0]), "remember_fact", f[1]))(rng.choice(FACTS))),
        (4, lambda: (lambda f: (rng.choice(RECALL).format(w=f[1]), "recall", f[1]))(rng.choice(FACTS))),
        (4, lambda: (lambda q: (rng.choice(WEB).format(x=q[0]), "web_search", q[1]))(rng.choice(SEARCHES))),
        (5, lambda: (rng.choice(WEATHER).format(t=rng.choice(TOWNS)), "weather", None)),
        (2, lambda: (rng.choice(TIME), "time", None)),
        (2, lambda: (rng.choice(DATE), "date", None)),
        (2, lambda: (rng.choice(COUNTDOWN), "countdown", None)),
        (4, lambda: (rng.choice(REMINDER), "reminder", None)),
        (3, lambda: (rng.choice(CALC), "calc", None)),
        (2, lambda: (rng.choice(CONVERT), "convert", None)),
        (3, lambda: (rng.choice(LIVE), "live_start", None)),
        (2, lambda: (rng.choice(LIVE_STOP), "live_stop", None)),
        (2, lambda: (rng.choice(SUMMARY), "live_summary", None)),
        (2, lambda: (rng.choice(QUIZ), "quiz_start", None)),
        (3, lambda: (lambda w: (rng.choice(EXPLAIN).format(w=w), "explain", w))(rng.choice(TERMS))),
        (4, lambda: (rng.choice(DOCS), "doc_work", None)),
        (1, lambda: (rng.choice(GREET), "greeting", None)),
        (1, lambda: (rng.choice(THANKS), "thanks", None)),
        (1, lambda: (rng.choice(HELP), "help", None)),
    ]
    weights = [w for w, _ in makers]
    out, seen = [], set()
    tries = 0
    while len(out) < n and tries < n * 50:
        tries += 1
        text, want, arg = rng.choices(makers, weights)[0][1]()
        kind = "base"
        if want not in ("greeting", "thanks", "help"):
            text = rng.choice(PLEASE_BEFORE) + text + rng.choice(PLEASE_AFTER)
        r = rng.random()
        if r < 0.15:
            text, kind = typo(text, rng), "battitura"
        elif r < 0.25:
            text, kind = strip_accents(text), "senza accenti"
        elif r < 0.35:
            text, kind = text[:1].upper() + text[1:] + ("?" if not text.endswith(("?", "!")) else ""), "maiuscola"
        if text in seen:
            continue
        seen.add(text)
        out.append({"text": text, "intent": want, "arg": arg, "kind": kind})
    return out


def judge(router, case: dict, intent) -> str:
    """"ok", "wrong" (another action, or the right one about something else) or "none"."""
    if intent is None:
        return "none"
    args = " ".join(str(v) for v in intent.args.values()).lower()
    same = {"find_file": "where_is", "where_is": "find_file"}  # both look for the file and show it
    if intent.name != case["intent"] and same.get(intent.name) != case["intent"]:
        return "wrong"
    if case["arg"]:  # about the right thing: the word as it was written (maybe with a typo) is in the arguments
        import difflib

        want = strip_accents(case["arg"].lower())
        said = max(re.findall(r"\w+", strip_accents(case["text"].lower())) or [""],
                   key=lambda w: difflib.SequenceMatcher(None, w, want).ratio())
        if said[:4] not in strip_accents(args) and want[:4] not in strip_accents(args):
            return "wrong"
    return "ok"


def main() -> None:
    from mingo.understanding import router

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
    cases = generate(n)
    print(f"{len(cases)} requests, {len(set(c['intent'] for c in cases))} kinds of action")
    by, kinds = collections.Counter(), collections.defaultdict(collections.Counter)
    examples = collections.defaultdict(list)
    missed = []
    for c in cases:
        verdict = judge(router, c, router.route(c["text"]))
        by[verdict] += 1
        kinds[c["intent"]][verdict] += 1
        kinds["~" + c["kind"]][verdict] += 1
        if verdict != "ok" and len(examples[(c["intent"], verdict)]) < 3:
            examples[(c["intent"], verdict)].append(c["text"])
        if verdict == "none":
            missed.append(c)
    total = len(cases)
    print(f"\n===== CAPIRE (regole), {total} richieste: capite {by['ok']} = {by['ok'] / total:.1%}, "
          f"AZIONE SBAGLIATA {by['wrong']} = {by['wrong'] / total:.2%}, non capite {by['none']} = {by['none'] / total:.1%}")
    for k in sorted(kinds):
        c = kinds[k]
        t = sum(c.values())
        print(f"   {k:20} {c['ok']:5}/{t:<5} {c['ok'] / t:5.0%}   sbagliate {c['wrong']:4}   non capite {c['none']:4}")
    print("--- esempi di azioni sbagliate e non capite:")
    for (intent, verdict), texts in sorted(examples.items()):
        for t in texts:
            got = router.route(t)
            print(f"   [{verdict}] {intent}: {t!r} -> {got.name + ' ' + str(got.args) if got else '—'}")
    if len(sys.argv) > 3:  # the AI on what the rules did not understand
        from brain_bench import Client, start_server

        server, model, shard, shards, most = sys.argv[2], sys.argv[3], *map(int, sys.argv[4:7])
        sample = missed[shard::shards][:most]
        proc, port = start_server(server, model)
        ai = collections.Counter()
        try:
            client = Client(port, qwen="qwen3" in model.lower())
            for c in sample:
                raw = client.chat(router.LLM_SYSTEM, router.clean(c["text"]), max_tokens=120, temperature=0, schema=router.LLM_SCHEMA)
                try:
                    intent = router.intent_from_llm(json.loads(raw))
                except ValueError:
                    intent = None
                v = judge(router, c, intent)
                ai[v] += 1
                if v != "ok" and ai[v] <= 15:
                    print(f"   AI [{v}] {c['intent']}: {c['text']!r} -> {intent.name if intent else '—'} "
                          f"{intent.args if intent else ''}")
        finally:
            proc.terminate()
        t = sum(ai.values())
        print(f"\n===== L'IA sulle richieste che le regole non capiscono ({t} di {len(missed)}): capite {ai['ok']} = "
              f"{ai['ok'] / max(1, t):.0%}, AZIONE SBAGLIATA {ai['wrong']}, non capite {ai['none']}")


if __name__ == "__main__":
    main()

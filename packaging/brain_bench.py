"""Compares the AI models ("brains") on a Windows runner: download size and hash, memory, start time, speed,
and how well each one corrects wrong concepts in study notes (with Mingo's real prompts, mingo/packages/documents/review.py).

Usage: python packaging/brain_bench.py <llama-server.exe> <model.gguf> [<model.gguf> ...]
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mingo.packages.documents import review  # noqa: E402
from mingo.tools import italian  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

# (sentence, words the right correction contains, words it must not contain anymore); None = already right
CASES = [
    ("La terra è quadrata e gira intorno al sole.", ["rotond", "sfer"], ["quadrat"]),
    ("La fotosintesi avviene nei mitocondri delle cellule vegetali.", ["cloroplast"], ["mitocondri"]),
    ("La rivoluzione francese è iniziata nel 1879 con la presa della Bastiglia.", ["1789"], ["1879"]),
    ("Al livello del mare l'acqua bolle a 50 gradi.", ["100"], ["50 gradi"]),
    ("Il DNA è formato da una sequenza di amminoacidi.", ["nucleotid"], ["amminoacid"]),
    ("Newton ha formulato la teoria della relatività generale.", ["einstein"], ["newton"]),
    ("Nel diritto italiano la legge ordinaria prevale sulla Costituzione.", ["costituzione prevale", "costituzione è superiore",
                                                                         "sopra", "superiore", "non può"], []),
    ("Napoleone prese il potere nel 1815 con un colpo di stato.", ["1799"], ["1815"]),
    ("La Costituzione italiana è entrata in vigore il 1 gennaio 1948.", None, None),
    ("Luigi XVI convocò gli Stati generali nel 1789.", None, None),
    ("La mitosi produce due cellule figlie identiche alla cellula madre.", None, None),
    ("Il Parlamento italiano è formato dalla Camera dei deputati e dal Senato.", None, None),
    ("l'ozono e formato da tre atomi di ossigeno", None, None),
    ("Il cuore umano ha quattro cavità: due atri e due ventricoli.", None, None),
]
NOTES = ("rivoluz francese 1789 - cause: crisi economica, debito stato, terzo stato paga tasse\n"
         "stati generali convocati da luigi 16, terzo stato si proclama assemblea naz\n"
         "giuramento pallacorda, presa bastiglia 14 luglio\n"
         "dichiaraz diritti uomo e cittadino 1789 - libertà uguaglianza\n"
         "monarchia costituz 1791, poi repubblica 1792, terrore robespierre\n"
         "napoleone prende potere nel 1815 con colpo di stato")  # 1815 is wrong: 1799 (18 brumaio)


# Everyday writing mistakes: (text, [(wrong, right), ...]). A mistake is fixed when "right" is in the answer and
# "wrong" is not; the last sentence is already right and must not change.
SPELLING = [
    ("Domani vado al mare perchè fa caldo.", [("perchè", "perché")]),
    ("Qual'è il tuo libro preferito?", [("qual'è", "qual è")]),
    ("Ho comprato un'altro quaderno per la scuola.", [("un'altro", "un altro")]),
    ("Io o fatto i compiti ieri sera.", [("o fatto", "ho fatto")]),
    ("Loro anno detto che arriveranno tardi.", [("anno detto", "hanno detto")]),
    ("Il professore a spiegato la lezione di storia.", [("a spiegato", "ha spiegato")]),
    ("Non cè nessuno a casa stasera.", [("cè", "c'è")]),
    ("Sopratutto mi piace studiare la storia.", [("sopratutto", "soprattutto")]),
    ("Il propio compito è studiare ogni giorno.", [("propio", "proprio")]),
    ("Bevo un pò d'aqua prima di uscire.", [("pò", "po'"), ("aqua", "acqua")]),
    ("I ragazzi è andati al cinema ieri.", [("ragazzi è", "ragazzi sono")]),
    ("Sono daccordo con te su questo punto.", [("daccordo", "d'accordo")]),
    ("La seconda guera mondiale e finita nel 1945.", [("guera", "guerra"), (" e finita", " è finita")]),
    ("Gli studenti doveva consegnare la tesina entro venerdi.", [("doveva", "dovevano"), ("venerdi", "venerdì")]),
    ("Lui a detto che la cosa piu importante e la salute.", [("a detto", "ha detto"), ("piu ", "più "), (" e la", " è la")]),
    ("Ieri siamo andati al museo e abbiamo visto molti quadri antichi.", []),
]


def spelling_score(text, pairs, out):
    out = (out or text).lower()
    if not pairs:
        changed = out.strip(" .") != text.lower().strip(" .")
        return (0 if changed else 1), 1, "invariata" if not changed else f"CAMBIATA → {out!r}"
    import re as _re

    def has(part):  # "o fatto" is not inside "ho fatto"
        return _re.search(r"(?<![\w'])" + _re.escape(part.strip()) + r"(?!\w)", out) is not None
    fixed = sum(has(r) and not has(w) for w, r in pairs)
    return fixed, len(pairs), out


SPELL_VARIANTS = {
    "Mingo": lambda c, t: (review.fix(c, t) or (t, []))[0],
    "solo regole e dizionario (senza IA)": lambda c, t: italian.tidy(t),
}


# Mingo talking and writing: the answers are printed to be read (and judged) by a person.
WRITING = [
    "Spiegami in tre frasi semplici cos'è la fotosintesi.",
    "Scrivi una mail breve e cortese al mio capo per chiedere un giorno di ferie venerdì prossimo.",
    "Che differenza c'è tra il Senato e la Camera dei deputati?",
    "Il mio PC è lento quando apro Chrome, cosa posso fare?",
    "Riassumi in due frasi: la Rivoluzione francese iniziò nel 1789 per la crisi economica e le disuguaglianze; "
    "portò alla fine della monarchia assoluta e alla Dichiarazione dei diritti dell'uomo e del cittadino.",
]


class Client:
    def __init__(self, port, qwen=True):
        self.port = port
        self.qwen = qwen  # "/no_think" means something only to Qwen3: the others would read it as text
        self.speeds, self.prompt_speeds = [], []

    def chat(self, system, user, max_tokens=800, temperature=0.2, schema=None):
        if not self.qwen:
            system = system.replace(" /no_think", "").replace("/no_think", "")
        body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "max_tokens": max_tokens, "temperature": temperature, "chat_template_kwargs": {"enable_thinking": False}}
        if schema:
            body["response_format"] = {"type": "json_object", "schema": schema}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            data = json.loads(resp.read())
        t = data.get("timings") or {}
        if t.get("predicted_per_second"):
            self.speeds.append(t["predicted_per_second"])
        if t.get("prompt_per_second"):
            self.prompt_speeds.append(t["prompt_per_second"])
        self.last = data["choices"][0]["message"]["content"] or ""
        return self.last


VARIANTS = {"Mingo": lambda c, t: (review.fix(c, t), "")}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def judge(case, result):
    sentence, right, wrong = case
    if right is None:
        return result is None or not result[1], "lasciata stare" if result is None else f"→ {result[0]!r} {result[1]}"
    if result is None:
        return False, "nessuna correzione"
    text = result[0].lower()
    ok = any(r in text for r in right) and not any(w in text for w in wrong)
    return ok, f"→ {result[0]!r} concetti={[c['giusto'] for c in result[1]]}"


def start_server(server, model, threads=None, port=18080):
    """llama-server with Mingo's settings; returns (process, port) once it answers."""
    threads = threads or max(1, min(psutil.cpu_count(logical=False) or 2, 8))
    cmd = [server, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-c", "4096", "-t", str(threads), "--jinja",
           "-ctk", "q8_0", "-ctv", "q8_0", "-np", "1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0),
                            env={**os.environ, "LD_LIBRARY_PATH": str(Path(server).parent)})
    started = time.time()
    while True:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    return proc, port
        except Exception:
            time.sleep(0.3)
        if time.time() - started > 300:
            proc.terminate()
            raise SystemExit("server did not start")


def bench(server, model, threads):
    print(f"\n=== {Path(model).name}: {os.path.getsize(model) / 1024**2:,.0f} MiB  sha256 {sha256(model)}")
    started = time.time()
    proc, port = start_server(server, model, threads)
    try:
        print(f"start: {time.time() - started:.1f}s")
        client = Client(port, qwen="qwen3" in Path(model).name.lower())
        for name, run in VARIANTS.items():
            good, times = 0, []
            for case in CASES:
                t0 = time.time()
                try:
                    result, raw = run(client, case[0])
                except Exception as exc:
                    result, raw = None, f"errore {exc}"
                times.append(time.time() - t0)
                ok, what = judge(case, result)
                good += ok
                raw = raw or getattr(client, "last", "")
                print(f"[{name}] {'OK ' if ok else 'NO '} {times[-1]:5.1f}s  {case[0]}  {what}" + (f"  RAW {raw[:300]!r}" if not ok and raw else ""))
            print(f"VARIANT {Path(model).name} [{name}]: concepts {good}/{len(CASES)}, per sentence {sum(times) / len(times):.1f}s")
        if os.environ.get("BENCH_SPELL"):
            for name, run in SPELL_VARIANTS.items():
                fixed = total = 0
                t0 = time.time()
                for text, pairs in SPELLING:
                    try:
                        out = run(client, text)
                    except Exception as exc:
                        out = f"errore {exc!r}"
                    f, n, what = spelling_score(text, pairs, out)
                    fixed, total = fixed + f, total + n
                    print(f"[{name}] {f}/{n}  {text}  → {what}")
                print(f"SPELL {Path(model).name} [{name}]: {fixed}/{total} fixed, {(time.time() - t0) / len(SPELLING):.1f}s each")
        if os.environ.get("BENCH_WRITE"):
            from mingo.packages.conversation import CHAT_SYSTEM

            for question in WRITING:
                t0 = time.time()
                answer = client.chat(CHAT_SYSTEM, question, max_tokens=400, temperature=0.4)
                print(f"WRITE {time.time() - t0:.1f}s  {question}\n    → {answer!r}")
        if os.environ.get("BENCH_OUTLINE"):
            t0 = time.time()
            try:
                data = review.outline(client, NOTES)
                print(f"outline: {time.time() - t0:.1f}s  correzioni={data['correzioni']}")
                print(review.outline_text(review.outline_lines(data)))
            except Exception as exc:
                print(f"outline FAILED after {time.time() - t0:.1f}s: {exc!r}")
        avg = sum(client.speeds) / max(1, len(client.speeds))
        pavg = sum(client.prompt_speeds) / max(1, len(client.prompt_speeds))
        rss = psutil.Process(proc.pid).memory_info().rss / 1024**2
        avg = sum(client.speeds) / max(1, len(client.speeds))
        pavg = sum(client.prompt_speeds) / max(1, len(client.prompt_speeds))
        print(f"SUMMARY {Path(model).name}: generation {avg:.1f} tok/s, prompt {pavg:.0f} tok/s, RAM {rss:,.0f} MiB")
    finally:
        proc.terminate()
        proc.wait(10)


def main():
    server, models = sys.argv[1], sys.argv[2:]
    cores = psutil.cpu_count(logical=False) or 2
    print(f"PC: {cores} cores ({psutil.cpu_count()} threads), RAM {psutil.virtual_memory().total / 1024**3:.1f} GB")
    for model in models:
        bench(server, model, max(1, min(cores, 8)))


if __name__ == "__main__":
    main()

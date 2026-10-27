"""Compares the AI models ("brains") on a Windows runner: download size and hash, memory, start time, speed,
and how well each one corrects wrong concepts in study notes (with Mingo's real prompts, mingo/tools/review.py).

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
from mingo.tools import review  # noqa: E402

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
    ("La Costituzione italiana è entrata in vigore il 1 gennaio 1948.", None, None),
    ("l'ozono e formato da tre atomi di ossigeno", None, None),
    ("Il cuore umano ha quattro cavità: due atri e due ventricoli.", None, None),
]
NOTES = ("rivoluz francese 1789 - cause: crisi economica, debito stato, terzo stato paga tasse\n"
         "stati generali convocati da luigi 16, terzo stato si proclama assemblea naz\n"
         "giuramento pallacorda, presa bastiglia 14 luglio\n"
         "dichiaraz diritti uomo e cittadino 1789 - libertà uguaglianza\n"
         "monarchia costituz 1791, poi repubblica 1792, terrore robespierre\n"
         "napoleone prende potere nel 1815 con colpo di stato")  # 1815 is wrong: 1799 (18 brumaio)


class Client:
    def __init__(self, port):
        self.port = port
        self.speeds, self.prompt_speeds = [], []

    def chat(self, system, user, max_tokens=800, temperature=0.2, schema=None):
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


FEW_SHOT = (
    "\n\nEsempi.\nTesto: «Il sole gira intorno alla terra ogni 24 ore.» → concetti: [{sbagliato: «Il sole gira intorno "
    "alla terra», giusto: «La Terra gira su sé stessa», perche: «il giorno dipende dalla rotazione della Terra, che gira "
    "intorno al Sole in un anno»}], testo: «La Terra gira su sé stessa ogni 24 ore.»\n"
    "Testo: «l'acqua e fatta di idrogeno e ossigeno» → concetti: [], testo: «L'acqua è fatta di idrogeno e ossigeno.»"
)
B_SYSTEM = (
    "Sei un professore italiano che corregge gli appunti di uno studente. Per prima cosa controlla se ogni "
    "affermazione è vera (scienze, storia, diritto, economia, date, numeri, nomi): ogni affermazione falsa va in "
    "«concetti» con cosa c'era scritto, la versione giusta e il perché. Poi scrivi in «testo» il testo corretto: "
    "affermazioni false sostituite con quelle giuste, ortografia, accenti, grammatica e punteggiatura sistemati, "
    "stesso stile di chi ha scritto. Non aggiungere informazioni che non c'erano. /no_think" + FEW_SHOT
)
B_SCHEMA = {"type": "object", "properties": {"concetti": review.CONCEPTS, "testo": {"type": "string"}},
            "required": ["concetti", "testo"]}
C_SYSTEM = (
    "Sei un professore italiano che corregge gli appunti di uno studente. Dividi il testo nelle sue affermazioni e "
    "per ognuna decidi se è vera o falsa secondo quello che si studia a scuola e all'università; se è falsa scrivi "
    "la versione giusta e il perché. Poi scrivi in «testo» il testo corretto (affermazioni false sostituite, "
    "ortografia, accenti e punteggiatura sistemati, stesso stile). Non aggiungere informazioni nuove. /no_think"
)
C_SCHEMA = {"type": "object", "properties": {
    "controllo": {"type": "array", "items": {"type": "object", "properties": {
        "affermazione": {"type": "string"}, "vera": {"type": "boolean"}, "giusta": {"type": "string"},
        "perche": {"type": "string"}}, "required": ["affermazione", "vera", "giusta", "perche"]}},
    "testo": {"type": "string"}}, "required": ["controllo", "testo"]}


def fix_variant(client, text, system, schema):
    raw = client.chat(system, text, max_tokens=500, temperature=0.1, schema=schema)
    data = json.loads(raw)
    after = str(data.get("testo", "")).strip()
    if "controllo" in data:
        concepts = [{"sbagliato": c.get("affermazione", ""), "giusto": c.get("giusta", ""), "perche": c.get("perche", "")}
                    for c in data["controllo"] if c.get("vera") is False and c.get("giusta")]
    else:
        concepts = review._concepts(data, "concetti")
    if not review.acceptable(text, after, concepts):
        return None, raw
    return (after, concepts), raw


VARIANTS = {
    "A attuale": lambda c, t: (review.fix(c, t), ""),
    "B concetti prima + esempi": lambda c, t: fix_variant(c, t, B_SYSTEM, B_SCHEMA),
    "C controllo affermazioni": lambda c, t: fix_variant(c, t, C_SYSTEM, C_SCHEMA),
}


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


def bench(server, model, threads):
    print(f"\n=== {Path(model).name}: {os.path.getsize(model) / 1024**2:,.0f} MiB  sha256 {sha256(model)}")
    port = 18080
    cmd = [server, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-c", "4096", "-t", str(threads), "--jinja",
           "-ctk", "q8_0", "-ctv", "q8_0", "-np", "1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0),
                            env={**os.environ, "LD_LIBRARY_PATH": str(Path(server).parent)})
    started = time.time()
    try:
        while True:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.3)
            if time.time() - started > 300:
                raise SystemExit("server did not start")
        print(f"start: {time.time() - started:.1f}s")
        client = Client(port)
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
        if os.environ.get("BENCH_OUTLINE"):
            t0 = time.time()
            data = review.outline(client, NOTES)
            print(f"outline: {time.time() - t0:.1f}s  sections={[s['titolo'] for s in data['sezioni']]}  correzioni={data['correzioni']}")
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

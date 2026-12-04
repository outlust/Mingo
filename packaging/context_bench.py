"""How well does Mingo understand short requests that lean on the conversation? («correggilo», «quello di prima»)

Each case: a few exchanges already had (with the files that came up), then a vague request in everyday words, and
what it means: the action and, when it is about a file of the conversation, which one. The same requests are asked
to the AI twice: as before (the request alone) and with the conversation (mingo/understanding/context.py).

Usage (a llama-server already running with Mingo's model):
  python packaging/context_bench.py http://127.0.0.1:58123 [--show]
"""
import json
import os
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("MINGO_DATA_DIR", tempfile.mkdtemp())

from mingo.understanding import catalog, context, router  # noqa: E402

TASKS = {"read_file": "read", "correct_file": "correct", "doc_correct": "correct", "doc_outline": "outline",
         "convert_file": "convert", "open_file": "open", "find_file": "open", "where_is": "show"}
D = r"C:\Users\mario\Desktop"
DOC, NOTES, BILL, CV = D + r"\appunti.docx", D + r"\appunti.txt", D + r"\bolletta luce marzo.pdf", D + r"\CV_mario.pdf"


def ans(text, *paths):
    return {"text": text, "blocks": [{"type": "buttons", "buttons": [
        {"label": "Apri il file", "action": "open_file", "args": {"path": p}} for p in paths]}]}


# (the exchanges before: [(request, answer)], the request, what it means: (task or intent, file number or 0))
CASES = [
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "ora correggi gli errori se ci sono", ("correct", 1)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "e poi fammelo diventare uno schema per studiare", ("outline", 1)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "aprimelo", ("open", 1)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "adesso fallo diventare un pdf", ("convert", 1)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "cosa c'è scritto dentro?", ("read", 1)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "fammi un riassunto veloce", ("read", 1)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "dov'è finito?", ("show", 1)),
    ([("trova la bolletta della luce", ans("Ho trovato «bolletta luce marzo.pdf».", BILL))],
     "leggimela", ("read", 1)),
    ([("trova la bolletta della luce", ans("Ho trovato «bolletta luce marzo.pdf».", BILL))],
     "quanto devo pagare? leggi un po'", ("read", 1)),
    ([("trova la bolletta della luce", ans("Ho trovato «bolletta luce marzo.pdf».", BILL))],
     "mettila in word che la devo modificare", ("convert", 1)),
    ([("trova il mio curriculum", ans("Ho trovato «CV_mario.pdf».", CV)),
      ("trova la bolletta della luce", ans("Ho trovato «bolletta luce marzo.pdf».", BILL))],
     "riapri quello di prima, il curriculum", ("open", 2)),
    ([("trova il mio curriculum", ans("Ho trovato «CV_mario.pdf».", CV))],
     "controlla se ci sono errori di scrittura", ("correct", 1)),
    ([("leggi il file appunti", ans("Ecco cosa c'è scritto in «appunti.txt»: …", NOTES))],
     "sistemalo che è un casino", ("outline", 1)),
    ([("leggi il file appunti", ans("Ecco cosa c'è scritto in «appunti.txt»: …", NOTES))],
     "ok ora mettilo a posto con titoli e punti", ("outline", 1)),
    ([("leggi il file appunti", ans("Ecco cosa c'è scritto in «appunti.txt»: …", NOTES))],
     "me lo fai in word?", ("convert", 1)),
    # the conversation is there, but the request is about something else: the action alone, no file
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "che tempo fa domani?", ("weather", 0)),
    ([("trova la bolletta della luce", ans("Ho trovato «bolletta luce marzo.pdf».", BILL))],
     "il computer è lentissimo", ("performance", 0)),
    ([("trova la bolletta della luce", ans("Ho trovato «bolletta luce marzo.pdf».", BILL))],
     "trova anche quella del gas", ("find_file", 0)),
    ([("trasforma il file appunti in un word", ans("Fatto: ho creato «appunti.docx».", DOC))],
     "ricordami alle 5 di studiare", ("reminder", 0)),
    ([("trova il mio curriculum", ans("Ho trovato «CV_mario.pdf».", CV))],
     "non mi va più internet", ("fix_pc", 0)),
]


def skills():
    return catalog.CORE[:-1] + [catalog.Skill("convert_file", "convertire un file in un altro formato (Word in PDF, "
                                                              "CSV in XML, foto in PDF)", arg="text")] + [catalog.CORE[-1]]


def ask(url, system, user, schema):
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": 120, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_object", "schema": schema}}
    req = urllib.request.Request(url + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])


def meaning(data, files_offered):
    task = TASKS.get(data.get("intent"))
    n = data.get("file") or 0
    if task and files_offered and isinstance(n, int) and n >= 1:
        return task, n
    return data.get("intent"), 0


def right(got, want):
    g, w = got, want
    if w[1]:  # about a file: the task and the very file
        return g == w
    return g[0] == w[0] or (w[0] == "find_file" and g[0] in ("find_file", "open"))


def main():
    url, show = sys.argv[1], "--show" in sys.argv
    sk = skills()
    score = {"prima": 0, "con il contesto": 0}
    times = {"prima": [], "con il contesto": []}
    for before, request, want in CASES:
        conv = context.Conversation()
        for req, answer in before:
            conv.add(req, answer, "")
        conv.files = [p for p in conv.files]  # paths of another PC: describe() lists them even if missing
        files = conv.files
        for label in score:
            started = time.time()
            if label == "prima":
                data, offered = ask(url, catalog.system(sk), router.clean(request), catalog.schema(sk)), False
            else:
                desc = describe(conv)
                data, offered = ask(url, catalog.system(sk, desc), router.clean(request), catalog.schema(sk, len(files))), True
            times[label].append(time.time() - started)
            got = meaning(data, offered)
            ok = right(got, want)
            score[label] += ok
            if show and not ok:
                print(f"[{label}] «{request}»: voleva {want}, ha capito {got}")
    n = len(CASES)
    for label in score:
        avg = sum(times[label]) / n
        print(f"{label:16} {score[label]:2}/{n} capite ({100 * score[label] // n}%), {avg:.1f} s in media")


def describe(conv):
    """describe() without the check that the files exist (they are made-up paths)."""
    lines = ["Conversazione finora (dalla più vecchia):"]
    for t in conv.turns:
        lines += [f"- Utente: {t['you']}", f"  Mingo: {t['mingo']}"]
    lines.append("File di cui si è parlato (1 = il più recente):")
    for i, f in enumerate(conv.files, 1):
        name, folder = f.rsplit("\\", 1)[1], f.rsplit("\\", 2)[1]
        lines.append(f"{i}. {name} (cartella {folder})")
    return "\n".join(lines)


if __name__ == "__main__":
    main()

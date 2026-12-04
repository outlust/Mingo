"""How well does Mingo understand a request said the way people say it? (vague, everyday words, no conversation)

Each request goes the same way as in the chat (assistant._answer): the rules, the tiny model, then the AI.
Printed: who decided (regole / modellino / IA / nessuno), what it understood and whether it is what was meant.

Usage (a llama-server already running with Mingo's model):
  python packaging/vague_bench.py 58123 [--show]
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("MINGO_DATA_DIR", tempfile.mkdtemp())

from mingo.understanding import router  # noqa: E402

FIND = {"find_file", "open_file", "where_is"}  # where_is looks for the file when nothing was told
DOC_FIX = {"correct_file", "doc_work:correct"}
OUTLINE = {"doc_work:outline", "file_task:outline"}
READ = {"read_file", "file_task:read"}

# (the request, the meanings that are right)
CASES = [
    ("dove ho messo quel documento con scritto rachele piccoli", FIND),
    ("in quale file c'è scritto rachele piccoli", FIND),
    ("mi trovi la roba della scuola di storia", FIND),
    ("ho bisogno della foto del passaporto", FIND),
    ("c'è il file del curriculum da qualche parte?", FIND),
    ("voglio vedere le foto delle vacanze", FIND),
    ("il file della tesina me lo apri?", FIND),
    ("sistemami gli appunti che ho sul desktop", OUTLINE | DOC_FIX),
    ("puoi dare un'occhiata agli errori nel file appunti", DOC_FIX),
    ("puoi controllare se nel file appunti ci sono errori di battitura", DOC_FIX),
    ("fammi un riassunto del file appunti", READ),
    ("cosa c'è scritto in appunti", READ),
    ("leggimi ad alta voce appunti", READ),
    ("trasformami in schema la roba di scienze", OUTLINE),
    ("fai diventare il file appunti un pdf", {"convert_file"}),
    ("voglio il file appunti in word", {"convert_file"}),
    ("cancella tutti gli screenshot", {"empty_folder"}),
    ("il computer va a rilento", {"performance"}),
    ("non sento niente dalle casse", {"fix_pc"}),
    ("internet non va", {"fix_pc"}),
    ("lo schermo si è girato", {"fix_pc"}),
    ("la webcam non si vede", {"fix_pc"}),
    ("ho il disco pieno", {"space"}),
    ("c'è un casino nella cartella download", {"organize"}),
    ("metti a posto la scrivania del pc", {"organize"}),
    ("ho un sacco di foto uguali", {"duplicates"}),
    ("domani porto l'ombrello?", {"weather"}),
    ("ricordami di chiamare la nonna alle 6", {"reminder"}),
    ("quanto fa il 20 per cento di 45", {"calc"}),
    ("quanti giorni mancano a natale", {"countdown"}),
    ("che giorno cade pasqua", {"date"}),
    ("quanto sono 3 miglia in km", {"convert"}),
    ("chiudi spotify", {"close_program"}),
    ("mettimi la lezione per iscritto mentre il prof parla", {"live_start"}),
    ("fammi delle domande sulla rivoluzione francese per ripassare", {"quiz_start"}),
    ("che significa resilienza", {"explain"}),
    ("il pc è al sicuro?", {"pc_security"}),
    ("ho scaricato una cosa strana, è pericolosa?", {"check_downloads"}),
    ("ricorda che le bollette le tengo nella cartella casa", {"remember_place", "remember_fact"}),
    ("dove avevo detto che tengo le bollette", {"where_is", "recall"}),
    ("rendi più carino questo testo: ciao prof non vengo", {"write"}),
    ("che sai fare", {"help"}),
]


def assistant(port: int):
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.llm.port = port
    a.llm.ensure_running = lambda: None
    a.llm.status = lambda: {"state": "ready"}
    a.llm_if_ready = lambda: a.llm
    return a


def understand(a, text):
    """The steps of assistant._answer, without doing anything."""
    from mingo.understanding import addons

    intent = router.route(text)
    if intent:
        return "regole", intent
    if addons.registry().is_sure(addons.pick([text])):
        return "IA risponde", router.Intent("chat")
    ai = a._llm_route(text)
    if ai and ai.name != "chat":
        return "IA", ai
    guess = a._guess(text)
    if guess:
        return "modellino", guess
    return ("IA", ai) if ai else ("nessuno", None)


def name(intent):
    if intent is None:
        return "-"
    mode = intent.args.get("mode") or intent.args.get("task")
    return f"{intent.name}:{mode}" if mode and intent.name in ("doc_work", "file_task") else intent.name


def main():
    port, show = int(sys.argv[1]), "--show" in sys.argv
    a = assistant(port)
    right, by = 0, {}
    started = time.time()
    for text, want in CASES:
        who, intent = understand(a, text)
        ok = name(intent) in want
        right += ok
        by.setdefault(who, [0, 0])
        by[who][0] += ok
        by[who][1] += 1
        if show or not ok:
            print(f"{'ok ' if ok else 'NO '} [{who:11}] «{text}» → {name(intent)} {intent.args if intent else ''}")
    n = len(CASES)
    print(f"\ncapite {right}/{n} ({100 * right // n}%) in {time.time() - started:.0f} s")
    for who, (ok, tot) in by.items():
        print(f"  {who:11} decide {tot:2} volte, giuste {ok}")


if __name__ == "__main__":
    main()

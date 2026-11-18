"""«Crea un file sul desktop chiamato test.txt e dentro scrivi …» said in 50,000 ways: does Mingo get the name,
the format, the folder and the text right, and does it leave alone what is not a new file?

Requests are made from pieces (how you ask, how you name the file and its format, where it goes, how you say
what goes in it, the order of all this, voice transcription without punctuation or with fillers), each with
the answer expected. They go through the same path as a request to Mingo (router.route).

Usage: python packaging/create_corpus.py [how many, default 50000] [--show N]
"""
import os
import random
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

ASK = ["crea", "creami", "fammi", "fai", "prepara", "preparami", "genera", "mi crei", "puoi creare", "potresti creare",
       "vorrei che creassi", "crea per favore", "Mingo, crea", "Mingo crea", "ehi Mingo, creami", "allora, crea",
       "ok Mingo, fammi", "mi fai", "mi serve che crei", "devi creare", "crea subito", "per favore crea"]
THING = ["un file", "un nuovo file", "un file di testo", "un documento", "un file txt", "una nota", "un nuovo documento"]
NAMES = ["test", "spesa", "lista della spesa", "appunti", "idee progetto", "compiti", "note riunione", "ricetta",
         "todo", "report 2026", "bozza lettera", "Mario", "viaggio a Roma", "prova", "esame di storia", "password",
         "lista regali", "diario", "numeri utili", "promemoria", "Verona", "film da vedere", "libri", "palestra",
         "budget ottobre", "cose da fare", "nota1", "progetto-mingo", "relazione", "domande colloquio"]
NAME_SAY = ["chiamato {n}", "di nome {n}", "che si chiama {n}", "col nome {n}", "con il nome {n}", "intitolato {n}",
            "dal nome {n}", "chiamato «{n}»", 'chiamato "{n}"', "con nome {n}", "nominato {n}"]
EXT_SAY = [("", ".txt"), (".txt", ".txt"), (" punto txt", ".txt"), (" in formato txt", ".txt"),
           (" formato txt", ".txt"), (" di tipo txt", ".txt"), (" con estensione txt", ".txt"), (".md", ".md"),
           (" in formato markdown", ".md"), (" in formato testo", ".txt")]
FOLDER_SAY = [("sul desktop", "Desktop"), ("sulla scrivania", "Desktop"), ("nei documenti", "Documenti"),
              ("nella cartella documenti", "Documenti"), ("nei download", "Download"), ("in download", "Download"),
              ("", "Desktop"), ("sul desktop", "Desktop"), ("nelle immagini", "Immagini")]
BODY_SAY = ["e dentro scrivi", "e al suo interno scrivi", "e all'interno scrivi", "con dentro", "con scritto",
            "con il testo", "e scrivici", "e scrivi", "e mettici", "che contiene", "con questo testo:",
            "e il contenuto è", "in cui scrivi", "e dentro ci scrivi", ", dentro scrivi", ". Dentro scrivi:",
            "e dentro metti", "e scrivi dentro", "e ci scrivi", "con scritto che", "e dentro scrivi:",
            "e nel file scrivi", "e poi scrivi", ", e dentro ci metti", "con la frase", "e il testo è"]
TEXTS = ["ciao a tutti", "comprare il latte, le uova e il pane", "domani alle 15 riunione con Luca",
         "questo è il mio primo test con Mingo", "ricordati di chiamare la mamma", "pagare la bolletta della luce entro venerdì",
         "il codice del cancello è 4521", "Oggi è il 31 del 10 2026. Sono a Verona.", "film: Dune, Interstellar, Oppenheimer",
         "studiare il capitolo 3 e fare gli esercizi", "la riunione è spostata a lunedì", "buon compleanno!",
         "idea: un'app per annaffiare le piante", "portare la macchina dal meccanico", "1 kg di farina, 3 uova, 200 g di zucchero",
         "domande: quanto costa, quando arriva, chi lo installa", "non dimenticare il passaporto",
         "scrivere a Giulia per la cena", "chiamato il tecnico, arriva giovedì", "dentro la scatola ci sono i cavi"]
FILLER = ["", "", "", "ehm ", "allora ", "senti ", "ok "]
NOT_A_FILE = [
    "apri il file {n}", "trova il file chiamato {n}", "cerca il file {n}.txt", "cancella il file {n}",
    "rinomina il file {n}", "crea una cartella chiamata {n} sul desktop", "dove ho messo il file {n}",
    "scrivimi una mail a Luca", "scrivi un messaggio a Giulia", "fammi un riassunto del documento {n}",
    "mostrami i file sul desktop", "che c'è scritto nel file {n}", "apri il documento {n} sul desktop",
    "leggimi il file {n}", "sposta il file {n} nei documenti", "chi ha creato il file {n}?",
    "scrivimi {n}", "come si scrive {n}", "che tempo fa a Verona", "crea un promemoria alle 15 per chiamare Luca",
    "dimmi cosa c'è nel file {n}", "manda il file {n} a Mario", "stampa il file {n}"]


def make(rng: random.Random) -> tuple[str, dict | None, str]:
    """(request, expected {"name", "ext", "folder", "content"} or None for "not a new file", the kind of request)."""
    if rng.random() < 0.12:
        tpl = rng.choice(NOT_A_FILE)
        return tpl.format(n=rng.choice(NAMES)), None, "non è un file: " + tpl.split("{")[0].strip()
    ask, thing = rng.choice(ASK), rng.choice(THING)
    name = rng.choice(NAMES)
    ext_say, ext = rng.choice(EXT_SAY)
    if thing == "un file txt" and ext_say == "":
        ext = ".txt"
    folder_say, folder = rng.choice(FOLDER_SAY)
    name_part = rng.choice(NAME_SAY).format(n=name + (ext_say if ext_say.startswith(".") else "")) + \
        ("" if ext_say.startswith(".") else ext_say)
    text = rng.choice(TEXTS) if rng.random() < 0.85 else ""
    body = rng.choice(BODY_SAY)
    order = rng.choice(["thing-folder-name", "folder-thing-name", "thing-name-folder", "reverse"])
    if order == "reverse" and text:  # «scrivi X in un file chiamato Y sul desktop»
        verb = rng.choice(["scrivi", "scrivimi", "salva", "metti", "salvami"])
        req = f"{verb} {text} in {thing} {name_part} {folder_say}"
    else:
        if order == "reverse":
            order = "thing-folder-name"
        parts = {"thing-folder-name": [thing, folder_say, name_part], "folder-thing-name": [folder_say, thing, name_part],
                 "thing-name-folder": [thing, name_part, folder_say]}[order]
        req = f"{ask} " + " ".join(p for p in parts if p)
        if text:
            req += (" " if not body.startswith((",", ".")) else "") + f"{body} {text}"
    req = rng.choice(FILLER) + req
    style = rng.random()
    if style < 0.3:  # the recogniser: no punctuation, no capitals
        req = re.sub(r"[«»\"]", "", req)
        req = re.sub(r"(?<!\d)[,:](?!\d)", "", req).lower()
        kind = "voce"
    else:
        kind = "scritto"
    want_text = text
    if style < 0.3:
        want_text = re.sub(r"(?<!\d)[,:](?!\d)", "", text).lower()
    return req, {"name": name, "ext": ext, "folder": folder, "content": want_text}, f"{order}/{kind}"


def norm(s: str) -> str:
    return re.sub(r"[\s.,:;!«»\"]+", " ", s.lower()).strip()


def check(req: str, want: dict | None) -> str | None:
    """What is wrong (None: all right)."""
    from mingo.understanding import router

    intent = router.route(req)
    got = intent.args if intent and intent.name == "create_file" else None
    if want is None:
        return f"creato un file: {got}" if got else None
    if got is None:
        return f"non capito come file ({intent.name if intent else 'niente'})"
    wrong = []
    if norm(got["name"]) != norm(want["name"]):
        wrong.append(f"nome {got['name']!r} invece di {want['name']!r}")
    if got["ext"] != want["ext"]:
        wrong.append(f"formato {got['ext']} invece di {want['ext']}")
    if got["folder"] != want["folder"]:
        wrong.append(f"cartella {got['folder']} invece di {want['folder']}")
    if norm(got["content"]) != norm(want["content"]):
        wrong.append(f"testo {got['content']!r} invece di {want['content']!r}")
    return "; ".join(wrong) or None


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 50000
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 15
    rng = random.Random(31)
    ok, by_kind, problems, examples = 0, defaultdict(Counter), Counter(), defaultdict(list)
    for _ in range(n):
        req, want, kind = make(rng)
        wrong = check(req, want)
        by_kind[kind]["tot"] += 1
        if wrong:
            by_kind[kind]["ko"] += 1
            key = re.sub(r"'[^']*'|\{.*\}|«[^»]*»", "…", wrong)
            problems[key] += 1
            if len(examples[key]) < 3:
                examples[key].append((req, wrong))
        else:
            ok += 1
    print(f"{ok}/{n} giuste ({ok / n:.1%})\n")
    print("per tipo di richiesta:")
    for kind, c in sorted(by_kind.items(), key=lambda kv: -kv[1]["ko"] / kv[1]["tot"]):
        print(f"  {kind:<40} {1 - c['ko'] / c['tot']:6.1%}  ({c['tot']})")
    print("\nerrori più comuni:")
    for key, count in problems.most_common(show):
        print(f"  {count:5}  {key}")
        for req, wrong in examples[key]:
            print(f"         «{req}»  →  {wrong}")


if __name__ == "__main__":
    main()

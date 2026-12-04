"""The catalog: what Mingo can DO, written down once, so nobody has to read the code to know it.

Every entry is an action that already exists as code (a do_<name> of the core or of a package). The AI fallback
never sees the code: it sees this list, picks one id (JSON constrained to the ids) and the code does the rest.
Packages that are switched off take their actions out of the list, so the AI cannot pick what is not there.

A package can add its own actions without touching the core, with a SKILLS list in its __init__.py:

    SKILLS = [{"id": "send_invoice", "does": "mandare una fattura per mail", "arg": "client"}]

`does` is what the AI reads (short, in the words people use); `arg` names the parameter of do_<id> that gets the
important part of the request (omit it when the action needs nothing). An empty `does` keeps the id in the JSON
schema without describing it in the prompt.

`chat` is the action "no script does this": the answer is written by the AI with the add-ons
(mingo/understanding/addons.py) that fit the request.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    id: str
    does: str = ""
    handler: str = ""  # do_<handler> runs it; empty = the same as id
    arg: str = ""  # for package skills: the do_<id> parameter that gets «arg»

    @property
    def runs(self) -> str:
        return self.handler or self.id


# The actions of the core and of the packages shipped with Mingo, in the order the AI reads them.
CORE = [
    Skill("find_file", "cercare un file sul PC, dal nome o da cosa c'è scritto dentro"),
    Skill("open_file", "aprire un file", handler="find_file"),
    Skill("read_file", "leggere, mostrare o riassumere cosa c'è scritto in un file salvato sul PC"),
    Skill("correct_file", "correggere gli errori dentro un file (Word, PDF, testo)"),
    Skill("where_is", "dove gli avevo detto di aver messo una cosa (un posto che ti ho fatto ricordare)"),
    Skill("web_search", "cercare su internet, solo quando chiedo di cercare (cerca su internet, su google)"),
    Skill("duplicates", "file doppi"),
    Skill("organize", "mettere in ordine una cartella in disordine (Download, Desktop, Documenti): c'è casino, è tutto mischiato"),
    Skill("space", "liberare spazio su disco"),
    Skill("performance", "PC lento, programmi pesanti"),
    Skill("close_program", "chiudere un programma"),
    Skill("write", "correggere o riscrivere un testo che ti incollo nella richiesta"),
    Skill("recall", "cosa ti avevo detto io di ricordare (cosa ti avevo detto su…, cosa ricordi di…)"),
    Skill("remember_fact", "ricordare un'informazione"),
    Skill("check_downloads", "controllare se un file scaricato è pericoloso o è un virus"),
    Skill("pc_security", "il PC è protetto? antivirus, firewall"),
    Skill("help", "cosa sai fare"),
    Skill("time", "che ore sono"),
    Skill("date", "che giorno è, in che giorno cade una data"),
    Skill("countdown", "quanto manca a una data o festa"),
    Skill("weather", "meteo, pioggia, temperatura, serve l'ombrello"),
    Skill("reminder", "promemoria, timer, sveglia a un'ora"),
    Skill("calc", "calcoli e percentuali"),
    Skill("convert", "conversioni di unità"),
    Skill("live_start", "trascrivere dal vivo una lezione o riunione"),
    Skill("live_stop", "fermare la trascrizione"),
    Skill("live_summary", "riassunto della lezione"),
    Skill("doc_correct", "correggere il documento o il testo che ho aperto", handler="doc_work"),
    Skill("doc_outline", "schematizzare, sistemare gli appunti per studiarli", handler="doc_work"),
    Skill("quiz_start", "interrogazione o domande per ripassare"),
    Skill("explain", "il significato di una parola della lezione (cosa vuol dire…)"),
    Skill("remember_place"),
    Skill("create_file"),
    Skill("fix_pc", "un problema del PC da risolvere: internet o wifi, audio o cuffie, microfono, webcam, schermo girato "
                    "o sgranato, secondo monitor, luminosità, bluetooth, stampante, tastiera, mouse, chiavetta USB, "
                    "aggiornamenti, batteria, ora sbagliata, programma bloccato; in arg il problema"),
    Skill("chat", "rispondere tu, senza toccare il PC: domande di cultura generale, consigli, ricette, opinioni, "
                  "spiegazioni, scrivere una mail, un messaggio, una poesia o una lista, tradurre, chiacchierare"),
]

HEAD = ("Sei il classificatore di comandi di Mingo, un assistente per PC Windows. "
        "Leggi la richiesta dell'utente e scegli UNA sola azione dalla lista. Se la richiesta non chiede di fare "
        "qualcosa sul PC, sui suoi file o con quello che ti ha chiesto di ricordare, scegli chat. ")
TAIL = (" In «arg» metti la parte importante della richiesta (nome del file, ricerca, programma, cartella, testo), "
        "altrimenti stringa vuota. /no_think")


def package_skills(packages: list) -> list[Skill]:
    out = []
    for p in packages:
        for s in getattr(p, "SKILLS", []):
            out.append(Skill(s["id"], s.get("does", ""), s.get("handler", ""), s.get("arg", "")))
    return out


def available(core) -> list[Skill]:
    """The actions that can run now: their code exists and its package is on. `chat` is always last."""
    from mingo import packages

    skills = [s for s in CORE if s.id != "chat" and core.handler(s.runs)]
    known = {s.id for s in skills}
    skills += [s for s in package_skills(packages.on(core)) if s.id not in known and core.handler(s.runs)]
    return skills + [CORE[-1]]


# With the conversation: the AI also says which of the files talked about the request is about
CONTEXT = (" Se la richiesta parla di un file della conversazione («correggilo», «quello di prima», «trasformalo», "
           "«anche l'altro»), in «file» metti il suo numero dall'elenco; se non parla di un file dell'elenco, «file» "
           "è 0. Usa la conversazione solo per capire a cosa si riferisce la richiesta: l'azione è quella dell'ultima "
           "richiesta.")


def system(skills: list[Skill], context: str = "") -> str:
    listed = ", ".join(f"{s.id} ({s.does})" for s in skills if s.does)
    return HEAD + "Azioni: " + listed + "." + TAIL + (CONTEXT + "\n\n" + context if context else "")


def schema(skills: list[Skill], files: int = 0) -> dict:
    out = {
        "type": "object",
        "properties": {"intent": {"type": "string", "enum": [s.id for s in skills]}, "arg": {"type": "string"}},
        "required": ["intent", "arg"],
    }
    if files:
        out["properties"]["file"] = {"type": "integer", "minimum": 0, "maximum": files}
        out["required"].append("file")
    return out

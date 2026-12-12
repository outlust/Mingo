"""The 1002 Windows problems a person asks about (mingo/data/problemi_windows.md, the user's list of 2026-12-10):
found by their words, given to the AI as notes when it answers in words, so it says the real procedure (the
Windows 11 menus in Italian, the keys, the commands) instead of a vague one.

The search is by words, no AI: a few milliseconds. Each word counts by how rare it is in the list («bitlocker»
much, «computer» little); the problem as the person says it counts most, its category and its answer less.
Measured in docs/piani/problemi-windows.md.
"""
import functools
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from mingo.core.memory import normalize

SOURCE = Path(__file__).parents[1] / "data" / "problemi_windows.md"
ITEM = re.compile(r'^(\d+)\. \*\*\[([FMA])\]\*\* "(.+?)" → (.+)$')
# words that say nothing about which problem it is («da solo» does: «si riavvia da solo»)
STOP = set("""il lo la i gli le un uno una di a da in con su per tra fra e o ed che non mi ti si ci vi ne è e ho ha
hai sono come cosa del dello della dei degli delle al allo alla ai agli alle dal dalla dai nel nello nella nei nelle
sul sullo sulla sui sulle col mio mia miei mie tuo tua suo sua se ma anche piu più poi quando dove perche perché
quello quella questo questa c ce l un po voglio vorrei posso puoi devo faccio fare fa fatto mettere metto metti mette
messo dice chiede tutto tutti niente qualcosa sempre ancora già gia me te noi voi""".split())

# The words a person uses for what the list says with another word, the list's word first: one table, read both
# ways, never a sentence of the tests (2026-12-10)
SAME = """pc computer portatile notebook laptop
immagine foto fotografia
file documento
eliminare cancellare rimuovere
recuperare ripristinare ripescare riavere
mostrare vedere comparire visualizzare apparire
piccolo minuscolo piccolino
girato ruotato capovolto rovesciato storto
sospensione addormentare addormentarsi dormire standby
spegnere arrestare
accendere accensione avviare avvio
disconnettere staccare scollegare
collegare connettere attaccare
schermo monitor display
telefono cellulare smartphone telefonino
mail email posta
zip zippare comprimere compresso
programma app applicazione software
scaricare download
virus malware infetto
truffa phishing raggiro
bloccato impallato piantato congelato
rumore rumoroso
scalda caldo surriscalda bollente
audio suono
casse altoparlante speaker
cuffie auricolari
trovare ritrovare""".splitlines()


@dataclass(frozen=True)
class Problem:
    n: int
    level: str  # F easy, M medium, A hard
    said: str  # as the person says it
    answer: str  # what Mingo proposes or does
    category: str

    @property
    def risky(self) -> bool:
        return self.answer.rstrip().endswith("[!]")


# the pronoun glued to a verb («formattarla», «aprirlo», «ripescarle»), then the endings of a verb («formattare»,
# «formattato», «formattando» are one word): the list says «formattare», the person «devo formattarla». The noun of
# a verb too («aggiornamento», «installazione»), and «lentissimo» is «lento»
CLITIC = re.compile(r"(?<=[aei]r)(?:gl[iea]|l[aoie]|ne|mi|ti|ci|si|vi)$")
VERB = re.compile(r"(?:are|ere|ire|ato|ata|ati|ate|uto|uta|uti|ute|ito|ita|iti|ite|ando|endo|"
                  r"amento|amenti|imento|imenti|azione|azioni|izione|izioni|issimo|issima|issimi|issime)$")


def stem(word: str) -> str:
    """«bloccato» and «bloccare», «chiavetta» and «chiavette»: the ending changes, the word does not."""
    word = CLITIC.sub("e", word) if len(word) >= 7 else word
    root = VERB.sub("", word)
    if len(root) >= 4 and root != word:
        return root
    return word[:-1] if len(word) >= 4 and word[-1] in "aeio" else word


@functools.cache
def _same() -> dict[str, str]:
    return {stem(w): stem(line.split()[0]) for line in SAME for w in line.split()}


def words(text: str) -> list[str]:
    plain = re.sub(r"(?<=[a-z])-(?=[a-z])", "", normalize(text))  # «Wi-Fi» and «wifi», «e-mail» and «email»
    same = _same()
    return [same.get(s, s) for s in (stem(w) for w in re.findall(r"[a-z0-9]+(?:\.[a-z0-9]+)*", plain)
                                     if w not in STOP and len(w) > 1)]


@functools.cache
def problems() -> tuple[Problem, ...]:
    out, category = [], ""
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            category = line[3:].strip()
        elif m := ITEM.match(line.strip()):
            out.append(Problem(int(m[1]), m[2], m[3], m[4].strip(), category))
    return tuple(out)


@functools.cache
def _index():
    fields = [(Counter(words(p.said)), Counter(words(p.category)), Counter(words(p.answer))) for p in problems()]
    df = Counter(w for said, cat, ans in fields for w in set(said) | set(cat) | set(ans))
    idf = {w: math.log(len(fields) / n) for w, n in df.items()}
    average = sum(len(said) for said, _, _ in fields) / len(fields)
    return fields, idf, average


SAID, CATEGORY, ANSWER = 2.0, 0.6, 0.8  # how much a word counts where it is found
# A problem said in few words that the request matches is closer than a long one it matches as much: «che versione
# di Windows ho installata» is «Quale versione di Windows ho?», not «Due versioni di Office installate insieme»
LENGTH = 0.3


def find(text: str, k: int = 3) -> list[tuple[Problem, float]]:
    """The problems closest to the request, best first, with their score (0 when no word of it is in the list)."""
    fields, idf, average = _index()
    asked = set(words(text))
    if not asked:
        return []
    scored = []
    for p, (said, cat, ans) in zip(problems(), fields):
        s = sum(idf.get(w, 0) * (SAID if w in said else ANSWER if w in ans else CATEGORY if w in cat else 0) for w in asked)
        if s:
            scored.append((s / (1 - LENGTH + LENGTH * len(said) / average), p))
    scored.sort(key=lambda x: -x[0])
    return [(p, round(s, 2)) for s, p in scored[:k]]


# Below this, one word in common is enough to look alike: «la capitale dell'australia» and «Qual è la differenza tra
# spegnere…», «la pasta alla carbonara» and «Cambiare la pasta termica» (2026-12-10, docs/piani/problemi-windows.md)
SURE = 15.0
CLOSE = 0.6  # the other problems in the note: as close as this to the first, for the AI to choose the one that fits
LEVELS = {"F": "facile", "M": "medio", "A": "difficile"}


def close(text: str) -> list[Problem]:
    """The problems of the list surely about this request, best first: [] when none is. The first shares at least two
    words with the request; the others come along when nearly as close («devo formattarla»: formatting a stick, and
    the PC asking to format, where formatting is the wrong answer)."""
    found = find(text)
    if not found or found[0][1] < SURE or len(set(words(text)) & set(words(found[0][0].said + " " + found[0][0].answer))) < 2:
        return []
    return [p for p, s in found if s >= CLOSE * found[0][1]]


# The problems of the list Mingo checks or does itself: under the answer, a button runs it (Assistant.act_guess)
DOES = {
    13: "fix_pc:sudden_restart", 25: "fix_pc:sudden_restart", 26: "fix_pc:blue_screen", 27: "fix_pc:blue_screen",
    78: "pc_do:crash_report", 864: "pc_do:crash_report", 73: "pc_do:repair_system", 855: "pc_do:repair_system",
    63: "fix_pc:start_menu", 804: "fix_pc:start_menu", 64: "fix_pc:taskbar", 810: "fix_pc:taskbar",
    1002: "pc_do:restore_point", 71: "pc_do:memory_test", 59: "pc_do:disk_health", 70: "pc_do:disk_health",
    38: "pc_do:hibernation_off", 100: "pc_do:hibernation_off", 481: "pc_do:update_apps", 504: "pc_do:store_reset",
    772: "pc_do:battery_level", 784: "pc_do:battery_health", 300: "pc_do:network_reset", 317: "pc_do:network_reset",
    304: "fix_pc:internet", 474: "fix_pc:updates", 475: "fix_pc:updates", 482: "pc_do:update_reset",
    358: "fix_pc:printer", 359: "fix_pc:printer", 866: "fix_pc:printer", 880: "pc_do:pc_info", 881: "pc_do:pc_info",
    988: "pc_do:ip_address", 985: "pc_do:shutdown_cancel",
}


def action(text: str) -> str | None:
    """What Mingo can do for the problem of the list this request is about («fix_pc:printer»), or None."""
    found = close(text)
    return DOES.get(found[0].n) if found else None


def note(text: str) -> str:
    """The closest problems of the list as a note for the AI that answers in words; "" when none is close."""
    lines = []
    for p in close(text):
        risky = " È RISCHIOSO: prima di farlo chiedi conferma e consiglia un backup o un esperto." if p.risky else ""
        lines.append(f"- «{p.said}» ({LEVELS[p.level]}, {p.category}): {p.answer.removesuffix('[!]').strip()}.{risky}")
    if not lines:
        return ""
    return ("[Procedure di Windows 11 dalla lista di Mingo, per problemi simili a questa richiesta. Se uno è proprio "
            "il problema della persona, spiega quella procedura, passo per passo, con i nomi dei menu e i tasti come "
            "sono scritti qui. Se non c'entrano, ignorale.]\n" + "\n".join(lines))

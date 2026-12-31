"""The conversation so far: what the AI needs to understand short requests that lean on it.

«trasformalo in uno schema», «e quello di prima?», «mandalo anche sul telefono»: alone they say nothing; with the
last few exchanges and the files that came up, the AI knows what «-lo» and «quello» are. Nothing here is written to
disk or sent anywhere: it lives while the chat does. The chat's bin (and closing Mingo) forgets it, and so does a
long pause (IDLE_MINUTES): the requests of this morning are not what «-lo» means now.
"""
import re
import time
from collections import deque
from pathlib import Path

from mingo.core.memory import normalize
from mingo.understanding import asking

TURNS = 4  # exchanges the AI reads: enough for «-lo», short enough to stay fast on a laptop
FILES = 5  # files remembered, the most recent first
IDLE_MINUTES = 30

# A request that leans on what was said: «correggilo», «mandamela», «quello di prima», «anche l'altro», «poi»…
REFERS = re.compile(
    r"\b\w{3,}[aiei](?:me|ce|te|glie|se)?(?:lo|la|li|le)\b|"  # correggilo, leggimelo, mandala, aprili
    # «lo apri?», «me la mandi?»: at the start, where «la» is «it»; mid-sentence it is «the» (seen on the real PC:
    # «chi ha scritto la divina commedia?» went to the AI with the conversation, then to a Google search)
    r"^\W*(?:e\s+|ma\s+|allora\s+)?(?:me\s+|te\s+|ce\s+|se\s+)?(?:lo|la|li|le|gli|ne)\s+\w+(?:i|a|e|o)\b(?=.*\?)|"
    r"\b(?:quello|quella|quelli|quelle|questo|questa|stesso|stessa|altro|altra|precedente|prima|appena|ultimo|ultima)\b|"
    r"\b(?:anche|pure|poi|ancora|invece)\b|"
    r"(?<!\w)(?:lì|là|li dentro|lì dentro|là dentro)(?!\w)",  # «spostali lì», «mettile là dentro»
    re.I)


class Conversation:
    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self.turns: deque[dict] = deque(maxlen=TURNS)
        self.files: list[str] = []  # paths, the most recent first
        self.updated = 0.0
        self.file_at = 0.0  # when the latest file was talked about

    def _fresh(self) -> None:
        if self.updated and time.time() - self.updated > IDLE_MINUTES * 60:
            self.clear()

    def add(self, request: str, answer: dict, did: str = "") -> None:
        """One exchange: what was asked, the start of the answer, what Mingo did, and the files in the answer."""
        self._fresh()
        text = re.sub(r"\s+", " ", answer.get("text") or "").strip()[:160]
        # what the answer showed in its list («scuola › 2 anno · 7 file»): where things went is often there, not in
        # the words above it
        shown = [str(i.get("title", ""))[:60] for b in answer.get("blocks") or [] if isinstance(b, dict)
                 and b.get("type") == "list" for i in b.get("items") or [] if isinstance(i, dict) and i.get("title")]
        if shown:
            text += " [" + "; ".join(shown[:5]) + ("; …" if len(shown) > 5 else "") + "]"
        self.turns.append({"you": request.strip()[:200], "mingo": text, "did": did, "asks": asks(answer.get("text") or "")})
        self.note_files(answer)

    def note_files(self, answer: dict) -> None:
        """The files an answer is about: its «Apri il file» buttons and the files it lists."""
        found = []
        for block in answer.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            for b in block.get("buttons") or []:
                if not isinstance(b, dict):
                    continue
                path = (b.get("args") or {}).get("path")
                if path and b.get("action") in ("open_file", "doc_run", "read_file", "correct_file", "convert_file"):
                    found.append(path)
            for item in block.get("items") or []:
                for b in (item.get("buttons") or []) if isinstance(item, dict) else []:
                    path = (b.get("args") or {}).get("path")
                    if path:
                        found.append(path)
        for path in reversed(list(dict.fromkeys(found))):  # the first of the answer ends up the most recent
            if path in self.files:
                self.files.remove(path)
            self.files.insert(0, path)
        del self.files[FILES:]
        if found:
            self.updated = self.file_at = time.time()
        if self.turns:
            self.updated = time.time()

    def latest_file(self) -> str | None:
        self._fresh()
        return next((f for f in self.files if Path(f).exists()), None)

    def file_list(self) -> list[str]:
        self._fresh()
        return [f for f in self.files if Path(f).exists()]

    def empty(self) -> bool:
        self._fresh()
        return not self.turns and not self.files

    def describe(self) -> str:
        """The conversation for the AI, in a few lines of Italian."""
        self._fresh()
        lines = []
        if self.turns:
            lines.append("Conversazione finora (dalla più vecchia):")
            for t in self.turns:
                lines.append(f"- Utente: {t['you']}")
                if t["mingo"]:
                    lines.append(f"  Mingo: {t['mingo']}")
        files = self.file_list()
        if files:
            lines.append("File di cui si è parlato (1 = il più recente):")
            for i, f in enumerate(files, 1):
                p = Path(f)
                lines.append(f"{i}. {p.name} (cartella {p.parent.name})")
        return "\n".join(lines)


# What the rules understand the same with or without the conversation: their reading stands even when a word
# above matches («torna alla canzone di prima», «è sicuro questo sito www…», «il codice è 4512, ricordatelo»,
# «il cestino lascialo stare»: seen on the real PC, the AI with the conversation read them as «cosa ricordi di…»,
# a Google search, 6-25 s each). Not the requests about a thing of the conversation: files, texts, reminders
STANDS_ALONE = {"pc_do", "fix_pc", "howto", "dont_act", "check_url", "open_site", "remember_fact", "remember_place",
                "remember_link", "weather", "time", "date", "countdown", "calc", "convert", "set_city", "greeting",
                "thanks", "how_are_you", "help", "what_i_did", "undo_last", "space", "duplicates", "performance",
                "pc_security", "check_downloads", "live_stop", "live_summary", "doc_live_stop", "reminders_list",
                "privacy", "use_voice", "speak_answers",
                # the agenda keeps the appointment just talked about: «spostalo alle 11», «domani calcetto, segnalo»
                "agenda_add", "agenda_list", "agenda_move", "agenda_cancel", "calendar_connect"}


def stands_alone(text: str, intent) -> bool:
    """The rules' reading of a request that `refers`, good without the conversation. Two words or less
    («spegnilo», «alzalo ancora») are all about what was said before."""
    return intent is not None and (intent.name in STANDS_ALONE and len(text.split()) > 2
                                   or asking.named_first(asking.as_order(text)) is not None)  # «il contratto, aprimelo»


def refers(text: str) -> bool:
    """Does the request lean on the conversation («correggilo», «quello di prima», «anche»)?"""
    return bool(REFERS.search(text))


# A request that goes on from the one before without saying it again: «e domani?», «e a Milano?», «ed in francese?»,
# «ancora», «di più», «più forte», «un altro po'»
FOLLOWS = re.compile(r"^\W*(?:e|ed|ma|invece|allora|anche|pure)\s+\w|"
                     r"^\W*(?:di più|di meno|ancora|un altro|un'altra|un altro po'|un po' di più|un po' di meno)(?!\w)|"
                     r"^\W*(?:più|meno)\s+\w+\W*$", re.I)
# What was understood is put right: «no, intendevo il desktop», «volevo dire la cartella download», «no, la musica»
CORRECTS = re.compile(r"^\W*(?:no\b[\s,!.]*)?(?:intendevo|volevo dire|dicevo)\b|"
                      r"^\W*no[\s,!.]+(?:il|lo|la|i|gli|le|l'|un|una|in|nella|nel|sul|sulla|a|non quell\w*)\b|"
                      # a day or an hour put right: «no, alle 16», «anzi giovedì», «scusa, domani alle 10»
                      r"^\W*(?:no|anzi|cioè|cioe|scusa|scusami)\b[\s,!.]*(?:alle|all'|dalle|per le|verso le|per|"
                      r"domani|dopodomani|oggi|stasera|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|"
                      r"domenica)\b", re.I)


def follows_on(text: str) -> bool:
    """Does the request go on from the one before, so that alone it says too little?"""
    return bool(FOLLOWS.search(text) or REFERS.search(text))


def corrects(text: str) -> bool:
    """Does the request put right what Mingo understood just before («no, intendevo il desktop»)?"""
    return bool(CORRECTS.search(text))


# ---- the answer to what Mingo asks ----
# «Sì», «no»: only an answer that says nothing else («sì ma domani» is a request). On normalized words too
AROUND = r"(?:eh|ah|oh|beh|mah|ma|dai|mingo|grazie|per favore|per piacere|pure|certo|guarda)"
AGREES = re.compile(rf"\W*(?:{AROUND}\W+)*(?:(?:s[iì]|ok(?:ay)?|va bene|vabb[eè]|cert(?:o|amente)|d.accordo|volentieri|perfetto|esatto|"
                    rf"giusto|vai|fai|fallo|procedi|segna(?:l[ao]|mel[ao])?|ricorda(?:mel[ao])?)\b\W*)+(?:{AROUND}\b\W*)*", re.I)
# «toglilo», «facciamo alle 19», «spostala a martedì»: what is done to the thing just done
CHANGE_IT = r"(?:(?:rimett|togl|annull|cancell|elimin|lev|spost|anticip|posticip|rimand|rinvi|mett|segn|ripet|cambi)\w{0,3}l[oaie]\b|facciamo\b|fa(?:i|ll[oa])\b)"
# the order said again is a yes: «Lo sposto a giovedì?» › «spostala», «Spengo il PC adesso?» › «sì, spegni»
_AGAIN = re.compile(rf"\W*(?:(?:{AROUND}|(?P<yes>s[iì])|ok(?:ay)?|va bene)\W+)*(?!lascia|annulla|ferma|aspetta)(?P<verb>\w{{2,}}?)[ai](?P<it>(?:me)?l[oaie])?"
                    rf"(?: (?:tutt[oaie]|il (?:pc|computer)|adesso|subito|pure))*\W*(?:{AROUND}\b\W*)*", re.I)
# «Lo tolgo?», «Svuoto il Cestino?» › «cancellala», «togli tutto», and not «annulla»
TO_REMOVE = re.compile(r"\b(?:tolgo|cancello|elimino|svuoto|butto|levo|disinstallo|da parte)\b", re.I)
REMOVE_IT = re.compile(rf"\W*(?:(?:{AROUND}|s[iì]|ok(?:ay)?|va bene)\W+)*(?:cancella|elimina|togli|leva|butta|svuota|disinstalla)(?:l[oaie]|mel[oaie])?(?: (?:tutt[oaie]|pure|via))*"
                       rf"\W*(?:{AROUND}\b\W*)*", re.I)
REFUSES = re.compile(rf"\W*(?:{AROUND}\W+)*(?:(?:no+|non (?:serve|importa|occorre|farlo|lo fare|ora|adesso|voglio|segnarl[ao]|"
                     rf"ce n.[eè] bisogno|\w+rl[oaie])|meglio di no|niente|annulla|lascia (?:stare|perdere)|lascial[oaie](?: (?:stare|l[iì]|cos[iì]|dov.[eè]))?|aspetta|ferm[oa]|fermati)\b\W*)+"
                     rf"(?:{AROUND}\b\W*)*", re.I)
# «A quando lo sposto?», «In che formato? Per esempio…», «… (le cartelle): dimmi i nomi». Not «per riaccenderlo dimmi
# «accendi il Wi-Fi»»: that is advice
ASKS = re.compile(r"\?(?:\W*$|\s+(?:dimmi|per esempio)\b)|(?:^|[.:;!)]\s+)dimmi\b(?!\s+(?:per esempio\s+)?«)", re.I)
_ORDER = {"prim": 0, "second": 1, "terz": 2, "quart": 3, "quint": 4, "sest": 5, "settim": 6, "ottav": 7, "ultim": -1}
_AND_NOTHING = set("""il lo la i gli le l un uno una quello quella quelli quelle questo questa del dello della dei degli delle di da in al allo
alla con per direi facciamo voglio vorrei scelgo prendi metti opzione numero allora ecco eh ah beh si ok va bene grazie favore piacere mingo piu""".split())


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", normalize(text)))


# «ancora», «un filo di meno», «più piano», «troppo»: after the volume or the brightness
_BIT = r"(?:(?:ancora )?un (?:altro )?)?(?:po'?|poco|pochino|pochettino|filo|filino|tantino|pelo|pelino|pizzico)"
_A_BIT = re.compile(rf"\W*(?:(?:{AROUND}|no|s[iì]|ok|ora|adesso|così|fai|fa|e'?|è)\W+)*(?:(?P<too>troppo)|(?P<same>(?:ancora|di nuovo)(?: {_BIT})?|un altro {_BIT})|"
                    rf"(?:(?:ancora|molto|{_BIT}) )*(?:di )?(?P<sign>più|piu|meno))(?: (?P<how>fort[ei]|alt[oa]|luminos[oa]|chiar[oa]|pian[oi]|bass[oa]|scur[oa]|bui[oa]))?"
                    rf"\W*(?:{AROUND}\b\W*)*", re.I)


def a_bit(text: str, done: str) -> str | None:
    """What «ancora», «un filo di meno», «troppo» ask after volume_up, brightness_down…: the same again, or the other way. None when
    it is not clear («di più», after «abbassa il volume»)."""
    m = re.fullmatch(r"(volume|brightness)_(up|down|set)", done) and _A_BIT.fullmatch(text)
    if not m:
        return None
    what, last = done.split("_")
    way = {"up": 1, "down": -1, "set": 0}[last]
    if m["how"]:
        way = (1 if m["how"][0].lower() in "falc" else -1) * (-1 if m["too"] or (m["sign"] or "").lower() == "meno" else 1)
    elif m["too"]:
        way = -way
    elif m["sign"]:
        way = 0 if way < 0 else -1 if m["sign"].lower() == "meno" else 1
    return f"{what}_{'up' if way > 0 else 'down'}" if way else None


def takes_back(text: str) -> bool:
    """Does the request put another thing in the place of what was just done? «No, chiamala solo Ricette», «volevo dire il dentista»."""
    return bool(re.search(rf"^\W*(?:{AROUND}\W+)*(?:no|anzi|scusa|(?:ho|mi sono) sbagliat[oa])\b|\b(?:volevo dire|intendevo)\b", text, re.I)) \
        and not re.search(r"\b(?:anche|pure|altr[oaie])\b", text, re.I)


def asks(text: str) -> bool:
    """Does an answer of Mingo ask the person for something?"""
    return bool(ASKS.search(text))


def wants_yes(text: str) -> bool:
    """Does an answer with a button ask to press it? «Spengo il PC adesso? Salva prima il lavoro aperto.»: «ok», «va bene» say
    yes to it. Not «Ho trovato 4 doppioni.», nor one that only quotes a question («Ho cercato «chi è?»»)."""
    return "?" in re.sub(r"«[^»]*»", "", text)


def says_again(said: str, question: str) -> bool:
    """The order repeated after what Mingo asked, in the verb of the question or in another one for taking away."""
    if REMOVE_IT.fullmatch(said) or re.match(r"\W*s[iì]\W+(?:\w+\W+)?annulla(?:l[oaie]|mel[oaie])\b", said):  # «sì, annullala»
        return bool(TO_REMOVE.search(question))
    m = _AGAIN.fullmatch(said)
    verb = m and re.sub(r"g([nl])$", r"\1g", m["verb"])  # spegni, togli: spengo, tolgo
    return bool(m and (m["yes"] and m["it"] or re.search(rf"\b{re.escape(verb)}o\b", question, re.I)))


# what only an action of Mingo does, said as done: «Ho cancellato l'appuntamento», «Ok, ho aggiornato: …», «Fatto!», «Ti ricorderò
# alle 18». Not what the AI does in words («ho scritto», «ho tradotto»)
_DONE = (r"(?:aggiornat|segnat|spostat|cancellat|aggiunt|impostat|spent|acces|apert|chius|mandat|inviat|creat|salvat|eliminat|tolt|rimoss|"
         r"attivat|disattivat|annullat|programmat|prenotat|modificat|cambiat|sistemat|riavviat|installat|disinstallat|scaricat|copiat|rinominat|"
         r"regolat|alzat|abbassat|registrat|annotat|svuotat|avviat|fissat|inserit|mess|pianificat|chiamat|ordinat|riordinat|bloccat|sbloccat|"
         r"collegat|scollegat|fermat|stampat|convertit|ripristinat|pulit|allungat|prolungat|ripetut)[oaie]")
_CLAIMS = re.compile(rf"^\W*(?:(?:ok(?:ay)?|va bene|certo|perfetto|d.accordo|sì|ecco)\W+)*fatto\b|\b(?:l.)?ho\s+(?:(?:già|appena|subito|anche|ora|adesso)\s+)*{_DONE}\b|"
                     rf"\bl.ho fatto\b|\b(?:è|sono)\s+(?:stat[oaie]\s+|ora\s+|adesso\s+|già\s+)+(?!chiamat){_DONE}\b|\b(?:ti|te l[oa])\s+(?:ricorder|avviser|avvertir|sveglier)ò\b", re.I)
# a text to write or to tell may say anything
_TEXT = re.compile(r"\b(?:(?:ri)?scriv|dett|traduc|raccont|invent|compon|corregg|riassum|messagg|letter|e?mail|frase|poesi|stori|barzellett|canzon|filastrocc|augur)\w*", re.I)


def claims(answer: str, text: str) -> bool:
    """Does an answer in words say that Mingo did something? Words do nothing: Qwen said «Ho cancellato l'appuntamento» of one still in
    the agenda (2026-12-26: 4 times in 6, after something Mingo had just done). Not in a text asked for, nor to «hai spento…?»."""
    return bool(_CLAIMS.search(answer[:300])) and not _TEXT.search(text) and not re.search(r"\bhai\b", text, re.I)


def noise(text: str) -> bool:
    """Said aloud and not understood: a word cut short («Sea» for «sì»), or written in another alphabet («Але сей»)."""
    words = normalize(text).split()
    return bool(re.search(r"[^\W\d_a-zßæøœđł]", " ".join(words))) or len(words) == 1 and len(words[0].strip(" .,!?")) < 5


def choices(blocks: list) -> list[tuple[str, str, dict]]:
    """What an answer gives to choose from: (name, what is under it, the button that picks it)."""
    out = []
    for block in blocks:
        for row in block.get("items", []) if block.get("type") == "list" else block.get("buttons", []):
            buttons = row.get("buttons", []) if block.get("type") == "list" else [row]
            pick = next((b for b in buttons if not b.get("confirm") and not b.get("drop")), None)
            if pick:
                out.append((row.get("title") or row.get("label", ""), row.get("subtitle", ""), pick))
    return out


def choice(said: str, blocks: list) -> dict | None:
    """«Quale sposto?» › «la seconda», «il dentista», «quella di martedì»: the button of the only one it can be."""
    shown = choices(blocks)
    said_too = _words(" ".join(pick["label"] for name, _, pick in shown if pick["label"] != name))  # «cancella la seconda»
    words = _words(said) - _AND_NOTHING - said_too
    if not shown or not 0 < len(words) < 6:
        return None
    n = next((n for start, n in _ORDER.items() if re.fullmatch(start + "[aoei]", " ".join(words))), None)
    if n is not None:
        return shown[n][2] if n < len(shown) else None
    fits = [pick for name, under, pick in shown if words <= _words(f"{name} {under}")]
    return fits[0] if len(fits) == 1 else None


def read_out(blocks: list) -> str:
    """The choices as they are said, when they are few: «dentista o cena da Paolo?»."""
    shown = [name for name, _, pick in choices(blocks)]
    if not 1 < len(set(shown)) == len(shown) < 5 or {"Sì", "No"} & set(shown):
        return ""
    return f"{', '.join(shown[:-1])} o {shown[-1]}?"


def read_rows(blocks: list) -> str:
    """The first rows of a list as they are said, with their hour: «Domani hai 2 impegni:» alone tells nothing to who listens."""
    rows = next((b["items"] for b in blocks if b.get("type") == "list"), [])
    said = [row["title"][:80] + (f", {hour[0]}" if (hour := re.match(r"[^·]*\balle \d[\d:]*", row.get("subtitle") or "")) else "")
            for row in rows[:4]]
    more = len(rows) - len(said)
    return "; ".join(said + ([f"e altri {more}" if more > 1 else "e un altro"] if more else [])) + "." if rows else ""


if __name__ == "__main__":
    assert follows_on("e domani?") and follows_on("ancora un po'") and follows_on("più forte") and follows_on("anche excel")
    assert not follows_on("che ore sono") and not follows_on("alza il volume") and not follows_on("elenca i file")
    assert corrects("no, intendevo il desktop") and corrects("volevo dire la cartella download")
    assert not corrects("no grazie") and not corrects("notizie di oggi")
    assert corrects("no, alle 16") and corrects("anzi giovedì") and not corrects("anzi cancellalo")

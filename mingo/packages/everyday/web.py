"""Answers from the internet: the sentences of a search that fit the question, read by the AI for a short answer.
Used by do_web_search and the tool web_answer, not by the rules (heard.py does not read it)."""
import re
from urllib.parse import urlparse

from mingo.core.memory import normalize

# what the AI reads of the results: on the PC of 2026-12-24 it read ~55 word-pieces a second, so 90 words (~5 s) and
# not the whole page of results (~650 pieces, 13 s)
WORDS = 90
SYSTEM = ("Oggi è {today}. Rispondi alla domanda in italiano con una sola frase breve e semplice, usando solo i "
          "risultati di internet qui sotto. Se non bastano, dillo. Se chiede quando succede una cosa, di' la prossima volta "
          "dopo oggi. Non inventare numeri, date, orari o prezzi. /no_think")
# the words of a question that say nothing about what is looked for («dell'» of «dell'INPS» found every «della»)
STOP = set("""chi cosa cos che quale quali qual quando dove come quanto quanta quanti quante perche ha hanno ho e sono era
il lo la i gli le un uno una di del della dei delle degli dello dell a al alla ai alle all da dal dalla dall in nel nella nei
nell con su sul sulla sull per tra fra mi ti ci si sai dire dimmi puoi mingo non piu anche ma o se quel quell cerca
cercami internet google online""".split())


# what says a lot about the person and nothing to a search: «quanto costa il cardiologo per mia mamma Teresa Bianchi?»
_KIN = (r"\b((?i:(?:mi[oa]|miei|mie|nostr[oaie])\s+(?:mamma|madre|papà|padre|babbo|genitori|figli[oae]?|marito|moglie|nonn[oaie]|zi[oaie]?|fratell[oi]|"
        r"sorell[ae]|nipot[ei]|cugin[oaie]|amic[oai]|amiche|vicin[oaie]|suocer[oaie]|cognat[oaie]|compagn[oaie]|fidanzat[oa]|bimb[oaie]|bambin[oaie]|"
        r"ragazz[oaie]|colleg(?:a|hi|he))))(?:,?\s+(?i:(?:che )?si chiama))?((?:\s+(?i:di)\s+[A-ZÀ-Ý][\wà-ù]+)?)")  # «mio cugino di Napoli Ciro Esposito»
_NO_NAME = r"(?!(?:[A-Z]{2,}|Down|Alzheimer|Parkinson|Asperger|Erasmus|Under|Over|Testimon[ei]|Covid)\b)"  # «mio figlio Down»
_ME = re.compile(r"(?:(?:(?:^|(?<=[,.;:!?] )|(?<=\bciao )|(?<=giorno )|(?<=sera )|(?<=\be ))(?:io )?|\bio )(sono)|\bmi chiamo|\bil mio nome è)"  # not «chi sono»
                 r"((?:\s+(?-i:[A-ZÀ-Ý])[\wà-ù'’]+){1,3})\s*(?:,|e(?= ))?\s*", re.I)
_CODES = re.compile(r"(?:\s*(?:è|:|numero|n\.))?\s*(?:\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b|\bIT\d{2}\s?[A-Z](?:\s?\d){10}(?:\s?[A-Z0-9]){12}\b|"
                    r"\S+@\S+\.\w+|(?<![\d.,])\d(?:[ \-]?\d){12,}\b)", re.I)
_MY_NUMBER = re.compile(r"(\b(?:mi[oa]|nostr[oa])\b[^?!,;\d]{0,40}?)(?:\s+è)?\s*\+?\d(?:[ .\-/]?\d){8,}\b", re.I)  # not «di chi è il numero 045…?»
# «abito in via Garibaldi 12, che scuole ci sono vicino?»: the street is in the question, the door is nobody's business
_MY_DOOR = re.compile(r"(\b(?:abit\w+|viv(?:o|iamo)|cas[ae] (?:mia|nostra)|(?:mia|nostra) casa)\b[^?!;\d]{0,20}?\b(?:via|viale|piazza|piazzale|corso|vicolo|"
                      r"largo|strada|borgo)\s(?:(?!\s(?:da|per|con|a|in)\s)[^?!,;\d]){2,40}?),?\s+(?:n[.°]?\s*|numero\s+|al\s+)?\d+(?:\s?/\s?[a-z]|[a-z])?(?!\w)", re.I)
# «la targa della mia macchina è AB123CD», «la password è Gatto1234, è sicura?», «sono nato il 3 marzo 1950»: the year is asked for
_MY_CAR = re.compile(r"(\b(?:mi[oa]|nostr[oa])\b[^?!;]{0,40}?)(?:\s+è)?\s*\b[A-Z]{2}\s?\d{3}\s?[A-Z]{2}\b", re.I)
_SECRET = re.compile(r"(\b(?:password|pin|parola d['’]ordine|codice segreto)\b(?:\s+(?!è\b)[\wà-ù'’]+){0,4}?)(?:\s+è|\s*:)\s+(?=\S*\d|\S+\s+(?:è|va|può)\b)\S+", re.I)
_BORN = re.compile(r"(\bnat[oa]\s+)(?:il\s+|l['’]\s*)\d{1,2}\s+\w+\s+(?:del\s+)?(?=\d{4}\b)(\d{4})(?:,?\s+a\s+[A-ZÀ-Ý][\wà-ù]+)?")


def outgoing(question: str) -> str:
    """The question as it leaves the PC: without the names of the person and of who is dear to them, their codes, address, door,
    telephone number, plate, passwords and day of birth."""
    from .aloud import NAMES

    known = rf"(?i:{'|'.join(sorted(NAMES))})\b"
    name = rf"(?:{_NO_NAME}[A-ZÀ-Ý][\wà-ù'’]*|{known}(?:\s+[\wà-ù'’]+(?=\s+(?:ha|è|non|può|deve|abita|vive|sta)\b))?)"  # «mia madre teresa bianchi ha 80 anni»
    q = _ME.sub(lambda m: m[0] if m[1] and m[2].split()[0].lower() not in NAMES else "", question)
    q = _MY_DOOR.sub(r"\1", _MY_NUMBER.sub(r"\1", _MY_CAR.sub(r"\1", _CODES.sub("", q))))
    q = _BORN.sub(r"\1nel \2", _SECRET.sub(r"\1", q))
    q = re.sub(rf"{_KIN}(?:,?\s+[(]?(?:e\s+)?{name})+[)]?", r"\1\2", q)
    q = re.sub(rf"(?={known}){name}(?:\s+{name})*,\s+(?={_KIN})", "", q)  # «Marco Rossi, mio figlio, può votare?»
    if not re.match(r"\W*(?:mingo\W+)?(?:chi|quand\w*|dove|di che|quanti anni)\s*['’]?\s*(?:è|era|sono|fu|ha|aveva|nacque|morì|visse)\b", q, re.I):  # «chi era la signora Maria Curie?»
        q = re.sub(rf"\b((?i:signor[ae]?|sig\.(?:ra|na)?))\s+(?={known}){name}(?:\s+{name})*", r"\1", q)  # not «La signora Dalloway»
    return " ".join(q.split()).strip(" ,") or question


def host(url: str) -> str:
    return re.sub(r"^www\.", "", urlparse(url).netloc)


# the question asks for a number, a date, a time: the sentences that have one are likelier to be the answer. «quando
# inizia l'ora legale?» got the sentences that only said the question again («le date in cui inizia l'ora legale…»),
# and the AI answered from memory, wrongly (2026-12-24)
ASKS_NUMBER = re.compile(r"\b(?:quando|quanto|quanta|quanti|quante|ora|orari\w*|numero|anni|anno|costa|costo|prezzo|"
                         r"giorno|data|dista|dura|alto|alta|abitanti|scade)\b")
NUMBER = re.compile(r"\d|\b(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|"
                    r"dicembre|lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica)\b")


def best(question: str, results: list[dict], words: int = WORDS) -> list[tuple[int, str]]:
    """From each of the first results the sentence that fits the question best (the most words of it; one with a
    number when it asks for one; never a question), `words` words in all at most, best first, then in the order of the
    results: [(number of the result, sentence)]. One a page: the pages say the answer with other words."""
    asked = normalize(question)
    wanted = {w for w in re.findall(r"\w+", asked) if w not in STOP and len(w) > 1}
    # «chiudono» finds «chiude», «postali» finds «postale»: the start of a word, not the whole
    stems = {w if len(w) <= 4 else w[:-2] if len(w) > 6 else w[:-1] for w in wanted}
    number = bool(ASKS_NUMBER.search(asked))
    scored = []
    for rank, result in enumerate(results[:8]):
        here = []
        for sentence in re.split(r"(?<=[.!?…])\s+|\s+·\s+|\s+\.\.\.\s+", result["text"]):
            plain = normalize(sentence)
            seen = re.findall(r"\w+", plain)
            hits = sum(any(w.startswith(stem) for w in seen) for stem in stems)
            if hits and len(seen) > 3 and not sentence.rstrip().endswith("?"):
                # a date said whole («domenica 29 marzo 2026») beats a page that only has years («dal 1996 al 2050»)
                numbers = min(len(NUMBER.findall(plain)), 2) if number else 0
                here.append((hits + numbers - rank * 0.15, rank, " ".join(sentence.split()[:40])))
        if here:
            scored.append(max(here))
    picked, used = [], 0
    for _, rank, sentence in sorted(scored, key=lambda s: -s[0]):
        size = len(sentence.split())
        if used + size > words:
            continue  # a shorter one of another page may still fit
        picked.append((rank, sentence))
        used += size
    return sorted(picked, key=lambda p: p[0])


def trusted(answer: str, read: str) -> bool:
    """Every number of two digits or more in the AI's answer (a phone number, a price, a day, a year) is in what it
    read, rounded is fine («circa 962.000» for 962.003). With pages that did not say it the AI gave the bollo auto
    as due «il 24 dicembre 2026», today (2026-12-24): a number made up is worse than no answer."""
    digits = lambda text: re.sub(r"(?<=\d)[\s.,'](?=\d)", "", text)
    have = digits(read)
    return all(len(n.rstrip("0")) < 2 or n.rstrip("0") in have for n in re.findall(r"\d{2,}", digits(answer)))


# the AI says that the pages do not say it
UNSURE = re.compile(r"\b(?:purtroppo|(?:nessun )?risultati|(?:le )?(?:fonti|informazioni)|non (?:lo )?(?:so|posso|ho|basta\w*|forni\w+|indic\w+|specific\w+|"
                    r"riport\w+|menzion\w+|contengono|è (?:possibile|chiaro|specificat\w|indicat\w|disponibil\w|riportat\w|menzionat\w)|"
                    r"(?:ci )?sono (?:\w+ )?(?:informazion|dat|risultat|sufficient)\w*|viene \w+|vengono \w+))\b", re.I)


def prompt(question: str, picked: list[tuple[int, str]], results: list[dict]) -> str:
    lines = "\n".join(f"[{host(results[rank]['url'])}] {sentence}" for rank, sentence in picked)
    return f"Risultati di internet:\n{lines}\n\nDomanda: {question}"


if __name__ == "__main__":  # python -m mingo.packages.everyday.web: a quick self-check, no internet
    found = [{"title": "Poste", "url": "https://www.poste.it/uffici", "text": "Gli uffici postali il sabato chiudono alle "
              "12:35. Il resto della settimana alle 19:05."},
             {"title": "Altro", "url": "https://example.com", "text": "Una pagina che parla di tutt'altro e di niente."}]
    got = best("a che ora chiudono gli uffici postali il sabato?", found)
    assert got and got[0] == (0, "Gli uffici postali il sabato chiudono alle 12:35."), got
    assert all(rank == 0 for rank, _ in got) and host(found[0]["url"]) == "poste.it"
    assert trusted("Chiama l'803 164, costa 116,20 euro.", "il numero 803164 ... costa 116.20 euro")
    assert not trusted("Il numero è 800 434 320.", "il numero verde è 803 164") and trusted("Circa 962.000", "962.003 unità")
    assert not trusted("Scade il 24 dicembre 2026.", "il bollo auto 2026: scadenze") and trusted("Dura 9 ore.", "dura 9 h 21")
    print("ok")

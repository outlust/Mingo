"""What the voice recogniser writes, put back as it was meant: before Mingo decides what is asked.

Speaking adds what typing does not: fillers («ehm», «cioè», «praticamente»), words said twice («il il»), English and
technical words written as they sound («uai fai», «maus», «daunload»), letters spelled one by one («u s b»),
apostrophes lost («l audio»), numbers in letters («tra dieci minuti»). Only the words Mingo reads change:
the chat shows what was said.
"""
import re

# always noise when spoken
_PURE = r"(?:e+h+m*|u+h+m*|m{2,}|h+m+|boh|beh|mah)"
# words that are noise when they open the request or are set apart by a pause (a comma, «...»)
_DISCOURSE = r"(?:cioè|cioe|tipo|allora|praticamente|niente|ecco|insomma|dunque|diciamo|vabbè|vabbe|ok|okay|dai)"
# these only with a pause after them: «ascolta, …» (but «ascolta la lezione»), «sì, …» (but «si è bloccato»)
_PAUSED_ONLY = r"(?:ascolta|sì|si|no|guarda|aspetta|comunque)"
# noise anywhere: they are never the thing asked
_ANYWHERE = r"(?:cioè|cioe|praticamente|insomma|diciamo|dunque|ecco|allora)"

_NIENTE_THING_RE = re.compile(r"^\W*(?:(?:niente|zero|nessun\w*)[,.\s]+)+(?:l'|(?:il|lo|la|l|i|gli|le)\s+)?([a-zà-ù-]+)", re.I)


def _niente_thing(s: str) -> bool:
    for pattern, word in _SOUNDS_RE:  # «niente uai fai», «niente spotifi»: the word as it was meant
        s = pattern.sub(word, s)
    s = _LETTERS_RE.sub(lambda m: m.group(1).replace(" ", ""), s)
    m = _NIENTE_THING_RE.match(s)
    if not m or re.search(r"\b(?:on|off|si|sì|acceso|accesa|spento|spenta|su|giu|giù|alto|alta|basso|bassa)\W*$", s, re.I):
        return False  # «niente, wifi on»: a pause before a command
    from mingo.understanding import problems

    word = re.sub(r"[^a-z]", "", m.group(1).lower().replace("à", "a"))
    return any(noun.split()[0] == word for noun in problems._SIMPLE_BY_NOUN)


_OPENING_NOT_NIENTE_RE = re.compile(
    rf"^(?:\W*(?:{_DISCOURSE.replace('|niente', '')}\b(?:\s*[,.…!]+|\s+)|{_PAUSED_ONLY}\s*(?:[,.…!]+\s*)))+", re.I)
_PURE_RE = re.compile(rf"(?<![\w'’]){_PURE}(?![\w'’])\s*(?:[,.…]+)?\s*", re.I)
_ANYWHERE_RE = re.compile(rf"(?<![\w'’]){_ANYWHERE}(?![\w'’])\s*(?:[,.…]+)?\s*", re.I)
_OPENING_RE = re.compile(rf"^(?:\W*(?:{_DISCOURSE}\b(?:\s*[,.…!]+|\s+)|{_PAUSED_ONLY}\s*(?:[,.…!]+\s*)))+", re.I)
# «apri tipo chrome»: «tipo» as a filler (but «che tipo di file», «un tipo», «di tipo txt»)
_TIPO_RE = re.compile(r"(?<!\bdi )(?<!\bche )(?<!\bun )(?<!\bil )(?<!\blo )(?<!\bdel )(?<!\bnel )(?<!\bquale )(?<!\bquel )"
                      r"(?<!\bstesso )(?<!\bogni )(?<!\bformato )(?<=\s)tipo\s+(?!di\b)", re.I)
_PAUSED_RE = re.compile(rf"(?<=\s)(?:{_DISCOURSE}|{_PAUSED_ONLY})\s*(?:,|\.{{2,}}|…)\s*", re.I)

# English and technical words as an Italian recogniser writes them
_SOUNDS = [
    (r"u[ae]i[ -]?fai|wai[ -]?fai|wi[ -]fi|wifai|uifi|wi-?fy", "wifi"),
    (r"blu[e]?[ -]?t[uo]{1,2}t[h]?|blutooth|bluethoot|bluetoot", "bluetooth"),
    (r"(?:ue|we)b[ -]cam|uebcam", "webcam"),
    (r"you[ -]tube|iu[ -]?tub[e]?|youtub", "youtube"),
    (r"t[i]{1,2}ms", "teams"),
    (r"zum", "zoom"),
    (r"google[ -]chrome|google[ -]crom[e]?", "chrome"),  # «google chrome non va» is the program, not internet
    (r"crom[e]?", "chrome"),
    (r"spotif(?:ai|i)", "spotify"),
    (r"e(?:x|xc|c|cc|cs|ks|s|ss)[ei]l+|ex[ -]cel", "excel"),
    (r"uord", "word"),
    (r"(?:u|w|uh|wh)[aou]+(?:z|zz|ts|tz)[ -]?[au]p+", "whatsapp"),
    (r"f(?:e[iy]?|a)[sc]e?[ -]?b(?:u|oo)[ck]", "facebook"),
    (r"p(?:au|ao|o|ou|ow)[uw]?er[ -]point", "powerpoint"),
    (r"(?:aut|out)[ -]?lu+[ck]|out[ -]look", "outlook"),
    (r"g[ -]mail|gimeil|jmail", "gmail"),
    (r"ruter|rauter|rooter", "router"),
    (r"ma[u]s[e]?", "mouse"),
    (r"t[ae]c[h]?[ -]?pad|touch[ -]pad", "touchpad"),
    (r"air[ -]pods|erpods?|airpod", "airpods"),
    (r"scr(?:ee|i|e)n*[ -]?(?:sh|sci|sc|s)h?[oe]t+[oei]?", "screenshot"),
    (r"daun[ -]?load[s]?|down[ -]load[s]?|downlod[s]?", "download"),
    (r"desk[ -]top|destop|desctop|dextop", "desktop"),
    (r"acca di emme i", "hdmi"),
    (r"pi di effe|pfd|dpf|pdff", "pdf"),
    (r"fami", "fammi"),
    (r"dimi", "dimmi"),
    (r"dami", "dammi"),
    # «trova il mio CV» said «ci vi»: heard «civi», «C.V.»; «ci vi» only where a CV is meant (not «ci vi siete»)
    (r"c[iì]v[iì]|c[iì]-v[iì]|c\.\s?v\.?|ci vi(?=\s*(?:$|[.,;?!]|(?:di|del|della|dello|in|che|e|per|aggiornat\w*|"
     r"nuov\w*|vecchi\w*)\b))", "cv"),
    (r"iu es bi|u es bi", "usb"),
    (r"on[ -]line", "online"),
    (r"off[ -]line", "offline"),
    (r"hot[ -]spot", "hotspot"),
    (r"edset|head[ -]set", "headset"),
    (r"uindo[u]?s|windos|uindows", "windows"),
    (r"apdeit|ap[ -]date", "update"),
    (r"imeil|i[ -]mail|e-mail", "email"),
    (r"pass[ -]word|pasword|passwor", "password"),
    (r"minco|mingò|minko|mink[o]|mimbo|mingbo|minbo|mingho", "mingo"),
    # heard by Whisper on the voice test (packaging/voice_accuracy.py)
    (r"catella|catela|cattella|cartela|catelle", "cartella"),
    (r"connettemi", "connettermi"),
    (r"risponte|risponta", "risponde"),
    (r"schermosi", "schermo si"),
    (r"msb", "usb"),
    (r"doccato", "bloccato"),
    (r"(?:cerita|certa)(?= su internet)", "cerca"),
]
# (?:…): the edges hold for every way of hearing it, not only the first and the last («windosw» is not «windows»+w)
_SOUNDS_RE = [(re.compile(rf"(?<![\w'’])(?:{a})(?![\w'’])", re.I), b) for a, b in _SOUNDS]
# «bingo», «mango»: Mingo misheard, only where you call it (at the start, or before a comma)
# «grazie mille bingo», «buongiorno mango»: Mingo misheard at the end of a greeting or a thanks
_NAME_END_RE = re.compile(r"(\b(?:grazie(?:\s+mille|\s+tante)?|ciao|buongiorno|buonasera|salve|ok|perfetto|bravo|brava)[,\s]+)"
                          r"(?:bingo|mango|mino|ringo|lingo|minio|minco|mimbo)(?=\W*$)", re.I)
# «apri la niente cartella»: «niente» said as a pause, between an article and its word (but «non sento niente»)
_NIENTE_RE = re.compile(r"\b(il|lo|la|le|gli|un|una|su|del|della|dei|nel|nella|sul|sulla|al|alla) niente\s+(?!da\b|di\b)", re.I)
# «vuota niente il cestino», «riaccendi il tipo wifi»: a pause word inside a command, between the verb (or the
# article) and Mingo's word. Only there: «non trovo niente nel desktop», «che tipo di file» stay as they are.
_PAUSE_IN_COMMAND_RE = re.compile(r"(\bnon\s+)?\b(\w+)\s+(?:(?:niente|tipo)\s+)+(?=((?:il|lo|la|l'|i|gli|le|in|un|una)\s+)?([\w'-]+))",
                                  re.I)


# «non niente alzare», «come niente aggiungo», «in che tipo modo»: after these words a «niente»/«tipo» is a pause
# («non» must never be lost: «non alzare il volume» is not «alza il volume»)
_PAUSE_AFTER_RE = re.compile(r"\b(non|come|che|e)\s+(?:(?:niente|tipo)\s+)+(?!di\b|da\b|più\b|piu\b)", re.I)


# «come trovo la password niente del wifi», «cerca niente su internet», «mingo niente mi trovi»: a «niente» in the middle
# with no «non» before it is a pause. It stays where it means nothing: «non sento niente», «non c'è niente di»,
# «per niente», «fa niente», «sento niente», «niente di nuovo».
_NIENTE_MID_RE = re.compile(r"(?<=[\w'’])(\s+)niente(?:\s*,)?\s+(?=([\w'’]+))", re.I)
_NIENTE_NEGATION_RE = re.compile(r"(?<![\w'’])(?:non|né|mica|nessun\w*|senza|nulla)(?![\w'’])", re.I)
_NIENTE_TAKERS = {"se", "quando", "perché", "perche", "ma", "ora", "adesso", "per", "quasi", "fa", "o", "con", "e", "di", "da", "nel", "proprio", "più", "piu",
                  "va", "vanno", "funziona", "funzionano", "sento", "sente", "senti", "vedo", "vede", "vedi", "succede",
                  "c'è", "ce", "esce", "escono", "parte", "capisco", "trovo", "trova", "serve", "servono", "importa",
                  "è", "dice", "fatto", "fai", "faccio", "carica", "stampa", "scrive", "legge", "suona", "arriva",
                  "arrivano", "compare", "appare", "apre", "chiude", "ho", "hai", "ha", "abbiamo", "tutto", "quasi"}
_NIENTE_BEFORE_THING = {"favore", "piacere", "qualche", "il", "lo", "la", "i", "gli", "le", "un", "una", "uno"}
_NIENTE_NOT_PAUSE = {"di", "da", "altro", "più", "piu", "male", "paura", "affatto", "meno", "nulla", "niente"}


def _niente_mid(m: re.Match) -> str:
    before = m.string[:m.start()]
    prev = (re.findall(r"[\w'’]+", before) or [""])[-1].lower()
    after = m.group(2).lower()
    if prev in ("per", "da", "di", "a") and after in _NIENTE_BEFORE_THING and not _NIENTE_NEGATION_RE.search(before):
        return m.group(1)  # «per niente favore», «c'è da niente qualche parte»: «niente» cannot go there
    if (_NIENTE_NEGATION_RE.search(before) or prev in _NIENTE_TAKERS or after in _NIENTE_NOT_PAUSE):
        return m.group(0)
    return m.group(1)


_SHORT_VERBS = {"apri", "fai", "dai", "alza", "togli", "crea", "vai", "usa", "dimmi", "leggi", "metti", "trova", "cerca"}


def _pause_in_command(m: re.Match) -> str:
    negated, before, article_after, after = m.group(1), m.group(2).lower(), m.group(3), m.group(4).lower().strip("'")
    if negated or after in ("di", "da"):
        return m.group(0)  # «non fai niente il sabato», «niente di nuovo»
    article = before in ("il", "lo", "la", "i", "gli", "le", "un", "una")
    imperative = before.endswith(("a", "i")) and (before in _vocab() or before in _SHORT_VERBS)
    mingos = (after in _vocab() or after in _TECH or after in _ACRONYMS or after in _SHORT_NOUNS
              or after in ("mio", "mia", "miei", "mie", "tuo", "tua", "suo", "sua"))  # «dimmi il tipo mio ip»
    if (imperative and article_after) or ((article or imperative) and mingos):
        return (m.group(1) or "") + m.group(2) + " "
    return m.group(0)


_NAME_RE = re.compile(r"^(\W*(?:ehi |ok |ciao |hey )?(?:mingo,? )?)(?:bingo|mango|mino|ringo|lingo|minio)\b", re.I)
# letters said one by one: «u s b», «p d f», «h d m i»
_LETTERS_RE = re.compile(r"(?<![\w'’])((?:[a-z] ){1,4}[a-z])(?![\w'’])", re.I)
_SHORT_NOUNS = {"file", "foto", "app", "mail", "sito", "link", "tv", "pc", "wifi", "audio", "rete", "disco", "mouse",
                "nome", "ora", "data"}
# «gli aggiornamenti di tipo windows»: «tipo» is a pause before Mingo's words, but not before a kind of file
# («un file di tipo txt», «del tipo word»)
_KINDS = {"txt", "pdf", "word", "excel", "testo", "immagine", "immagini", "foto", "file", "documento", "documenti",
          "csv", "json", "xml", "png", "jpg", "jpeg", "docx", "xlsx", "pptx", "powerpoint", "video", "audio", "musica",
          "markdown", "md", "odt", "zip", "nota", "foglio", "presentazione", "tabella", "lettera"}
_OF_TIPO_RE = re.compile(r"(?<![\w'’])(di|del)\s+tipo\s+(?=([\w'’]+))", re.I)


def _of_tipo(m: re.Match) -> str:
    after = m.group(2).lower()
    if after in _KINDS or after in ("di", "da") or not (after in _vocab() or after in _TECH):
        return m.group(0)
    return m.group(1) + " "
_ACRONYMS = {"usb", "pdf", "cv", "hdmi", "sd", "pc", "ip", "dns", "cd", "dvd", "tv", "wc", "vpn", "sms", "pin", "ssd", "ram", "cpu"}
# «l audio», «c è», «dov è»: the apostrophe lost
_APOSTROPHE_RE = re.compile(r"(?<![\w'’])(l|dell|nell|all|sull|dall|quest|quell|dov|cos|c|un)\s+(?=[aeiouàèéìòùh])", re.I)
# «non ce connessione» (but «non ce la faccio»)
_NON_CE_RE = re.compile(r"(?<![\w'’])non\s+ce\s+(?!(?:la|lo|li|le|ne|l)\b)", re.I)
_C_E_RE = re.compile(r"(?<![\w'’])c\s+(?=è\b)", re.I)
_CE_RE = re.compile(r"(?<![\w'’])ce\s+(?=(?:da|un|una|uno|il|qualche|qualcosa|niente|nessun\w*|ancora|sempre|scritto)\b)", re.I)
# «il wifi e spento»: the «è» written without its accent
_E_IS_RE = re.compile(r"(?<=\w )e (?=(?:tutto |troppo |molto |sempre |di nuovo |ancora )?(?:spent|acces|lent|bloccat|rott|"
                      r"sparit|mut[oa]\b|girat|capovolt|sottosopra|ner[oa]\b|scur|offline|online|impallat|congelat|ferm[oa]\b|"
                      r"pien|sgranat|sfocat|enorm|piccol|stort|disattivat|attiv|collegat|scollegat|instabil|debol|"
                      r"al contrario|in carica|lentissim|bassissim|bloccat))", re.I)
# the same word (or two) said twice: «il il», «non mi non mi»
_TWICE_RE = re.compile(r"(?<![\w'’])(((?:\w+['’])?\w+['’]?)(?:\s+(?:\w+['’])?\w+['’]?)?)\s+\1(?![\w'’])", re.I)
# the apostrophe one letter too late: «la'pp», «lo'ra» → «l'app», «l'ora»
_LATE_APOSTROPHE_RE = re.compile(r"(?<![\w'’])(l)([aeiou])['’](?=\w)", re.I)
# a preposition heard apart from its article: «nel la cartella», «nel i documenti», «sul il desktop»
_SPLIT_PREP = {("nel", "la"): "nella", ("nel", "le"): "nelle", ("nel", "i"): "nei", ("nel", "gli"): "negli",
               ("nel", "il"): "nel", ("nel", "lo"): "nello", ("sul", "la"): "sulla", ("sul", "il"): "sul",
               ("sul", "le"): "sulle", ("del", "la"): "della", ("del", "il"): "del", ("del", "le"): "delle",
               ("al", "la"): "alla", ("al", "il"): "al", ("dal", "la"): "dalla", ("dal", "il"): "dal"}
_SPLIT_PREP_RE = re.compile(r"(?<![\w'’])(nel|sul|del|al|dal)\s+(la|le|i|gli|il|lo)(?![\w'’])", re.I)
# an order cut in two: «a pri la calcolatrice», «ri avvia il pc», «ab bassa il volume»
_SPLIT_ORDER_RE = re.compile(r"^(\W*(?:mingo\W+|per favore\W+|puoi\W+)?)([a-z]{1,6}) ([a-z]{2,8})(?![\w'’])", re.I)


def _split_order(m: re.Match) -> str:
    from mingo.understanding.asking import VERBS

    whole = (m.group(2) + m.group(3)).lower()
    if whole not in VERBS.values() or _known(m.group(2).lower()) and _known(m.group(3).lower()):
        return m.group(0)  # two true words: «ri» or «pri» is not one
    return m.group(1) + whole
_TWICE_OK = {"ciao", "no", "sì", "piano", "pian", "via", "bene", "molto", "poco", "subito", "presto", "ah", "oh"}


def _no_twice(m: re.Match) -> str:
    return m.group(0) if m.group(2).lower() in _TWICE_OK or m.group(2).isdigit() and len(m.group(2)) == 1 else m.group(1)


def fix(text: str) -> str:
    """The request without what speaking added (fillers, repeats, words heard wrong, lost apostrophes).
    Repeated until nothing changes: one cleaning uncovers the next («niente bingo mostrami»: without «niente» the
    name is first, «blocca il tipo tipo pc»: without the repeat «tipo» is a pause)."""
    s = text
    for _ in range(4):
        cleaned = _fix_once(s)
        if cleaned == s:
            break
        s = cleaned
    return s or text


# «dimmi un po' quanto fa 18 per 12», «senti un po', che ore sono?»: said to begin. Not «senti un po' di musica»
_A_BIT_RE = re.compile(r"\b(dimmi|senti|guarda|vedi|vediamo|ascolta|spiegami) un po['’]?(?![\w'’])(?!\s+(?:di|d['’]|più|piu|meno|meglio|troppo)\b)", re.I)


def _fix_once(text: str) -> str:
    if not text:
        return text
    s = text
    s = _PURE_RE.sub(" ", s)
    s = _OPENING_NOT_NIENTE_RE.sub("", s.strip())  # «niente» waits: «niente audio» is the problem itself
    s = _ANYWHERE_RE.sub(" ", s)
    s = _PAUSED_RE.sub(" ", s)
    s = _TIPO_RE.sub(" ", s)
    s = re.sub(r"^\W*\.\.\.\s*|\s*\.\.\.\s*", " ", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = _NAME_RE.sub(lambda m: m.group(1) + "mingo", s)
    s = _NAME_END_RE.sub(lambda m: m.group(1) + "mingo", s)
    s = _NIENTE_RE.sub(lambda m: f"{m.group(1)} ", s)
    for pattern, word in _SOUNDS_RE:
        s = pattern.sub(word, s)
    s = _PAUSE_IN_COMMAND_RE.sub(_pause_in_command, s)
    s = _PAUSE_AFTER_RE.sub(r"\1 ", s)
    s = _A_BIT_RE.sub(r"\1", s)
    s = _OF_TIPO_RE.sub(_of_tipo, s)
    s = _LETTERS_RE.sub(lambda m: m.group(1).replace(" ", "") if m.group(1).replace(" ", "").lower() in _ACRONYMS
                        else m.group(1), s)
    s = _C_E_RE.sub("c'", s)
    s = _CE_RE.sub("c'è ", s)
    s = _NON_CE_RE.sub("non c'è ", s)
    s = _SWAPPED_RE.sub(_unswap, s)
    s = _E_IS_RE.sub("è ", s)
    s = _LATE_APOSTROPHE_RE.sub(lambda m: m.group(1) + "'" + m.group(2), s)
    s = _SPLIT_PREP_RE.sub(lambda m: _SPLIT_PREP.get((m.group(1).lower(), m.group(2).lower()), m.group(0)), s)
    s = _SPLIT_ORDER_RE.sub(_split_order, s)
    s = _APOSTROPHE_RE.sub(lambda m: m.group(0) if m.group(1).lower() == "un" else m.group(1) + "'", s)
    s = re.sub(r"un'(?=[aeiou])", "un'", s)
    for _ in range(2):
        s = _TWICE_RE.sub(_no_twice, s)
    s = re.sub(r"\b(più|piu)\s+(piano|forte)\s+\2\b", r"\1 \2", s, flags=re.I)
    s = re.sub(r"\s+([,.?!])", r"\1", s)
    s = re.sub(r"^[\s,.;:…]+", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = _NIENTE_MID_RE.sub(_niente_mid, s)
    if re.match(r"(?:niente|zero)\b", s, re.I) and not _niente_thing(s):  # «niente, apri chrome»: a pause
        s = re.sub(r"^(?:(?:niente|zero)[\s,.…!]*)+", "", s, flags=re.I)
        s = _OPENING_RE.sub("", s)
    return s or text


_UNITS = {"zero": 0, "uno": 1, "un": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
          "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13, "quattordici": 14, "quindici": 15,
          "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19}
_TENS = {"venti": 20, "trenta": 30, "quaranta": 40, "cinquanta": 50, "sessanta": 60, "settanta": 70, "ottanta": 80,
         "novanta": 90}


def _number(word: str) -> int | None:
    w = word.lower().replace("tré", "tre")
    if w in _UNITS:
        return _UNITS[w]
    total = 0
    if w.startswith("mille"):
        total, w = 1000, w[5:]
    elif "mila" in w:
        head, w = w.split("mila", 1)
        n = _number(head)
        if n is None:
            return None
        total, w = n * 1000, w
    if w.startswith("cento") or "cento" in w:
        head, _, w = w.partition("cento")
        n = _UNITS.get(head, 1 if head == "" else None)
        if n is None:
            return None
        total += n * 100
    if not w:
        return total or None
    for t, v in _TENS.items():
        for stem in (t, t[:-1]):  # «ventuno», «trentotto»: the last vowel goes before uno/otto
            if w.startswith(stem):
                rest = w[len(stem):]
                if rest == "" and stem == t:
                    return total + v
                if rest in _UNITS and _UNITS[rest] < 10 and rest not in ("un", "una", "zero"):
                    return total + v + _UNITS[rest]
    return total + _UNITS[w] if w in _UNITS and total else None


# letters swapped while typing the words around a request: «per faovre», «graize», «subtio»
_SWAP_WORDS = ("favore", "grazie", "subito", "mingo", "scusa", "aiutami", "help")
_SWAPPED_RE = re.compile(r"(?<![\w'’])([a-z]{5,7})(?![\w'’])", re.I)


def _unswap(m: re.Match) -> str:
    w = m.group(1)
    for good in _SWAP_WORDS:
        if w.lower() != good and len(w) == len(good) and w[0].lower() == good[0] and sorted(w.lower()) == sorted(good):
            return good
    return w


# the words of Mingo's commands that are not in the Italian dictionary
_TECH = {"windows", "wifi", "bluetooth", "download", "desktop", "chrome", "spotify", "webcam", "touchpad", "mouse",
         "router", "screenshot", "youtube", "teams", "zoom", "excel", "word", "update", "online", "offline", "hotspot",
         "airpods", "headset", "please", "fahrenheit", "celsius", "trackpad", "antivirus", "firewall", "email", "password", "hdmi"}
# after an apostrophe too: «l'aggionramento»
_WORD_RE = re.compile(r"(?<![\w])([a-zàèéìòù]{5,})(?![\w'’])", re.I)
# real words that are, one swap away, a word that starts Mingo's commands: «quanti gironi mancano», «cosa hai
# slavato», «seganti che»: the command word was meant (not «prefetto»: it is said as itself)
_SWAP_NOT = {"prefetto"}


_VOCAB: set[str] = set()


def _vocab() -> set[str]:
    """The words Mingo's rules look for, read from their own code (it works in the installed app too, where there
    are no .py files): a swapped word is put back only into one of these («tornio» is never what «torino» meant)."""
    if not _VOCAB:
        import types

        from mingo import packages
        from mingo.understanding import problems, router
        from mingo.tools import fixit, howto, pcdo

        # the core's modules with rules, the rules of router.RULES (the packages' too) with the texts and the package
        # files they use (OPEN_DOC, FILE_WORDS; everyday: everyday, compose). Not the rest of a package (its answers,
        # its windows.py, the tools only it uses): those texts are not words people say. Of a package's PROBLEMS, the
        # regexes of the checks (they were fixit's); the guides' words were never read.
        rules = [rule for _owner, rule in router.RULES]  # the owners are package names, not words people say
        # by id: a rule may use a list (security's HOWTO), which cannot be a dict key
        used = list({id(v): v for v in (rule.__globals__.get(name) for rule in rules for name in rule.__code__.co_names)}.values())
        modules = [router, problems, fixit, pcdo, howto]
        modules += [m for m in used if isinstance(m, types.ModuleType) and m.__name__.startswith(packages.__name__ + ".")
                    and not m.__name__.endswith(".windows")]
        pairs = []
        for p in packages.ALL:
            # with the other ways of saying it («also»: «il monitor che ho attaccato»)
            pairs += [pair for e in getattr(p, "PROBLEMS", []) if "fix" in e for pair in [(e["about"], e["broken"])] + e.get("also", [])]

        def strings(code):
            for c in code.co_consts:
                if isinstance(c, str):
                    yield c
                elif isinstance(c, types.CodeType):
                    yield from strings(c)

        def walk(value, depth=0):
            if isinstance(value, str):
                yield value
            elif isinstance(value, re.Pattern):
                yield value.pattern
            elif isinstance(value, types.FunctionType):
                yield from strings(value.__code__)
            elif isinstance(value, (list, tuple, set, frozenset)) and depth < 3:
                for v in value:
                    yield from walk(v, depth + 1)
            elif isinstance(value, dict) and depth < 3:
                for k, v in value.items():
                    yield from walk(k, depth + 1)
                    yield from walk(v, depth + 1)

        values = [*walk(pairs), *walk(rules), *walk([v for v in used if isinstance(v, (str, re.Pattern))])]
        for p in packages.ALL:  # the «come si fa» guides and the PC actions, theirs since they left howto.py and pcdo.py
            values += [*walk(getattr(p, "HOWTO", [])), *walk(getattr(p, "ACTIONS", []))]
        for module in modules:
            for key, value in vars(module).items():
                # Python's own names (__file__, __builtins__...) and functions imported from elsewhere are not words said
                if key.startswith("__") or isinstance(value, types.FunctionType) and value.__module__ != module.__name__:
                    continue
                if not (module is router and key == "RULES"):  # read above
                    values += walk(value)
        for text in values:
            _VOCAB.update(w.lower() for w in re.findall(r"[a-zàèéìòù]{5,}", text, re.I))
        _VOCAB.update(_TECH)
        _VOCAB.add("profilo")  # it was read from the Wi-Fi checks, now in the internet package's windows.py
        # read from the names of headphones (HEADPHONE_WORDS), now in the audio_video package's windows.py
        _VOCAB.update(("vivavoce", "jabra", "sennheiser", "logitech", "razer", "corsair", "hyperx", "beats", "steelseries"))
    return _VOCAB


_STEMS: set[str] = set()


def _stems() -> set[str]:
    """The first six letters of Mingo's words: «bollett» in a rule makes «bolletta» one of them too."""
    if not _STEMS:
        _STEMS.update(w[:6] for w in _vocab() if len(w) >= 6)
    return _STEMS


def _known(word: str) -> bool:
    from mingo.tools import italian

    return word in _TECH or italian.known(word)


def _doubles(word: str) -> list[str]:
    """The words with one or two letters doubled, or doubled ones said once: «coregi» → «correggi», «volumme» → «volume»."""
    def once(w: str) -> set[str]:
        return {w[:i] + w[i] + w[i:] for i in range(1, len(w) - 1) if w[i] not in "aeiouh" and w[i] not in (w[i - 1], w[i + 1])} \
            | {w[:i] + w[i + 1:] for i in range(1, len(w)) if w[i] == w[i - 1] and w[i] not in "aeiou"}
    first = once(word)
    return sorted(first | {c for w in first for c in once(w)} - {word})


def swaps(text: str, names: bool = True) -> str:
    """Two letters swapped («vetnola», «aggoirnato», «winodws»), or a double letter written once or the other way
    round («abbasa», «coregi», «volumme»: the mistake people make most): put back when exactly one word comes out.
    Words with a capital in the middle of a sentence are names, and stay as they are."""
    def fix(m: re.Match) -> str:
        w = m.group(1)
        if w[:1].isupper() and text[:m.start()].strip(" «\"'"):  # a name (not the first word)
            return w
        if re.search(r"\b(?:dott|dottor|dottore|dottoressa|signor|signora|signore|sig|avvocato|avv|ingegner|ing|"
                     r"professor|professoressa|prof)\W*$", text[:m.start()], re.I):
            return w  # «il dottor binachi»: a surname, written as said
        low = w.lower()
        if low in _vocab() or low in _SWAP_NOT:
            return w
        found = {low[:i] + low[i + 1] + low[i] + low[i + 2:] for i in range(len(low) - 1) if low[i] != low[i + 1]}
        if _known(low):
            # a real word, but one swap from a word that starts a command or names a part of the PC: «quanti gironi
            # mancano», «la batterai finisce subito»
            found = [c for c in found if c in _swap_targets()]
        elif _known(low.capitalize()):
            if not names:
                return w  # a name, kept as it is
            found = [c for c in found if c in _vocab()]  # «il mirco delle cuffie»; but «torino» is a town, not «tornio»
        else:
            found = ([c for c in found if c in _vocab()] or [c for c in found if _known(c) and c[:6] in _stems()]
                     # only into Mingo's words: «fattua» is «fattura» to who looks for the file, not «fatua»
                     or [c for c in _doubles(low) if c in _vocab()] or [c for c in found if _known(c)])
        if len(found) != 1:
            return w
        return found[0].capitalize() if w[:1].isupper() else found[0]
    text = _SHORT_SWAP_RE.sub(_short_swap, text)
    return _WORD_RE.sub(fix, text)


# short words swapped after an apostrophe or said alone: «l'pap», «l'roa», «l'dhmi», «la sub» → «l'app», «l'ora»…
_SHORT_TARGETS = {"app", "ora", "hdmi", "usb", "wifi", "mail", "file", "foto", "audio", "sito", "rete"}
_SHORT_SWAP_RE = re.compile(r"(?<=[lL]['’])([a-z]{3,4})(?![\w'’])|(?<![\w'’])([a-z]{3,4})(?=\s+(?:non|è|e)\b)")


def _short_swap(m: re.Match) -> str:
    w = m.group(1) or m.group(2)
    if w in _SHORT_TARGETS or _known(w):
        return m.group(0)
    found = [c for c in _SHORT_TARGETS if len(c) == len(w) and c != w and sorted(c) == sorted(w)
             and sum(a != b for a, b in zip(c, w)) == 2]
    return found[0] if len(found) == 1 else m.group(0)


_SWAP_TARGETS: set[str] = set()


def _swap_targets() -> set[str]:
    if not _SWAP_TARGETS:
        from mingo.understanding import problems
        from mingo.understanding.router import COMMAND_WORDS

        _SWAP_TARGETS.update(COMMAND_WORDS)
        _SWAP_TARGETS.update(n for n in problems._SIMPLE_BY_NOUN if " " not in n and len(n) >= 5)
        _SWAP_TARGETS.difference_update(_SWAP_NOT)
    return _SWAP_TARGETS


_NUMBER_WORD = re.compile(r"(?<![\w'’])([a-zàèéìòù]+)(?![\w'’])", re.I)
# «sei» is a number only next to a number's job (it is also «you are»)
_NUMBER_JOB = re.compile(r"^(?:minut|second|or[ae]\b|giorn|settiman|mes|ann|volt|per\b|diviso|meno|più|piu|percent|%|"
                         r"chil|gramm|metr|centimetr|pollic|libbr|migli|grad|euro|e mezz|e un quarto)", re.I)


def numbers(text: str) -> str:
    """«tra dieci minuti» → «tra 10 minuti», «quanto fa trentasette per dodici» → «quanto fa 37 per 12»."""
    words = list(_NUMBER_WORD.finditer(text))
    if not words:
        return text
    out, last = [], 0
    for m in words:
        n = _number(m.group(1))
        if n is None:
            continue
        w = m.group(1).lower()
        after = text[m.end():].lstrip()
        before = text[:m.start()].rstrip().lower()
        if w in ("un", "una", "uno") or w == "cento" and re.search(r"\bper$", before):
            continue  # an article far more often than a number; «per cento» is a percentage
        if w in ("sei", "mille", "zero") and not (_NUMBER_JOB.match(after) or re.search(r"\b(?:alle|le|fa|per|meno|più|piu|diviso|tra|fra)$", before)):
            continue  # «sei sicuro?», «grazie mille»
        out.append(text[last:m.start()] + str(n))
        last = m.end()
    out.append(text[last:])
    return "".join(out)

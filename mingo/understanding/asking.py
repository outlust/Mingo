"""How a request is asked, apart from what it asks.

«potresti cercarmi la bolletta?», «mi trovi la bolletta?», «vorrei che mi trovassi la bolletta», «ho bisogno che tu mi
cerchi la bolletta» ask the same thing: «cerca la bolletta». The rules of the packages know the order said like that,
in the imperative; here every other way of asking becomes that one, for all the rules at once. A new verb is one line
in VERBS, not a regex in every package (measured: docs/piani/modelli-specifici.md, «La forma della richiesta»).

Only the way of asking changes: what is asked (a file's name, a fact, a time) stays as it was said. Left as they are:
a question to know («devo spegnere il computer ogni sera?»), a story («devo mandare la foto ma non so come si fa»), a
question about what Mingo can do («sai aprire i pdf?»), «ti ricordi…?» (what Mingo remembers, not «ricordati»).
"""
import functools
import re

# The verbs of what people ask Mingo: the infinitive and the «tu» imperative. The other forms (cercarmi, cerchi,
# cercheresti, cercassi…) are made from these two.
VERBS = {
    "abbassare": "abbassa", "abilitare": "abilita", "accelerare": "accelera", "accendere": "accendi",
    "aggiornare": "aggiorna", "aggiungere": "aggiungi", "allegare": "allega", "alzare": "alza", "analizzare": "analizza",
    "andare": "vai", "annotare": "annota", "annullare": "annulla", "aprire": "apri", "attivare": "attiva",
    "aumentare": "aumenta", "avviare": "avvia", "avvisare": "avvisa", "bloccare": "blocca", "buttare": "butta",
    "calcolare": "calcola", "cambiare": "cambia", "cancellare": "cancella", "caricare": "carica", "catturare": "cattura",
    "cercare": "cerca", "chiudere": "chiudi", "collegare": "collega", "comprimere": "comprimi", "condividere": "condividi",
    "connettere": "connetti", "conservare": "conserva", "continuare": "continua", "controllare": "controlla",
    "convertire": "converti", "copiare": "copia", "correggere": "correggi", "creare": "crea", "dare": "dai",
    "dettare": "detta", "dire": "di", "diminuire": "diminuisci", "disabilitare": "disabilita", "disattivare": "disattiva",
    "disconnettere": "disconnetti", "disinstallare": "disinstalla", "eliminare": "elimina", "eseguire": "esegui",
    "estrarre": "estrai", "fare": "fai", "fermare": "ferma", "fotografare": "fotografa", "impostare": "imposta",
    "incollare": "incolla", "ingrandire": "ingrandisci", "insegnare": "insegna", "installare": "installa",
    "interrogare": "interroga", "inviare": "invia", "lanciare": "lancia", "leggere": "leggi", "levare": "leva",
    "liberare": "libera", "mandare": "manda", "memorizzare": "memorizza", "mettere": "metti", "minimizzare": "minimizza",
    "mostrare": "mostra", "nascondere": "nascondi", "ordinare": "ordina", "organizzare": "organizza",
    "ottimizzare": "ottimizza", "passare": "passa", "preparare": "prepara", "prendere": "prendi", "pulire": "pulisci",
    "recuperare": "recupera", "registrare": "registra", "regolare": "regola", "riaccendere": "riaccendi",
    "riaprire": "riapri", "riassumere": "riassumi", "riattivare": "riattiva", "riavviare": "riavvia",
    "ricordare": "ricorda", "ridurre": "riduci", "rileggere": "rileggi", "rimettere": "rimetti", "rimuovere": "rimuovi",
    "rimpicciolire": "rimpicciolisci", "rinominare": "rinomina", "riordinare": "riordina", "riparare": "ripara",
    "ripristinare": "ripristina", "riprendere": "riprendi", "riprodurre": "riproduci", "ripulire": "ripulisci",
    "riscrivere": "riscrivi", "risolvere": "risolvi", "ritrovare": "ritrova", "salvare": "salva", "saltare": "salta",
    "sbloccare": "sblocca", "scansionare": "scansiona", "scaricare": "scarica", "scattare": "scatta",
    "schiarire": "schiarisci", "scollegare": "scollega", "scrivere": "scrivi", "scurire": "scurisci", "segnare": "segna",
    "selezionare": "seleziona", "silenziare": "silenzia", "sistemare": "sistema", "smettere": "smetti",
    "sospendere": "sospendi", "spedire": "spedisci", "spegnere": "spegni", "spiegare": "spiega", "spostare": "sposta",
    "staccare": "stacca", "stampare": "stampa", "svegliare": "sveglia", "svuotare": "svuota", "tenere": "tieni",
    "togliere": "togli", "tornare": "torna", "tradurre": "traduci", "trascrivere": "trascrivi",
    "trasformare": "trasforma", "trovare": "trova", "velocizzare": "velocizza", "verificare": "verifica",
    "zittire": "zittisci",
}
# the forms that are not made by the rule: (before a pronoun, «tu» present, conditional, subjunctives)
_IRREGULAR = {
    "fare": ("far", "fai", "faresti", ("faccia", "facessi")),
    "dire": ("dir", "dici", "diresti", ("dica", "dicessi")),
    "dare": ("dar", "dai", "daresti", ("dia", "dessi")),
    "andare": ("andar", "vai", "andresti", ("vada", "andassi")),
    "tenere": ("tener", "tieni", "terresti", ("tenga", "tenessi")),
    "togliere": ("toglier", "togli", "toglieresti", ("tolga", "togliessi")),
    "spegnere": ("spegner", "spegni", "spegneresti", ("spenga", "spegnessi")),
    "tradurre": ("tradur", "traduci", "tradurresti", ("traduca", "traducessi")),
    "ridurre": ("ridur", "riduci", "ridurresti", ("riduca", "riducessi")),
    "riprodurre": ("riprodur", "riproduci", "riprodurresti", ("riproduca", "riproducessi")),
    "estrarre": ("estrar", "estrai", "estrarresti", ("estragga", "estraessi")),
}
# «fammi», «dimmi», «dammi»: the short imperatives double the pronoun's first letter
_SHORT = {"fai": "fa", "di": "di", "dai": "da", "vai": "va"}
# «ricordami» (remind me) is not «ricorda» (remember), «dimmi», «mostrami», «leggimi», «interrogami»: the «mi» says to
# whom. With the other verbs it says nothing («mi chiudi chrome?» = «chiudi chrome») and goes.
_KEEP_MI = {"ricordare", "dire", "mostrare", "insegnare", "spiegare", "leggere", "rileggere", "interrogare", "avvisare",
            "svegliare", "mandare", "inviare", "spedire", "dare", "scrivere", "fare", "segnare", "annotare",
            "riassumere", "tradurre"}

# what the person wants to know, see, learn: what Mingo does for that («vorrei sapere l'ora» → «dimmi l'ora»)
_CONVERSE = {"sapere": "dimmi", "conoscere": "dimmi", "vedere": "fammi vedere", "imparare": "insegnami",
             "capire": "spiegami"}
# «vorrei sapere se domani piove», «vorrei capire perché non stampa»: the question itself is what is asked
_QUESTION_WORD = re.compile(r"\s*(?:se|che|come|quando|quant[oaie]|qual[ei]?|qual'?|chi|dove|dov['’]|perch[eé]|cosa|"
                            r"cos['’]|in\s+che|a\s+che|di\s+che|da\s+che|per\s+quanto)\b", re.I)

_PRONOUN = (r"(?:(?:me|te|ce|ve|se|glie)(?:lo|la|li|le|ne)|mi|ti|ci|vi|si|gli|lo|la|li|le|ne)")
# the pronouns said before a verb: «me lo», «mi», «la», «l'». Not «ti» before «trovi», «ricordi»: «ti ricordi…?» is a
# question; after «puoi», «vorrei che» it is the person's own «ricordati» («ti puoi ricordare che…»)
_TO_ME = r"(?:me|ce|glie)\s+(?:lo|la|li|le|ne)|me(?:lo|la|li|le|ne)|glie(?:lo|la|li|le|ne)|mi|ci|gli|lo|la|li|le|ne|l['’]"
_TO_YOU = r"te\s+(?:lo|la|li|le|ne)|te(?:lo|la|li|le|ne)|ti|" + _TO_ME
# polite words, a pause or Mingo's name before the request: kept as they are
_LEAD = (r"(?P<lead>(?:\W*(?:mingo|ehi|ciao|senti|scusa|scusami|ascolta|dai|allora|ok|okay|per\s+favore|per\s+piacere|"
         r"per\s+cortesia|perfavore|ti\s+prego|buongiorno|buonasera|per\s+caso|gentilmente)\b[\s,!.:;]*)*)"
         r"(?P<soft>non\s+(?:è|e)\s+che\s+)?")  # «non è che mi trovi…?»: a polite way to ask, not a «non»
# words that may come between the way of asking and the verb («potresti per favore cercarmi…»)
_FILL = r"(?:(?:per\s+favore|per\s+piacere|per\s+cortesia|per\s+caso|gentilmente|cortesemente|un\s+attimo|subito|tu)\s+)*"

# «puoi…», «potresti…», «mi faresti il favore di…», «ti chiedo di…»: a question to you that asks for something
_YOU = (r"(?:puoi|potresti|potrai|riesci\s+a|riusciresti\s+a|ce\s+la\s+fai\s+a|ce\s+la\s+faresti\s+a|vuoi|vorresti|"
        r"devi|dovresti|ti\s+va\s+di|ti\s+andrebbe\s+di|ti\s+dispiace|ti\s+dispiacerebbe|ti\s+spiace|ti\s+spiacerebbe|"
        r"mi\s+faresti\s+(?:il\s+favore|la\s+cortesia|la\s+gentilezza)\s+di|fammi\s+(?:il\s+favore|la\s+cortesia)\s+di|"
        r"faresti\s+(?:il\s+favore|la\s+cortesia)\s+di|saresti\s+cos[iì]\s+gentile\s+da|sarebbe\s+possibile|"
        r"si\s+potrebbe|ti\s+chiedo\s+di|ti\s+chiederei\s+di|volevo\s+chiederti\s+di|ti\s+volevo\s+chiedere\s+di|"
        r"vorrei\s+chiederti\s+di|ti\s+prego\s+di|ti\s+pregherei\s+di|(?P<can>sai|sapresti))")
# not «aiutami a…», «mi dai una mano a…»: help to do it oneself, the guide (howto.is_lesson)
# «vorrei…», «ho bisogno di…»: what the person wants. The second group may also be a story or a question
# («devo spegnere il computer ogni sera?», «devo mandare la foto ma non so come»): see _NEED_NOT
_WANT = r"(?:vorrei(?:\s+tanto)?|voglio|volevo|mi\s+piacerebbe|desidero|desidererei)"
_NEED = (r"(?:devo|dovrei|mi\s+tocca|ho\s+bisogno\s+di|avrei\s+bisogno\s+di|mi\s+serve|mi\s+servirebbe|"
         r"mi\s+occorre|mi\s+occorrerebbe|necessito\s+di)")
_NEED_NOT = re.compile(r"\?|\b(?:come|perch[eé]|non\s+so|ma|per[oò]|se|quando|prima\s+di|dopo)\b", re.I)
# «vorrei che tu…», «ho bisogno che mi…»
_WANT_THAT = (r"(?:vorrei|voglio|volevo|mi\s+piacerebbe|desidero|preferirei|ho\s+bisogno|avrei\s+bisogno|mi\s+serve|"
              r"mi\s+servirebbe|ti\s+chiedo|ti\s+chiederei)\s+che")
# a bare infinitive is an order only if nothing says it is a question or an opinion («spegnere il pc fa male?»)
_NOT_ORDER = re.compile(r"\?|\b(?:fa\s+(?:bene|male)|conviene|(?:è|e['’]|era|sarebbe|sarà)\s+(?:meglio|utile|giusto|"
                        r"sbagliato|pericoloso|necessario|importante|normale|possibile|difficile|facile|vero)|serve\s+a|"
                        r"significa|vuol\s+dire|si\s+pu[oò]|si\s+fa)\b", re.I)
# «me la apri la cartella?»: «la» is the cartella said again, not one thing more
_NAMED_AFTER = re.compile(r"\s*(?:(?:un\s+po['’]?|un\s+pochino|un\s+attimo|subito|pure|tu|adesso|ora|per\s+favore)\s+)*"
                          r"(?:l['’]|(?:il|lo|la|i|gli|le|un|una|uno|quel|quella|quello|quei|quelle|questo|questa|"
                          r"questi|queste|tutto|tutta|tutti|tutte|mio|mia|miei|mie)\b)", re.I)
# «ti volevo chiedere: che giorno è il 25 aprile?»: only the question
_ASK_OPENING = re.compile(r"(?:ti\s+volevo\s+chiedere|volevo\s+chiederti|ti\s+chiedo|vorrei\s+chiederti|"
                          r"ho\s+una\s+domanda|una\s+domanda)\s*[:,]\s*", re.I)


def _stem(inf: str) -> str:
    """The infinitive before a pronoun: «cercar(mi)», «chiuder(lo)», «far(mi)»."""
    return _IRREGULAR[inf][0] if inf in _IRREGULAR else inf[:-1]


def _forms(inf: str) -> tuple[set[str], set[str], set[str]]:
    """(«tu» present, conditional, subjunctives) of a verb: cerchi / cercheresti / cerchi, cercassi."""
    imp = VERBS[inf]
    if inf in _IRREGULAR:
        _, now, would, subj = _IRREGULAR[inf]
        return {now}, {would}, set(subj)
    stem, end = inf[:-3], inf[-3:]
    if end == "are":
        hard = stem + "h" if stem.endswith(("c", "g")) else stem  # cerc-are → cerchi, cercheresti
        soft = stem[:-1] if stem.endswith(("ci", "gi")) else hard  # lasci-are → lasceresti
        now = {stem} if stem.endswith("i") else {hard + "i"}  # cambi-are → cambi
        if stem.endswith("i"):
            now.add(stem + "i")  # avvi-are → avvii
        return now, {soft + "eresti"}, now | {stem + "assi"}
    if end == "ere":
        return {imp}, {stem + "eresti"}, {stem + "a", stem + "essi"}
    return {imp}, {stem + "iresti"}, {imp[:-1] + "a", stem + "issi"}  # apr-ire → apra, aprissi; pulisci → pulisca


@functools.cache
def _tables():
    """Every form → its infinitive, and the regexes that find them."""
    now, would, subj, stems = {}, {}, {}, {}
    for inf, imp in VERBS.items():
        n, w, s = _forms(inf)
        for f in n:
            now.setdefault(f, inf)
        for f in w:
            would.setdefault(f, inf)
        for f in s | {imp}:
            subj.setdefault(f, inf)
        stems[_stem(inf)] = inf

    def alt(words):
        return "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))

    end = r"(?![\w'’])"
    infinitive = rf"(?P<inf>{alt(stems)})(?:e|(?P<enc>{_PRONOUN}))" + end
    converse = rf"(?P<conv>{alt(_CONVERSE)})" + end
    finite = alt({**now, **would})
    return {
        "now": now, "would": would, "subj": {**subj, **now}, "stems": stems,
        "you": re.compile(rf"(?:(?P<pro>{_TO_YOU})\s+)?{_YOU}\s+{_FILL}(?:(?:(?P<pro2>{_TO_YOU})\s+)?{infinitive}|"
                          rf"(?P<imp>{alt(v for v in VERBS.values() if len(v) >= 4)}){end})", re.I),
        "want": re.compile(rf"(?:io\s+)?(?P<w>{_WANT}|{_NEED})\s+{_FILL}(?:{infinitive}|{converse})", re.I),
        "that": re.compile(rf"(?P<neg>non\s+)?{_WANT_THAT}\s+(?:tu\s+)?(?:(?P<pro>{_TO_YOU})\s+)?(?P<fin>{alt({**subj, **now})})"
                           rf"{end}(?:\s+tu{end})?", re.I),
        "dont": re.compile(rf"non\s+(?:devi|dovresti)\s+(?:(?P<pro>{_TO_YOU})\s+)?{infinitive}", re.I),
        "asks": re.compile(rf"(?P<pro>{_TO_ME})\s+(?P<fin>{finite}){end}(?:\s+tu{end})?", re.I),
        "cond": re.compile(rf"(?P<fin>{alt(would)}){end}(?:\s+tu{end})?", re.I),
        "bare": re.compile(infinitive, re.I),
        "lead": re.compile(_LEAD, re.I),
    }


def _split(pronouns: list[str]) -> tuple[str, str]:
    """(to whom, what) of the pronouns said: «me lo» → (mi, lo), «l'» → ("", lo), «glielo» → (gli, lo)."""
    to, what = "", ""
    for p in pronouns:
        p = (p or "").lower().replace("’", "'").replace(" ", "")
        if not p:
            continue
        if p == "l'":
            what = "lo"
            continue
        m = re.fullmatch(r"(me|te|ce|ve|se|glie)(lo|la|li|le|ne)", p)
        if m:
            to, what = {"me": "mi", "te": "ti", "ce": "ci", "ve": "vi", "se": "si", "glie": "gli"}[m.group(1)], m.group(2)
        elif p in ("mi", "ti", "ci", "vi", "si", "gli"):
            to = p
        else:
            what = p
    return to, what


def _imperative(inf: str, to: str, what: str, rest: str) -> str:
    """«cerca», «trovamelo», «fammi», «dimmi»: the order, with its pronouns after it."""
    if what and what != "ne" and _NAMED_AFTER.match(rest):
        what = ""  # «me la apri la cartella?»: the cartella is named after, «la» was it
    if to in ("mi", "ci") and inf not in _KEEP_MI and not what:
        to = ""  # «mi chiudi chrome?»: «mi» says nothing
    if inf == "dire" and not to:
        to = "mi"  # «potresti dire che ore sono?» → «dimmi»
    pronoun = _pronouns(to, what)
    imp = VERBS[inf]
    if pronoun and imp in _SHORT:
        base = _SHORT[imp]
        return base + (pronoun if pronoun.startswith("gl") else pronoun[0] + pronoun)
    return imp + pronoun


def _clause(s: str, first: bool) -> str:
    """One clause said as an order, or as it was."""
    t = _tables()
    lead = t["lead"].match(s)
    head, body = s[:lead.end("lead")], s[lead.end():]  # «non è che» goes with the way of asking
    if not body:
        return s
    out = _order(body, first, t)
    return s if out is None else head + out


def _order(body: str, first: bool, t: dict) -> str | None:
    """`body` (after the polite words) said as an order, or None when it is not a request asked in another way."""
    opening = _ASK_OPENING.match(body)
    if opening:
        return body[opening.end():]

    m = t["dont"].match(body)
    if m:  # «non devi spegnere il pc» → «non spegnere il pc»: an order not to (the rules know it said so)
        to, what = _split([m.group("pro"), m.group("enc")])
        inf = t["stems"][m.group("inf").lower()]
        return "non " + (_stem(inf) + _pronouns(to, what) if to or what else inf) + body[m.end():]

    m = t["that"].match(body)
    if m:
        inf = t["subj"][m.group("fin").lower()]
        to, what = _split([m.group("pro")])
        rest = body[m.end():]
        if m.group("neg"):  # «non voglio che apri word» → «non aprire word»
            return "non " + (_stem(inf) + _pronouns(to, what) if to or what else inf) + rest
        return _imperative(inf, to, what, rest) + rest

    m = t["you"].match(body)
    if m and not (m.group("can") and not _has_me(m)):  # «sai aprire i pdf?» asks what Mingo can do
        rest = _ASKED.sub("", body[m.end():])
        if m.group("imp"):  # «puoi metti in pausa la musica»
            return m.group("imp").lower() + rest
        inf = t["stems"][m.group("inf").lower()]
        to, what = _split([m.group("pro"), m.group("pro2"), m.group("enc")])
        return _imperative(inf, to, what, rest) + rest

    m = t["want"].match(body)
    if m:
        rest = body[m.end():]
        need = not re.match(_WANT, m.group("w"), re.I)
        if need and _NEED_NOT.search(body) or not need and re.search(r"\b(?:ma|per[oò]|non\s+so)\b", rest, re.I):
            return None  # «devo spegnere il pc ogni sera?», «vorrei mandarla ma non so come»: not an order
        if m.group("conv"):
            verb = m.group("conv").lower()
            if _QUESTION_WORD.match(rest) and verb in ("sapere", "capire", "conoscere"):
                return rest.lstrip()  # «vorrei sapere se piove» → «se piove»
            return _CONVERSE[verb] + rest
        inf = t["stems"][m.group("inf").lower()]
        to, what = _split([m.group("enc")])
        return _imperative(inf, to, what, rest) + rest

    m = t["asks"].match(body)
    if m:  # «mi trovi il contratto?», «me la apri la cartella?», «lo chiudi?»
        word = m.group("fin").lower()
        inf = t["now"].get(word) or t["would"][word]
        to, what = _split([m.group("pro")])
        rest = _ASKED.sub("", body[m.end():])
        return _imperative(inf, to, what, rest) + rest

    m = t["cond"].match(body)
    if m:  # «apriresti la calcolatrice?»
        rest = _ASKED.sub("", body[m.end():])
        return _imperative(t["would"][m.group("fin").lower()], "", "", rest) + rest

    m = first and t["bare"].match(body)
    if m and len(body.split()) <= 8 and not _NOT_ORDER.search(body[m.end():]):  # «cercare il file della tesi»
        inf = t["stems"][m.group("inf").lower()]
        to, what = _split([m.group("enc")])
        rest = body[m.end():]
        return _imperative(inf, to, what, rest) + rest

    m = _NEED_THING.match(body)
    if m:  # «avrei bisogno del curriculum» → «ho bisogno del curriculum», as the rules know it
        return ("ho bisogno" if m.group("have") else "mi servono" if m.group("more") else "mi serve") + body[m.end():]
    return None


# the «?» of «puoi annullare l'ultima cosa?», «mi trovi il contratto?»: part of the way of asking, not of the order
# («annulla l'ultima cosa?» would be a question how to do it, howto.match)
_ASKED = re.compile(r"\s*\?+\s*$")

# the polite conditional of a need for a thing, not for an action («avrei bisogno di fare…» is _NEED)
_NEED_THING = re.compile(r"(?:io\s+)?(?:(?P<have>avrei\s+bisogno)|mi\s+(?:servirebbe|occorrerebbe|"
                         r"(?P<more>servirebbero|occorrerebbero)))(?![\w'’])", re.I)


def says_not(order: str) -> bool:
    """«non aprire word», «non voglio che cancelli niente» (as_order: «non cancellare niente»): an order not to do one
    of Mingo's actions. Whatever the rest says, nothing is done (router.route)."""
    t = _tables()
    body = order[t["lead"].match(order).end():]
    m = re.match(rf"non\s+(?:(?:{_TO_YOU})\s+)?", body, re.I)
    verb = m and t["bare"].match(body, m.end())
    # not what Mingo tells or shows: «non dire niente a nessuno, il codice è 4581» is not «leave the PC alone»
    return bool(verb) and t["stems"][verb.group("inf").lower()] != "dire"


def _pronouns(to: str, what: str) -> str:
    if to and what:
        return {"mi": "me", "ti": "te", "ci": "ce", "vi": "ve", "si": "se", "gli": "glie"}[to] + what
    return to or what


def _has_me(m: re.Match) -> bool:
    return any((m.group(g) or "").lower().replace(" ", "").startswith(("mi", "me", "ci", "ce"))
               for g in ("pro", "pro2", "enc"))


_CLAUSE = re.compile(r"(?<=[,;:?!.])\s+")


def as_order(text: str) -> str:
    """The request said as an order: «potresti cercarmi la bolletta?» → «cerca la bolletta?», «vorrei sapere che
    ore sono» → «che ore sono», «me lo alzi un po' il volume?» → «alza un po' il volume?». As it was when it is
    already an order, or not a request."""
    parts = _CLAUSE.split(text)
    seps = _CLAUSE.findall(text)
    out = [_clause(p, i == 0) for i, p in enumerate(parts)]
    return "".join(p + (seps[i] if i < len(seps) else "") for i, p in enumerate(out)).strip()


# ---- several requests in one sentence ---------------------------------------------------------------------------
# «spegni il bluetooth e accendi il wifi», «alza il volume, poi apri spotify», «apri la calcolatrice e anche word».
# router.route_many cuts the sentence where a second request starts, and keeps the cut only if every piece is
# understood on its own and the first one ends where its words end (ENDS_THERE): in «ricordami di comprare il pane
# e il latte», «cerca come si fa il pane e la pizza» the «e» is part of what is asked.

# the requests whose words cannot go on after an «e»: an action, a question with its answer. Not the folders' ones:
# «metti in ordine il desktop e i download» is one request for two folders (files.organize_args)
ENDS_THERE = {"pc_do", "close_program", "time", "date", "weather", "countdown", "calc", "convert", "performance",
              "pc_security", "check_downloads", "quiz_start", "live_stop", "what_i_did", "reminders_list", "help",
              "undo_last"}
# what may come second: anything asked, not a chat, a thanks, an order not to do. Not «scrivi ciao» either: it writes
# in the window that was in front, and right after «apri chrome» that is still the old one (a document of the person)
NOT_ASKED = {"chat", "dont_act", "greeting", "thanks", "how_are_you", "type_here"}

_JOINTS = re.compile(r"\s*,\s*(?:e\s+)?(?:poi\s+|dopo\s+|anche\s+|pure\s+)?|\s+e\s+(?:poi\s+|dopo\s+|anche\s+|pure\s+)?|"
                     r"\s+poi\s+", re.I)
# «che tempo fa», «quanti giorni mancano»: a question may be the second request too
_QUESTION = re.compile(r"(?:che|quanto|quanti|quante|quale|qual|come|dove|quando|cosa|chi)\b", re.I)
_ARTICLE = re.compile(r"(?<![\w'’])(?:l['’]|(?:il|lo|la|i|gli|le|un|una|uno)\b)", re.I)
# a word after «e» that is not a thing: «e di comprare il latte», «e che la password è…», «e a Roma»
_NOT_A_THING = re.compile(r"(?:di|a|da|in|con|su|per|tra|fra|che|se|non|mi|ti|ci|si|ne|ma|o|poi|quando)\b", re.I)


# «fammi», «dimmelo», «fallo»: the short imperatives with their pronoun (the ones with a thing: «-lo», «-la»…)
_DOUBLED = r"(?:fa|di|da|va)(?:mmi|cci|gli|mme(?:lo|la|li|le|ne)|cce(?:lo|la|li|le|ne)|gli(?:elo|ela|eli|ele|ene)|llo|lla|lli|lle|nne)"
_DOUBLED_THING = r"(?:fa|di|da|va)(?:mme(?:lo|la|li|le|ne)|cce(?:lo|la|li|le|ne)|gli(?:elo|ela|eli|ele|ene)|llo|lla|lli|lle|nne)"


@functools.cache
def _orders():
    """The imperatives (with a pronoun after them, «mandalo», «fammi»), to know where a request starts. Not «di»
    and «dai»: after an «e» they are a «di comprare…», a «dai»."""
    imps = sorted(set(VERBS.values()) - {"di", "dai"}, key=len, reverse=True)
    alt = "|".join(re.escape(v) for v in imps)
    return (re.compile(rf"(?:{_DOUBLED}|(?:{alt})(?:{_PRONOUN})?)(?![\w'’])", re.I),
            re.compile(rf"(?:{_DOUBLED_THING}|(?:{alt})(?:me|te|ce|ve|glie)?(?:lo|la|li|le|ne))(?![\w'’])", re.I))


def _starts_request(text: str) -> bool:
    body = text[_tables()["lead"].match(text).end():]
    order, _ = _orders()
    return bool(order.match(body) or _QUESTION.match(body) or as_order(body) != body)


def _leans_back(text: str) -> bool:
    """«mandalo sul telefono», «aprila»: it is about what the first request gives; one request, not two."""
    _, back = _orders()
    return bool(back.match(text[_tables()["lead"].match(text).end():]))


def _verb_part(text: str) -> str | None:
    """«metti in pausa» of «metti in pausa la musica», «apri» of «apri spotify»: to say it again with the next thing."""
    order, _ = _orders()
    said = as_order(text)
    m = order.match(said)
    if not m:
        return None
    article = _ARTICLE.search(said, m.end())
    return said[:article.start()].strip() if article else said[:m.end()]


def splits(text: str) -> list[tuple[str, str, bool]]:
    """Where the sentence may hold two requests: (the first, the rest, the verb said again), the earliest cut first.
    «apri la calcolatrice e anche word» → («apri la calcolatrice», «apri word», True): the verb said once is meant
    for both, so the second must be the same kind of request (router.route_many)."""
    out = []
    for m in _JOINTS.finditer(text):
        left, right = text[:m.start()].strip(), text[m.end():].strip(" .!")
        if not left or not right or _leans_back(right):
            continue
        if _starts_request(right):
            out.append((left, right, False))
            continue
        thing = re.sub(r"^(?:anche|pure)\s+", "", right, flags=re.I)
        verb = _verb_part(left)
        if verb and len(thing.split()) <= 4 and not _NOT_A_THING.match(thing) and not _SAYS.search(thing):
            out.append((left, f"{verb} {thing}", True))
    return out


def unjoined(text: str) -> str:
    """The sentence without the words that join its requests: «che ore sono e poi quanto fa 7 per 8» → «che ore sono |
    quanto fa 7 per 8». Their «poi», «anche» do not lean on the conversation (context.refers); what is left may: «apri
    word e anche l'altro»."""
    return _JOINTS.sub(" | ", text)


# a thing alone says nothing of itself: «spegni il bluetooth e il wifi non va», «alza il volume e lo schermo è nero»
# go on with a problem, not with «spegni il wifi», «alza lo schermo»
_SAYS = re.compile(r"\b(?:non|che|è|sono|si|ha|hanno|ho|va|vanno|fa|fanno|sta|stanno|era|erano|funzion\w*)\b|"
                   r"\be['’](?=\s)", re.I)

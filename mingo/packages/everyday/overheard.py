"""What people agree on while Mingo listens to them («sì, domani alle cinque ci vediamo», «giovedì alle dieci ho il
dentista»), found in the last phrases heard: only then «Segno in agenda?» is worth asking.

A request to Mingo is one sentence, and agenda.parse_event reads it. A chat is many, of nobody knows who, with the day
in one and the hour in another. So the phrases go by one clause at a time and a plan is kept: its day, its hour, what it
is, and what it still needs (nothing, an hour, a yes, someone who joins). The last word wins; a «no» or a «ti faccio
sapere» stops it. The past, habits, opening hours, television and other people's business never make a plan by
themselves: with a doubt, Mingo says nothing."""
import json
import logging
import re
from datetime import datetime, timedelta

from mingo.audio.voice import hours_as_said
from mingo.core.memory import normalize

from . import agenda
from .everyday import HOLIDAYS

log = logging.getLogger(__name__)

NEAR = 5  # sentences about something else after which a plan is over: what comes next is another one
LONGEST = 6000  # characters read: a couple of minutes of talk are about 2000
SPEECH = 6  # words about something else in one clause: with more it is a story or a lesson, whatever day and hour are in it

_DAYS = agenda._WEEKDAYS
_MONTHS = agenda._MONTHS

# ---- the words, cleaned of what speaking and the recogniser add ------------------------------------------

_NOISE = re.compile(r"<unk>|\b(?:e+h+m+|u+h+m*|m{2,}h?|cioè|diciamo|praticamente|insomma)\b[\s,.…]*", re.I)
_TWICE = re.compile(r"\b(\w+(?:\s\w+)?)(?:[\s,]+\1\b)+", re.I)  # «domani, domani alle cinque», «ci, ci vediamo»
_GLUED = re.compile(r"\b(ci|ce|domani|stasera|alle|dalle)(?=(?:vediamo|vedemo|troviamo|sentiamo|si vede|alle|due|tre|quattro|"
                    r"cinque|sei|sette|otto|nove|dieci|undici|dodici)\b)", re.I)  # «civediamo», «allecinque»
_THOUGHT = r"(?:(?:ho|abbiamo|avevo|avevamo|avrei|avremmo) pensato|pensavo|pensavamo)"
_SHOULD = {"vo": "devo", "vi": "devi", "va": "deve", "vamo": "dobbiamo", "vate": "dovete", "vano": "devono"}
# what the recogniser writes for what was said (Parakeet on 90 spoken appointments, 2026-12-25); its hours: hours_as_said
_MISHEARD = ((re.compile(rf"\b({_DAYS}|domani|oggi) o (?=mezzogiorno)", re.I), r"\1 a "),
             (re.compile(r"\b(?:c'è|si) (?=(?:vediamo|troviamo|incontriamo|sentiamo)\b)", re.I), "ci "),
             (re.compile(r"\bserà\b", re.I), "sera"), (re.compile(r"\be' ", re.I), "è "),
             # not misheard, but easier to read so: which of the two, and an hour that goes with its part of the day
             (re.compile(r"\b(?:a |per )?(?:pranzo o (?:a |per )?cena|cena o (?:a |per )?pranzo)\b", re.I), "quando"),
             (re.compile(r"\b(dopo (?:cena|pranzo)|nel pomeriggio|la mattina|la sera|di mattina|di sera),\s+(?=(?:verso |tipo )?(?:alle|all'|le|per le)\b)",
                         re.I), r"\1 "),
             # a plan, whatever its tense: «ma non dovevamo vederci domani?», «abbiamo pensato domenica», «si è liberato un posto»
             (re.compile(rf"\bnon dove(vo|vi|va|vamo|vate|vano)\b(?=[^.!?]*\b(?:domani|dopodomani|oggi|stasera|{_DAYS})\b[^.!?]*\?)", re.I),
              lambda m: _SHOULD[m.group(1).lower()]),
             (re.compile(rf"\b{_THOUGHT} di (?=\w+r(?:e|ci|vi|ti)\b)", re.I), "potremmo "),
             (re.compile(rf"\b{_THOUGHT} (?:a |per )?(?=(?:domani|dopodomani|stasera|alle|{_DAYS})\b)", re.I), "potremmo fare "),
             (re.compile(r"\b(?:si è|s'è) (?:appena )?liberat[oa] (?=un)", re.I), "magari c'è "),
             # like another time, which is not when: «come l'altra volta»
             (re.compile(rf"[\s,]+come (?:(?:l'|le )(?:altr|ultim)[ae] volt[ae]|la (?:volta|settimana) scorsa|ieri|l'altro giorno|(?:{_DAYS}) scors[oa])\b",
                         re.I), ""))
_HO = re.compile(r"(\|[\s,]*)o (?=(?:il|la|lo|un|una|gli|le) |l')", re.I)  # «alle 15 o il dentista»
_GREETING = re.compile(r"\bbuon\w*\s+(?:giorn\w+|mattin\w+|pomeriggio|ser\w+|notte|domenica|sabato|fine settimana|natale|"
                       r"anno|pasqua|compleanno|appetito|lavoro)\b|^\W*notte\b(?! )", re.I)
# «sei libero?», «ci sei?»: the verb, not the number six
_YOU_ARE = re.compile(r"\b((?:ci|ce|tu|non|se|che|dove|come|quando|ma|già|ancora|quindi)\s+)sei\b(?!\s+(?:e|meno)\b)|"
                      r"\bsei(?=\s+(?:liber|occupat|impegnat|sicur|d'accordo|a casa|in giro|in |pront|via|matt|fuor|stat|"
                      r"arrivat|già|sempre|un|il|la|lo|tu|bell|brav|proprio|troppo)\w*)", re.I)
_ABOUT_TV = re.compile(r"\b(?:guard\w+|vist[oaie]|veder\w*|(?:il|dopo il|prima del) (?:tg|telegiornale)|avev\w+|accend\w+|spegn\w+|"
                       r"cambia)\b", re.I)  # people here, about it
_CLAUSE = re.compile(
    r"\s*[,;:]\s+|\s+(?=(?:ma|però|anzi|invece|perché|quindi|oppure|mentre|finché|tanto|così(?! (?:facciamo|va|come)))\b)"
    rf"|\s+(?=e\s+(?:poi|dopo|alle|all'|domani|io|tu|lui|lei|noi|loro|torn\w+|ci|mi|ti|si|la|lo|non)\b)|\s+(?=o\s+(?:alle|all'|domani|dopodomani|"
    rf"{_DAYS})\b)"
    r"|\s+(?=se\s+(?!vedemo|vediamo|troviamo|trovemo|sentimo|sentiamo|beccamo|vedremo)\w)"
    r"|(?<!\binvece)(?<!\ba)(?<!\bper)(?<!\bverso)(?<!\bdi)(?<!\bda)(?<!\bfacciamo)\s+(?=che\s+(?!viene\b|ore?\b|ne\b|dici\b|dite\b|giorn|fai\b|"
    r"fate\b|si fa))", re.I)


# «il tecnico mi ha detto che viene domani»: what comes after is a sentence of its own, marked «»»
_TOLD_YOU = re.compile(r"\b(?:che|cosa)\s+(?:ti|vi|le|gli)\s+(?:ha|hanno)\s+detto\b", re.I)
_NOT_THAT_DAY = re.compile(rf"\b(?:invece (?:di|che)|anziché|al posto di)\s+(?:di\s+)?(?:il\s+)?(?:{_DAYS}|domani|dopodomani|oggi|stasera)\b", re.I)
_IF_FINE = re.compile(r"[,\s]*\bse (?:per (?:te|voi|lei) (?:è (?:uguale|lo stesso|ok)|va bene|fa lo stesso|non è un problema)|(?:ti|vi|le) va(?: bene)?|"
                      r"non (?:ti|vi|le) (?:di)?spiace|sei d'accordo|siete d'accordo)\b", re.I)
_TOLD = re.compile(r"\b(?:mi|ci)\s+(?:ha|hanno)\s+(?:appena\s+)?(?:detto|scritto|confermato|"
                   r"risposto)\b(?!\s+di\b)(?:\s+che\b)?\s*[:,]?\s*(?=\w)", re.I)


def _sentences(phrases) -> list[str]:
    text = "\n".join(str(p) for p in phrases or [] if p)[-LONGEST:].replace("’", "'").replace("‘", "'")
    out = []
    for phrase in text.split("\n"):
        phrase = _TWICE.sub(r"\1", _GLUED.sub(r"\1 ", _NOISE.sub(" ", phrase)))
        for wrong, right in _MISHEARD:
            phrase = wrong.sub(right, phrase)
        phrase = _IF_FINE.sub("", _NOT_THAT_DAY.sub(" ", hours_as_said(phrase)))
        phrase = _TOLD.sub(". » ", phrase)
        formal = re.search(r"(?<!\bla )(?<!\bil )(?<!\bdella )(?<!\bdel )\bsignor[ae]?\b", phrase, re.I)
        for s in re.split(r"(?<=[.!?…])\s+", phrase):
            if re.search(r"\w", s):  # «ha la visita, signora»: «ha» is said to the person, as «hai»
                out.append(re.sub(r"\bha\b", "hai", s.strip()) if formal else s.strip())
    return out


# ---- the day, the hour, the part of the day --------------------------------------------------------------

_DAY = re.compile(
    r"\b(?:dopodomani|dopo domani|domani l'\s*altro|domani|domattina|oggi|stasera|stamattina|stamani|stanotte)\b"
    rf"|\b(?:(?:di|per|questo|questa)\s+)?(?:prossim[oa]\s+)?(?:{_DAYS})\b(?:\s+\d{{1,2}}\b(?!\s*[:.,]\s*\d|\s+e\s))?"
    rf"(?:\s+(?:di\s+)?(?:{_MONTHS})\b)?(?:\s+(?:prossim[oa]|che viene)\b)?"
    rf"|\b(?:per\s+|entro\s+)?(?:il|l'|del|dell')\s*(?:\d{{1,2}}|primo)\b(?:\s+(?:di\s+)?(?:{_MONTHS})\b|"
    r"\s+del(?:\s+prossimo mese|\s+mese prossimo)\b|\s+di questo mese\b)?(?!\s*(?:%|per 100|per cento|euro|piano|minut))"
    rf"|\b(?:\d{{1,2}}|primo)\s+(?:di\s+)?(?:{_MONTHS})\b|\b\d{{1,2}}/\d{{1,2}}\b"
    r"|\b(?:tra|fra)\s+(?:\d+|una?)\s+(?:giorn[oi]|settiman[ae]|mes[ei])\b"
    rf"|\b(?:per\s+|a\s+)?(?:{'|'.join(HOLIDAYS)})\b", re.I)
_SINCE = re.compile(r"\b(?:da|dal|dall'|dalla)\s*$", re.I)  # «da lunedì», «dal 20 settembre»: since when, not when
_NEXT_WEEK = re.compile(r"\b(?:della\s+|di\s+|la\s+)?(?:settimana prossima|prossima settimana|settimana che viene)\b", re.I)
# not when it is: «ci sono fino alle sei», «prima delle otto»
_UNTIL = re.compile(r"\bfino\s+(?:alle|all'|a)\s*(?:\d{1,2}(?:[:.]\d{2})?(?:\s+e\s+(?:mezz[ao]|un quarto|\d{1,2}))?|una|"
                    r"mezzogiorno|mezzanotte|tardi)\b|\b(?:prima|entro)\s+(?:delle|dell'|le|l')\s*(?:\d{1,2}|una)\b", re.I)
# an hour with no «alle»: «sei e mezza?», «facciamo le dieci», «ore sedici»
_BARE_HOUR = re.compile(r"(?<![\w'])(?:(?:le\s+|ore\s+)?(\d{1,2}\s+(?:e\s+(?:mezza|un quarto|3 quarti)|meno\s+(?:un quarto|\d{1,2})))|"
                        r"(?:(?:le|ore|facciamo|famo)|(?:quell[oa]|film|spettacolo|treno|volo|messa) delle)\s+(\d{1,2}(?:[.:]\d\d\b|\s+e\s+(?:\d{1,2}|mezza|"
                        r"un quarto|3 quarti))?)|"
                        r"(l'una(?:\s+e\s+(?:mezza|un quarto))?)|(mezzogiorno(?:\s+e\s+(?:mezzo|un quarto))?))(?![\w'])", re.I)
# a number alone, when an hour was asked or just proposed: «Quindici e trenta.», «Nove va benissimo»
_NUMBER = re.compile(r"\W*(?:(?:mah|boh|beh|direi|verso|tipo|ok|sì|si|dai|allora|magari|facciamo)\W+)*(\d{1,2}(?:\s+e\s+\d{1,2})?)"
                     r"(?:\W+(?:va\s+ben\w*|ok|perfett[oa]|ci\s+st[oa]|ci\s+sono|sì|dai|grazie))*\W*", re.I)
_MEALS = {"colazione": 8, "pranzo": 13, "pranziamo": 13, "desinare": 13, "merenda": 17, "aperitivo": 19, "apericena": 19,
          "cena": 20, "ceniamo": 20, "dopo cena": 21}
_MEAL = re.compile(r"\b(?:dopo cena|" + "|".join(_MEALS) + r")\b", re.I)
_AT_FRIENDS = re.compile(r"^(?!.*\b(?:per|lavoro|ufficio|studio|officina)\b).*\bda (?-i:[A-ZÀ-Ý])\w+", re.I)  # «sabato alle otto da Gigi»
_MORNING = re.compile(r"\b(?:digiuno|prelievo|analisi|esami del sangue|risonanza|tac|ecografia|intervento|operazione|ricovero|ospedale|colazione|"
                      r"alba|sveglia\w*|presto|prima del lavoro|funghi)\b"
                      r"|\b(?:accompagn\w+|port\w+)\b.*\bscuola\b|\b(?:partiamo|si parte|parto|partenza|treno|aereo|volo|gita)\b", re.I)
_EVENING = re.compile(r"\b(?:cena|cenare|ceniamo|cenone|veglione|aperitivo|apericena|cinema|teatro|concerto|discoteca|pizza|pizzata|pizzeria|calcetto|"
                      r"padel|birr[ae]|pub|ristorante|trattoria|sushi|spettacolo|karaoke|burraco|bowling|spritz|dopo il lavoro|festa|compleanno|compi(?:o|e|amo) (?:gli )?\d*\w*\W?anni|film|"
                      r"si mangia|mangiamo|(?:un|prenot\w+ (?:il|un|per un)) tavolo|tavolo per|vigilia)\b", re.I)


def _slots(clause: str, now: datetime, number: bool = False) -> dict:
    """The day, the hour (its words: they are read at the end, with the rest of the talk) and the part of the day said in
    a clause, and "text", the clause with a «|» in their place and its numbers in digits. `number`: an hour is the
    subject, so a number alone is one."""
    t = _YOU_ARE.sub(lambda m: (m.group(1) or "") + "s_ei", _GREETING.sub(" ", clause))
    t = _UNTIL.sub(" ", agenda.plain(t))
    out = {"day": None, "time": None, "part": None, "days": 0, "rough": False}
    for pattern in (agenda.TIME_RE, agenda.NOON, agenda.BARE_TIME):
        m = pattern.search(t)
        if m:
            out["time"] = ("" if pattern is not agenda.BARE_TIME else "ore ") + m.group(0).lower()
            t = t[:m.start()] + " | " + pattern.sub(" | ", t[m.end():])
            break
    week = " settimana prossima" if _NEXT_WEEK.search(t) else ""
    t = _NEXT_WEEK.sub(" ", t) if week else t
    for m in _DAY.finditer(t):
        word = m.group(0).lower()
        found = None if _SINCE.search(t[:m.start()]) else agenda.find_day(word + week, now.date())
        if found:
            out["days"] += 1
            out["rough"] = not out["day"] and bool(re.match(r"(?:tra|fra)\b.*\b(?:settiman|mes)", word))
            out["day"] = out["day"] or agenda.eve(found[0], t)
            if word in ("stasera", "stamattina", "stamani", "stanotte", "domattina"):
                out["part"] = "sera" if word == "stasera" else "notte" if word == "stanotte" else "mattina"
    t = _DAY.sub(" | ", t)
    m = agenda.DAY_PART.search(t)
    if m:
        out["part"] = m.group(1).lower()
        t = agenda.DAY_PART.sub(" | ", t)
    meal = _MEAL.search(t)
    if meal and not out["part"] and not re.match(r"\s+al sacco\b", t[meal.end():], re.I):
        out["part"] = "pomeriggio" if re.search(r"\bdopo pranzo\b", t, re.I) else meal.group(0).lower()
        t = re.sub(r"\bdopo (?:cena|pranzo)\b", " | ", t, flags=re.I)
    if not out["time"]:
        m = _BARE_HOUR.search(t) or (_NUMBER.fullmatch(t) if number else None)
        if m and not re.search(r"\bsono\s+$", t[:m.start()], re.I):
            said = next(g for g in m.groups() if g)
            out["time"] = ("al" if said.lower().startswith("l'") else "a " if said.lower().startswith("m") else "alle ") + said.lower()
            t = t[:m.start(m.lastindex)] + " | " + t[m.end(m.lastindex):]
    if out["time"] and out["part"] and out["part"] not in _MEALS and not agenda.DAY_PART.search(out["time"]):
        out["time"] += " di " + out["part"]  # «domani mattina alle sette»: with its hour, whatever is said later
    out["text"] = _HO.sub(r"\1ho ", re.sub(r"(?:\s*\|\s*)+", " | ", t)).replace("s_ei", "sei").strip()
    return out


# ---- what a clause does to the plan --------------------------------------------------------------------------

# booking something to come is no past: «ho prenotato il ristorante per sabato», «la riunione è spostata a lunedì»
_BOOKED = (r"(?:fissat|prenotat|spostat|rimandat|rinviat|anticipat|posticipat|organizzat|programmat|previst|confermat|segnat|"
           r"convocat|concordat|stabilit|decis|invitat|dett|dat|pres|mess|rimast)[oaie]\b")
_SET = re.compile(r"\b(?:è|sono|sarà|saranno|(?:l')?(?:hanno|ho|abbiamo)|rest(?:a|ano)|riman(?:e|gono))\s+(?:già\s+)?(?:stat[oaie]\s+)?(?:fissat|"
                  r"prenotat|"
                  r"spostat|rimandat|rinviat|anticipat|posticipat|organizzat|programmat|previst|confermat|convocat)[oaie]\b", re.I)
_PAST = re.compile(
    r"\b(?:ieri|scors[oaie]|l'altro giorno|una volta|quella volta|all'epoca|da (?:giovan[ei]|piccol[oaie]|ragazz\w+)|già fatt[aie](?! la prenotaz\w+))\b"
    r"|\b(?:\d+|un|una|due|qualche)\s+(?:ann[oi]|mes[ei]|giorn[oi]|settiman[ae]|or[ae]|minut[oi])\s+fa\b"
    r"|\b(?:ero|eri|era|eravamo|eravate|erano|sta[vw][oia]|stavamo|avev[oia]|avevamo|avevano|c'era|c'erano|dovev[oia]|dovevamo)\b"
    r"|\b\w{2,}(?:avamo|avate|avano|evamo|evate|evano|ivamo|ivate|ivano)\b"
    r"|\b(?!(?:vole|chia|tra|chiama|cerca|pensa|chiede|prelie|sollie|rilie|allie|bra|schia|otta|rice)v[oia]\b)\w{2,}[ae]v[oia]\b"
    r"|\b(?:ven|dorm|usc|riusc|fin|part|apr|sent|cap|serv|sal|offr|prefer|mor)iv[oia]\b"
    r"|\b(?:ho|hai|ha|abbiamo|avete|hanno|sono|sei|è|siamo|siete|l'ho|l'ha|l'hanno|l'abbiamo|m'ha|m'hanno|s'è)\s+"
    rf"(?:(?:già|appena|sempre|anche|proprio|più|poi|solo|tutt[oi]|mai|ancora|pure|me|ne)\s+){{0,2}}(?!{_BOOKED}|sabato|subito|gelat|mercat|minut|"
    rf"marit|aiut|malat|occupat)"
    r"(?:\w{2,}(?:at|ut|it)|(?:s?fatt|vist|scritt|lett|pers|spes|chiest|rispost|chius|apert|rott|mort|nat|vint|cors|success|"
    r"offert|tolt|mess|rimast|scopert|iscritt))[oaie]\b", re.I)
_HABIT = re.compile(
    rf"\b(?:ogni|tutt[ie]\s+(?:i|le|gli)\s+(?:{_DAYS}|(?:giorn|mattin|pomerigg|ser[ea]|nott|settiman|mes|ann|estat|invern|volt|sabat|domenic|"
    rf"weekend)\w*)|"
    r"di solito|solitamente|normalmente|abitualmente|(?:volta|volte)\s+(?:a|alla|al)|al (?:giorno|mese)|alla settimana|tranne)\b"
    rf"|(?<!per )\b(?:il|al|la|alla|i|le)\s+(?:{_DAYS})\b(?!\s+\d)|\b(?:{_DAYS})\s+e\s+(?:il\s+|la\s+)?(?:{_DAYS})\b", re.I)
_MEDIA = re.compile(r"\b(?:tv|televisione|rai|canale|italia uno|rete quattro|sky|netflix|dazn|radio|puntat[ae]|episodi\w*|edizione|"
                    r"telegiornale|tg|in onda|in diretta|diretta|trasmission[ei]|trasmett\w+|(?:prima|seconda) serata|replica|"
                    r"telespettatori|ascoltatori|pubblicità|notiziario|champions|serie a|campionato|punt[oi] vendita|concorrent[ei]|"
                    r"arrivo previsto|rotonda|svolta a|annuncio ritardo|intercity|applauso|bentornat[ie]|benvenuti|iscrivetevi|"
                    r"consiglio dei ministri|ministr[oi]|decreto|parlamento|presidente|governo|leader|premier|vertice|"
                    r"passiamo (?:allo sport|al meteo|alla cronaca|alla pubblicità|alle previsioni|ad altro)|(?:mi piace|like) (?:al|sul)|(?:nuovo|"
                    r"prossimo|questo) video|"
                    r"(?:ci|ce) vediamo (?:un|il|la|una|quel\w*)\s+(?:film|partita|serie|puntata|documentario))\b", re.I)
_RIGHT = re.compile(r"\b(?:ah già|hai ragione|è vero(?! che))\b", re.I)
_INVITED = re.compile(r"\b(?:vieni|venite|vengo|veniamo|andiamo|da (?:me|te|noi|voi))\b", re.I)
# «lui le dice: ci vediamo domani»: a story, in somebody else's words
_SAYS = re.compile(r"\b(?:lui|lei|gli|le|mi|ci)\s+(?:le\s+|gli\s+)?(?:dice|fa|risponde|ha detto|hanno detto|disse|diceva|chiede)\W*$", re.I)
# words that touch again what was agreed: «anzi», «facciamo alle nove», «spostiamo»
_CHANGE = re.compile(r"\b(?:anzi|meglio|facciamo|facciamolo|spost\w+|anticip\w+|posticip\w+|rimand\w+|allora|cambi\w+|purtroppo|scusa\w*|va bene|"
                     r"non (?:ci )?(?:posso|riesco|vengo|veniamo|possiamo|riusciamo|sono|ce la)|lascia (?:stare|perdere)|salta|annull\w+|"
                     r"disd\w+)\b", re.I)
_YEAR = re.compile(r"\b(?:nel|del)\s+(?:1\d{3}|20[01]\d|[3-9]\d)\b|\bsar(?:à|anno) stat[aoei]\b", re.I)  # «il 18 ottobre del 58»
_FIRST = re.compile(r"\b(?:ho|abbiamo|devo|dobbiamo|vado|vengo|passo|porto|mi)\b", re.I)
# whose hours these are: a shop's, a train's, a match's; not somebody's plan
_TIMETABLE = re.compile(r"\b(?:apr(?:e|ono|irà)|chiud(?:e|ono|erà)|apert[oaie]|chius[oaie]|orari[oi]?|binario|fermat[ae]|gioca(?:no)?|sciopero|"
                        r"(?:il|un|quel|prossimo|ultimo)\s+(?:treno|autobus|pullman|bus|volo|traghetto)|partit[ae] (?:inizia|comincia|è)|"
                        r"sveglia\w*|svegli[oa]?|alz[oai]|dorm\w+|piov\w+|nevic\w+|pioggia|neve|nebbia|tramonta|sorge)\b", re.I)
# an «if» that is a doubt, not a courtesy («se vuoi, domani alle cinque passo»)
_IF = re.compile(r"\b(?:un giorno o l'altro|uno di questi giorni|una di queste sere|prima o poi)\b|^\W*(?:e\s+|ma\s+)?se\s+(?!vedemo|vediamo|"
                 r"ci (?:vediamo|sentiamo|troviamo)\b.*\?|trov|sent|bec|vuoi|vuole|volete|ti va|vi va|puoi|riesci|sei|per te|per voi|per lei|le va|"
                 r"possibile)", re.I)
_CLOCK = re.compile(r"\b(?:sono|erano|saranno|sono già|sono quasi)\s+le\s+\d|\bche or[ae] (?:sono|è)\b", re.I)  # «sono le otto»
_MAYBE = re.compile(r"\b(?:magari|potremmo|potrei|potresti|potreste|potrebbe|può|possiamo|puoi|potete|dovremmo|vorrei|vorremmo|volevo(?! dire)|"
                    r"volevamo|mi piacerebbe|sarebbe|avrei|propon(?:go|e|gono)|proporrei|direi|che ne dici|che ne dite|che dici|o\s+\||oppure|"
                    r"se (?:vuoi|vuole|volete|ti va|vi va|puoi|riesci|sei liber\w|per te|per voi|per lei|ti fa|le va|possibile))", re.I)
# they cannot, or it is only why they can: «domani non c'è», «siamo al completo»; «sì, tanto mia moglie non c'è»
_AWAY = re.compile(r"^(?!.*\b(?:mi|tu|su|nostr|vostr)[oa]\s+\w+\s+(?:\w+\s+)?non c'è).*\bnon (?:abbiamo|c'è)\b(?=(?:\s+più)?\s*(?:\||$|[.,!?]|(?:post[oi]|nessun\w*|disponibil\w*|spazio|buchi|tavoli)\b|(?:il|lo|la|l')\s*"
                   r"(?:dottor|medic|titolar|signor|dentist|tecnic|capo|responsabil|avvocat|notai|parrucchier|estetist)))"
                   r"|\b(?:siamo|è|sono) (?:tutt[oi] )?(?:al completo|pien[oi]|occupat[oi])\b"
                   r"|\b(?:siamo|è) (?:tutt[oi] )?(?:chius[oiae]|malat[oiae]|a un congresso|in (?:ferie|vacanza|sciopero|malattia))\b", re.I)
_LATER = re.compile(r"\b(?:facci[oa]\w* sapere|fa(?:mmi|temi|cci) sapere(?! com(?:'è(?! mess)|e (?:è|va|sta|stai|ti trovi))\b)|(?:ti|vi|le|gli) (?:dico|confermo(?!.*\|)|aggiorno|scrivo)\b(?! che)|"
                    r"non (?:lo |ne )?so\b|non si sa\b|(?<!ci )(?<!ce )(?<!si )(?<!se )(?<!la )(?<!lo )vediamo\b(?!ci)|devo (?:sentire|vedere|"
                    r"chiedere|controllare)|"
                    r"dipende|forse|può darsi|ci penso(?! io)|se riesco|chissà|ci organizziamo|decidiamo|ne riparliamo|ci aggiorniamo|richiam(?:o|iamo)\b(?!.*\|)|"
                    r"ci sentiamo(?! (?:\||domani|alle))|sentiamoci(?! \|))", re.I)
_CALLED_OFF = re.compile(r"\b(?:salta tutto|salta|è saltat\w|annull\w+|disdett\w|disdic\w+|disdire|non se ne fa)\b"
                         r"|\b(?:rimandat|rinviat|spostat)\w\b(?=.*\|)(?!.*\b(?:a|al|all'|alle|per)\s*\|)", re.I)
_PUT_OFF = re.compile(r"\b(?:rimandat|rinviat|spostat)\w\b", re.I)  # with no new day in the whole sentence
_NO = re.compile(r"\bnon\s+(?:(?:mi|ti|ci|vi|si|ce la|lo|la)\s+)*(?:(?:posso|possiamo|riesco|riusciamo)(?!\s+(?:a\s+)?(?!ven|ess|ved|pass|and|usc|"
                 r"arriv|far)\w+[aei]r(?:e|[lnmtcs]\w+)\b)|faccio|facciamo|vengo|veniamo|viene|"
                 r"vado|andiamo|passo|passiamo|vediamo|sentiamo|troviamo|se ne parla|fa più)\b"
                 r"|\bnon (?:ci sono|ci siamo|è possibile|ho (?:più )?(?:tempo|voglia))\b"
                 r"|\b(?:impossibile|sono via|siamo via|(?:ho|abbiamo) (?:già|da fare|un (?:altro )?impegno|altri impegni|una cosa)|"
                 r"è un casino|sono incasinat\w|un'altra volta|lascia(?:mo)? (?:stare|perdere)|allora niente(?!\s+\w)|neanche|nemmeno|(?:proprio|"
                 r"direi di|mi sa di|credo di|temo di|meglio di) no)\b"
                 r"|^\W*(?:(?:eh|ah|oh|ma|mah|beh|guarda|senti|purtroppo|mi dispiace)\W+)*no+\W*(?:(?:guarda|grazie|dai|mi dispiace|purtroppo|"
                 r"aspetta|niente)\W*)*$"
                 r"|\|\s*(?:no|niente)\b|^\W*niente\s", re.I)
_NOT_THIS = re.compile(r"\b(?:non|invece (?:di|che))\s+(?:(?:è|sono|più|per|di|a|al|alle)\s+)*\|", re.I)  # «non oggi», «non è più martedì»
# busy at that time, said as an answer: «sabato sono dai miei», «alle tre ho la bimba a nuoto», «sabato lavoro»
_BUSY = re.compile(r"\b(?:ho|abbiamo|lavor\w+|parto|partiamo|dormo|(?<!ci )(?:sono|siamo)(?!\s+(?:da (?:te|voi|lei)|sotto|lì|là|liber\w|dispon\w+|"
                   r"pront\w)))\b", re.I)
_YES = re.compile(r"^\W*(?:(?:eh|ah|ma|e|beh|oh|dai|allora|ecco|mah|uh)\W+)*(?:s[iì]\b|ok\w*|va\s+ben\w*|vabb[eè]|perfett\w+|cert\w+|volentieri\w*|"
                  r"d'accordo|dai\b|andata|affare fatto|ben[ei]\w*|ottim\w+|fatt[oa]\b|conferm\w+|con piacere|come no|"
                  r"assolutamente|senz'altro|sicur\w+|giusto|esatt\w+|daje|yes|aggiudicat\w|per (?:me|noi) (?:s[iì]|va|ok)|anche per (?:me|noi)|"
                  r"anch'io|anche io|pure io|contaci|a (?:\||stasera|dopo)|vada\b|nessun problema|non c'è problema|non vedo l'ora|"
                  r"(?:buona|bella|bellissima|ottima) idea|che bello|evviva|ricevuto|così facciamo|facciamo così|accett\w+)"
                  r"|\|\s*(?:s[iì]|ok|va ben\w*|perfetto)\b", re.I)
# a yes only to who comes here («l'idraulico può venire venerdì alle nove»: «menomale»; of an office open tomorrow, or of
# the rain, it is relief), and only to an hour that is offered («c'è un posto domani alle tre»: «prendilo!»)
_GLAD = re.compile(r"^\W*(?:(?:eh|ah|ma|e|beh|oh|dai|ecco|uh)\W+)*(?:meno ?male\b(?! che)|finalmente\W*$)", re.I)
_TAKE_IT = re.compile(r"^\W*(?:(?:eh|ma|e|beh|oh|dai|sì)\W+)*prendi(?:lo|la)\b", re.I)
_A_PLACE = re.compile(r"\b(?:posto|buco|tavolo|appuntamento)\b", re.I)
# the speaker takes part: stronger than a «sì», it also takes up what was only news («nonna ha la visita…», «la porto io»)
_JOIN = re.compile(r"\b(?:(?:la|lo|li|le|l'|ti|vi|ci)\s*(?:porto|portiamo|accompagno|accompagniamo|vado|andiamo|vengo|veniamo|raggiungo|aspetto|"
                   r"aspettiamo)|"
                   r"(?:vengo|veniamo|vado|andiamo)\s+(?:anch'io|anche noi|io|noi|pure io|a prender\w+)|(?:io )?ci (?:sto|sono|siamo|sarò|"
                   r"saremo)(?! \w+ti\b)|"
                   r"non (?:manco|mancherò|manchiamo)|(?:me l[ao] |lo |la )?segno|segnato|prendo nota|riesco|mi organizzo|mi libero|"
                   r"arriv(?:o|iamo)|prenoto|ci penso io|port(?:o|iamo) (?:io )?(?:il|la|le|i|l'|un|una)\b|resto a casa)\b", re.I)
_WHEN = re.compile(r"\b(?:(?:a|per|verso|da)\s+che\s+or[ae]|che ora(?!\s+(?:è|sono)\b)|quando(?: è)?|quand'è|che giorno|dove)\b", re.I)
_ASKS = re.compile(r"^\W*(?:(?:e|ma|allora|senti|scusa|però)\W+)*(?:(?:a|per|verso|da)\s+che\s+or[ae]|quando\b(?!\s+\w+(?:o|iamo)\b)|dove|"
                   r"ti va|vi va|ti andrebbe|che ne dic\w+|che ne dite|ci stai|ci state)\b", re.I)
# «quando hai posto?», «quando posso venire?»: what is asked is an appointment, not when something happens
_WHEN_FREE = re.compile(r"\bquando\s+(?:(?:hai|ha|avete|avresti|avrebbe|avreste)\s+(?:un\s+)?(?:posto|buco|tempo)|(?:posso|possiamo|potrei|puoi|può|potete)\s+"
                        r"(?:venire|passare|portar\w+|ricever\w+|far\w+|vener\w+)|riesc\w+|(?:sei|siete|è)\s+liber\w)", re.I)
_TAG = re.compile(r"^\W*(?:ok|okay|va bene(?: a tutti| per te| per voi)?|no|vero|giusto|d'accordo|ti va(?: bene)?|vi va(?: bene)?|ci stai|"
                  r"che (?:ne )?dici|che (?:ne )?dite|ti torna|ce la fai|puoi|riesci|ci sei|sei dei nostri|allora)\W*$", re.I)
_FREE = re.compile(r"\bè (?:a|in) casa\b|\b(?:che|cosa)\s+(?:fai|fate|facciamo|si fa|hai|avete)|\bsei\s+(?:liber|occupat|impegnat|in giro|a casa)|"
                   r"\bsiete\s+(?:liber|"
                   r"a casa)|\bhai\s+(?:da fare|impegni|tempo|programmi|qualcosa)|\bci\s+(?:sei|siete)\b|\blavori\b|\bti va\b|\bpuoi\b|"
                   r"\briesci\b", re.I)

# words that say nothing by themselves around a day and an hour: with only these a clause is «alle cinque, dai»
_PLAIN = set("""sì si no ok okay va vada bene ben benissimo benone perfetto ottimo allora dai e ed o ma però anzi meglio
facciamo famo fare facciamolo può per la le il lo i gli un una uno al alla allo alle all ai a ad da dal dalla di del della in
nel su con tipo verso circa intorno attorno magari più presto prestissimo tardi prima dopo io tu noi voi me te ci c'è siamo sono
sarà saranno sia vi mi ti posso possiamo riesco riusciamo libero liberi libera disponibile quindi confermo confermato confermiamo
confermata d'accordo ecco senti senta guarda guardi scusa grazie mille prego certo certamente volentieri eh ah oh boh mah beh direi
penso credo solito solita stesso stessa posto ora ore orario anche pure solo proprio esatto giusto così quello quella questa questo
questi mese ce ne già buono buona comodo invece poi raccomando puntuale puntuali tutti tutte entrambi ragazzi amore mamma
papà nonno nonna signora signor capo cara caro tesoro altrimenti almeno segno segna segniamo segnato mettiamo diciamo fissiamo
fissato fissata fissa prenotato prenotata spostato spostata spostiamo spostare rimandato rimandata anticipiamo cambiamo cambiato
primo prossimo prossima giorno punto potremmo spaccate massimo esattamente aspetta aspettiamo sto stai stanno essere lì là qui qua
devo dobbiamo preferisco vabbè vediamo sta stiamo ormai fine rimane rimaniamo restiamo insieme quanto che era meno
finalmente aò ciò uffa arrivo arriviamo arrivi oppure se non bella bello ciao salve pronto buongiorno buonasera
arrivederci sempre hanno detto dicono possibile inizia comincia accordo raga ragazze gente ehi uè delle l'hanno l'ho l'abbiamo
invece ar er der ner veramente effettivamente realtà ragione infatti appunto po' vado vai davanti fuori dentro sotto direttamente""".split())
_PLACE_OF = r"(?:davanti|sotto|fuori|dentro|vicino|dietro|di fronte|presso|accanto|lì|là|qui|qua)"
_WHERE = re.compile(
    rf"\b(?:{_PLACE_OF}\s+(?:(?:al|alla|allo|ai|a|la|lo|il|le|i|da|dal|dalla)\s+|(?:all'|l'|dall')\s*)?|(?:al|alla|allo|ai|in|a|da|dal|dalla|dallo|"
    r"dai|nel|nella|sul|sulla)\s+|(?:all'|dall'|nell'|sull')\s*)(?:casa\s+(?:di\s+|del\s+|della\s+)?|vecchi[oa]\s+|nuov[oa]\s+|solit[oa]\s+|"
    r"stess[oa]\s+|"
    r"san\s+|santa\s+|via\s+|piazza\s+)?(?!\|)[\w']+(?:\s+(?:(?:di|del|della|dei|degli|delle|da|san|santa|via)\s+)+[\w']+)?"
    r"(?:\s+(?:mia|tua|sua|nostra|vostra|mio|tuo|nostro|medico|dentistico|parrocchiale))?", re.I)

# ---- what the plan is --------------------------------------------------------------------------------------------

# whom one goes to, or who comes home: «ho il dentista», «viene l'idraulico»
_PERSON = (r"(?:dentist[ai]|igienista|dottor(?:e|essa)|medico|pediatra|oculista|cardiolog[oa]|dermatolog[oa]|ginecolog[oa]|ortopedic[oa]|"
           r"fisioterapista|fisiatra|psicolog[oa]|psichiatra|\w*terapeuta|nutrizionista|dietolog[oa]|logopedista|otorino|urolog[oa]|"
           r"neurolog[oa]|endocrinolog[oa]|allergolog[oa]|podolog[oa]|osteopata|ostetrica|veterinari[oa]|parrucchier[ea]|barbiere|"
           r"estetista|tatuatore|meccanico|gommista|carrozziere|elettrauto|commercialista|notaio|avvocat[oa]|geometra|architett[oa]|"
           r"assicuratore|consulente|idraulico|elettricista|tecnic[oi]|murator[ei]|imbianchin[oi]|falegname|giardiniere|fabbro|"
           r"caldaista|antennista|perito|corriere)")
# an appointment by itself: «la visita è giovedì alle dieci» is enough
_SURE = (r"(?:visita|ecografia|risonanza|tac|radiografia|lastr[ae]|analisi|esami del sangue|prelievo|vaccin\w+|tampone|mammografia|"
         r"\w+scopia|elettrocardiogramma|operazione|intervento|ricovero|day hospital|\w*terapia|sedut[ae]|iniezion[ei]|puntur[ae]|"
         r"medicazione|pulizia dei denti|agopuntura|massaggi\w*|ceretta|tatuaggio|revisione|tagliando|rogito|firma|patronato|caf|trasloco|"
         r"sopralluogo|consegna|(?<!sala )riunion[ei]|meeting|call|videochiamata|videocall|videoconferenza|colloqui[o]?|appuntament[oi]|incontro|"
         r"presentazione|demo|lezion[ei]|ripetizion[ei]|esam[ei]|interrogazione|laurea|assemblea|consiglio di (?:classe|istituto)|"
         r"ricevimento|seminario|webinar|formazione|udienza|concorso|provino|saggio|recita|prove|catechismo|compleanno|festa|"
         r"matrimonio|battesimo|comunione|cresima|funerale|anniversario|addio al (?:nubilato|celibato)|inaugurazione|grigliata|"
         r"pizzata|cenone|rimpatriata|picnic|gita|escursione|allenamento)")
# done together or by who speaks: said with a day and an hour, it is a plan («sabato alle otto pizza»)
_SHARED = (r"(?:cena|pranzo|desinare|colazione|aperitivo|apericena|merenda|caffè|gelato|pizza|sushi|birr(?:a|etta)|kebab|calcetto|padel|tennis|"
           r"palestra|piscina|nuoto|pilates|yoga|zumba|danza|corsa|allenamento|biciclettata|(?<=in )bici|bocce|bowling|burraco|scacchi|"
           r"(?<=a )carte|tombola|campo (?:da|di) \w+|uscita|passeggiata|camminata|nuotata|giro (?=in |a |al ))")
# anyone's, or on television: someone must say «ci andiamo», «vengo», «ho i biglietti»
_PUBLIC = (r"(?:partita|calcio|gara|torneo|basket|pallavolo|volo|treno|aereo|traghetto|pullman|concerto|spettacolo|mostra|messa|corso|test|"
           r"mercato|mercatino|fiera|sagra|maratona|evento|conferenza|film)")
_PLACE = (r"(?:cinema|teatro|museo|mare|montagna|lago|stadio|terme|discoteca|karaoke|ristorante|pizzeria|trattoria|banca|biblioteca|"
          r"ospedale|aeroporto|porto|stazione|tribunale|comune|scuola|posta|spiaggia|parco|chiesa|bar|piazza|centro|ufficio|campo|università|"
          r"fermata|parcheggio|rifugio|oratorio|municipio|supermercato|studio|mensa)")
_STOP = (r"(?:che|chi|e|ed|o|ma|se|di|a|da|in|con|su|per|tra|fra|alle|verso|quando|perché|così|poi|è|sono|sarà|ho|hai|abbiamo|ce|ci|mi|ti|vi|si|"
         r"direi|va|vado|vieni|"
         r"venite|andiamo|facciamo|non|quindi|però|allora|dai|ok|tu|io|noi|voi|lui|lei|loro|me|te|sì|no|tutti|qui|qua|lì|là|più|ciò|insieme|"
         r"amore|grazie|possiamo|posso|puoi|fissat[oa]|spostat[oa])\b")
_HEAD = (r"(?:(?:il|lo|la|i|gli|le|un|uno|una|altr[oaie]|mio|mia|miei|mie|tuo|tua|tuoi|tue|suo|sua|nostr[oaie]|vostr[oaie]|tutt[oaie]|quest[oaie]|"
         r"nuov[oaie]|prim[oa]|ultim[oa]|signora?|dottor|dottoressa|professor\w*|zi[oa]|nonn[oa]|don|san|santa|fine|via|amic[oa])\s+|(?:l|un)'\s*)*")
# never an article alone («pizza con i»); «con i ragazzi» is who comes, «ciao ragazzi» is who one speaks to
_NAME = rf"{_HEAD}(?!{_STOP}|(?:il|lo|la|i|gli|le|un|uno|una|l)\b|(?<!i )ragazzi\b)[\wàèéìòù-]+(?:\s+(?-i:[A-ZÀ-Ý])[\wàèéìòù-]+)?(?:\s+e\s+(?-i:[A-ZÀ-Ý])[\wàèéìòù-]+)?"
_OF = (rf"(?:\s+(?:di|del|della|dello|dei|degli|delle|con|col|coi|dal|dalla|dallo|dai|dagli|dalle|da|per)\s+{_NAME}|"
       rf"\s+(?:dell'|dall'|all'|d')\s*{_NAME}|\s+a casa (?:di|del|della) {_NAME}|\s+(?:medic[oa]|aziendale|sportiv[oa]|oculistica|dentistica|"
       rf"fiscale)\b)")
_THING = re.compile(rf"(?<!\w)(?:(?P<person>{_PERSON})|(?P<sure>{_SURE})|(?P<shared>{_SHARED})|(?P<public>{_PUBLIC})|"
                    rf"(?P<place>{_PLACE}))(?![\w'])(?P<of>{_OF}{{0,2}})", re.I)
_NOT_ME = re.compile(r"\s+(?:da|con|per|di|a)\s+(?:me|te|noi|voi|lui|lei|loro|qualcuno|casa)\b.*", re.I)
# not what the plan is: «dopo la messa», «niente partita», «quello della gita»
_ASIDE = re.compile(r"\b(?:niente|dopo|durante|prima|senza|pausa|di|del|della|dello|dei|degli|delle|dell')\s*(?:(?:la|il|lo|le|i|un|una)\s+|"
                    r"l')?$", re.I)
_TO = re.compile(r"\b(?:a|al|allo|alla|in|per|da|dal|dalla|dallo|dai|dalle)\s+$|\b(?:all'|dall'|per l')$|\bper (?:il|la|lo|le|i)\s+$", re.I)

# who does it: the speakers («ci vediamo», «vengo», «vieni», «si parte», «mi riceve»)
_MEET = re.compile(r"\b(?:(?:ci|ce|se)\s+(?:si\s+|s')?(?:ri|r)?(?:vediamo|vedemo|vedremo|troviamo|trovemo|troveremo|incontriamo|incontreremo|"
                   r"becchiamo|ritroviamo)|ci\s+(?:si\s+|s')(?:vede|trova|incontra|becca|rivede|ritrova)|"
                   r"(?:ri)?(?:vediamoci|troviamoci|incontriamoci|becchiamoci|ritroviamoci|vederci|incontrarci|trovarci|beccarci)|"
                   r"ci (?:possiamo|potremmo|dobbiamo|vogliamo) (?:vedere|incontrare|trovare)|usciamo|si esce|mi vedo con)\b", re.I)
_COME = re.compile(r"\b(?:vengo|veniamo|vieni|venite|venga|verr[òo]|verremo|venire|(?<!\bun )(?<!\bdi )(?<!\bal )(?<!\bil )passo|"
                   r"passiamo(?! (?:all[ao]|al|ad)\b)|(?<!\blo )(?<!\bla )passi(?!\s+(?:(?:il|lo|la|i|gli|le|un|una|quel\w*|del\w*)\s|l'))|passate|passer[òo]|"
                   r"passeremo|passare|andiamo|andiamoci|andremo|si va|si parte|(?:ti|vi|la|le|l')\s*(?:aspetto|aspettiamo|raggiungo|raggiungiamo|"
                   r"porto|accompagno)|"
                   r"porto|portiamo|porti|portate|accompagno|accompagniamo|accompagni|accompagnate|partiamo|partiremo|siamo (?=(?:tutti\s+)?(?:a|al|"
                   r"da|dai|dal|alla)\b)|(?<!ci )sono (?=da\b)|"
                   r"sar(?:ò|emo) (?=da\b)|passa(?:no)? (?:da|a prender)|stai pront\w)\b", re.I)
# «mangiamo», «aiutiamo», «guardiamo»: what «noi» do, except thinking, staying, working
# for someone of one's own: «porto la bimba in piscina», «accompagno mamma dal dottore»
_ERRAND = re.compile(r"(?<!\bti )(?<!\bvi )\b(?:porto|portiamo|accompagno|accompagniamo)\s+(?:(?:il|lo|la|i|gli|le|mi[oae]i?|nostr[oaie])\s|l'|"
                     r"mamma\b|papà\b|nonn[oa]\b)", re.I)
_WE = re.compile(r"\b(?!(?:s|abb|sapp|vogl|poss|dobb|cred|pens|sper|dic|parl|ved|sent|mett|facc|st|rest|riman|torn|dorm|svegl|alz|lavor|chiud|apr|"
                 r"ricord|conosc|cap|aspett|chiam|ricev|offr|propon|continu|prosegu|salut|ringraz|scus|ten|lasc|d|am|od|pagh|scopr|ripart)iamo)"
                 r"\w{2,}iamo(?:ci)?\b|\bsi (?:mangia|gioca|cena|pranza|beve|balla|festeggia|corre)\b|\b(?:magnamo|annamo|giocamo)\b", re.I)
# «torniamo in palestra?», «torniamo dal dentista»: to it again; not back from the sea, nor to every day's places
_AGAIN = re.compile(rf"\b(?:ri)?torniamo\b(?!.*\bda(?:l|llo|lla|i|gli|lle)?\s(?!{_PERSON}))(?!.*\b(?:dall'|a scuola|in ufficio))", re.I)
_GO = re.compile(r"\b(?:vado|vai|andr[òo]|(?:possiamo|potremmo|vogliamo|va di|vorrei|volevo|dovrei) andare)\b", re.I)
_SEE = re.compile(rf"\b(?:vedo|incontro)\s+(?P<who>(?:(?:il|la|i|le|gli|mio|mia|miei|mie|zi[oa]|nonn[oa])\s+)*(?:(?-i:[A-ZÀ-Ý])\w+|sorella|fratello|"
                  rf"cugin[oa]|capo|amic\w+|colleg\w+|client\w+))", re.I)
_CALL = re.compile(r"\b(?:(?:ti|vi|la|lo|le|gli|mi) (?:ri)?(?P<video>video)?(?:chiamo|chiami|telefono|telefoni|chiamiamo|chiamano|chiama)|"
                   r"(?:ri)?(?:video)?chiam(?:ami|atemi|iamoci)|"
                   r"(?:ci|ce|se) (?:ri)?(?:sentiamo|sentimo|chiamiamo|videochiamiamo)|(?:ri)?sentiamoci|telefonami)\b", re.I)
_HAVE = re.compile(r"\b(?:(?:ce l'|c'|ci )?ho|(?:ce l'|c'|ci )?abbiamo|hai|avete|avrò|avremo|m[ie] hanno (?:dato|fissato|messo|spostato)|"
                   r"ci hanno (?:dato|fissato)|"
                   r"(?:ri)?(?:inizi|cominci)(?:o|amo)|prenoto|prenotiamo|facciamo|facciamoci|famo|faccio|farò|faremo|fare|prendo|prendiamo|"
                   r"prendiamoci|prendere|beviamo|"
                   r"beviamoci|organizziamo|ti va|vi va|ti andrebbe|mi tocca|prenotare|fissare|c'è|ci sarà|chiam(?:o|avo) per|vorrei|"
                   r"volevo)(?!\w)", re.I)
_GAVE = re.compile(r"\b(?:m[ie]|ci) (?:ha (?:dato|fissat[oa]|mess[oa]|spostat[oa]|pres[oa]|prenotat[oa])|danno|propon(?:e|gono)|offrono)\b", re.I)
# «ho il concorso», «abbiamo le prove»: any thing one has at an hour, but not «ho una cosa», «ho la macchina»
_OWN = re.compile(rf"\b(?:ho|abbiamo|avrò|avremo)\s+(?:(?:poi|anche|pure)\s+)?(?P<what>(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|(?:l|un)'\s*)"
                  r"(?!altr|cos|impegn|problem|sonn|fam|macchin|temp|febbr|mal|dubb|ide[ae]|svegli|turn|cas[ae]|figli|fratell|sorell|marit|mogli|"
                  r"amic|"
                  r"colleg|numer|foto|sacc|po'|buc|mezz|or[ae]\b|minut|giorn|settiman|mes[ei]|ann[oi]|vit[ae]|test[ae]|pied|ginocch|schien|telefon|"
                  r"cellular|computer|chiav|sold|bigliett|can[ei]|gatt|volt|ragion|sensazion|impression|vogli|forz|scus|mod[oi]|post|fil[ae]|libr|"
                  r"qualc|bimb|bambin|piccol|appartament)"
                  rf"{_NAME}(?:{_OF}){{0,2}})", re.I)
_HERE = re.compile(r"\b(?:da|a casa) (?:me|te|noi|voi|mia|tua|nostra)\b", re.I)
_HOME = re.compile(r"\b(?:viene|vengono|arriva|arrivano|passa|passano|verrà|verranno|passerà|arriverà|"
                   r"(?:può|possono|potrebbe|potrebbero|riesce a|riescono a) (?:venire|passare))\b", re.I)
# somebody does it to or for who speaks: «il direttore mi riceve», «ci fanno vedere la casa», «me la porta lunedì»
_TO_ME = re.compile(r"\b(?:(?:mi|ti|ci|vi)|(?:me|te|ce|ve)\s+(?:l[aeio]|ne)|(?:me|te|ce|ve)\s+l')\s*(?!pare\b|sembra|serv|piac|interess|manc|bast|"
                    r"convien|dic|dispiac|"
                    r"import|capit|succed|cost|ricord|rest|riman|vuol|mett|sa\b|dà\b|è\b|era\b|ha\b|hanno\b|fa(?:nno)? (?:male|paura|schifo|ridere)|"
                    r"chiede|sta\b|stanno)"
                    r"(?:riceve|visita|opera|fa(?:nno)?|porta|aspetta|consegna|monta|installa|ripara|sistema|accompagna|vede|dà|danno|manda|ritira|"
                    r"controlla|"
                    r"taglia|chiama|passa|viene|vengono|raggiung[ea]|insegna|interroga|esamina)(?:no|nno)?\b", re.I)
_HELP = re.compile(r"\b(?:mi|ci)\s+(?:(?:dai|date|daresti|dareste) una mano|aiut(?:i|ate|eresti|ereste))\b", re.I)
# an event with a name of its own: «la prova dell'abito è |», «l'atto è fissato per |»
_IT_IS = re.compile(rf"^\W*(?:(?:e|ma|allora|guarda|senti|oh|ah)\W+)*(?P<what>(?:(?:il|lo|la|un|una)\s+|l'\s*|un'\s*){_NAME}(?:{_OF}){{0,2}})\s+(?:è|"
                    rf"sarà)\s+(?:(?:per|a)\s+)?\|", re.I)
_BRING = re.compile(rf"\b(?:mi |ci |vi |ti )?(?:consegnano|consegna|montano|installano|portano|(?:può|possono|riescono a) (?:consegn|mont|install|port)are)\s+(?P<what>(?:(?:il|lo|la|i|gli|le)\s+|"
                    rf"l')\s*{_NAME})", re.I)
_FOR_ME = re.compile(rf"\b(?:mi|ci)\s+(?:fai|fate|faresti|fareste|farebbe)\s+(?P<what>(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|(?:l|un)'\s*)"
                     rf"(?!favor|piacer|cortesi|fischi|squill|regal|ide[ae]\b|cenn)"
                     rf"{_NAME}(?:{_OF})?)", re.I)
_MUST = re.compile(r"\b(?:devo|dobbiamo|devi|dovete|bisogna)\s+(?P<do>(?:andare|portare|passare|chiamare|telefonare|ritirare|prendere|"
                   r"accompagnare|vedere|incontrare|consegnare|pagare|essere|venire|fare)\b)", re.I)
_ROUTINE = re.compile(r"\b(?:a letto|a dormire|a casa(?!\s+(?:di|del|sua|mia|tua|nostra|vostra))|al lavoro|a lavorare|a lavoro|in bagno|a nanna|"
                      r"fuori il cane|doccia|la spesa|le pulizie|il bucato|la lavatrice)\b", re.I)
# somebody to pick up, and who does it: «mio fratello atterra alle sei», «lo vai a prendere?»
_PEOPLE = (rf"\b(?:(?:il|la|i|le|gli|mi[oa]|miei|mie|tu[oa]|nostr[oaie])\s+)*(?!{_STOP})(?:(?-i:[A-ZÀ-Ý])\w+|mamma|papà|nonn[oaie]|zi[oaie]|fratell[oi]|"
           r"sorell[ae]|cugin[oaie]|figli[oae]?|nipot[ei]|bimb[oaie]|bambin[oaie]|ragazz[oaie]|marito|moglie|suocer[oaie]|cognat[oaie]|amic\w+|miei)")
_COMES = r"(?:torna(?:no)?|arriva(?:no)?|atterra(?:no)?|sbarca(?:no)?|esc(?:e|ono))"
_BACK = re.compile(rf"(?P<who>{_PEOPLE})\s+{_COMES}\b|\b{_COMES}\s+(?P<whom>{_PEOPLE})\b", re.I)
_FETCH = re.compile(r"\bl[oaie] (?:vado|vai|andiamo|andate|passi) (?:io |tu |noi |voi )?a prendere\b|"
                    r"\b(?:vado|vai|andiamo|andate|passi|andare|passare) (?:io |tu |noi |voi )?a prenderl[oaie]\b", re.I)
_LANDING = re.compile(r"\b(?:atterr(?:o|iamo)|arriv(?:o|iamo)|torn(?:o|iamo) (?:da|dal|dalla|dall'))\b", re.I)
_TO_DO = re.compile(rf"\b(?:a|fanno|fa)\s+(?P<do>(?!mangiare\b|trovar|prender)\w{{2,}}(?:are|ere|ire|rre))\b(?P<what>\s+{_NAME}(?:{_OF})?)?", re.I)
_AT = re.compile(rf"\b(?P<at>da|dal|dalla|dallo|dai|dagli)\s+(?P<who>{_NAME})", re.I)
_FOR = re.compile(rf"\bper\s+(?=(?:il|lo|la|i|gli|le|un|una)\s|l')(?P<what>{_NAME}{_OF}?)", re.I)
_WITH = re.compile(rf"\bcon\s+(?P<who>{_NAME})", re.I)
_SPOT = re.compile(rf"\b(?P<at>(?:davanti (?:al|alla|allo)|sotto|al|alla|allo|in|nel|nella)\s+{_PLACE}\b(?:\s+(?-i:[A-ZÀ-Ý])\w+)?)", re.I)
_IN_FRONT = re.compile(r"\b(?:davanti|di fronte|sotto|fuori)\s+(?:al|alla|allo|all'|a|da|dal|dalla|casa|il|la|l')", re.I)
_VAGUE = {"me", "te", "lui", "lei", "noi", "voi", "loro", "casa", "solo", "sola", "tutti", "momento", "resto", "forza", "favore", "ora",
          "bene", "mattina", "giorno", "volta", "cosa", "fine", "prima"}

# what a plan still needs before Mingo may ask
NOTHING, HOUR, YES, JOIN = range(4)  # nothing; a day and an hour with it; a yes; someone here who takes part


def _title(said: str) -> str:
    """The words of a title as they are read alone: «la riunione» → «Riunione»."""
    said = re.sub(r"^(?:(?:il|lo|la|i|gli|le|un|uno|una)\s+|(?:l|un)'\s*)", "", said.strip(" ,.;:!?|"), flags=re.I)
    said = re.sub(r"\s+", " ", said).strip()
    return said[:1].upper() + said[1:]


def _of(thing: str) -> str:
    """«il divano» → «del divano», «la lavatrice» → «della lavatrice»: for «Consegna …»."""
    for article, joined in (("il ", "del "), ("lo ", "dello "), ("la ", "della "), ("l'", "dell'"), ("i ", "dei "), ("gli ", "degli "), ("le ", "delle ")):
        if thing.lower().startswith(article):
            return joined + thing[len(article):]
    return "di " + thing


def _left(text: str) -> list[str]:
    """The words of a clause that are neither plain talk nor a place: any means it is about something else."""
    text = re.sub(r"\b(?:in|siamo|saremo|siete|per)\s+\d+\b|\bè\s*(?=\||ok\b|perfett|meglio|buon|comod|liber|troppo|(?:a|alle|in|al|da|dal|"
                  r"per) )", " ",
                  _WHERE.sub(" ", _WHEN.sub(" ", text)))
    return [w for w in re.findall(r"[^\W_]+(?:'[^\W_]+)?'?", text.lower()) if w not in _PLAIN and w.rstrip("'") not in ("l", "un", "dell", "c", "all")]


def _what(text: str) -> tuple[str, int, int, bool] | None:
    """What a clause plans: (title, how much it says: 0 nothing, 1 a meeting … 3 what it is, what it still needs, whether
    it is a plan even before a day or an hour is said); None when it plans nothing. `text` has its day and its hour out
    already («ho il dentista |»)."""
    things = [m for m in _THING.finditer(text) if not _ASIDE.search(text[:m.start()])]
    named = next((m for m in things if not m.group("place")), None)  # «ci vediamo a cena al ristorante»: the dinner
    thing = named or (things[0] if things else None)
    title = _title(_NOT_ME.sub("", thing.group(0))) if thing else ""
    whose = bool(thing and re.search(r"\s(?:da|dai|dal|dalla|con|di)\s", thing.group("of")))
    reason = _FOR.search(text)
    reason = _title(reason.group("what")) if reason and reason.group("what").split()[-1].lower() not in _VAGUE else ""
    routine = _ROUTINE.search(text) and not re.search(r"\b(?:ci andiamo|andiamo insieme|con (?:me|te|noi|voi))\b", text, re.I)
    at = _AT.search(text)
    at = _title(f"{at.group('at')} {at.group('who')}") if at and at.group("who").lower() not in _VAGUE else ""
    do = _TO_DO.search(text)
    do = _title(do.group("do") + do.group("what")) if do and do.group("what") else ""
    spot = _SPOT.search(text)
    meeting = f"Incontro {spot.group('at')}" if spot else "Incontro"
    meet, come = _MEET.search(text), _COME.search(text) or thing and _AGAIN.search(text)
    if meet or (come and not routine):
        # «ci vediamo davanti alla scuola», «ti aspetto, dottoressa»: where, or who, not what
        if thing and not (thing.group("place") and (meet or not _TO.search(text[:thing.start()]))) \
                and not (thing.group("person") and not _TO.search(text[:thing.start()]) and not _HOME.search(text)):
            return title, 3, NOTHING, True
        if reason or do:
            return reason or do, 3, NOTHING, True
        if re.search(r"\ba (?:mangiare|pranzo|cena)\b", text, re.I):
            return "Mangiare", 2, NOTHING, True
        town = re.search(r"\bandiamo (a\s+[A-Z]\w+)", text)
        if town or at:
            return _title(town.group(1)) if town else at, 2, NOTHING, True
        who = _WITH.search(text)
        if who and who.group("who").lower().split()[-1] not in _VAGUE:
            return "Incontro con " + who.group("who").strip(), 2, NOTHING, True
        return meeting, 1, NOTHING, True
    if _FETCH.search(text):
        return "Incontro", 1, HOUR, True
    call = _CALL.search(text)
    if call:
        return "Videochiamata" if call.group("video") else "Chiamata", 2, NOTHING, True
    see = _SEE.search(text)
    if see:
        return "Incontro con " + see.group("who"), 2, NOTHING, True
    for_me = _FOR_ME.search(text)
    if for_me:
        return _title(for_me.group("what")), 3, YES, True  # «mi fai la piega sabato?»
    must = _MUST.search(text)
    if must:
        verb = must.group("do").lower()
        if thing and verb in ("andare", "passare", "essere", "venire", "fare", "portare"):
            return title, 3, NOTHING, True
        if verb == "essere":
            return meeting, 1, HOUR, False  # «dobbiamo essere lì alle cinque»
        said = re.match(rf"\w+\s+{_NAME}(?:{_OF})?", text[must.start("do"):], re.I)
        return (_title(said.group(0)), 3, NOTHING, True) if said and verb not in ("andare", "passare", "essere", "venire", "fare") else None
    bring = _BRING.search(text)
    if bring:
        return "Consegna " + _of(bring.group("what").strip()), 3, NOTHING, True
    if _HOME.search(text) and not _TIMETABLE.search(text) and not re.search(r"\bpart(?:e|ono)\b", text, re.I):
        if thing and (_MEAL.search(thing.group(0)) or thing.group("person") and not _TO.search(text[:thing.start()])):
            return title, 3, NOTHING, True  # «viene l'idraulico», «i miei vengono a pranzo»
        return title if named else reason or "Incontro", 3 if named or reason else 1, YES, False
    if not thing and re.search(r"\b(?:prenot(?:are|o|iamo)|un tavolo|tavolo per)\b", text, re.I):
        return ("Tavolo" if "tavolo" in text.lower() else "Prenotazione") + (f" d{at[1:]}" if at else ""), 2, HOUR, True
    given = _GAVE.search(text) and next((m for m in things if m.group("sure")), None)
    if given:
        return _title(_NOT_ME.sub("", given.group(0))), 3, NOTHING, True  # «il dottore mi ha fissato la risonanza |»
    if thing and _HAVE.search(text):
        public = thing.group("public") and re.search(r"\bc'è\b", text, re.I) and not whose
        return (title, 3, JOIN if public else NOTHING, not public) if not re.search(r"\bnon (?:c'è|ho|abbiamo|hai)\b", text, re.I) else None
    if _GO.search(text) and not routine:
        return (title, 3, NOTHING, True) if thing else (do, 3, NOTHING, True) if do else (at, 2, NOTHING, True) if at else \
            (meeting, 1, HOUR, False) if re.search(r"\b(?:lì|là)\b", text) else None  # «dormo da Luca, vado lì alle sette»
    if _HELP.search(text):
        return title or reason or "Incontro", 3 if title or reason else 1, YES, True  # «mi dai una mano sabato col trasloco?»
    own = _OWN.search(text)
    if own:
        return _title(own.group("what")), 3, HOUR, False
    if _WE.search(text) and not routine or _TO_ME.search(text):
        eat = next((name for verb, name in (("mangi", "Mangiare"), ("pranz", "Pranzo"), ("cen", "Cena")) if re.search(rf"\b{verb}", text, re.I)), "")
        name = title or reason or do or eat or at
        return (name or meeting, 3 if title or reason or do else 2 if eat else 1, HOUR if name or spot or _TO_ME.search(text) else YES,
                bool(title and _WHEN.search(text)) or "?" in text and bool(title or re.search(r"\binsieme\b", text, re.I)))
    if named and _SET.search(text):
        return title, 3, NOTHING, False  # «l'assemblea è convocata per |», «la lezione me l'hanno spostata a |»
    if named and re.search(r"\b(?:ha|hanno|avrà|avranno|deve|devono)\b", text, re.I) and not named.group("public"):
        return title, 3, JOIN, False  # «nonna ha la visita»: somebody else's, until someone says «la porto io»
    if named and not _left(_WITH.sub(" ", _THING.sub(" ", text))):
        if named.group("person") and "|" not in text and not re.search(r"\b(?:il|lo|la|dal|dalla)\s+$|'$", text[:named.start()], re.I):
            return None  # «grazie dottore»: whom one speaks to
        if re.search(r"\bva(?:nno)?\s+(?:da|dal|dalla|a|al|alla|in)\b", text, re.I):
            return title, 3, JOIN, False  # «domani alle cinque va dal parrucchiere»: somebody else
        if named.group("public"):
            return title, 3, JOIN if _WHEN.search(text) else YES, False  # «il concerto quand'è?»
        return title, 3, NOTHING if named.group("sure") or named.group("person") or whose else HOUR, "?" in text or bool(_WHEN.search(text))
    if _HERE.search(text) and not _left(_FOR.sub(" ", _THING.sub(" ", text))):
        title = reason or (title if named else "")
        return title or "Incontro", 3 if title else 1, NOTHING, False  # «stasera alle sette da me per la partita», «film da me?»
    if thing and _EVENING.search(thing.group(0)) and re.match(rf"\W*\|\W*{re.escape(thing.group(0))}\W*$", text, re.I):
        return title, 3, HOUR, True  # «giovedì sera teatro»
    is_ = _IT_IS.search(text)
    if is_:
        return _title(is_.group("what")), 3, JOIN, False
    if _IN_FRONT.search(text) and not _left(text):
        return meeting, 1, HOUR, False  # «domani alle nove davanti al cinema»
    if re.match(r"\W*(?:(?:ok\w*|allora|ciao|va bene|sì|perfetto)\W+)*a \|", text, re.I) and not _left(text):
        return "Incontro", 1, YES, False  # «a giovedì»
    if _LANDING.search(text):
        return "Incontro", 1, JOIN, False  # «atterro venerdì alle dieci»: «vengo a prenderti»
    if reason and "|" in text and not _left(_FOR.sub(" ", text)):
        return reason, 3, YES, False  # «per la grigliata, sabato alle otto»
    return None


# words of who gives or takes a day and an hour, with no name for what: «posso darle giovedì alle nove», «facciamo le sei»
_OFFER = re.compile(r"\b(?:facciamo|famo|vada per|fissiamo|fissat\w|mettiamo|confermatissim\w|conferm\w+|ci (?:sto|sono|siamo|sei|siete)|va ben\w*|"
                    r"perfetto|posso|possiamo|potrei|riesc[io]|riusciamo|puoi|può|liber[oaie]|disponibil\w+|disponibilità|appuntamento|(?:ti|vi|"
                    r"le) va|"
                    r"(?:ho|avrei|c'è|abbiamo|hai|avete|avresti|ha|hanno) (?:un )?(?:posto|buco)|la (?:metto|segno|fisso|aspetto)|le (?:do|dò|fisso|"
                    r"segno)|meglio|segno|segnato|preferisc\w|l[oa] (?:spost|anticip|posticip|rimand)(?:o|iamo)|spostiamol[oa]|volevo dire|intendevo)\b|"
                    r"\b(?:ho|avrei|abbiamo|avremmo) (?:solo |libero |ancora )*(?=\|)", re.I)


# somebody was to book it, and has: «dovevi chiamare il dentista», «già fatto, giovedì alle dieci»
_TO_BOOK = re.compile(r"\b(?:fissare|prenotare|spostare|prendere (?:un |l')?appuntamento|(?:ri)?chiam(?:a|are|ato|i)|telefon(?:a|are|ato)|sentire|sentito)\b", re.I)
_BOOKED_IT = re.compile(r"(?:^\W*(?:sì\W+)?|\b(?:già|appena)\s+)(?:fatto|preso|(?:fissat|prenotat|confermat)[oaie])\b", re.I)
# a question about what was just said, not about something else: «giovedì sera teatro, ti ricordi?», «…, che faccio?»
_ABOUT_IT = re.compile(r"\W*(?:(?:e|ma)\s+)?(?:(?:te lo |ve lo |ti |vi )?ricord(?:i|ate)|(?:che|cosa) (?:faccio|facciamo|(?:gli |le )?(?:dico|rispondo)))\W*", re.I)


# ---- the plan, sentence after sentence -------------------------------------------------------------------------------

def _same_hour(one: str | None, two: str | None) -> bool:
    """«alle 10» and «per le 10» are the same hour, whatever part of the day."""
    a, b = (agenda.TIME_RE.search(x or "") for x in (one, two))
    return one == two or bool(a and b and int(a.group(1)) % 12 == int(b.group(1)) % 12 and a.groups()[1:3] == b.groups()[1:3])


class _Plan:
    def __init__(self):
        self.day = self.time = self.part = None
        self.rough = False  # the day is only about then: «tra due settimane»
        self.times: list[str] = []  # the hours said, in order: «alle sette», «anzi alle otto»
        self.what, self.rank, self.need = "", 0, None  # need None: only a day or an hour so far, and nothing to do
        self.asked = self.yes = self.off = False  # a question still open; someone accepted; a «no», a «ti faccio sapere»
        self.meant = False  # «ci vediamo», «passo da te», «alle cinque ho il dentista»: then the hour is enough, with no day
        self.ours = False  # between who speaks («ci vediamo»), not one's own («ho il dentista»): a «sabato lavoro» stops it
        self.said: list[str] = []
        self.idle = 0
        self.pairs: dict = {}  # the hour said with each day: «lunedì alle nove o mercoledì pomeriggio», «lunedì»

    def agreed(self) -> bool:
        if self.off or self.asked or self.need in (None, JOIN) or not (self.time or self.day and self.part) or not (self.day or self.meant):
            return False
        if not self.time and self.rank < 2 and not self.yes:
            return False  # «ci vediamo domani mattina», with no hour and no answer: a goodbye
        return self.yes or self.need == NOTHING or self.need == HOUR and bool(self.time)

    def take(self, said: dict, clause: str) -> bool:
        """Puts in the day and the hour of a clause; True when one said before changed."""
        before, new = (self.day, self.time, self.part), False
        if said["day"] and said["day"] != self.day:
            new = bool(self.day) and not self.rough  # «tra due settimane c'è il matrimonio, sabato ventuno»
            if not said["time"] and not said["part"] and said["day"] in self.pairs:
                self.time, self.part = self.pairs[said["day"]]
            elif said["time"] and self.day:
                self.part, self.times = None, []
            elif said["part"] and said["part"] not in _MEALS and self.day:
                self.time, self.times = None, []  # «lunedì alle nove oppure mercoledì pomeriggio»: that hour was Monday's
            self.day, self.rough = said["day"], said["rough"]
        if said["part"] and (said["part"] not in _MEALS or not self.part and not self.time):
            self.part = said["part"]
        if said["time"]:
            new = new or bool(self.time) and not _same_hour(self.time, said["time"])
            self.time = said["time"]
            self.times.append(said["time"])
        if self.day:
            self.pairs[self.day] = (self.time, self.part)
        if before != (self.day, self.time, self.part) and clause.strip() not in self.said:
            self.said.append(clause.strip())
        return new

    def name(self, title: str, rank: int, need: int, clause: str) -> None:
        """Puts in what it is: the most telling name wins, and the clause that needs the least."""
        if rank > self.rank or not self.what or title and self.what == "Incontro":  # «ci vediamo?», «alle otto al bar»
            self.what, self.rank = title, max(rank, self.rank)
        self.need = need if self.need is None else min(self.need, need)
        if rank and clause.strip() not in self.said:
            self.said.append(clause.strip())


def _apart(clause: str, said: dict, now: datetime, hour_asked: bool) -> bool:
    """The past, a habit, an «if», what time it is now: nothing of it is a plan."""
    clause = re.sub(r"\b(?:ho|abbiamo) sbagliato\b|\bmi sono sbagliat[oa]\b", " ", clause, flags=re.I)  # just now
    return bool(_PAST.search(clause) or _YEAR.search(agenda.plain(clause)) or _HABIT.search(clause) or _IF.search(clause)
                or not hour_asked and _CLOCK.search(agenda.plain(clause))
                or said["days"] > 1 and re.search(r"\|\s*è\s*\|", said["text"])  # «domani è domenica»
                or re.search(r"\bquest[oa] è \|", said["text"], re.I)  # «questo è il dodici»: the bus
                or now.hour >= 13 and re.search(r"\bstama(?:ni|ttina)\b", clause, re.I))


def _follow(phrases, now: datetime) -> dict | None:
    sentences = _sentences(phrases)
    plan, done = _Plan(), None  # the plan being made, and the last one agreed on before it
    other = ""  # the last question was about something else: "when" of it, or any other thing
    hour_asked = False
    on_air = 0  # sentences since the television or the radio were heard: their «ci vediamo domani» is nobody's here
    story = 0  # sentences since something past was told: «davanti alla stazione, giovedì alle otto» is where it happened
    day, part, there, far = None, None, "", 9  # the last day said, with nothing to do on it, its words, and how many sentences ago
    about, near = "", 0  # who was named a moment ago: «ho chiamato l'idraulico», «e quando viene?»
    to_book, owed = "", 0  # what somebody was to book, a moment ago
    fetch, when, waits = "", {}, 0  # who comes back, and when, a moment ago: nobody's plan, until «lo vai a prendere?»
    for sentence in sentences:
        quoted, sentence = sentence.startswith("»"), sentence.lstrip("» ")
        asks = "?" in sentence[-3:] and not re.match(r"\W*(?:lo )?sai che\b", sentence, re.I) or bool(_ASKS.search(sentence))
        clauses = [c for c in _CLAUSE.split(sentence) if c and re.search(r"\w", c)]
        read = [_slots(c, now, hour_asked or bool(plan.asked and plan.time)) for c in clauses]
        whats = [_what(r["text"]) for r in read]
        dated = any(r["day"] or r["time"] for r in read)
        if _PUT_OFF.search(sentence) and not dated and not asks:
            plan, done = _Plan(), None  # «la riunione è rimandata»
            continue
        # «…, vieni?», «…, a che ora atterri?»: the question is the last clause only; «…, al bar?», «…, ok?»: all of it
        last = len(clauses) - 1
        alone = asks and last > 0 and not _TAG.match(clauses[-1]) and (whats[-1] or _left(read[-1]["text"]))
        media = bool(_MEDIA.search(sentence)) and not _INVITED.search(sentence)
        on_air = 3 if media and not _ABOUT_TV.search(sentence) else max(0, on_air - 1)
        story = 3 if _PAST.search(sentence) or _TOLD_YOU.search(sentence) else max(0, story - 1)
        answer, other, was_asked, hour_asked = other, "", hour_asked, False
        change = _CHANGE.search(sentence) or _RIGHT.search(sentence) and not any(r["time"] and _left(r["text"]) for r in read)
        settled = plan.agreed()
        if plan.need is None and plan.day and any(r["day"] for r in read):
            plan = _Plan()  # «il trentuno dicembre, ultimo giorno»: another day, and nothing to do on that one
        # after a word about something else, only what names it again touches an agreement: its day, «ci vediamo», «anzi»
        closed = settled and plan.idle > 0 and not was_asked and not change and \
            not any(r["day"] and r["day"] == (plan.day or now.date()) or _MEET.search(r["text"]) for r in read)
        # «io una, per la pressione, alle otto»: that hour is of the pill; «e alle undici arriva la spesa»
        stray = settled and not asks and not any(w and (w[3] or w[1] > 1 or plan.rank < 3) for w in whats) and any(_left(r["text"]) for r in read) and \
            not (_YES.search(sentence) or _OFFER.search(sentence) or change or was_asked)
        usual = any(_HABIT.search(c) for c in clauses) and not any(whats)  # «alle sette e venti, come tutte le mattine»
        elsewhere = False  # an hour of the sentence was of something else: «le pastiglie alle otto e alle venti»
        who = next((m for m in map(_THING.search, clauses) if m and m.group("person")), None)
        about, near = (_title(who.group(0)), 3) if who else (about, near - 1)
        booked = owed > 0 and _BOOKED_IT.search(sentence) and not asks
        if _TO_BOOK.search(sentence):
            named = next((m for m in map(_THING.search, clauses) if m and not m.group("place")), None)
            to_book, owed = _title(named.group(0)) if named else "Appuntamento", 3
        back = next(filter(None, (_BACK.search(r["text"]) for r in read)), None) if dated and not asks and not _PAST.search(sentence) else None
        if back:
            *before, name = (back["who"] or back["whom"]).split()  # «Mio fratello», «La Giulia»: a capital only in a name
            fetch, waits = " ".join(["Andare a prendere", *map(str.lower, before), name]), 4
            when = {k: next((r[k] for r in read if r[k]), None) for k in ("day", "time", "part")}
        owed, waits = owed - 1, waits - 1
        refused = False  # «domani no, ho la riunione»: the reason, not another plan
        # «mi ha detto: domani ti aspetto», in a story; «mi chiama e mi dice che…»
        told = quoted and story > 0 and bool(re.search(r"\b(?:ti|te|tu|vi)\b", sentence, re.I)) or \
            bool(re.search(r"\be (?:mi|gli|le|ci) (?:dice|fa|risponde)\b", sentence, re.I))
        touched = apart = doubt = False  # doubt, «se vinco al lotto, …»: what follows hangs on it
        far += len(sentence.split()) > 2 or not asks  # «Festeggi?»; «domani mattina lavoro, ma alle cinque ci vediamo?»; «sabato teniamo noi i bimbi» «ve li portiamo alle sette»
        if far > 2 or re.search(r"\b(?:adesso|ora|subito|tra poco|più tardi|(?:comincia|inizia)(?:no)?)\b", sentence, re.I):
            day, part, there = None, None, ""
        for i, (clause, said, what) in enumerate(zip(clauses, read, whats)):
            text = said["text"]
            question = asks and (not alone or i == last or bool(_WHEN.search(text)) and not _left(text))  # «a che ora, che devo esserci?»
            if waits > 0 and _FETCH.search(text) and not (said["day"] or said["time"] or said["part"]):
                said, what = {**said, **when}, (fetch, 3, HOUR, True)
            slot = said["day"] or said["time"] or said["part"]
            if _CALLED_OFF.search(text) and not question and not (said["time"] and _PUT_OFF.search(text)):
                plan, done, touched = _Plan(), None, True
                thing = _THING.search(text)
                if thing:  # «la cena di stasera salta, la facciamo domani»: still a dinner
                    plan.what, plan.rank = _title(thing.group(0)), 3
                continue
            told = told or bool(_SAYS.search(clause))
            if _apart(clause, said, now, was_asked) or media or told:
                apart, doubt = True, doubt or bool(_IF.search(clause))
                other = ("when" if _CLOCK.search(clause) else "other") if question else other  # «che ore sono?» «le cinque»
                continue
            if _NOT_THIS.search(text) or apart and slot and not _OFFER.search(text) and not (what and (what[3] or said["day"])):
                plan.part = None if said["part"] == plan.part else plan.part
                continue  # «non oggi»; «lunedì scorso, alle nove»
            if what and what[1] < 2 and near > 0 and _HOME.search(text) and not _left(_HOME.sub(" ", text)):
                what = (about, 3, NOTHING, True)
            if refused and what and not slot and _BUSY.search(text):
                continue
            strange = bool(what and what[1] == plan.rank == 3 and what[0] != plan.what)  # another thing with a name
            finer = said["time"] and not said["day"] and not plan.time  # «viene venerdì mattina», «hanno detto verso le dieci»
            if closed and not finer and (not what or not slot or not said["day"] and (not what[3] or what[1] == 3 and what[0] != plan.what)):
                continue  # once it is agreed, what they say of something else does not move it
            if said["part"] and not (said["day"] or said["time"] or plan.day) \
                    and re.search(r"\b(?:la (?:mattina|sera|notte)|il pomeriggio)\b", clause, re.I):
                continue  # «la sera viene il marciume»: every evening
            if not question and (_NO.search(text) or _AWAY.search(text) and not (_YES.search(sentence) or re.search(r"\btanto\b", text, re.I))):
                if answer and not slot or said["day"] and plan.day and said["day"] != plan.day:
                    continue  # «mi porti il libro?» «non posso»; «venerdì non posso», when it is on Saturday
                if plan.need is not None:
                    plan.off, plan.asked, touched, refused = True, False, True, True
                    plan.part = None if said["part"] else plan.part  # «domani mattina no, facciamo alle sette»
                else:
                    done = None
                continue
            if _LATER.search(text):  # «fammi sapere» stops only what was still open
                plan.off = plan.need is not None and not (settled and re.search(r"\bfa(?:mmi|temi|cci) sapere\b|\brichiam", text, re.I))
                continue
            left = _left(text)
            same = said["day"] in (None, plan.day) and (not said["time"] or _same_hour(said["time"], plan.time))
            if plan.ours and (plan.idle == 0 or said["day"]) and slot and same and not question and _BUSY.search(text) \
                    and (left and not _OFFER.search(text) or not said["time"]) \
                    and not (what and what[1] == 3 and said["day"] and said["time"]):
                plan.off, plan.asked, touched = True, False, True  # «sabato?» «sabato sono dai miei»
                continue
            if stray and slot and not finer or settled and strange and not slot or (usual or elsewhere) and slot and not what and not left:
                continue
            elsewhere = elsewhere or bool(said["time"] and left and not what and not question and not _OFFER.search(text))
            settles = slot and (not left or was_asked and said["time"] and len(left) < 3)  # «a che ora vai?» «esco alle otto»
            offer = bool(_OFFER.search(text)) and len(left) < 3 and not _TIMETABLE.search(text)
            if settles and not what and answer == "when" and not offer and not touched:
                continue  # «quando torni?» «domani alle cinque»
            soft = question or doubt or bool(_MAYBE.search(text))
            glad = _GLAD.search(text) and plan.rank == 3 and any(_HOME.search(x) or _BRING.search(x) for x in plan.said) or \
                _TAKE_IT.search(text) and any(map(_A_PLACE.search, plan.said))
            yes, join = bool(_YES.search(text) or glad) and not soft, bool(_JOIN.search(text)) and not soft
            if what and (len(left) > SPEECH or on_air and not question and (what[1] < 2 or not _FIRST.search(text))
                         or story and not question and what[1] < 2 and _IN_FRONT.search(text)
                         or not what[3] and not dated and not plan.day and plan.need in (None, JOIN)
                         or not slot and plan.need is not None and (_CALL.search(text) or re.match(r"\W*(?:che|perché|siccome|tanto|"
                                                                                                   r"così)\b", text, re.I))):
                what = None  # a speech; the television's goodbye; a noun with no day and no hour, about nothing said before; what
                # goes with a plan, not the plan: «ma chiamami», «che devo portare la bimba a scuola»
            if what and plan.need == JOIN and not (said["day"] or day) and not (_COME.search(text) or _HERE.search(text) or join):
                what = None  # «domenica c'è la maratona»: «che pizza» is not going there
            if booked and not what and said["day"] and said["time"] and not left:
                done, plan, what = plan if plan.agreed() else done, _Plan(), (to_book, 3, NOTHING, True)
            if not what and slot and (offer or settles and (question or plan.need is not None)):
                # «posso darle giovedì alle nove», «venerdì sono libera», «alle nove»; «il dentista ha un posto domani alle tre»
                what = (about, 3, YES, True) if near > 0 and _A_PLACE.search(text) else ("", 0, YES, True)
            if what:
                title, rank, need, _ = what
                since = ""
                if day and not said["day"] and (not plan.day or rank == 3 and title != plan.what and day != plan.day):
                    said["day"], said["part"], since = day, said["part"] or part, there
                own = rank == 3 and title != plan.what and (said["day"] and (said["time"] or said["part"] or strange or closed)
                                                            or strange and said["time"] and not plan.day)
                moved = plan.day and said["day"] != plan.day and \
                    (closed and not what[3] or title and title != plan.what and plan.rank == 3 and not plan.ours)
                # «sabato ho il dentista», «domenica alle dieci ci vediamo?»: the dentist stays where it is, and also with
                # «e la sera ci vediamo?», the same day
                meets = plan.agreed() and plan.rank == 3 and not plan.ours and said["day"] in (None, plan.day) and \
                    not (said["time"] and _same_hour(said["time"], plan.time)) and bool(_MEET.search(text))
                if plan.need is not None and (said["day"] or own or meets) and (
                        own and (strange or plan.agreed()) or moved or meets or plan.need == JOIN
                        or plan.agreed() and question and settles and said["day"] != plan.day):
                    done = plan if plan.agreed() else done  # another thing at another time
                    plan, old = _Plan(), plan
                    if meets:
                        plan.day = old.day
                    elif not own and not moved and old.need != JOIN:  # «e venerdì?»: the same thing, unless it says what
                        plan.day, plan.what, plan.need, plan.pairs = old.day, old.what, YES, old.pairs
                        plan.time, plan.part, plan.times = old.time, old.part, old.times[-1:]
                was, before, news = plan.yes or plan.agreed(), (plan.day, plan.time), plan.need in (YES, JOIN)
                changed = plan.take(said, clause)
                plan.said[:0] = [since] * bool(since and since not in plan.said)  # «venerdì compio quarant'anni», «vi aspetto alle otto»
                plan.name(title, rank, need, clause)
                plan.meant = plan.meant or what[3] and rank > 1 and bool(said["time"] or question) or rank > 0 and bool(
                    _MEET.search(text) or _COME.search(text) or _HERE.search(text) or _CALL.search(text))
                thing = _THING.search(text)
                plan.ours = plan.ours or question or rank == 1 or bool(
                    not _ERRAND.search(text) and (_MEET.search(text) or _COME.search(text) or thing and thing.group("shared")))
                plan.off, touched = False, True
                if soft:
                    plan.asked = plan.asked or not was or before != (plan.day, plan.time)
                    plan.yes = plan.yes and not changed
                else:
                    if yes or join or slot and (was_asked or plan.asked and not changed):
                        plan.yes = True  # an hour to «a che ora?», the same hour again: that is a yes
                    full = rank == 3 and need == NOTHING and said["day"] and said["time"]  # «venerdì alle cinque ho il colloquio»
                    plan.asked = not plan.yes and not full and (plan.asked or changed and not was and not news)
            elif question and _WHEN.search(text) and plan.need is not None and not plan.time and len(left) < 2:
                hour_asked = touched = True  # «a che ora esci?»
            elif slot and (plan.need in (None, JOIN) or not plan.day) and \
                    (question and (_FREE.search(text) or len(left) == 1 and not re.search(r"[aeo]no$", left[0])) or settles):
                plan = _Plan() if plan.need == JOIN else plan
                plan.take(said, clause)  # «sabato sera che fai?», «domenica mattina biciclettata?»: the day they talk about
                if plan.day and plan.time and not question:
                    plan.name(*((about, 3) if quoted and near > 0 else ("", 0)), YES, clause)  # «ha chiamato il tecnico, mi ha detto domani alle dieci»
                touched = True
            elif said["day"] and said["time"] and not question and plan.need is None and len(left) <= SPEECH and not _TIMETABLE.search(text):
                plan.take(said, clause)  # news with a day and an hour: only «ci vengo», «me lo segno» makes it a plan
                plan.name("", 0, JOIN, clause)
                touched = True
            elif question and left and not _ABOUT_IT.fullmatch(text):
                other = "when" if _WHEN.search(text) else "other"
            if said["day"]:
                day, part, there, far = said["day"], said["part"], clause.strip(), 9 if _BUSY.search(text) else 0  # not after «domani lavoro»
            if question and (_WHEN.search(text) and not left or _WHEN_FREE.search(text)):
                hour_asked, touched, other = True, touched or plan.need is not None, ""
            if join and plan.off and re.search(r"\bio\b", text, re.I):
                plan.off = False  # «io non posso, vai tu» «ok, vado io»
            if (yes and not answer or join) and plan.need is not None and plan.idle < 2 and not plan.off:
                plan.need = min(plan.need, YES) if join else plan.need
                if plan.need < JOIN:
                    plan.asked, plan.yes, touched = False, True, True
        plan.idle = 0 if touched else plan.idle + 1
        if plan.idle >= (NEAR if plan.need is not None and plan.day else 2):
            done, plan = plan if plan.agreed() else done, _Plan()
    for p in (plan, done):
        event = _event(p, now) if p and p.agreed() else None
        if event:
            return event
    return None


def _hours(plan: _Plan, heard: str) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    """When it begins and ends. An hour with no part of the day is read as in the agenda («alle cinque»: 17), then as the
    talk says («a cena», «a digiuno»), and near the one said before it: «alle sette», «anzi alle otto» is 20."""
    part = plan.part or ""
    if not plan.time:
        return (agenda.PARTS.get(part) or _MEALS[part], 0), None
    start = end = None
    for time in plan.times or [plan.time]:
        m, before = agenda.TIME_RE.search(time), start
        if not m:
            start, end = agenda.take_times(time)[1:]
            continue
        hour = int(m.group(1))
        p = m.group(4) or m.group(5) and hour < int(m.group(5)) and m.group(8) or part  # «dalle otto alle dieci di sera»
        if not m.group(4) and hour < 6 and p.startswith("mattin"):
            p = ""  # «domani mattina lavoro», «alle cinque?»
        if p in _MEALS or p == "pomeriggio" and 8 <= hour <= 11:
            p = "sera" if p in ("cena", "ceniamo", "dopo cena") else ""
        if not p and 4 <= hour <= 8 and _MORNING.search(heard) and not _EVENING.search(heard):
            p = "mattina"
        elif not p and (5 <= hour <= 11 and _EVENING.search(heard) or 7 <= hour <= 9 and plan.rank < 3 and _AT_FRIENDS.search(heard)):
            p = "sera"
        start = agenda._clock(m.group(1), m.group(2), m.group(3), p, "")
        end = agenda._clock(m.group(5), m.group(6), m.group(7), m.group(8) or p, "") if m.group(5) else None
        if start and before and hour <= 12 and not m.group(4):
            other = ((start[0] + 12) % 24, start[1])
            if other[0] == before[0] or not p and other[0] > 5 and abs(other[0] - before[0]) < abs(start[0] - before[0]):
                start = other
    return start, end


def _event(plan: _Plan, now: datetime) -> dict | None:
    """The plan as agenda.parse_event gives an appointment; None when it is already past."""
    heard = " ".join(dict.fromkeys(plan.said))
    start, end = _hours(plan, f"{heard} {plan.what}")
    if not start:
        return None
    said = f"{plan.part or ''} {plan.time or ''}"
    today = now.date()
    begin = agenda.at(plan.day or today, start, said, now)
    if begin <= now and plan.day in (None, today) and start[0] < 12 and not agenda.DAY_PART.search(said):
        begin += timedelta(hours=12)  # «oggi alle nove», said in the afternoon
    if not plan.day and now - begin > timedelta(minutes=10):  # «ci vediamo alle 15», at 16; a little after, it is now
        begin = agenda.at(today + timedelta(days=1), start, said, now)
    if not now < begin < now + timedelta(days=400):
        return None
    finish = begin.replace(hour=end[0], minute=end[1]) if end else begin
    if (not plan.day or plan.rank < 2) and end and end[0] - start[0] > 4:
        return None  # «vi aspettiamo dalle nove alle venti»: a shop
    title = plan.what or "Incontro"
    if title == "Mangiare":
        title = "Pranzo" if begin.hour < 16 else "Cena"
    return {"title": title, "start": begin, "end": finish if finish > begin else begin + agenda.LENGTH, "all_day": False,
            "remind": 0 if agenda.TASKS.match(title) else None, "heard": heard}


def appointment(phrases: list[str], now: datetime | None = None) -> dict | None:
    """The last agreement in the phrases heard (oldest first), as agenda.parse_event gives it plus "heard", the words that
    say it; None when there is none. Rules only: it runs after every phrase, in a few thousandths of a second."""
    try:
        return _follow(phrases, now or datetime.now())
    except Exception as exc:  # any text may come in, and the listening must go on; never what was said in the log
        log.warning("overheard: %s while reading the phrases", type(exc).__name__)
        return None


# ---- the AI's look -------------------------------------------------------------------------------------------------------

# only the last phrases, not what was found: with the title and the hour in front of it Qwen threw away 31 good ones of 98
# (this one, on 362 cases: 302 agreements kept of 304, 30 false alarms taken away of 58, a second each)
JUDGE = ("Leggi le ultime frasi sentite in casa. Scrivi 1 se chi parla ha un impegno sicuro, anche se spostato a un nuovo giorno: un incontro "
         "deciso insieme, un appuntamento, una visita, una lezione, una consegna, qualcuno che viene. Scrivi 0 se è una proposta senza risposta, "
         "un rifiuto, una cosa annullata, passata o di tutte le settimane, un impegno di altre persone, un orario di negozi o treni, una partita, "
         "la televisione, una notizia, un racconto o una spiegazione. /no_think")


def agreed(llm, phrases: list[str], event: dict) -> dict | None:
    """The local AI's look at what appointment() found: None when it says it is no agreement."""
    p = llm.next_token(JUDGE, "\n".join(f"- {x}" for x in phrases[-10:]), '{"impegno": ')
    return event if p.get("1", 0.0) >= p.get("0", 0.0) else None


# ---- an agreement the rules do not see: the big AI chooses a number and copies the words that say when (as in after.py) ------

START = '{"scelta": '
# always the same, letter by letter: the AI keeps it read on the disk (INSTRUCTIONS). The phrases are after it
LISTENS = (
    "Sei la parte di Mingo che sta in ascolto in casa e segna in agenda gli impegni di chi parla. Leggi le ultime frasi sentite: una persona o più, "
    "anche al telefono, e qualche parola può essere scritta male. Scegli il numero:\n"
    "1 = un impegno deciso, ancora da venire, dove va chi parla, da solo o con altri, o dove qualcuno viene da chi parla: si vedono, hanno una visita, "
    "una lezione, una riunione, accompagnano o vanno a prendere qualcuno\n"
    "2 = una proposta che non ha ancora un sì, o rifiutata, o ancora da decidere\n"
    "3 = una cosa di altri, anche di un parente: il suo dentista, il suo esame, il suo viaggio, l'ora in cui torna. Chi parla non ci va\n"
    "4 = l'orario di un negozio, di un ufficio, di un treno, di un programma, di una partita da guardare\n"
    "5 = la televisione, la radio, una notizia, un racconto, una cosa già passata\n"
    "6 = una cosa di tutti i giorni o di tutte le settimane, o l'ora in cui ci si alza, si mangia, si dorme\n"
    "7 = una cosa annullata\n"
    "0 = altro\n"
    "Solo con 1: in «giorno» e «ora» copia le parole sentite che dicono quando, le ultime su cui sono d'accordo, e lascia vuoto quello che non dicono; "
    "in «nome» scrivi in poche parole che cos'è, come si scrive in agenda.\n"
    "Esempi:\n"
    '«Ho sentito la dentista.» «E allora?» «Mi prende giovedì alle tre.» → {"scelta": 1, "giorno": "giovedì", "ora": "alle tre", "nome": "Dentista"}\n'
    '«Domenica grigliata da Franco.» «A che ora?» «Verso l\'una.» → {"scelta": 1, "giorno": "domenica", "ora": "verso l\'una", "nome": "Grigliata da Franco"}\n'
    '«Venerdì alle otto pizza?» «Ti faccio sapere.» → {"scelta": 2}\n'
    '«Passo da te alle sei.» «Facciamo le sei e mezza.» «Va benissimo.» → {"scelta": 1, "giorno": "", "ora": "le sei e mezza", "nome": "Incontro"}\n'
    '«Il figlio dei vicini si sposa sabato alle undici.» «Ah sì?» → {"scelta": 3}\n'
    '«Mio cognato giovedì alle otto ha gli esami del sangue.» «Speriamo bene.» → {"scelta": 3}\n'
    '«La Carla lunedì alle nove parte per il mare.» → {"scelta": 3}\n'
    '«Il bambino domani esce alle quattro.» «Lo prendo io.» → {"scelta": 1, "giorno": "domani", "ora": "alle quattro", "nome": "Prendere il bambino"}\n'
    '«La posta domani chiude alle sette.» «Allora vado adesso.» → {"scelta": 4}\n'
    '«Il colloquio me l\'hanno messo martedì alle nove.» «In bocca al lupo!» → {"scelta": 1, "giorno": "martedì", "ora": "alle nove", "nome": "Colloquio"}\n'
    '«Il presidente parla domani alle diciotto.» → {"scelta": 5}\n'
    '«Ci vediamo alle cinque?» «Non ce la faccio.» → {"scelta": 2}\n'
    '«I miei arrivano sabato alle undici.» «Vado io in stazione.» → {"scelta": 1, "giorno": "sabato", "ora": "alle undici", "nome": "Andare in stazione"}\n'
    '«Il martedì alle sei ho sempre yoga.»; «Domani mi sveglio alle sei.» → {"scelta": 6}\n'
    '«Allora domani alle quattro.» «Mi sa che salta tutto.» → {"scelta": 7}\n'
    '«Sabato alle nove c\'è il derby.» «Lo guardi?» → {"scelta": 4} /no_think'
)
SURELY = 0.9
CLOSE = 8  # sentences in which a day and an hour are of the same thing
# words the AI reads at most (a second for every 25), and in a phrase on average: who talks on for longer is a television, a lesson,
# a video. In 51 hours of those it found an agreement every hour and a half; at home, in the 407 conversations tried, only one is so long, and it is no agreement
WORDS, TALKS_ON = 120, 22
# «mio marito stasera torna alle otto», «giovedì alle dieci ha la riunione»: told of somebody else, unless one of those who speak is in it
_THEIR = re.compile(r"\b(?:ha|hanno|va(?!\s+(?:ben\w*|meglio))|vanno|torna(?:no)?|part(?:e|ono)|gioca(?:no)?|esc(?:e|ono)|si\s+ved(?:e|ono)|si\s+spos\w+)\b", re.I)
_OUR = re.compile(r"\b(?:io|noi|ci|me|mi(?!\s+ha(?:nno)?\s+(?:detto|scritto|raccontato))|nostr\w+|ho|vado|vengo|devo|prendo|port[oi]|passo|passi|accompagno|"
                  r"vieni|venite|\w+iamo)\b", re.I)


def when_told(phrases: list[str], now: datetime | None = None) -> tuple | None:
    """The last day and hour in what was just said, whatever is said of them: what makes it worth the AI's time. None with no hour."""
    day = hour = None
    for sentence in _sentences(phrases)[-CLOSE:]:
        for clause in () if _MEDIA.search(sentence) else _CLAUSE.split(sentence):
            said = _slots(clause, now or datetime.now()) if clause and re.search(r"\w", clause) else {}
            day, hour = said.get("day") or day, said.get("time") or hour
    return (day, hour) if hour else None


def read(llm, phrases: list[str], now: datetime | None = None) -> dict | str | None:
    """The agreement the AI finds in the phrases, as appointment() gives it; "open" for a proposal still without an answer, None for
    anything else."""
    now, said = now or datetime.now(), phrases[-10:]
    if len(said) > 2 and len(" ".join(said).split()) > TALKS_ON * len(said):
        return None
    while len(said) > 1 and len(" ".join(said).split()) > WORDS:
        said = said[1:]
    close = _sentences(said)[-4:]
    if any(_THEIR.search(x) and when_told([x], now) for x in close) and not any(_OUR.search(x) for x in close):
        return None
    user = "\n".join(f"- {x}" for x in said)
    odds = llm.next_token(LISTENS, user, START)
    if odds.get("1", 0.0) < SURELY:
        return "open" if odds.get("1", 0.0) + odds.get("2", 0.0) > 0.5 else None
    begin = START + '1, "giorno": "'
    try:
        words = json.loads(begin + llm.chat(LISTENS, user, max_tokens=60, temperature=0, start=begin, stop=["}"]).strip(" ,") + "}")
    except ValueError:
        return None
    there, plan = normalize(agenda.plain(" ".join(said))), _Plan()
    for k in ("giorno", "ora"):
        told = normalize(agenda.plain(str(words.get(k) or ""))).strip()
        if told and all(w in there for w in re.findall(r"\w+", told)):  # only what was said, not what the AI worked out
            part = re.search(rf"\b{re.escape(told)} (?:di )?(?:mattina|pomeriggio|sera|notte)\b", there)  # «sabato sera da noi?» … «alle otto»
            told = part.group(0) if part else f"il {told}" if k == "giorno" and told.isdigit() else told
            plan.take(_slots(told, now, number=True), told)
        if told and k == "giorno" and not plan.day and not plan.part:
            return None  # a day misheard: today would be a guess
    last = when_told(said, now)
    if not plan.time and last:
        plan.take({"day": None, "time": last[1], "part": None, "rough": False}, last[1])
    plan.said = said  # «stasera», «di mattina»: the hour is read with all of it
    plan.name(_title(str(words.get("nome") or "Incontro"))[:60], 3, NOTHING, "")
    return _event(plan, now) if plan.time or plan.part else None

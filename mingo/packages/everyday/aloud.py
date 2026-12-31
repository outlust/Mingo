"""What is said aloud to nobody («ma quanto è alto il Monte Bianco?»): is it a question Mingo may answer by itself? Only a
general one, the same for everybody: not one for who is there, nor about the person's own things and people, nor one that
wants no answer. In doubt it is not: a Mingo that keeps quiet is better than one that meddles.

And what one says while busy with something else: a trouble of this computer («ma perché non si sente niente?»), a thing not
to forget («domani devo chiamare l'idraulico»). Mingo offers, in writing.

Rules on the words the recogniser wrote; only general() is the local AI's look, one token. Nothing here goes on the
internet, or on the disk."""
import re

from mingo.tools import italian

from .everyday import numbers_to_digits

_SENTENCE = re.compile(r"(?<=[.!?…])\s+")
# what comes before the question itself, taken away: «boh, ma…», «mamma mia, …»
_LEAD = re.compile(r"^\W*(?:(?:ma|e|ed|eh|ah|oh|o|boh|mah|beh|bah|allora|dunque|quindi|poi|però|oddio|madonna|mamma mia|dio mio|aspetta|"
                   r"aspe|vediamo|ecco|cioè|uhm|ehm|mmh|no|sì|insomma|comunque)\b\W*)+", re.I)
_WONDER = re.compile(r"^(?:chissà|chi sa|mi (?:chiedo|domando)|non (?:mi )?ricordo(?: più| mai)*|(?:vorrei|mi piacerebbe)(?: proprio)? sapere|"
                     r"(?:sono|sarei) curios[oa] di sapere)\s+(?:se\s+)?", re.I)
_ASKS = re.compile(r"^(?:(?:di|in|a|da|per|con|su|tra|fra|ogni)\s+)?(?:(?:chi|che|cosa|qual[ei]?|quant[oaie]|quando|dove|come|perché)(?!\w)|"
                   r"(?:cos|quant|quand|dov|com)['’])|^(?:il|lo|la|i|gli|le|un|una|si (?:dice|scrive)|è vero)(?!\w)|^(?:l|un)['’]", re.I)
# the recogniser writes «.» or «!» after one general question in six («Ma quanto è alto il Monte Bianco!»): these are questions
# all the same. Not one more in 51 hours of real talk (2026-12-25)
_SURELY = re.compile(
    r"(?:quant[oaie] (?:è|sono|era|erano) (?:alt|lung|larg|profond|grand|pesant|distant|lontan|vecchi|estes)\w*|(?:(?:in|di) )?(?:qual è|quali sono|"
    r"che (?:anno|secolo))|dove si trova(?:no)?|(?:che )?cos['’]è|cosa (?:significa|vuol dire)|quant[ie] \w+ (?:ha|hanno|aveva|ci sono|ci vogliono|dura)|"
    r"quanto (?:pesa|dista|misura|dura)|chi ha (?:vinto|inventato|scoperto|costruito|scritto|dipinto|fondato|composto)|"
    r"quando (?:è|sono|fu) (?:nat|mort|finit|iniziat|cadut|scoppiat|uscit)\w+|come si (?:dice|scrive|chiama))(?!\w)", re.I)
_MUSING = re.compile(r"^\W*(?:boh|mah|bah|chissà|vediamo|uhm|eh|non (?:lo so|(?:me lo|mi) ricordo)(?: più)?)\W*$", re.I)

# for someone who is there, or on the phone
_YOU = re.compile(
    r"\b(?:tu|te|ti|voi|ve|vi|tuo|tua|tuoi|tue|vostr[oaie]|hai|fai|vai|stai|sai|vuoi|puoi|devi|vieni|esci|dici|tieni|siete|avete|fate|andate|"
    r"(?<!sono )(?<!erano )state|sapete|volete|potete|dovete|venite|lei|(?:mi|ci) d(?:ai|ici|ice|ia|ica)|(?:mi|ci) passi|(?:lo|la|mi) sa|può|scusi|"
    r"senta|dica)\b|\bt['’]"
    r"|(?:^|\b(?:quando|dove|come|chi|perché|quanto|ma|ci|tu|non|se|che)\s+)sei\b(?!\s+(?:per|più|meno|diviso|e)\b)"
    r"|(?:^|[,.?!]\s*)(?:ragazz[ie]|amore|tesoro|signor[ea]|mamma|papà|nonn[ao]|scusa|senti|guarda|ascolta|pronto|ciao|dai)\b", re.I)
# the verb right after «quando», «dove»: «a che ora arrivi?», «perché piangi?», «dove abitate?»
_VERB = re.compile(r"\b(?:a che ora|quando|dove|come|perché|cosa|chi|quanto|che (?:lavoro|numero))\s+(?:(?:ci|mi|ne|lo|la|li|le|non)\s+)*"
                   r"(\w{2,}i|\w+[aei]te)\b", re.I)
_NO_VERB = set("gli si ci mi altri oggi ieri mai poi ogni noi tutti molti questi quelli chi quasi quindi avanti nei dei dai sui".split())
# the person's own: things, people, thoughts
_ME = re.compile(
    r"\b(?:io|me|mi|mi[oae]|miei|noi|nostr[oaie]|su[oa]|suoi|sue|ho|devo|dobbiamo|posso|voglio|vorrei|faccio|sto|vado|vengo|prendo|metto|"
    r"compro|cucino|leggo|avrò|sarò|avevo|ero|stavo|volevo|dovevo|perché (?:sono|non)|(?<!ne )\w+iamo|\w+[aei]remo|andremo|potremo|vedremo|faremo|"
    r"mamma|papà|babbo|nonn[oaie]|zi[oaie]|cugin[oaie]|fratell[oi]|sorell[ae]|figli[oae]?|marit[oi]|mogli[e]?|bimb[oaie]|bambin[oaie]|suocer[oaie]|"
    r"cognat[oaie]|compagn[oa]|fidanzat[oa]|amic[oahei]+|collegh?[aie]|vicin[oaie] di casa|capo(?! verde\b))\b|\bm['’]", re.I)
_HERE = re.compile(r"\bquest(?:[oaei]\b(?!\s+(?:sera|notte|settimana|mese|weekend|fine settimana|estate|inverno|autunno|primavera))|['’](?!anno\b|"
                   r"estate\b|inverno\b|autunno\b))|\bquel(?:l[oaei])?\b|\bquell['’]|\b(?:quei|quegli|qui|qua|lì|là|coso|affare|robe?|laggiù)\b", re.I)
# health: a number said wrong would do harm
_HEALTH = re.compile(r"\b(?:pastigli\w*|pillol\w*|compress[ae]|gocce|tachipirin\w*|paracetamolo|ibuprofene|aspirin\w*|antibiotic\w*|cortisone|"
                     r"melatonina|dos[ei]|medicin\w*|farmac[oi]|febbre|sintom[oi]|mal di|malatti\w*|diagnosi|tumor[ei]|gravidanza)\b", re.I)
# who tells what somebody asked; a word that asks for nothing
_TOLD = re.compile(r"\b(?:fa|fanno|dett[oa]|dico|dice|dicono|chiest[oa]|chiede|chiedono|rispost[oa]|risponde|domandato)\s*[:«\"]", re.I)
_RHETORICAL = re.compile(
    r"\bquant[oa] (?:è|sono|era)\s+(?!(?:più )?(?:alt|lung|larg|profond|grand|pesant|distant|lontan|vecchi|veloc|antic|estes|spess|piccol|cald|"
    r"fredd|potent|rar)\w*\b)(?!(?:il|lo|la|l['’]|un|una)\b)|\bchi (?:lo sa|se ne|se lo|l['’]avrebbe|si crede|me l[oa])\b|\bche (?:senso|ci|ne|fine|"
    r"succede)\b|\bcome mai\b|\b(?:successo|accaduto)\b|\bmai\W*$|\ba che serve\b|\bche (?:or[ae]|giorno)(?: era)?\W*$|^se\b|,\s*(?:eh|no|vero)\W*$|\btutt[oa] bene\b", re.I)
_FUTURE = re.compile(r"\b(?!sarà\b|sarann)\w+r(?:à|anno)\b", re.I)
_SMALL = set("""chi che cosa cos quale quali qual quanto quanta quanti quante quant quando quand dove dov come com perché il lo la i gli le un uno una l d
di del dei della delle degli dello dell a al alla ai alle allo all da dal dalla dai dalle in nel nella nei nelle nell su sul sulla con per tra fra e o ma se
è sono era erano sia siano fosse ha hanno aveva avevano fa fanno si ne ci c non più mai vero""".split())
_MEANING = re.compile(r"\bcos['’]è\b|\bcosa (?:è|sono|vuol dire|significa)\b|\bche (?:significa|vuol dire)\b|\bcome si (?:dice|scrive)\b|"
                      r"\bchi (?:è|era|fu)\b", re.I)

# A person who is named, famous or not, never goes on the internet: the AI took 3 invented names of 27 for famous ones
# (2026-12-25), and one is too many. Whoever wants to know how old a singer is asks Mingo («Hey Mingo, …»).
# So no first name, and a capital letter only on what is known to be a place or a thing: the rest may be a surname
NAMES = set("""adriana alberto alessandra alessandro alessia alessio alice andrea angela angelo anna antonella antonio arianna aurora barbara
beatrice bianca bruno camilla carla carlo carolina caterina cecilia chiara claudia claudio cristian cristina daniela daniele davide debora
diego domenico donatella edoardo elena eleonora elisa elisabetta emanuele emilia emma enrico enzo erica ernesto ettore eva fabio fabrizio
federica federico filippo flavio franca francesca francesco franco gabriele gabriella gaia giacomo gianluca gianni ginevra giorgia giorgio
giovanna giovanni giulia giulio giuseppe giuseppina grazia greta ilaria irene ivan jacopo laura leonardo lorenzo luca lucia luciano luigi
luisa manuela marco margherita maria marina mario marta martina massimo matilde matteo mattia maurizio mauro michela michele mirko monica
nadia nicola nicole nicolò noemi olga paola paolo patrizia piero pietro raffaele renato riccardo rita roberta roberto rocco rosa rosaria
sabrina salvatore samuele sandra sandro sara serena sergio silvana silvia silvio simona simone sofia sonia stefania stefano susanna teresa
tommaso umberto valentina valeria valerio vanessa veronica vincenzo vittoria vittorio viola virginia walter
ahmed alba alex amina azzurra benedetta carmela carmen cesare christian ciro corrado costanza cristiano debora denis diana dino
dora elia eliana elvira emanuela ester fatima fausto ferdinando fiorella gennaro gerardo giada ginevra gino giuliana giuliano gloria guido
ilenia iolanda isabella jessica katia kevin leo letizia liliana livia loredana loretta maicol marcella marcello marianna mariella marisa
martino milena miriam mirella mohamed natalia omar ornella pasquale piera raffaella ramona romina rosanna rossella ruggero samantha
samira samuel santo saverio sebastiano sergej silvano teodoro thomas tiziana tiziano tullio ugo vito vittorina yuri""".split())
CITIES = set("""agrigento alessandria amalfi ancona aosta arezzo assisi asti bari belluno benevento bergamo biella bologna bolzano brescia brindisi cagliari capri
caserta catania catanzaro cesena chioggia como cortina cosenza cremona cuneo elba ercolano faenza ferrara firenze foggia forlì genova gorizia grosseto
ischia lampedusa lecce lecco livorno lucca mantova marsala matera merano messina milano modena monza napoli novara olbia padova palermo parma pavia
perugia pesaro pescara piacenza pisa pistoia pompei positano potenza prato ragusa ravenna reggio rimini roma rovigo salerno sanremo sassari savona siena
siracusa sondrio sorrento spezia taormina taranto teramo terni torino trapani trento treviso trieste udine urbino varese venezia verona viareggio
vicenza viterbo amburgo amsterdam ankara atene auschwitz baghdad bangkok barcellona basilea beirut belfast belgrado berlino berna bombay bordeaux boston
bratislava bruxelles bucarest budapest buenos cairo calcutta casablanca chernobyl chicago colonia copenaghen cracovia damasco danzica dubai dublino
edimburgo gerusalemme glasgow hanoi helsinki hiroshima hollywood hong istanbul kabul kiev lione lisbona liverpool londra los lubiana lugano madrid
manchester manila marsiglia mecca miami montreal mosca nairobi nashville nizza oslo oxford parigi pechino philadelphia pietroburgo praga riga
rotterdam salisburgo samarcanda samarkanda sarajevo seul shanghai siviglia sofia stalingrado stoccolma strasburgo sydney teheran tokyo tolosa toronto valencia
varsavia vienna vilnius washington waterloo wimbledon zagabria zurigo new las san santa santo sant""".split())
PLACES = set("""africa albania algeria alpi america andalusia ande angola antartide appennini arabia argentina armenia artico asia
atlantico australia austria azzorre babilonia balcani baviera belgio bielorussia birmania bolivia bosnia brasile bretagna bulgaria calabria california
cambogia camerun campania canada canarie capo caraibi catalogna ceylon cile cina cipro colombia congo corea corsica creta crimea croazia cuba danimarca
dolomiti ecuador egitto emirati estonia etiopia europa filippine finlandia florida francia friuli galles galizia georgia germania ghana giamaica
giappone gibilterra giordania gran grecia groenlandia guatemala haiti hawaii himalaya honduras inghilterra india indonesia iran iraq irlanda islanda
israele italia jugoslavia kenya kosovo kuwait lapponia lazio lettonia libano liberia libia liguria lituania lombardia lussemburgo macedonia madagascar
maiorca maldive malesia mali malta marche marocco marianne mauritius messico moldavia molise mongolia montenegro mozambico namibia nepal nicaragua
nigeria normandia norvegia nuova olanda oman pakistan palestina panama paraguay perù piemonte polinesia polonia portogallo provenza puglia qatar regno
romagna romania ruanda russia sahara sardegna scandinavia scozia senegal serbia siberia sicilia singapore siria slovacchia slovenia somalia spagna
stati sudafrica sudan svezia svizzera taiwan tanzania thailandia tibet toscana transilvania trentino tunisia turchia ucraina uganda umbria ungheria
urss uruguay usa vaticano veneto venezuela vietnam yemen zimbabwe
adige adriatico amazzoni arno atlantide danubio etna eufrate everest gange garda gardasee ionio kilimangiaro kilimanjaro cervino marmolada mediterraneo
mississippi nilo pacifico piave po reno rio rodano senna stromboli suez tamigi tevere ticino tigri tirreno trasimeno vesuvio volga
monte mar mare lago fiume torre isola isole fossa arena basilica cappella duomo muro muraglia colosseo museo galleria ponte teatro statua stadio pantheon
partenone louvre sistina guerra battaglia prima seconda terza rivoluzione risorgimento rinascimento medioevo impero antica antico repubblica stato unione
unità comunità parlamento senato camera costituzione governo consiglio ministero corte banca chiesa bibbia corano vangelo ramadan pasqua natale ferragosto
capodanno epifania befana carnevale quaresima halloween avvento giro tour mondiali europei olimpiadi champions coppa formula serie nazionale palio
nobel oscar eurovision festival sole luna terra marte venere mercurio giove saturno urano nettuno plutone via big polo equatore nato onu ue bce imu iva
spid inps internet google wikipedia youtube facebook whatsapp instagram euro dollaro maya aztechi egizi etruschi romani greci vichinghi longobardi dna
titanic gioconda""".split())
# what is asked about a person: here even a place is a surname («dove abita Ferrara?»), but after «della», «dell'»…
_LIFE = re.compile(r"\b(?:anni (?:ha|hanno|aveva|avrà|avrebbe|compie)|nat[oaie]|mort[oa]|chi (?:è|era|fu|sono|erano)|abit(?:a|ano|ava)|vive|viveva|"
                   r"lavor\w+|guadagn\w+|pesa|spos(?:a|ano|at[oaie])|compie|figli\w*|mogli\w*|marito|cognome|numero di|indirizzo|torn\w+|arriv\w+|"
                   r"viene|vengono|part(?:e|ono)|pensione|squadra è|sta|stava|(?<!si )dice|dett[oa]|chiede|chiest[oa]|prende|ricc[oa]|studio|casa|"
                   r"famiglia|signor\w*|dottor\w*|professor\w*|avvocat\w*|don)\b")
# … and here a surname that is also a word, written small: «quanti anni ha rossi?», «chi è conti?»
_NAKED = re.compile(r"\b(?:chi (?:è|era|fu)|anni (?:ha|aveva|avrà|avrebbe)|(?:nat|mort)[oa]|abita|lavora|guadagna|sposa|gli anni)\s+(?!(?:il|lo|la|i|gli|le|un|"
                    r"uno|una|stat[oa]|in|a|al|allo|alla|nel|nello|nella|di|da|per|con|quando|dove|più|meno|ogni|che|quest[oa]|anche|ancora|già|e)\b|l['’]|un['’])\w")
_CAPITAL = re.compile(r"[A-ZÀ-Ý]")
# an office is no surname, also when the recogniser writes it so: «chi è il Presidente della Repubblica?», not «il Presidente Rossi»
_OFFICE = re.compile(r"\b(?:Presidente|Papa|Re|Regina|Ministro|Premier|Sindaco|Imperatore)\b")
# a phone, a card, a code: six digits in a row, but not two years («la guerra del 1915 1918»); an e-mail address
_PRIVATE = re.compile(r"(?<!\d)(?!(?:1\d|20)\d\d\D(?:1\d|20)\d\d\b)\d(?:[ .\-/]?\d){5}|@|\bchiocciola \w+ punto\b", re.I)
_OF_THE = r"(?:\b(?:[dn]e|a|da|su)(?:l|llo|lla|i|gli|lle)\s+|\b(?:d|\w+l)['’])$"
_THE = r"(?:\b(?:il|lo|la|i|gli|le|un|uno|una|a|ad|in|da|per|tra|fra|di|su|cade|inventato)\s+|\bl['’])$"
_ARTICLE = r"(?:\b(?:\w*l[oae]?|i|gli)\s+|l['’])$"  # a city has none: «quanto è alto il Ferrara?» is somebody
_WORK = r"\bchi (?:ha (?:scritto|dipinto|composto|diretto|cantato)|cantava)\s+$"  # «chi ha scritto Pinocchio?»: a title
_PLACE = re.compile(r"\b(?:abitanti|trova|regione|provincia|stato|nazione|continente|paese|città|capitale|fuso|dista|lontan[oa]|chilometri|dove sono|fondat[oa])\b", re.I)


# «zitto», after Mingo spoke by itself
HUSH = re.compile(r"\b(?:zitt[oa]|taci|silenzio|smettila|piantala|basta(?: così)?\W*$|non (?:ce l['’]avevo|parlavo|dicevo|stavo parlando|chiedevo) "
                  r"(?:con|a) te|non (?:te )?l['’]ho chiesto|(?:nessuno|chi) ti ha (?:chiesto|chiamato|interpellato)|non ti ho (?:chiesto|chiamato)|"
                  r"fatti i \w+ tuoi)", re.I)


def to_someone(words: str) -> bool:
    """Said to somebody: «a che ora arrivi?», «scusi, quanto viene?»."""
    verb = _VERB.search(words)
    return bool(_YOU.search(words)) or bool(verb and verb.group(1).lower() not in _NO_VERB)


def question(words: str) -> str | None:
    """The question in a phrase, without what is around it («boh, ma…», «chissà…»), when nothing in it says that it is
    for someone, about the person or for the sake of saying; None otherwise."""
    sentences = [s for s in _SENTENCE.split(words.strip()) if re.search(r"\w", s)]
    while sentences and _MUSING.match(sentences[-1]):
        sentences.pop()
    if not sentences or _TOLD.search(words):
        return None
    said = _LEAD.sub("", sentences[-1])
    text = _WONDER.sub("", said)
    wonders, asks = text != said, "?" in sentences[-1] or bool(_SURELY.match(text))
    # «quando piove il traffico impazzisce.»: with no question mark only a recogniser that writes none at all is trusted
    if not (wonders or asks or _ASKS.match(text) and not re.search(r"[.!…]\s*$", text)):
        return None
    if _YOU.search(words) or not wonders and to_someone(text) or _HERE.search(text) or _ME.search(text) or _HEALTH.search(words) \
            or _RHETORICAL.search(text):
        return None
    text = text.strip(" .!?…,")
    if somebody(text) or len(text.split()) < 2:
        return None
    return (text[:1].upper() + text[1:] if _CAPITAL.search(words) else text) + "?"


def somebody(text: str) -> bool:
    """A person is named, or may be: «quanti anni ha Luca?», «chi è la Bianchi?», «come va con Schiavon?»."""
    asked = _OFFICE.sub(lambda m: m.group().lower(), text[:1].lower() + text[1:])
    if any(w.lower() in NAMES for w in re.findall(r"\w+", text)) or _NAKED.search(asked):
        return True
    life, place, end = _LIFE.search(asked), _PLACE.search(text), 0
    for name in re.finditer(r"\b[A-ZÀ-Ý]\w*", asked):
        before = asked[:name.start()]
        if not (end and re.fullmatch(r"\s+", asked[end:name.start()]) or re.search(_WORK, before)):  # «Monte Bianco»: the first word has told
            where = re.search(_OF_THE, before) or not life and (place or re.search(_THE, before))
            word = name.group().lower()
            if not where or word not in PLACES and (word not in CITIES or re.search(_ARTICLE, before)):
                return True
        end = name.end()
    return False


def for_everybody(text: str) -> bool:
    """A question of question() that asks for something to look up: enough words, and none of what will be one day. Not one
    with a private number, nor one with no capital letters at all, as the recogniser writes sometimes: a surname in it
    would not be seen. Nor one with a small word that is in no dictionary: «quanto costa l'idraulico turri?»."""
    if not _CAPITAL.search(text) or _PRIVATE.search(re.sub(r"\buno\b", "1", numbers_to_digits(text))):
        return False
    if not all(map(italian.known, set(re.findall(r"\b[a-zà-ù]{3,}\b(?!['’])", text)) - PLACES - CITIES)):
        return False
    words = re.findall(r"\w+", text)
    telling = [w for w in words if w.lower() not in _SMALL]
    enough = len(telling) > 1 or telling and (_MEANING.search(text) or any(w[:1].isupper() for w in words[1:]))
    where = re.match(r"dov", text, re.I) and not any(w[:1].isupper() for w in words[1:])  # «dov'è il telecomando?»
    return bool(_ASKS.match(text) and enough) and not where and not _FUTURE.search(text) and not re.search(r"\bmanca\b", text, re.I)


JUDGE = ("Una persona ha detto a voce alta questa domanda, senza rivolgersi a nessuno. Scrivi 1 se chiede un'informazione uguale per tutti, che "
         "si trova in un'enciclopedia o su internet: geografia, storia, scienza, lingua, personaggi famosi, sport, cucina, misure, date. Scrivi "
         "0 se riguarda lei, la sua casa, le sue cose, il suo lavoro o persone che conosce, o se è uno sfogo, un modo di dire, un'opinione, "
         "una previsione. /no_think")


def general(llm, text: str) -> bool:
    """The local AI's look at a question of for_everybody(): the same answer for everybody?"""
    p = llm.next_token(JUDGE, text, '{"generale": ')
    return p.get("1", 0.0) > SURE * (p.get("0", 0.0) + p.get("1", 0.0))


SURE = 0.8  # how sure the AI must be, of 1


# ---- what Mingo offers -------------------------------------------------------------------------

_BEFORE = re.compile(r"\b(?:ieri|prima|l['’]altr[oa]|un tempo|una volta|tornat[oa]|\w+(?:av|ev|iv)(?:a|ano)|era|erano|scors[oa]|(?<!di )nuov[oa]|se|quando)\b", re.I)
_OTHERS = re.compile(r"\b(?:telefon[oi]|cellular[ei]|smartphone|tablet|tele|tv|televisione|televisore|radio|autoradio|stereo|campanello|citofono|"
                     r"macchina|auto|moto|lavatrice|lavastoviglie|forno|frigo\w*|ascensore|telecomando|luce|luci|armadio|nebbia|a casa di|in ufficio|"
                     r"al lavoro|a scuola|mi[oa] (?!computer|pc|portatile|schermo|stampante|mouse|tastiera|file|foto|document|cartell)|tuo|tua|suo|sua)\b", re.I)
_PC = re.compile(r"\b(?:computer|pc|portatile|notebook|schermo|monitor|stampante|stampa|stampare|scanner|mouse|tastiera|wi-?fi|internet|connessione|"
                 r"audio|casse|cuffie|microfono|webcam|bluetooth|chiavetta|disco|word|excel|powerpoint|outlook|windows|browser|chrome|programma)\b", re.I)
_BROKEN = re.compile(r"\bnon (?:(?:mi|ci|si|me|la|lo) )*(?:va|vanno|funzion\w+|part\w+|sent\w+|ved\w+|apr\w+|accend\w+|colleg\w+|connett\w+|"
                     r"stamp\w+|caric\w+|rispond\w+|fa|c['’]è più|riesc\w+)\b|\blent\w+|\b(?:si )?blocca(?:t[oa])?\b|\bimpallat[oa]\b|\bun chiodo\b|"
                     r"\b(?:rott|pien|spent|mort)[oa]\b|\bdura (?:poc|pochissim)[oa]\b|\btroppo (?:scur|chiar|bass|alt|piccol|grand)[oa]\b|"
                     r"\bmaiuscol[oe]\b", re.I)
_NO_SOUND = re.compile(r"\bnon si sente (?:più )?(?:niente|nulla)\W*$", re.I)
_LOST = re.compile(r"\b(?:non (?:trovo|riesco a trovare)(?: più)?|dov['’]è(?: finit[oa])?|dove (?:è|sono)(?: finit[oaie])?|(?:è|sono) sparit[oaie])\s+"
                   r"(.*\b(?:file|foto|immagin[ei]|document[oi]|pdf|cartell[ae]|video|filmato)\b.*)", re.I)
_LONG = 16  # words: who complains, or must not forget something, says it in a few; a speech or a lesson does not


def complaint(words: str) -> str | None:
    """Something of this computer that does not work now, or a file that cannot be found («trova il file della tesi»): said
    by who is in front of it, not of another thing, place or time. Which trouble it is, the router says."""
    if len(words.split()) > _LONG or any(other.search(words) for other in (_YOU, _TOLD, _BEFORE, _OTHERS)):
        return None
    lost = _LOST.search(words)
    if lost:
        return f"trova {lost.group(1)}"
    return words if _PC.search(words) and _BROKEN.search(words) or _NO_SOUND.search(words) else None


# said in so many words: «devo ricordarmi di…»; or a day and one of the things people forget
_REMEMBER = re.compile(r"\b(?:(?:devo|dobbiamo|dovrei|bisogna)(?: \w+)? ricordar(?:mi|ci|si|e)|(?:mi|ci) (?:devo|dobbiamo) ricordare|ricordiamoci|"
                       r"bisogna che (?:mi|ci) ricord\w+|non (?:devo|dobbiamo|voglio) dimenticar(?:mi|ci|e)) di\s+"
                       r"(?=\w+r(?:e|mi|ci|si|l[oaie]|gli|glielo)\b)", re.I)
_ERRAND = re.compile(
    r"\b(?<!non )(?:devo|dobbiamo|(?:mi|ci) tocca)\s+(?=(?:(?:ri)?chiamare|telefonare|pagare|comprare|prendere|ritirare|(?:ri)?portare|spedire|"
    r"mandare|inviare|scrivere|rispondere|prenotare|disdire|annullare|rinnovare|consegnare|restituire|buttare|mettere fuori|"
    r"annaffiare|innaffiare|stendere|aggiustare|firmare|compilare|stampare|passare (?:in|da|dal|dalla|dai|al|alla|a)|"
    r"andare (?:in (?:posta|banca|farmacia|comune|tintoria)|a (?:pagare|prendere|ritirare|comprare|fare la spesa)|dal|dalla)|"
    r"fare (?:la spesa|benzina|il pieno|il bonifico|la ricarica|il bollo|i biglietti|la lavatrice|gli auguri))\b)", re.I)
_DAY = re.compile(r"\b(?:domani|domattina|dopodomani|stasera|stamattina|oggi|pomeriggio|lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica|"
                  r"weekend|settimana prossima|prossima settimana)\b", re.I)


def to_remember(words: str) -> str | None:
    """What the person must not forget, as a request of a reminder: «domani ricordami di chiamare l'idraulico»."""
    sentence = _SENTENCE.split(words.strip())[-1]
    found = _REMEMBER.search(sentence) or _DAY.search(sentence) and _ERRAND.search(sentence)
    if not found or "?" in sentence or len(sentence.split()) > _LONG or _TOLD.search(words) or re.search(r"\bse\b", sentence, re.I):
        return None
    before = _LEAD.sub("", sentence[:found.start()])
    return f"{before} ricordami di {sentence[found.end():]}".strip(" .!…")

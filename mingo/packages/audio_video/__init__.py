"""Audio e video: suono, cuffie, microfono, webcam, volume e musica. Leggi README.md."""
import re
import time

from mingo.audio import voices
from mingo.core.answer import reply
from mingo.core.intent import Intent
from mingo.tools import pcdo
from mingo.understanding.problems import BROKEN

from . import spotify, windows
from .windows import act_fix_balance  # noqa: F401  the «Rimetti l'audio al centro» button of the audio_balance guide

NAME = "audio_video"
TITLE = "Audio e video"
EXAMPLES = ["le cuffie non si sentono", "non mi sentono in videochiamata", "la webcam non va",
            "sento solo da una cuffia", "alza il volume", "metti una canzone di Vasco Rossi"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
SKILLS = [{"id": "play_song", "does": "far partire una canzone, un cantante o una playlist su Spotify; in arg il titolo o il cantante", "arg": "query"}]

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes moved
# as they were from the old fixit and pcguide.
PROBLEMS = [
    {"id": "mic", "group": "Microfono",
     "about": r"\b(?:microfono|microfon\w*|mic|micro)\b|non\s+(?:mi\s+)?sentono|non\s+mi\s+sente\b|nessuno\s+mi\s+sente|"
              r"non\s+sentono\s+(?:quello\s+che\s+dico|la\s+mia\s+voce|cosa\s+dico)|la\s+mia\s+voce\s+non",
     "broken": None,
     "examples": ["non mi sentono in videochiamata", "il microfono non funziona", "nessuno mi sente su zoom"],
     "fix": windows.fix_mic,
     "related": ["bluetooth"]},  # a Bluetooth headset may be paired but not connected
    {"id": "webcam", "group": "Webcam",
     "about": r"\b(?:webcam|web\s+cam|telecamera|fotocamera|videocamera|camera\s+del\s+(?:pc|portatile|computer))\b|"
              r"non\s+mi\s+vedono|non\s+mi\s+vede\s+nessuno",
     "broken": None,
     "examples": ["la webcam non va", "in videochiamata non mi vedono", "la fotocamera del portatile è nera"],
     "fix": windows.fix_webcam},
    {"id": "audio", "group": "Audio",
     "about": r"\b(?:voce\s+(?:dei|del|nei|nel)\s+(?:video|film)|cuffi\w*|auricolar\w*|airpods|airpod|headset|casse|cassa|cassette|altoparlant\w*|speaker|audio|"
              r"suono|suoni|volume|jack|musica|sonoro)\b|non\s+(?:si\s+)?sent\w*\s+(?:niente|nulla|piu|bene)|"
              r"\b(?:pc|computer|portatile)\s+e\s+muto\b|\bnon\s+(?:mi\s+)?suona\b|non\s+fa\s+(?:piu\s+)?(?:rumore|suoni)\b|"
              r"non\s+sento|non\s+si\s+sente",
     "broken": BROKEN + r"|non\s+ha\b|basso|bassissimo|gracchi\w*|disturbat\w*|frusci\w*|dalle\s+casse|dal\s+pc\s+invece|non\s+sento|"
               r"collegat\w*|attaccat\w*|inserit\w*|suona|rumore",
     "examples": ["le cuffie non si sentono", "audio rotto", "le casse sono collegate ma non suonano"],
     "fix": windows.fix_audio,
     "related": ["bluetooth"]},  # headphones that «do not connect» may be the Bluetooth
    {"id": "audio_balance", "group": "Audio",
     "about": r"\b(?:audio|suono|cuffi\w*|auricolar\w*|casse|cassa|altoparlant\w*|musica)\b|\bsento\s+solo\b|"
              r"\bsi\s+sente\s+solo\b",
     "broken": r"(?:da\s+)?un\s+(?:solo\s+)?lato|solo\s+(?:a\s+|da\s+)?(?:destra|sinistra)|una\s+(?:sola\s+)?(?:cuffia|cassa)|"
               r"un\s+(?:solo\s+)?(?:orecchio|auricolare|altoparlante)|sbilanciat\w*|bilanciament\w*|"
               r"(?:da\s+|a\s+)?una\s+(?:sola\s+)?parte|(?:da\s+|a\s+)?un\s+(?:solo\s+)?(?:lato|orecchio)",
     "examples": ["sento solo da una cuffia", "l'audio esce da un lato solo", "le casse sono sbilanciate"],
     "guide": "L'audio da un lato solo è quasi sempre il bilanciamento destra/sinistra spostato: lo rimetto al centro io. "
              "Se resta, controlla che «Audio spaziale» (Impostazioni › Audio) sia spento.",
     "button": ("Rimetti l'audio al centro", "fix_balance", None, {}),
     "first": True},
]


# «metti Albachiara di Vasco Rossi», «fammi sentire una canzone dei Pooh», «metti il jazz su Spotify». Not «metti la musica»
# (it goes on from where it was) nor «metti la canzone di prima»
_PUT = r"(?:metti\w*|mett(?:i|ere)\s+su|fa(?:i|mmi|cci)\s+(?:partire|sentire|ascoltare)|riproduc\w+|suona\w*|(?:vorrei|voglio|vogliamo)\s+(?:ascoltare|sentire)|ascoltiamo|play)"
_SONG = r"(?:canzon[ei]|bran[oi]|musica|musiche|album|disco|playlist)"
_ANY = r"(?:(?:la|il|l|le|i|una|un|qualche|un\s+po['’]?\s+di|della|delle|dei|quella|quel)\s+)?"
_NOT_A_SONG = re.compile(r"\b(?:di\s+prima|precedente|prossim\w*|successiv\w*|pausa|sveglia|timer|promemoria|agenda|voce|vocale|audio\s+de\w+|messaggi\w*|lezione|"
                         r"registrazion\w*|ho|scaricat\w|file|cartella|volume|desktop|chiavetta|telefono|tasto|sfondo)\b")


# «metti Luca in rubrica», «metti Chrome a tutto schermo», «metti Dentista domani»: not a name to listen to
_NOT_A_NAME = re.compile(r"\b(?:su|sul|sulla|in|nel|nella|a|al|alla|tra|fra|come|da|per|con|oggi|domani|lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica|"
                         r"wi\s?fi|wireless|bluetooth|windows|word|excel|powerpoint|chrome|outlook|teams|zoom|google|youtube|netflix|qui|qua|li)\b")


def rule_play_song(raw, n, said, original):
    if _NOT_A_SONG.search(n):
        return None
    start = r"(?:mingo\s+|mi\s+|puoi\s+|potresti\s+)*"
    if re.fullmatch(rf"{start}{_PUT}\s+{_ANY}{_SONG}(?:\s+(?:a\s+caso|qualsiasi|qualunque|qualsivoglia))?", n) and not re.search(r"\b(?:canzoni|musiche|album|playlist)\b", n):
        return Intent("pc_do", {"action": "media_play"})  # any song: it goes on from where it was
    look = r"(?:cerca\w*|trova\w*)"
    m = re.fullmatch(rf"{start}{look}\s+su\s+spotify\s+(.+)", n) or re.fullmatch(rf"{start}{look}\s+(.+?)\s+su\s+spotify", n) \
        or re.fullmatch(rf"{start}{look}\s+((?:la|una)\s+canzone\s+\w.+)", n) \
        or re.fullmatch(rf"{start}{_PUT}\s+(.+?)\s+(?:su|con|da|in)\s+spotify(?:\s+per\s+favore)?", n) \
        or re.fullmatch(rf"{start}(?:su\s+)?spotify\s+{_PUT}\s+(.+)", n) \
        or re.fullmatch(rf"{start}{_PUT}\s+({_ANY}{_SONG}\s+\w.+)", n)
    if not m and not re.search(r"\d", n):  # a title and who sings it, by their capital letters
        m = re.match(rf"\s*(?:mingo,?\s+)?{_PUT}\s+((?:[A-ZÀ-Ý]|[Ll][aoe]\s+[A-ZÀ-Ý]).*?\s+(?:di|dei|degli|della|delle|d['’])\s*[A-ZÀ-Ý].*)", original, re.I) \
            if re.search(r"\b(?:di|dei|degli|della|delle|d['’])\s*[A-ZÀ-Ý]", original) and re.search(rf"(?i:{_PUT})\s+(?:(?:[Ll][aoe]|[Ii]l)\s+)?[A-ZÀ-Ý]", original) else None
    if not m and len(n.split()) <= 6 and not _NOT_A_NAME.search(n):  # «metti Laura Pausini», «metti i Pooh»: a name, by its capital letter
        m = re.fullmatch(r"\W*(?:[Mm]ingo\W+)?(?i:metti(?:mi)?|fammi sentire|fammi ascoltare|riproduci)\s+((?:(?:il|lo|la|i|gli|le)\s+|[Ll]['’])?[A-ZÀ-Ý].+?)[.!?]*", original)
    if m:
        query = re.sub(rf"^{_ANY}{_SONG}(?:\s+(?:che\s+si\s+chiama|intitolat\w|di|dei|degli|della|delle|del|dello|d))?\s+", "", m.group(1).strip(" .!?"), flags=re.I)
        query = re.sub(r"\s+(?:per\s+favore|grazie|su\s+spotify)$", "", query, flags=re.I)
        if not re.fullmatch(r"(?:adesso|ora|subito|ancora|un\s+po|di\s+nuovo|e\s+basta|per\s+favore|grazie|bella|qualcosa|qualunque)", query):
            return Intent("play_song", {"query": query})


def do_play_song(core, query: str) -> dict:
    if not spotify.there():
        return reply("Per la musica uso Spotify, e su questo PC non c'è. Si installa gratis dal Microsoft Store.", kind="warn")
    playing = spotify.play(query)
    if playing:
        return reply(f"Metto {playing}.", kind="ok")
    return reply(f"Ti ho aperto su Spotify la ricerca di «{query}»: premi ▶ sulla canzone che vuoi.", kind="info")


PLAY_CHECKS = 10  # every quarter of a second


# «alza il volume», «muto», «metti in pausa la musica»: found by pcdo.match, done here (Assistant.do_pc_do asks for
# act_<action>). They were the Assistant's _do_<action>.
def act_volume_up(core) -> dict:
    return windows.volume(core, change=0.1)


def act_volume_down(core) -> dict:
    return windows.volume(core, change=-0.1)


def act_volume_set(core, level: int) -> dict:
    return windows.volume(core, level=level)


def act_mute(core) -> dict:
    return windows.volume(core, muted=True)


def act_unmute(core) -> dict:
    return windows.volume(core, muted=False)


def act_media_pause(core) -> dict:
    if voices.sound_in_use() is False:  # one key for both: with nothing playing it would start the music, saying «Pausa.»
        return reply("Adesso non sta suonando niente.")
    pcdo.media("play_pause")
    return reply("Pausa.", kind="ok")


def act_media_play(core) -> dict:
    pcdo.media("play_pause")
    for _ in range(PLAY_CHECKS):  # with no player open the key does nothing: «Riparte.» only if something is heard (None: not known)
        if voices.sound_in_use() is not False:
            return reply("Riparte.", kind="ok")
        time.sleep(0.25)
    return reply("Non è ripartito niente: apri prima il programma della musica, poi ci penso io.", kind="warn")


def act_media_next(core) -> dict:
    pcdo.media("next")
    return reply("Prossima.", kind="ok")


def act_media_prev(core) -> dict:
    pcdo.media("prev")
    return reply("Precedente.", kind="ok")


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("video_call", r"videochiamat\w*|video\s+chiamat\w*|(?:collegar\w*|entrar\w*|partecipar\w*|usar\w*)\s+(?:a|in|su|con)?\s*"
                   r"(?:zoom|teams|meet|skype)|(?:riunione|lezione)\s+(?:online|su\s+zoom|su\s+teams|su\s+meet)",
     "Con WhatsApp sul computer: apri la chat della persona e premi l'icona della videocamera in alto. Per Zoom, Teams o "
     "Meet: apri il link dell'invito che ti hanno mandato (nella mail o nel messaggio), premi «Partecipa» e, se lo "
     "chiede, consenti microfono e videocamera. Se non ti sentono, dimmi «il microfono non va».", None),
    ("share_screen", r"condivid\w*\s+(?:lo\s+)?schermo|mostrare\s+lo\s+schermo\s+in\s+(?:chiamata|videochiamata)",
     "In Teams, Zoom o Meet c'è il pulsante «Condividi» (un riquadro con la freccia): scegli lo schermo o la finestra.", None),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("volume_set", r"\b(?:volume|audio|suono)\b.*?\b(?:a|al|allo|sul|fino\s+a)\s+"
                   r"(\d{1,3}|dieci|venti|trenta|quaranta|cinquanta|sessanta|settanta|ottanta|novanta|cento|massimo|minimo|meta)\b"),
    ("volume_up", r"^(?:piu|ancora)\s+(?:volume|audio|forte)$|\b(?:alza(?:mi)?|aumenta|sali|piu\s+alto|piu\s+forte|volume\s+su|alzare)\b.*\b(?:volume|audio|suono|musica)\b|"
                  r"\b(?:volume|audio)\s+(?:piu\s+)?(?:alto|su|forte)\b|^alza\b.*\b(?:troppo\s+(?:basso|piano)|non\s+sento)\b|"
                  r"^(?:piu\s+forte|alza(?:lo)?|volume\s+piu\s+alto)$|^alza(?:lo)?\s+(?:un\s+(?:po|pochino|pochettino|attimo)|di\s+piu|ancora)$"),
    ("volume_down", r"^meno\s+(?:volume|audio|forte)$|\b(?:abbassa(?:mi)?|diminuisci|riduci|piu\s+basso|piu\s+piano|volume\s+giu|abbassare)\b.*\b(?:volume|audio|suono|musica)\b|"
                    r"\b(?:volume|audio)\s+(?:piu\s+)?(?:basso|giu|piano)\b|^abbassa\b.*\btroppo\s+(?:forte|alto)\b|"
                    r"^(?:piu\s+piano|abbassa(?:lo)?|volume\s+piu\s+basso)$|^abbassa(?:lo)?\s+(?:un\s+(?:po|pochino|pochettino|attimo)|di\s+piu|ancora)$"),
    ("unmute", r"\b(?:riattiva|rimetti|ridammi|accendi|togli\s+(?:il\s+)?muto)\b.*\b(?:audio|suono|volume)\b|\btogli\s+(?:il\s+)?muto\b"),
    ("mute", r"^muto$|^(?:zitto|zitta|zitti|basta\s+audio|stai\s+zitto)$|\bazzera\s+(?:l\s+|il\s+)?(?:audio|volume|suono)\b|\btogli\s+(?:tutto\s+)?(?:il\s+)?volume\b|\b(?:metti\w*\s+(?:in\s+|il\s+)?muto|silenzia\w*|^silenzio|ammutolisci|togli\s+(?:l\s+)?audio|togli\s+(?:il\s+)?suono|spegni\s+(?:l\s+)?audio|"
             r"azzera\s+il\s+volume)\b"),
    ("media_pause", r"\b(?:metti\s+in\s+pausa|pausa)\b.*\b(?:musica|canzone|video|brano|spotify|youtube|film|podcast)\b|"
                    r"\b(?:ferma|stoppa|fermami)\b.*\b(?:musica|canzone|video|brano|film|podcast)\b|"
                    r"^(?:pausa|metti\s+(?:in\s+)?pausa|stop\s+musica)$"),
    # «rimetti la canzone di prima» is the one before (media_prev)
    ("media_play", r"^(?!.*\b(?:di\s+prima|precedente)\b).*?\b(?:riprendi|fai\s+ripartire|riparti|play|continua|rimetti|fai\s+partire)\b.*\b(?:musica|canzone|video|brano|spotify|film|podcast)\b|"
                   r"^(?:play|riprendi)$"),
    ("media_next", r"\b(?:prossima|successiva|salta|avanti|next|cambia)\b.*\b(?:canzone|brano|traccia|pezzo)\b|"
                   r"\b(?:canzone|brano|traccia)\s+(?:successiv\w*|dopo|seguente)\b|^(?:salta|prossima)$"),
    ("media_prev", r"\b(?:precedente|indietro|torna)\b.*\b(?:canzone|brano|traccia|pezzo)\b|\b(?:canzone|brano|traccia)\s+(?:precedente|prima)\b"),
]

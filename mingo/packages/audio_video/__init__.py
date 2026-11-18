"""Audio e video: suono, cuffie, microfono, webcam, volume e musica. Leggi README.md."""
from mingo.core.answer import reply
from mingo.tools import pcdo
from mingo.understanding.problems import _BROKEN

from . import windows
from .windows import act_fix_balance  # noqa: F401  the «Rimetti l'audio al centro» button of the audio_balance guide

NAME = "audio_video"
TITLE = "Audio e video"
EXAMPLES = ["le cuffie non si sentono", "non mi sentono in videochiamata", "la webcam non va",
            "sento solo da una cuffia", "alza il volume"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
FOR_AI = {}  # the catalogue for the AI comes later (docs/architettura-pacchetti.md, section 13)

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The regexes are the ones of
# fixit._RULES and pcguide.GUIDES, moved as they were.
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
     "broken": _BROKEN + r"|non\s+ha\b|basso|bassissimo|gracchi\w*|disturbat\w*|frusci\w*|dalle\s+casse|dal\s+pc\s+invece|non\s+sento|"
               r"collegat\w*|attaccat\w*|inserit\w*|suona|rumore",
     "examples": ["le cuffie non si sentono", "audio rotto", "le casse sono collegate ma non suonano"],
     "fix": windows.fix_audio,
     "related": ["bluetooth"]},  # headphones that «do not connect» may be the Bluetooth
    {"id": "audio_balance", "group": "Audio",
     "about": r"\b(?:audio|suono|cuffi\w*|auricolar\w*|casse|cassa|altoparlant\w*|musica)\b|\bsento\s+solo\b|"
              r"\bsi\s+sente\s+solo\b",
     "broken": r"(?:da\s+)?un\s+(?:solo\s+)?lato|solo\s+(?:a\s+|da\s+)?(?:destra|sinistra)|una\s+(?:sola\s+)?(?:cuffia|cassa)|"
               r"un\s+(?:solo\s+)?(?:orecchio|auricolare|altoparlante)|sbilanciat\w*|bilanciament\w*",
     "examples": ["sento solo da una cuffia", "l'audio esce da un lato solo", "le casse sono sbilanciate"],
     "guide": "L'audio da un lato solo è quasi sempre il bilanciamento destra/sinistra spostato: lo rimetto al centro io. "
              "Se resta, controlla che «Audio spaziale» (Impostazioni › Audio) sia spento.",
     "button": ("Rimetti l'audio al centro", "fix_balance", None, {}),
     "first": True},
]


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
    pcdo.media("play_pause")
    return reply("Pausa.", kind="ok")


def act_media_play(core) -> dict:
    pcdo.media("play_pause")
    return reply("Riparte.", kind="ok")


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
    ("share_screen", r"condivid\w*\s+(?:lo\s+)?schermo|mostrare\s+lo\s+schermo\s+in\s+(?:chiamata|videochiamata)",
     "In Teams, Zoom o Meet c'è il pulsante «Condividi» (un riquadro con la freccia): scegli lo schermo o la finestra.", None),
]

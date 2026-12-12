"""Aggiornamenti: Windows Update bloccato o che non parte, e rimetterlo a nuovo. Leggi README.md."""
from mingo.core.answer import btn, reply, settings_btn
from mingo.tools import fixit
from mingo.understanding.problems import BROKEN

from . import windows

NAME = "updates"
TITLE = "Aggiornamenti"
EXAMPLES = ["gli aggiornamenti sono bloccati", "windows update non funziona", "il pc non si aggiorna"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

# The known problems, tried by the core's engine (mingo/understanding/problems.py) in its ORDER (moved from the pc package).
PROBLEMS = [
    {"id": "updates",
     "about": r"\b(?:aggiornament\w*|windows\s+update|update|aggiorn\w*\s+(?:il\s+)?(?:windows|pc|computer|sistema))\b|"
              r"\bwindows\b.*\baggiorn\w*|\b(?:pc|computer|portatile)\b.*\bnon\s+si\s+aggiorn\w*",
     "broken": BROKEN + r"|bloccat\w*|fallit\w*|infinit\w*|non\s+finisce|si\s+ferma|ferm\w*|percentuale|riavvi\w*|come\s+si|"
               r"come\s+aggiorn\w*|aggiorn\w*",
     "examples": ["gli aggiornamenti sono bloccati", "windows update non funziona", "il pc non si aggiorna"],
     "fix": windows.fix_updates},
]


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("update", r"aggiorn\w*\s+(?:windows|il\s+pc|il\s+computer)|windows\s+update|aggiornament\w*\s+(?:di\s+)?windows",
     "Impostazioni › Windows Update › «Verifica disponibilità aggiornamenti», poi riavvia quando te lo chiede.",
     {"settings": "ms-settings:windowsupdate"}),
]


# The PC actions of this area: the core's engine pcdo.match tries them in pcdo.ORDER, Assistant.do_pc_do runs
# act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("update_reset", r"\b(?:resett\w*|reimpost\w*|ripar\w*|ripristin\w*|sblocc\w*|azzer\w*)\s+(?:gli\s+|l\s+)?"
                     r"(?:aggiornamenti|aggiornamento|windows\s+update)\b|\bsoftwaredistribution\b|\bcatroot2?\b"),
]

# Windows Update from scratch (item 482 of the list, risky: only proposed, with a button). The two folders are
# renamed, not deleted: they stay as a copy in C:\Windows
UPDATE_RESET = r"""
$services = 'wuauserv','cryptSvc','bits','msiserver'
Stop-Service -Name $services -Force -ErrorAction SilentlyContinue
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
foreach ($p in "$env:windir\SoftwareDistribution", "$env:windir\System32\catroot2") {
  $leaf = Split-Path $p -Leaf
  try { if (Test-Path $p) { Rename-Item -LiteralPath $p -NewName "$leaf.mingo-$stamp" -ErrorAction Stop }; $r[$leaf] = 'ok' }
  catch { $r[$leaf] = $_.Exception.Message }
}
Start-Service -Name $services -ErrorAction SilentlyContinue
"""


def act_update_reset(core) -> dict:
    return reply("Rimetto a nuovo Windows Update: fermo i suoi servizi, metto da parte la cartella dove scarica gli "
                 "aggiornamenti e quella delle loro firme, e lo faccio ripartire. Gli aggiornamenti già installati "
                 "restano; Windows riscarica solo quelli in sospeso. Procedo?",
                 {"type": "buttons", "buttons": [btn("Sì, rimetti a nuovo Windows Update", "update_reset_now", style="danger")]},
                 kind="warn")


def act_update_reset_now(core) -> dict:
    got = fixit.elevated(UPDATE_RESET, timeout=300)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    failed = [f"{k}: {v}" for k, v in got.items() if k in ("SoftwareDistribution", "catroot2") and v != "ok"]
    if failed or got.get("error"):
        return reply("Non sono riuscito a rimettere a nuovo Windows Update (" + "; ".join(failed or [got["error"]])
                     + "). Riavvia il PC e riprova.", kind="warn")
    return reply("Fatto: Windows Update riparte da capo. Nella pagina che ti apro premi «Verifica disponibilità "
                 "aggiornamenti». Le cartelle vecchie restano in C:\\Windows con «.mingo-» nel nome: quando gli "
                 "aggiornamenti vanno, si possono cancellare.",
                 {"type": "buttons", "buttons": [settings_btn("Windows Update", "update")]}, kind="ok")

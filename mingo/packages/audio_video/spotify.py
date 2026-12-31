"""A song on Spotify, with no account to connect: its search is opened with its own link, and the ▶ of the first result is
pressed through what Windows gives to screen readers (UI Automation). Works with the free Spotify too."""
import os
import subprocess
import time
from urllib.parse import quote

from mingo.core.config import IS_WINDOWS
from mingo.engines.engine import NO_WINDOW
from mingo.tools import pcdo
from mingo.tools.finder import nearness

# «look»: the names of the ▶ buttons, one a line; otherwise the one with that name is pressed. The name comes in the
# environment: what was said never becomes a command
_SCRIPT = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [Windows.Automation.AutomationElement]
$p = Get-Process Spotify -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { exit }
$all = $A::FromHandle($p.MainWindowHandle).FindAll('Descendants',
  (New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty, [Windows.Automation.ControlType]::Button)))
foreach ($b in $all) {
  $name = $b.Current.Name
  if (-not $env:MINGO_PLAY) { if ($name -match '^(Riproduci|Play) ') { $name } }
  elseif ($name -eq $env:MINGO_PLAY) { $b.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); 'fatto'; exit }
}
"""


def _buttons(press: str = "") -> list[str]:
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT], capture_output=True, timeout=20,
                          creationflags=NO_WINDOW, env={**os.environ, "MINGO_PLAY": press})
    return done.stdout.decode("utf-8", "replace").splitlines()


def there() -> bool:
    return IS_WINDOWS and pcdo._there("spotify:")


def best(query: str, names: list[str], before: set[str]) -> str:
    """The button of what was asked: the nearest name, or the first new one (Spotify understands misspelt names too). Just
    opened (nothing before) the new ones are those of its first page, not of the search: only the nearest then."""
    new = [name for name in names if name not in before]
    near = max(new or names, key=lambda name: nearness(query, name.split(" ", 1)[1]), default="")
    return near if near and nearness(query, near.split(" ", 1)[1]) >= 0.75 else next(iter(new), "") if before else ""


def play(query: str, wait: float = 15) -> str:
    """Starts it and returns what is playing («Albachiara di Vasco Rossi»), "" when the search is open but nothing started."""
    before = set(_buttons())
    os.startfile("spotify:search:" + quote(query, safe=""))
    until, seen = time.monotonic() + wait, None
    while time.monotonic() < until:
        names = _buttons()
        name = best(query, names, before)
        if name and names == seen:  # the page has finished changing
            return name.split(" ", 1)[1] if _buttons(press=name) else ""
        seen = names
        time.sleep(0.3)
    return ""

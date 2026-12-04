"""«svuota la cartella degli screenshot»: the files go to the safe area after «Sì», never a new screenshot."""
import pytest

from mingo.core import config
from mingo.understanding.router import route


@pytest.mark.parametrize("text,folder", [
    ("svuota la cartella degli screenshot", "Screenshot"),
    ("no cancella gli screenshot", "Screenshot"),
    ("elimina tutti gli screenshot", "Screenshot"),
    ("svuota la cartella download", "Download"),
    ("elimina i file nei download", "Download"),
    ("svuota i download", "Download"),
])
def test_emptying_a_folder_is_understood(text, folder):
    intent = route(text)
    assert intent.name == "empty_folder" and intent.args == {"folder": folder}


@pytest.mark.parametrize("text,name", [
    ("fai uno screenshot", "pc_do"), ("fammi uno screen", "pc_do"),
    ("svuota il cestino", "pc_do"), ("come si cancellano gli screenshot", "howto"),
])
def test_other_requests_stay_what_they_were(text, name):
    assert route(text).name == name


def test_a_delete_request_never_takes_a_screenshot():
    from mingo.tools import pcdo
    for text in ("cancella gli screenshot", "svuota la cartella degli screenshot", "togli gli screenshot"):
        assert pcdo.match(text) is None or pcdo.match(text)["action"] != "screenshot"


def test_the_screenshots_go_in_windows_own_folder():
    """Windows' «Pictures\\Screenshots» is shown as «Screenshot» in Italian: never a second folder next to it."""
    pictures = config.user_folders()["Immagini"]
    assert config.screenshots_dir() == pictures / "Screenshots"
    (pictures / "Screenshot").mkdir(parents=True)  # an older Mingo's folder, alone: still used
    assert config.screenshots_dir() == pictures / "Screenshot"
    (pictures / "Screenshots").mkdir()
    assert config.screenshots_dir() == pictures / "Screenshots"


def test_emptying_asks_first_then_moves_to_the_safe_area_with_undo():
    from mingo.core.assistant import Assistant
    from mingo.packages import files as files_pkg

    shots = config.screenshots_dir()
    (shots / "vecchi").mkdir(parents=True)
    for i in range(3):
        (shots / f"Screenshot {i}.png").write_bytes(b"x" * 10)
    (shots / "desktop.ini").write_text("x")
    a = Assistant()
    asked = files_pkg.do_empty_folder(a, "Screenshot")
    assert "3 file" in asked["text"] and len(list(shots.glob("*.png"))) == 3  # nothing moved before «Sì»
    plan = next(b for b in asked["blocks"] if b["type"] == "buttons")["buttons"][0]["args"]["plan"]
    done = files_pkg.act_quarantine_apply(a, plan)
    assert done["kind"] == "ok" and not list(shots.glob("*.png"))
    assert (shots / "vecchi").is_dir() and (shots / "desktop.ini").exists()  # folders and Windows' file stay

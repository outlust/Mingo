"""The package contract (docs/pacchetti.md), checked on every package in packages.ALL."""
import importlib
import json
import re
import types
from pathlib import Path

import pytest

from mingo import packages
from mingo.understanding import router
from mingo.core.assistant import Assistant
from mingo.core.intent import Intent

FIELDS = ("NAME", "TITLE", "EXAMPLES", "SETTINGS", "JOBS", "TOOLS", "USES")
README = ["# ", "## Cosa fa", "## Frasi che capisce", "## Frasi che NON deve prendere",
          "## Regole e posizione in RULES", "## Intent e pulsanti", "## Uso dell'IA", "## Strumenti offerti",
          "## Strumenti usati", "## Impostazioni e lavori automatici", "## Novità ed eventi",
          "## Cosa si può annullare", "## Telefono", "## Test, corpus e check su Windows", "## Limiti noti"]


def problems(packages) -> list[str]:
    """What breaks the contract, in words; [] when all is right."""
    out = []
    names = [getattr(p, "NAME", None) for p in packages]
    out += [f"NAME {n} is used twice" for n in set(names) if names.count(n) > 1]
    offered = {t for p in packages for t in getattr(p, "TOOLS", {})}
    seen = {}
    for p in packages:
        out += [f"{p.__name__} has no {f}" for f in FIELDS if not hasattr(p, f)]
        if not (p.__doc__ or "").strip():
            out.append(f"{p.__name__} has no docstring")
        out += [f"{p.__name__} uses {t}, which no package offers" for t in getattr(p, "USES", []) if t not in offered]
        for fn in dir(p):
            if fn.startswith(("do_", "act_")):
                if hasattr(Assistant, fn):  # the Assistant method would win without anyone noticing
                    out.append(f"{p.__name__}.{fn} has the name of an Assistant method")
                if fn in seen:
                    out.append(f"{fn} is in both {seen[fn]} and {p.__name__}")
                seen[fn] = p.__name__
    return out


def test_every_package_keeps_the_contract():
    assert problems(packages.ALL) == []


@pytest.mark.parametrize("p", packages.ALL, ids=lambda p: p.__name__)
def test_files_of_a_package(p):
    importlib.import_module(p.__name__)  # imports on Linux too: no Windows-only import at module level
    folder = Path(p.__file__).parent
    for f in folder.rglob("*.py"):
        for other in re.findall(r"mingo\.pacchetti\.(\w+)", f.read_text(encoding="utf-8")):
            assert other == p.__name__.split(".")[-1], f"{f.name} imports the package {other}: ask core.tool() instead"
    readme = (folder / "README.md").read_text(encoding="utf-8").splitlines()
    for heading in README:
        assert any(line.startswith(heading) for line in readme), f"README.md has no «{heading}»"


def test_no_name_is_defined_twice_in_a_file():
    # seen on the real PC: a second winsys._send (for Notepad) replaced the one that types, and «scrivi» crashed
    import ast

    from mingo.desktop import winsys

    twice = []
    for f in Path(packages.__file__).parents[1].rglob("*.py"):
        names = [n.name for n in ast.parse(f.read_text(encoding="utf-8")).body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        twice += [f"{f.name}: {n}" for n in set(names) if names.count(n) > 1]
    assert twice == []
    assert winsys._send([]) is True  # the keys' one: nothing to type, nothing sent


@pytest.mark.parametrize("p", packages.ALL, ids=lambda p: p.__name__)
def test_groups_of_a_package(p):
    entries = getattr(p, "PROBLEMS", [])
    if any("group" in e for e in entries):  # groups are all or nothing in a package
        for e in entries:
            assert isinstance(e.get("group"), str) and e["group"].strip(), f"{e['id']} has no group"


def fake_package(name="prova", title="Prova"):
    p = types.ModuleType(f"mingo.packages.{name}", "A package used only by these tests.")
    p.NAME, p.TITLE, p.EXAMPLES, p.SETTINGS, p.JOBS, p.USES = name, title, ["prova"], {}, {}, []
    p.TOOLS = {"saluta": lambda who: f"ciao {who}"}
    p.do_demo_hello = lambda core, who="Ada": {"text": f"ciao {who}", "blocks": [], "kind": "info"}
    p.act_demo_hello = p.do_demo_hello
    return p


def test_the_checks_see_a_broken_package():
    good, bad = fake_package(), fake_package()
    bad.USES = ["meteo"]
    bad.act_chat = lambda core: None
    found = problems([good, bad])
    assert "NAME prova is used twice" in found
    assert any("uses meteo" in f for f in found)
    assert any("act_chat has the name of an Assistant method" in f for f in found)
    assert any("do_demo_hello is in both" in f for f in found)
    assert problems([good]) == []


def test_handle_and_act_reach_a_package_and_say_when_it_is_off(monkeypatch):
    monkeypatch.setattr(packages, "ALL", [fake_package()])
    monkeypatch.setattr(router, "route", lambda text: Intent("demo_hello", {"who": "Bruno"}))
    a = Assistant()
    assert a.handle("saluta Bruno")["text"] == "ciao Bruno"
    assert a.act("demo_hello", {})["text"] == "ciao Ada"
    assert a.tool("saluta")("Ada") == "ciao Ada"
    assert a.tool("meteo") is None

    a.settings.packages["prova"] = False
    off = "Questo è nel pacchetto Prova, spento"
    assert a.handle("saluta Bruno")["text"] == off
    assert a.act("demo_hello", {})["text"] == off
    assert a.tool("saluta") is None
    assert a.act("demo_nothing", {})["text"] == "Azione sconosciuta."


def test_an_old_settings_file_loads_the_same():
    from mingo.core.config import Settings, data_dir

    data_dir().mkdir(parents=True, exist_ok=True)
    (data_dir() / "settings.json").write_text(json.dumps({"city": "Bologna", "speak_replies": True}), encoding="utf-8")
    s = Settings.load()
    assert (s.city, s.speak_replies, s.packages) == ("Bologna", True, {})
    s.packages["prova"] = False
    s.save()
    assert Settings.load().packages == {"prova": False}


def test_settings_and_home_tiles_of_a_package_switched_off_are_hidden():
    from mingo.core.assistant import Assistant
    a = Assistant()
    keys = {i["key"] for i in a.settings_view()["items"]}
    assert {"tidy_downloads", "duplicate_scan", "health_watch", "download_guard", "clickfix_guard"} <= keys
    assert any(t["text"] == "trova i file doppi" for t in a.home()["tasks"])
    a.settings.packages["files"] = False
    assert not {"tidy_downloads", "duplicate_scan"} & {i["key"] for i in a.settings_view()["items"]}
    assert not any(t["package"] == "files" for t in a.home()["tasks"])


def test_the_google_drive_section_needs_the_phone_package():
    from mingo.core.assistant import Assistant
    a = Assistant()
    assert a.settings_view()["google"] is not None
    a.settings.packages["phone"] = False
    assert a.settings_view()["google"] is None  # menu.js googleRow shows nothing


def test_the_packages_page_lists_and_switches_packages():
    """The data behind Impostazioni → Pacchetti (Pietro draws the page): every package, and its switch."""
    a = Assistant()
    view = a.settings_view()["packages"]
    assert [v["key"] for v in view] == [f"package:{p.NAME}" for p in packages.ALL] and all(v["on"] for v in view)
    desktop = next(v for v in view if v["key"] == "package:desktop")
    assert desktop["title"] == "Personalizzazione" and "Start" in desktop["groups"]
    a.set_setting("package:desktop", False)
    assert a.settings.packages["desktop"] is False  # on or off takes effect when Mingo starts again
    with pytest.raises(ValueError):
        a.set_setting("package:nothing", True)

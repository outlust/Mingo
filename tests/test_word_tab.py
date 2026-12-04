"""The «Mingo» tab in Word: the buttons of ribbon.xml call macros that exist, the macros ask Mingo for actions that
exist with the arguments they take, and the template is put in Word's STARTUP folder once, kept up to date."""
import inspect
import re
import zipfile

import pytest

from mingo.packages import documents
from mingo.packages.documents import word_tab

WORD = word_tab.TEMPLATE.parent
BAS = (WORD / "mingo.bas").read_text(encoding="utf-8")
RIBBON = (WORD / "ribbon.xml").read_text(encoding="utf-8")


def test_every_button_has_its_macro():
    actions = re.findall(r'onAction="(\w+)"', RIBBON)
    assert len(actions) == 5
    for name in actions:
        assert re.search(rf"^Public Sub {name}\(control As IRibbonControl\)", BAS, re.M), name


def test_the_macros_ask_for_what_mingo_does():
    asked = set(re.findall(r'""action"": ""(\w+)""', BAS))
    assert asked == {"doc_run", "doc_live_stop", "doc_from_word"}
    for name in asked:
        assert hasattr(documents, f"act_{name}"), name
    sent = set(re.findall(r'""(\w+)"": ', BAS.split("Private Sub WorkOnDocument", 1)[1].split("End Sub", 1)[0]))
    assert sent - {"action", "args"} == set(inspect.signature(documents.act_doc_run).parameters) - {"core"}
    assert set(re.findall(r'""mode"": """ & mode', BAS)) and {"correct", "outline", "live"} <= set(
        re.findall(r'WorkOnDocument "(\w+)"', BAS))


def test_the_tab_is_put_in_word_once_and_kept_up_to_date(tmp_path, monkeypatch):
    template = tmp_path / "Mingo.dotm"
    template.write_bytes(b"v1")
    monkeypatch.setattr(word_tab, "TEMPLATE", template)
    startup = tmp_path / "STARTUP"
    startup.mkdir()
    assert word_tab.install(startup) and (startup / "Mingo.dotm").read_bytes() == b"v1"
    assert not word_tab.install(startup)  # the same: not written again
    template.write_bytes(b"v2")
    assert word_tab.install(startup) and (startup / "Mingo.dotm").read_bytes() == b"v2"
    template.write_bytes(b"v3")
    monkeypatch.setattr(word_tab.shutil, "copyfile", lambda *a: (_ for _ in ()).throw(PermissionError("in use")))
    assert not word_tab.install(startup)  # Word open holds it: next time, no error


def test_no_word_no_tab(tmp_path, monkeypatch):
    monkeypatch.setattr(word_tab, "word_installed", lambda: False)
    assert not word_tab.install(tmp_path / "STARTUP")
    assert not (tmp_path / "STARTUP").exists()


def test_the_built_template_has_this_tab():
    if not word_tab.TEMPLATE.is_file():
        pytest.skip("Mingo.dotm not built yet: python packaging/make_word_tab.py")
    with zipfile.ZipFile(word_tab.TEMPLATE) as z:
        assert z.read("customUI/customUI14.xml").decode("utf-8") == RIBBON  # rebuilt after changing ribbon.xml
        assert "word/vbaProject.bin" in z.namelist()

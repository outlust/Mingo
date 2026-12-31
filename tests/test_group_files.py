"""«I tre punto md sul desktop raggruppali in una cartella» (the user, 2026-12-19): Mingo tidied Download instead.
Only the files of the type asked move, into one folder in the same place, and it can be undone."""
from mingo.core.assistant import Assistant
from mingo.core.config import user_folders


def test_the_files_of_a_type_go_in_one_folder_and_come_back(monkeypatch):
    a = Assistant()
    desktop = user_folders()["Desktop"]
    desktop.mkdir(parents=True, exist_ok=True)
    for name in ("frasi di test.md", "idee.md", "problemi.md", "lettera.txt"):
        (desktop / name).write_text("x", encoding="utf-8")
    answer = a.handle("I tre punto med che ci sono sul dekstop me li puoi raggruppare in una cartella", voice=True)
    assert "3 file" in answer["text"] and "File MD" in answer["text"]
    assert sorted(p.name for p in (desktop / "File MD").iterdir()) == ["frasi di test.md", "idee.md", "problemi.md"]
    assert (desktop / "lettera.txt").exists() and not (desktop / "idee.md").exists()
    undo = next(b for block in answer["blocks"] for b in block.get("buttons", []) if b["action"] == "undo")
    a.act("undo", undo["args"])
    assert (desktop / "idee.md").exists() and not any((desktop / "File MD").glob("*"))


def test_a_folder_name_said_is_used_and_nothing_else_moves():
    a = Assistant()
    downloads = user_folders()["Download"]
    downloads.mkdir(parents=True, exist_ok=True)
    for name in ("bolletta luce.pdf", "bolletta gas.pdf", "foto.jpg"):
        (downloads / name).write_text("x", encoding="utf-8")
    answer = a.handle("metti tutti i pdf nei download in una cartella chiamata bollette")
    assert "«bollette»" in answer["text"]
    assert sorted(p.name for p in (downloads / "bollette").iterdir()) == ["bolletta gas.pdf", "bolletta luce.pdf"]
    assert (downloads / "foto.jpg").exists()


def test_said_with_sistemare_and_the_folder_after_del():
    a = Assistant()
    desktop = user_folders()["Desktop"]
    desktop.mkdir(parents=True, exist_ok=True)
    for name in ("a.md", "b.md", "mare.jpg", "monti.png", "nota.txt"):
        (desktop / name).write_text("x", encoding="utf-8")
    answer = a.handle("Domingo, mi riesci per favore a sistemare tutti i file.md che ci sono sul desktop in una cartella?")
    assert sorted(p.name for p in (desktop / "File MD").iterdir()) == ["a.md", "b.md"], answer["text"]
    answer = a.handle("sistemami le foto del desktop in una cartella")
    assert sorted(p.name for p in (desktop / "File JPG e PNG").iterdir()) == ["mare.jpg", "monti.png"], answer["text"]
    assert (desktop / "nota.txt").exists()


def test_the_ai_s_organize_keeps_the_folder_that_was_said(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "running"})
    monkeypatch.setattr(a.llm, "chat", lambda *x, **k: '{"intent": "organize", "arg": "file"}')
    assert a._llm_route("mi daresti una sistemata al desktop").args == {"folder": "Desktop"}


def test_with_the_ai_that_chooses_the_rules_reading_stays(monkeypatch):
    """The real bug (2026-12-20): the big AI was asked to choose between «group_files» (its bare id) and «PC: mettere
    in ordine una cartella», took the second, and Mingo tidied Download; that reading was then learnt."""
    from mingo.understanding import catalog, learned, router

    a = Assistant()
    said = "Domingo, mi riesci per favore a sistemare tutti i file.md che ci sono sul desktop in una cartella?"
    intent = router.route(said)
    assert intent.name == "group_files" and a._sure(said, intent)  # the tiny model never learnt it: no AI to doubt it
    assert "cartella sola" in catalog.describe("group_files") and "in arg" not in catalog.describe("group_files")
    learned.remember_intent(said, "organize", {"folder": "Download"})  # what the bug had learnt
    assert a._learnt(said) is None
    assert a._from_choice("organize", "il desktop è un disastro, mettilo a posto").args == {"folder": "Desktop"}


def test_told_or_only_asked_no_file_moves():
    """«se metto tutte le foto in una cartella il computer va più veloce?» moved them (2026-12-25)."""
    a = Assistant()
    desktop = user_folders()["Desktop"]
    desktop.mkdir(parents=True, exist_ok=True)
    for name in ("a.pdf", "b.pdf", "mare.jpg"):
        (desktop / name).write_text("x", encoding="utf-8")
    for said in ("se metto i pdf del desktop in una cartella il computer va più veloce?",
                 "mettere i pdf del desktop in una cartella li cancella?",
                 "ho messo i pdf del desktop in una cartella e adesso non si aprono",
                 "mio figlio mette sempre i pdf del desktop in una cartella"):
        a.handle(said)
        assert sorted(p.name for p in desktop.iterdir()) == ["a.pdf", "b.pdf", "mare.jpg"], said
    a.handle("riesci a mettermi i pdf del desktop in una cartella?")  # asked as a question, but asked to do it
    assert sorted(p.name for p in (desktop / "File PDF").iterdir()) == ["a.pdf", "b.pdf"]

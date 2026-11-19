import threading
import time

import pytest

from mingo.packages.documents import textdocs


@pytest.mark.parametrize("title,program,name", [
    ("Lezione 3 - Appunti - Obsidian v1.6.7", "obsidian.exe", "Lezione 3.md"),
    ("● relazione.md - progetto - Visual Studio Code", "code.exe", "relazione.md"),
    (r"*C:\Users\me\Documents\lista.txt - Notepad++", "notepad++.exe", r"C:\Users\me\Documents\lista.txt"),
    ("lista.txt - Blocco note", "notepad.exe", "lista.txt"),
    ("Senza titolo - Blocco note", "notepad.exe", None),
])
def test_the_file_name_from_the_window_title(title, program, name):
    assert textdocs.file_name_from_title(title, program) == name


def test_an_obsidian_note_is_found_in_its_vault(tmp_path):
    vault = tmp_path / "Appunti"
    (vault / ".obsidian").mkdir(parents=True)
    note, other = vault / "Lezione 3.md", tmp_path / "Lezione 3.md"
    note.write_text("x")
    other.write_text("y")
    found = textdocs.find_open_file("Lezione 3 - Appunti - Obsidian v1.6.7", "obsidian.exe", lambda n: [other, note])
    assert found == note


def test_live_correction_of_a_note_on_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(textdocs.FileLiveCorrector, "TICK", 0.02)
    monkeypatch.setattr(textdocs.FileLiveCorrector, "QUIET", 0.05)
    note = tmp_path / "Lezione.md"
    note.write_text("# Già scritto prima, perchè no.\n", encoding="utf-8")
    fixes = {"Il professore a spiegato la **fotosintesi**.": "Il professore ha spiegato la **fotosintesi**.",
             "Il professore a spiegato la ⟦0⟧fotosintesi⟦1⟧.": "Il professore ha spiegato la ⟦0⟧fotosintesi⟦1⟧."}
    seen, ended, ready = [], threading.Event(), threading.Event()
    corrector = textdocs.FileLiveCorrector(
        note, lambda s: seen.append(s) or ((fixes[s], []) if s in fixes else None),
        lambda b, a, c: None, lambda c, reason: ended.set(), on_ready=lambda c: ready.set())
    corrector.start()
    assert ready.wait(2)
    time.sleep(0.05)
    note.write_text("# Già scritto prima, perchè no.\n- Il professore a spiegato la **fotosintesi**. Poi abbiam",
                    encoding="utf-8")  # the editor saved while you write
    deadline = time.time() + 3
    while corrector.fixed < 1 and time.time() < deadline:
        time.sleep(0.02)
    corrector.stop()
    assert ended.wait(2)
    text = note.read_text(encoding="utf-8")
    assert text == "# Già scritto prima, perchè no.\n- Il professore ha spiegato la **fotosintesi**. Poi abbiam"
    # the classic mistake is fixed without the AI, which then reads the cleaner sentence with the markup hidden;
    # the unfinished sentence and the old text are left alone
    assert seen == ["Il professore ha spiegato la ⟦0⟧fotosintesi⟦1⟧."]

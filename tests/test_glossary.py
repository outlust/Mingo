"""The words of a course, for the live transcription: rare names and terms from your notes and slides."""
import time
import zipfile
from types import SimpleNamespace

from mingo.core.assistant import Assistant
from mingo.packages import study
from mingo.tools import glossary

NOTES = ("La Rivoluzione francese. Nel 1789 il popolo prende la Bastiglia. Robespierre guida i giacobini contro i "
         "girondini. Robespierre fu ghigliottinato. La fotosintsi. Il DNA e l'ATP. IL DIRETTORIO governa dal 1795.")


def test_only_rare_words_and_never_a_typo_of_the_notes():
    words = glossary.terms([NOTES])
    assert words[0] == "Robespierre"  # the most used name first
    assert {"Bastiglia", "giacobini", "girondini", "DNA", "ATP", "Direttorio"} <= set(words)
    assert "rivoluzione" not in {w.lower() for w in words}  # common: the recogniser knows it
    assert "fotosintsi" not in words  # once, not Italian: a typo, not a word to teach
    assert "IL" not in words and "il" not in words  # a title in capitals is not an acronym


def test_the_words_fit_the_recogniser_s_prompt():
    many = " ".join(f"Nomeproprio{chr(97 + i)}{chr(97 + j)}" for i in range(26) for j in range(26))
    words = glossary.terms([many])
    assert words and len(", ".join(words)) <= glossary.MAX_PROMPT


def test_every_slide_is_read(tmp_path):
    path = tmp_path / "slide.pptx"
    with zipfile.ZipFile(path, "w") as z:
        for i in range(1, 8):  # more than the 3 slides the file search reads
            z.writestr(f"ppt/slides/slide{i}.xml", f"<p:sld><a:p><a:t>Titolo {i}</a:t></a:p>"
                                                   f"<a:p><a:t>Mitocondrio{i}</a:t></a:p></p:sld>")
    text = glossary.read(path)
    assert "Mitocondrio7" in text and "Titolo 1\nMitocondrio1" in text


def test_a_generic_folder_is_not_a_course(tmp_path):
    desk = tmp_path / "Desktop"
    course = tmp_path / "Storia"
    for folder in (desk, course):
        folder.mkdir()
        (folder / "appunti.md").write_text("x", encoding="utf-8")
        (folder / "slide.pdf").write_bytes(b"x")
        (folder / "foto.jpg").write_bytes(b"x")
    assert glossary.course_files(desk / "appunti.md", {desk}) == []
    assert [p.name for p in glossary.course_files(course / "appunti.md", {desk})] == ["slide.pdf"]


def test_the_course_words_reach_the_session_and_the_chat(tmp_path):
    course = tmp_path / "Storia"
    course.mkdir()
    notes = course / "appunti.md"
    notes.write_text(NOTES, encoding="utf-8")
    (course / "slide.md").write_text("Danton e Marat. Danton.", encoding="utf-8")
    a = Assistant()
    session = SimpleNamespace(title="Lezione di storia", glossary=[])
    study._course_words(a, session, {"kind": "file", "path": str(notes), "name": notes.name})
    assert "Robespierre" in session.glossary and "Danton" in session.glossary
    info = [e["text"] for e in a.events.since(0) if e["type"] == "live_info"][-1]
    assert info.startswith(f"Ho preso {len(session.glossary)} parole del corso da «appunti.md» e da un altro file della cartella")


def test_without_a_document_the_files_named_like_the_lesson(tmp_path, monkeypatch):
    slides = tmp_path / "Biologia cellulare.md"
    slides.write_text("Il ribosoma e il mitocondrio. Il ribosoma.", encoding="utf-8")
    other = tmp_path / "spesa.md"
    other.write_text("biologia? no", encoding="utf-8")
    a = Assistant()
    monkeypatch.setattr(a.index, "search", lambda q, **k: [{"path": str(other)}, {"path": str(slides)}])
    session = SimpleNamespace(title="Lezione di biologia", glossary=[])
    study._course_words(a, session, None)
    assert "ribosoma" in session.glossary

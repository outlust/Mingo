from mingo import notebook
from mingo.assistant import Assistant
from mingo.tools import review


def test_only_finished_sentences_are_corrected_where_they_are():
    text = "lui a mangiato la piza. Poi siamo andati a squola e"
    edits = notebook.live_edits(text, len(text), review.sure_fix)
    out = text
    for e in edits:  # the last first, as the editor applies them
        out = out[:e["start"]] + e["text"] + out[e["end"]:]
    assert out == "Lui ha mangiato la pizza. Poi siamo andati a squola e"  # the sentence being written waits
    assert {e["old"] for e in edits} == {"lui", "a", "piza"}
    whole = notebook.live_edits(text, None, review.sure_fix)  # the writer went to the next paragraph
    assert any(e["text"] == "scuola" for e in whole)


def test_notes_are_markdown_files_in_the_memory():
    a = Assistant()
    nb = a.notebook
    name = nb.new_name()
    nb.save(name, "# Lezione\n\nIl sole è una stella.")
    assert nb.read(name).startswith("# Lezione") and nb.notes()[0]["name"] == name
    assert (a.memory.root / "Quaderno" / f"{name}.md").is_file()
    assert nb.rename(name, "Fisica: il sole?") == "Fisica il sole"
    assert nb.read("Fisica il sole").endswith("stella.")
    assert nb.new_name() != nb.new_name("Altro")


def test_the_notebook_corrects_with_the_chosen_correction():
    a = Assistant()
    a.llm = None  # sure corrections: no AI
    edits = a.notebook_fix("ho visto la machina di papa'. E", 30)
    assert [e["text"] for e in edits] == ["papà", "macchina", "Ho"]

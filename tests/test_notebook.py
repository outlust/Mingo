import json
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


def test_windows_search_query_is_safe_and_only_on_windows(monkeypatch, tmp_path):
    from pathlib import Path

    from mingo.tools import winsearch

    words = winsearch.terms("trova il documento che parla del preventivo 2024'; DROP")
    assert words == ["preventivo", "2024", "drop"]  # no quotes, no little words
    sql = winsearch.build_sql(words, [Path("C:/Users/Ada/Documents")])
    assert "CONTAINS(*, '\"preventivo*\" AND \"2024*\" AND \"drop*\"', 1040)" in sql
    assert "SCOPE='file:C:/Users/Ada/Documents'" in sql
    monkeypatch.setattr(winsearch, "IS_WINDOWS", False)
    assert winsearch.search("preventivo", [tmp_path]) == []


def test_pc_security_in_plain_words(monkeypatch):
    from mingo.tools import security

    ok = {"defender": {"on": True, "realtime": True, "days": 1}, "antivirus": [], "uac": 1,
          "firewall": [{"name": "Domain", "on": True}, {"name": "Private", "on": True}]}
    assert [c["level"] for c in security.judge_status(ok)] == ["ok", "ok"]
    off = dict(ok, defender={"on": True, "realtime": False, "days": 1}, uac=0)
    assert [c["level"] for c in security.judge_status(off)] == ["pericolo", "ok", "attenzione"]
    other = dict(ok, defender=None, antivirus=[{"name": "Avast", "state": 266240}])  # another antivirus, on
    assert security.judge_status(other)[0]["text"] == "Antivirus attivo: Avast."
    a = Assistant()
    monkeypatch.setattr(security, "pc_status", lambda: off)
    out = a.handle("il mio pc è protetto?")
    assert "non è del tutto protetto" in json.dumps(out, ensure_ascii=False)


def test_memory_finds_by_meaning():
    a = Assistant()
    a.memory.remember_fact("il commercialista si chiama Rossi e riceve il martedì")
    a.memory.remember_fact("la password del wifi è sul frigo")
    assert "Rossi" in json.dumps(a.handle("cosa sai dei commercialisti?"), ensure_ascii=False)  # another form

    class Brain:
        def status(self):
            return {"state": "ready"}

        def chat(self, system, user, **kw):
            assert "ragioniere" in user and "1. il commercialista" in user
            return json.dumps({"righe": [1, 1, 7]})  # a repeat and a number that does not exist are dropped
    a.llm = Brain()
    out = json.dumps(a.handle("cosa ti avevo detto sul ragioniere?"), ensure_ascii=False)
    assert "Rossi" in out and "frigo" not in out


def test_what_follows_a_list_of_files(tmp_path, monkeypatch):
    a = Assistant()
    files = [tmp_path / "bolletta marzo.pdf", tmp_path / "bolletta aprile.pdf"]
    for f in files:
        f.write_text("x")
    a.reply_files = a._file_list([a._file_row(f) for f in files])
    opened = []
    monkeypatch.setattr(a, "act_open_file", lambda path: opened.append(("file", path)) or {"text": "ok"})
    monkeypatch.setattr(a, "act_open_location", lambda path: opened.append(("folder", path)) or {"text": "ok"})
    a.handle("apri la seconda")
    a.handle("aprilo")
    a.handle("fammi vedere dov'è")
    assert opened == [("file", str(files[1])), ("file", str(files[0])), ("folder", str(files[0]))]
    assert "quale apro" in json.dumps(a.handle("apri il quinto"), ensure_ascii=False)

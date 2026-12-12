"""The 1002 Windows problems (mingo/data/problemi_windows.md): all read, found by their words, given to the AI as a
note only when one is really close, with a button when Mingo does it itself."""
from mingo.understanding import windows_kb as kb


def test_the_whole_list_is_read():
    problems = kb.problems()
    assert len(problems) == 1002 and [p.n for p in problems] == list(range(1, 1003))
    assert sum(p.risky for p in problems) == 128 and len({p.category for p in problems}) == 42
    assert {p.level for p in problems} == {"F", "M", "A"}


def test_a_problem_said_in_other_words_is_found():
    assert kb.find("il pc prende un indirizzo che inizia con 169.254")[0][0].n == 304
    assert kb.find("la coda di stampa è bloccata e non si cancella niente")[0][0].n in (358, 359)
    assert kb.find("il wifi si stacca di continuo")[0][0].n == 299  # «Wi-Fi» in the list, «disconnette»
    assert kb.words("formattarla") == kb.words("formattare") and kb.words("lentissimo") == kb.words("lento")


def test_the_note_only_when_a_problem_is_close():
    note = kb.note("quando metto la chiavetta mi dice che devo formattarla")
    assert "NON formattare" in note and "RISCHIOSO" in note  # [!]: ask first, advise a backup
    for chat in ("come si fa la pasta alla carbonara?", "qual è la capitale dell'australia?", "ciao"):
        assert kb.note(chat) == "", chat


def test_what_mingo_does_itself_comes_as_a_button():
    from mingo.core.assistant import Assistant
    from mingo.packages import conversation

    assert kb.action("il file hiberfil.sys mi occupa un sacco di posto") == "pc_do:hibernation_off"
    assert kb.action("come si fa la pasta alla carbonara?") is None
    assert all(label.split(":")[0] in ("fix_pc", "pc_do") for label in kb.DOES.values())
    a = Assistant()
    a.llm = type("Words", (), {"chat": lambda self, system, user, **kw: "Ecco i passi.",
                               "status": lambda self: {"state": "ready"}})()
    answer = conversation.do_chat(a, "come vedo lo stato di salute della batteria del portatile")
    button = answer["blocks"][0]["buttons"][0]
    assert button["action"] == "guess" and button["args"]["label"] == "pc_do:battery_health"
    assert "salute della batteria" in button["label"]

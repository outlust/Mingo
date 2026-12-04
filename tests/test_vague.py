"""Requests said the way people say them (packaging/vague_bench.py measures them with the real AI)."""
from mingo.understanding import router


def test_what_is_written_inside_is_not_the_name():
    from mingo.packages.files import WRITTEN_INSIDE

    for text, words in [("quel documento con scritto rachele piccoli", "rachele piccoli"),
                        ("il file che contiene 345469", "345469"), ("il word che parla di napoleone", "napoleone")]:
        assert WRITTEN_INSIDE.search(text).group(1) == words
    assert WRITTEN_INSIDE.search("la bolletta della luce") is None


def test_errors_in_a_file_are_not_a_pasted_text():
    """«guarda se ci sono errori in appunti»: no text to correct, so not the paste box (the AI finds the file)."""
    for text in ("puoi dare un'occhiata agli errori nel file appunti", "guarda un po' se ci sono errori in appunti"):
        got = router.route(text)
        assert got is None or got.name != "write", (text, got)
    assert router.route("correggi: ciao prof non vengo").name == "write"  # a text given: it stays


def test_the_ai_names_only_the_broken_thing():
    from mingo.understanding import catalog

    skills = [catalog.Skill("fix_pc", "un problema del PC")]
    got = router.intent_from_llm({"intent": "fix_pc", "arg": "wifi"}, skills)
    assert got.name == "fix_pc" and got.args["problem"] == "internet"

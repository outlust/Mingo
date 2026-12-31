"""Mingo understands people who do not know the names of the parts of the PC: «la freccina», «la tavoletta sotto la
tastiera», «la spazzatura», «il computer è diventato una lumaca», «il programma per scrivere».

The phrases are in tests/data/parole_semplici.txt (with what Mingo must do). Groups 3 and 4 were written as a check on
phrases never seen while writing mingo/understanding/plain.py; new phrases go in a new group at the end."""
from pathlib import Path

import pytest

from mingo.understanding import plain, router

PHRASES = [tuple(x.strip() for x in line.split("|"))
           for line in (Path(__file__).parent / "data" / "parole_semplici.txt").read_text(encoding="utf-8").splitlines()
           if line.strip() and not line.startswith("#")]


@pytest.mark.parametrize("said, want", PHRASES)
def test_everyday_words(said, want):
    intent = router.route(said)
    assert intent is not None, said
    sub = intent.args.get("problem") or intent.args.get("action") or intent.args.get("topic")
    got = f"{intent.name}:{sub}" if sub and ":" in want else intent.name
    assert got == want, (said, intent)


def test_the_words_to_look_for_stay_as_said():
    # «spazzatura» means the bin when it is the PC's; in a file's name it is the person's word
    intent = router.route("trovami la lettera sulla spazzatura del condominio")
    assert intent.name == "find_file" and "spazzatura" in intent.args["query"]


def test_what_is_not_a_pc_word_is_left_alone():
    assert plain.translate("mi piace la musica") == "mi piace la musica"
    assert plain.translate("la ventola fa rumore") == "la ventola fa rumore"
    assert router.route("spegni il wireless").args["action"] == "wifi_off"  # «wireless» is the Wi-Fi, not bluetooth


@pytest.mark.parametrize("said", ["apri il coso per vedere le foto", "avvia quella cosa per scrivere le lettere"])
def test_a_thing_whose_name_is_not_known_is_the_program_for_that(said):
    intent = router.route(said)
    assert intent and intent.name == "pc_do" and intent.args["action"] in ("open_app", "open_folder"), (said, intent)


@pytest.mark.parametrize("said", ["spegni tra un'ora il forno", "mi serve una giacca nuova?", "quando porto il cappotto in lavanderia?",
                                  "ho messo anche il sale", "ho scritto anche il codice fiscale", "se svuoto la cartella download perdo anche le foto?",
                                  "ho svuotato la soffitta e ho perso un anello", "leggimi una storia"])
def test_words_of_every_day_that_are_not_for_the_pc(said):
    assert router.route(said) is None, router.route(said)


def test_what_is_written_down_keeps_the_persons_words():
    assert router.route("ricordami di buttare la spazzatura alle 9").args["text"] == "ricordami di buttare la spazzatura alle 9"

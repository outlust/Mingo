"""The AI reads every request the keywords are not sure of and picks what the person wants among a short list: what
the rules found, the tiny model's best guesses, answering in words (Assistant._choose, docs/flusso-richiesta.md).
The keywords are only a shortcut, for the requests that cannot be read another way."""
import io
import json
import math

import pytest

from mingo.core import config
from mingo.core.assistant import Assistant
from mingo.engines import llm as llm_module
from mingo.understanding import catalog, classifier, router

PRINTER = "la stampante fa la preziosa e non stampa"
ODD = "quella cosa del documento coi soldi per la Rossi srl"  # no rule takes it


class Brain:
    """The AI: says the number `pick`, sure of it at 90%, and copies `words` from the request when asked."""

    def __init__(self, pick, words=""):
        self.pick, self.words, self.asked = pick, words, []

    def status(self):
        return {"state": "ready", "chooses": True}

    def next_token(self, system, user, start):
        self.asked.append(user)
        return {str(self.pick): 0.9, "1" if self.pick == 0 else "0": 0.05}

    def chat(self, system, user, **kw):
        return self.words


def _mingo(monkeypatch, pick, top, words=""):
    a = Assistant()
    a.llm = Brain(pick, words)
    monkeypatch.setattr(classifier, "top", lambda text, n=3: top[:n])
    return a


def _buttons(answer):
    return [b for block in answer["blocks"] if block["type"] == "buttons" for b in block["buttons"]]


@pytest.mark.parametrize("said,action,pc,does", [
    ("abbassa che il bimbo dorme", "volume_down", 1.0, True),
    ("quanta pila ha ancora il portatile", "battery_level", 0.9, True),
    ("abbassa la cresta", "volume_down", 0.91, False),  # maybe not of this computer
    ("prima ho abbassato il volume perché dormiva il bambino", "volume_down", 1.0, False),  # told, not asked
    ("fammi vedere più grande", "show_desktop", 1.0, False),
])
def test_a_harmless_order_only_the_ai_saw_is_done_at_once(monkeypatch, said, action, pc, does):
    a, ran = _mingo(monkeypatch, 1, [(f"pc_do:{action}", 0.4)]), []
    a.llm.next_token = lambda system, user, start: {"1": pc, "2": 1 - pc} if system.startswith(catalog.THIS_PC) else {"1": 1.0}
    monkeypatch.setattr(a, "_run", lambda intent, text, *more: ran.append(intent.args["action"]) or {"text": "fatto", "kind": "ok"})
    answer = a.handle(said)
    assert ran == [action] * does and (does or _buttons(answer))


@pytest.mark.parametrize("said,label,p,yes,does", [
    ("ma dimmi un po' tutto quello che hai combinato finora", "what_i_did", 0.9, 1.0, "what_i_did"),
    ("ma dimmi un po' tutto quello che hai combinato finora", "what_i_did", 0.9, 0.5, "chat"),  # the AI, asked apart, says no
    ("ma dimmi un po' tutto quello che hai combinato finora", "what_i_did", 0.2, 1.0, "chat"),  # the tiny model does not believe it
    ("ho le carte tutte sparse, dagli un ordine", "organize", 0.9, 1.0, None),  # it changes something: asked
    ("le carte sono sempre tutte sparse in giro per la casa", "organize", 0.9, 1.0, "chat"),  # told, not asked
    ("scrivimi due righe per la Marisa che fa gli anni", "type_here", 0.9, 1.0, "chat"),
])
def test_what_the_ai_passed_over_is_looked_at_again(monkeypatch, said, label, p, yes, does):
    a = _mingo(monkeypatch, 2, [(label, p)])
    a.llm.next_token = lambda system, user, start: {"1": yes, "2": 1 - yes} if start == catalog.WANTS_START else {"2": 1.0}
    got = a._choose(said, None)
    assert got.name == does if does else label in str(got["blocks"])


def test_only_what_cannot_be_read_another_way_skips_the_ai(monkeypatch):
    a = Assistant.__new__(Assistant)
    for said in ["alza il volume", "metti la musica un po' più piano", "che ore sono", "ciao mingo",
                 "non abbassare il volume", "correggi questo testo: o mangiato la mela"]:
        assert a._sure(said, router.route(said)), said
    monkeypatch.setattr(classifier, "top", lambda text, n=3: [("fix_pc:printer", 0.6)])
    assert a._sure(PRINTER, router.route(PRINTER))  # the tiny model reads the same in the whole request
    for said in ("Ricordami lunedì mattina di pagare la bolletta del gas", "ricordami di buttare la spazzatura stasera",
                 "Suona tra un'ora, che devo tirare fuori il pane"):  # the tiny model reads a file, the bin, the audio in them
        assert router.route(said).name == "reminder" and a._sure(said, router.route(said)), said
    monkeypatch.setattr(classifier, "top", lambda text, n=3: [("howto:print", 0.6)])
    for said in [PRINTER, "mi trovi la bolletta della luce di settembre?", "alza la cornetta"]:
        assert not a._sure(said, router.route(said)), said
    monkeypatch.setattr(classifier, "top", lambda text, n=3: [("pc_do:volume_up", 0.9)])
    assert not a._sure("alza la cornetta", router.route("alza la cornetta"))  # verbs fool both: the AI reads it


def test_a_sure_request_never_waits_for_the_ai(monkeypatch):
    a = _mingo(monkeypatch, 1, [("time", 0.9)])
    assert a.handle("che ore sono")["text"] and a.llm.asked == []


def test_the_ai_picks_among_the_rules_the_tiny_model_and_words(monkeypatch):
    top = [("fix_pc:printer", 0.5), ("howto:print", 0.2), ("niente", 0.1), ("howto:add_printer", 0.1),
           ("fix_pc:audio", 0.05)]
    said = router.route(PRINTER)
    a = _mingo(monkeypatch, 1, top)
    assert a._choose(PRINTER, said) is said  # the rules' reading, first
    lines = a.llm.asked[0].splitlines()
    assert lines[2] == "1) PC: la stampante non stampa" and len(lines) == 2 + 4 + 2  # about this computer
    assert lines[-2].startswith("5) rispondere a parole") and lines[-1] == "0) nessuna di queste"

    assert _mingo(monkeypatch, 2, top)._choose(PRINTER, said) == router.Intent("howto", {"topic": "print"})
    assert _mingo(monkeypatch, 5, top)._choose(PRINTER, said) is said  # words never replace what the rules read
    assert _mingo(monkeypatch, 0, top)._choose(PRINTER, said) is None  # none: the old way, the rules' reading


def test_what_no_rule_reads_and_fits_no_action_is_answered_in_words(monkeypatch):
    top = [("fix_pc:frozen_app", 0.5), ("howto:lock", 0.3), ("performance", 0.1)]
    for pick in (0, 4):  # «none of these», «answer in words»: never the AI with every action (up to 17 s)
        a = _mingo(monkeypatch, pick, top)
        a._llm_route = lambda *args, **kw: pytest.fail("the slow way")
        assert a._choose("blocca la porta di casa", None).name == "chat"
    assert _mingo(monkeypatch, 0, top)._choose("non bloccare la porta", None).name == "dont_act"


def test_only_the_actions_on_the_computer_are_marked_pc():
    assert catalog.choice("fix_pc:printer").startswith("PC: ")
    assert catalog.choice("howto:lock").startswith("PC: ") and catalog.choice("space").startswith("PC: ")
    assert not catalog.choice("howto:scam_call").startswith("PC: ")  # a phone call is not the computer
    assert not catalog.choice("weather").startswith("PC: ") and not catalog.choice("find_file").startswith("PC: ")


def test_before_a_pc_action_for_another_thing_mingo_asks(monkeypatch):
    """«il campanello non suona»: rules and tiny model read the PC's audio; the AI says it is another thing: Mingo
    asks instead of checking the speakers. Not when the request names the computer, nor for actions not on it."""
    class Gate(Brain):
        def next_token(self, system, user, start):
            if system.startswith(catalog.THIS_PC):
                self.asked.append(user)
                return {"2": 0.95, "1": 0.04} if "campanello" in user else {"1": 0.97, "2": 0.02}
            return super().next_token(system, user, start)

    a = _mingo(monkeypatch, 1, [("fix_pc:audio", 0.9)])
    a.llm = Gate(1)
    monkeypatch.setattr(a, "do_fix_pc", lambda **kw: pytest.fail("checked the PC's audio for a doorbell"))
    answer = a.handle("il campanello non suona")
    assert answer["text"] == "Parli di questo computer?"
    assert [(b["action"], b["args"].get("name")) for b in _buttons(answer)] == [("meant", "fix_pc"), ("answer", None)]
    ran = []
    monkeypatch.setattr(a, "do_fix_pc", lambda **kw: ran.append(kw) or {"text": "controllo"})
    assert a.handle("le casse non suonano più")["text"] == "controllo"  # 1: this computer, done at once
    a.llm.asked.clear()
    assert a.handle("il campanello del computer non suona")["text"] == "controllo" and a.llm.asked == []
    assert a._other_thing("il campanello non suona", router.Intent("weather", {"text": "x"})) is None


def test_a_pc_order_only_the_ai_saw_is_asked_and_never_run_when_told_not_to(monkeypatch):
    top = [("pc_do:volume_up", 0.6), ("niente", 0.2), ("fix_pc:audio", 0.1)]
    answer = _mingo(monkeypatch, 1, top)._choose("alza la cornetta", None)
    assert answer["text"].startswith("Non sono sicuro")
    assert [b["action"] for b in _buttons(answer)] == ["guess", "answer"]
    assert _buttons(answer)[0]["args"]["label"] == "pc_do:volume_up"
    assert _mingo(monkeypatch, 1, top)._choose("non alzare la cornetta", None).name == "dont_act"


def test_what_must_stop_happening_is_not_an_order_to_leave_alone(monkeypatch):
    """«Non farmi più vedere la pubblicità» got «Va bene, non tocco niente», as if it were done (2026-12-26)."""
    adverts = "non farmi più vedere la pubblicità"
    said = router.route(adverts)
    a = _mingo(monkeypatch, 2, [("fix_pc:adware", 0.6), ("organize", 0.3)])
    assert said.name == "dont_act" and not a._sure(adverts, said)
    assert a._choose(adverts, said).args == {"problem": "adware"}
    a.llm.pick = 3  # what changes something never runs on a «non»
    assert "mettere in ordine" in a.llm.asked[0] and a._choose(adverts, said).name == "dont_act"
    for alone in ("non spostare più i miei file", "non toccare più niente"):
        assert a._sure(alone, router.route(alone)), alone


def test_an_action_picked_by_the_ai_takes_its_words_from_the_request(monkeypatch):
    a = _mingo(monkeypatch, 1, [("find_file", 0.5), ("niente", 0.3)], words="documento soldi Rossi")
    ran = []
    a.do_find_file = lambda query="", **kw: ran.append(query) or {"text": f"cerco {query}"}
    assert router.route(ODD) is None
    assert a.handle(ODD)["text"] == "cerco documento soldi Rossi" and ran == ["documento soldi Rossi"]


def test_when_the_ai_cannot_answer_the_old_way_runs(monkeypatch):
    a = _mingo(monkeypatch, 1, [("fix_pc:printer", 0.5)])
    a.llm.next_token = lambda *args: (_ for _ in ()).throw(OSError("server down"))
    assert a._choose(PRINTER, router.route(PRINTER)) is None


def test_the_ai_answer_is_read_as_one_token_with_how_sure(monkeypatch):
    sent = []

    def urlopen(req, timeout):
        sent.append(json.loads(req.data))
        top = [{"token": "2", "logprob": math.log(0.3)}, {"token": ' "2', "logprob": math.log(0.1)},
               {"token": "B", "logprob": 0.0}, {"token": " B", "logprob": -28.0}]  # « B» must not hide «B»
        return io.BytesIO(json.dumps({"choices": [{"logprobs": {"content": [{"top_logprobs": top}]}}]}).encode())

    monkeypatch.setattr(llm_module.urllib.request, "urlopen", urlopen)
    brain = llm_module.LocalLLM(config.Settings())
    monkeypatch.setattr(brain, "ensure_running", lambda: None)
    sure = brain.next_token("istruzioni", "richiesta", '{"scelta": ')
    assert sure["2"] == pytest.approx(0.4) and sure["B"] == pytest.approx(1.0)
    assert sent[0]["messages"][-1] == {"role": "assistant", "content": '{"scelta": '} and sent[0]["max_tokens"] == 1


def test_only_the_big_ai_chooses(tmp_path, monkeypatch):
    # the small AI (weak PCs) gained 8 right of 350 for 0,7 s more on a fast PC: there Mingo keeps the old way
    for size, chooses in (("large", True), ("small", False)):
        brain = llm_module.LocalLLM(config.Settings(model=dict(config.LLM_MODELS[size])))
        assert tmp_path in brain.model_path.parents  # never the real model: the test writes and deletes this file
        brain.model_path.parent.mkdir(parents=True, exist_ok=True)
        brain.model_path.write_bytes(b"gguf")
        monkeypatch.setattr(brain, "binary", lambda: "llama-server.exe")
        assert brain.status()["chooses"] is chooses, size
        brain.model_path.unlink()
    a = _mingo(monkeypatch, 1, [("find_file", 0.5)])
    a.llm.status = lambda: {"state": "ready", "chooses": False}
    a.do_find_file = lambda query="", **kw: {"text": f"cerco {query}"}
    a.handle(ODD)
    assert a.llm.asked == []


def test_the_ai_server_keeps_little_in_ram(tmp_path):
    # llama-server keeps the requests it read in RAM, 8 GB by default: with an AI call for most requests it grew to 7 GB
    brain = llm_module.LocalLLM(config.Settings())
    brain.loaded_model = tmp_path / "model.gguf"
    cmd = brain.command(tmp_path / "llama-server.exe")
    assert int(cmd[cmd.index("--cache-ram") + 1]) <= 512


class Cold(Brain):
    """The AI not started: state «ready» means its model is there, «running» that its server is on."""

    def __init__(self, state="ready", chooses=True):
        super().__init__(1)
        self.state, self.chooses, self.last_used = state, chooses, 0.0

    def status(self):
        return {"state": self.state, "chooses": self.chooses}


def test_the_ai_gets_ready_while_the_person_writes_or_speaks():
    a = Assistant.__new__(Assistant)
    a.llm = Cold()
    a.warm_ai().join(5)
    assert len(a.llm.asked) == 1  # started, its instructions read: the request will not wait for them
    a.llm = Cold(state="running")
    assert a.warm_ai() is None and a.llm.last_used and not a.llm.asked  # on already: only kept on
    a.llm = Cold(chooses=False)
    assert a.warm_ai() is None and not a.llm.asked  # the small AI is never started ahead


MONEY = "documento coi soldi della Rossi srl"  # no rule takes it, no word leans on the conversation


def test_what_the_ai_understood_runs_the_second_time_without_it(monkeypatch):
    a = _mingo(monkeypatch, 1, [("find_file", 0.5), ("niente", 0.3)], words="documento soldi Rossi")
    ran = []
    a.do_find_file = lambda query="", **kw: ran.append(query) or {"text": f"cerco {query}", "blocks": [], "kind": "info"}
    assert router.route(MONEY) is None
    a.handle(MONEY)
    a.llm.next_token = a.llm.chat = lambda *args, **kw: pytest.fail("asked the AI again")
    again = a.handle("Mingo, della Rossi srl il documento coi soldi")  # the same words, said another way
    assert ran == ["documento soldi Rossi"] * 2
    unlearn = next(b for b in _buttons(again) if b["action"] == "unlearn")  # «Non intendevo questo» forgets it
    a.act("unlearn", unlearn["args"])
    assert a._learnt(MONEY) is None


def test_what_leans_on_the_conversation_or_went_wrong_is_not_learnt(monkeypatch):
    a = _mingo(monkeypatch, 1, [("find_file", 0.5), ("niente", 0.3)], words="documento soldi Rossi")
    a.do_find_file = lambda query="", **kw: {"text": "Non l'ho trovato.", "blocks": [], "kind": "warn"}
    a.handle(MONEY)
    assert a._learnt(MONEY) is None  # it did not go well: the AI reads it again next time
    a.do_find_file = lambda query="", **kw: {"text": "cerco", "blocks": [], "kind": "info"}
    a.handle(ODD)  # «quella cosa…»: next time «quella» may be another one
    assert a._learnt(ODD) is None


def test_a_learnt_action_takes_the_new_request_where_it_took_the_whole_sentence():
    from mingo.understanding import learned

    learned.remember_intent("ricordami di chiamare Luca alle 5", "reminder", {"text": "ricordami di chiamare Luca alle 5"})
    assert learned.recall_intent("alle 5 ricordami di chiamare Luca") == (
        "reminder", {"text": "alle 5 ricordami di chiamare Luca"})
    assert "Luca" not in (config.data_dir() / learned.FILE).read_text(encoding="utf-8")  # the sentence is not kept


def test_the_answer_in_words_knows_the_conversation(monkeypatch):
    from mingo.packages import conversation

    a = Assistant()
    asked = []
    a.llm = type("Words", (), {"chat": lambda self, system, user, **kw: asked.append(user) or "Ecco.",
                               "status": lambda self: {"state": "ready"}})()
    a.conversation.add("metti in ordine il desktop", {"text": "Ecco come metterei in ordine il desktop: 8 file.",
                                                      "blocks": [{"type": "list", "items": [{"title": "2 anno · 7 file"}]}]})
    conversation.do_chat(a, "e adesso cosa faccio?")
    assert "metti in ordine il desktop" in asked[0] and "2 anno · 7 file" in asked[0]


def test_not_sure_between_two_readings_mingo_asks(monkeypatch):
    # every pick of the AI under 0.9 was wrong on new requests (2026-12-23): a click instead of a wrong action
    a = _mingo(monkeypatch, 1, [("howto:print", 0.5), ("fix_pc:printer", 0.3)])
    a.llm.next_token = lambda system, user, start: {"1": 0.5, "2": 0.45}
    answer = a.handle(PRINTER)
    buttons = _buttons(answer)
    assert [b["action"] for b in buttons] == ["as_said", "guess", "answer"]
    assert buttons[1]["args"]["label"] == "howto:print"


def test_sure_of_one_reading_mingo_does_not_ask(monkeypatch):
    a = _mingo(monkeypatch, 1, [("howto:print", 0.5), ("fix_pc:printer", 0.3)])
    a.llm.next_token = lambda system, user, start: {"1": 0.97, "2": 0.02}
    ran = []
    monkeypatch.setattr(a, "_run", lambda intent, text, *more: ran.append(intent) or {"text": "ok"})
    a.handle(PRINTER)
    assert ran and ran[0].name == "fix_pc"


def test_what_the_person_said_was_right_is_not_asked_again(monkeypatch):
    a = _mingo(monkeypatch, 1, [("howto:print", 0.5)])
    monkeypatch.setattr("mingo.understanding.learned.recall", lambda text: "rules")
    assert a._sure(PRINTER, router.route(PRINTER))


def test_the_tiny_model_sure_of_another_action_makes_mingo_ask(monkeypatch):
    # «c'è un file che si chiama…, me lo correggi?»: the tiny model sure of correcting it, the AI took «find» (2026-12-24)
    a = _mingo(monkeypatch, 2, [("correct_file", 0.95), ("find_file", 0.03)], words="contratto")
    answer = a.handle(ODD)
    assert [b["action"] for b in _buttons(answer)] == ["meant", "meant", "answer"]


def test_the_tiny_model_is_not_heard_against_the_ai_on_orders_of_the_pc(monkeypatch):
    a = _mingo(monkeypatch, 0, [("pc_do:restart", 0.97), ("fix_pc:frozen_app", 0.02)])
    assert a._tiny_disagrees("il computer si riavvia continuamente", ["pc_do:restart", "fix_pc:frozen_app"], 2, None) == 0
    assert a._tiny_disagrees("qualcosa", ["fix_pc:frozen_app", "pc_do:restart"], 2, "pc_do:restart") == 0


def test_the_tiny_model_does_not_turn_words_into_a_question(monkeypatch):
    # «dove era nato?» after Garibaldi: the AI answers in words, though «dove» makes the tiny model sure of a file
    a = _mingo(monkeypatch, 0, [("where_is", 0.95)])
    assert a._tiny_disagrees("dove era nato?", ["where_is"], 2, None) == 0


FASTER = "se metto le foto del desktop in una cartella il computer va più veloce?"  # it moved the files (2026-12-25)


@pytest.mark.parametrize("said, action", [
    (FASTER, ("group_files", {"kinds": [".jpg"], "folder": "Desktop"})),
    ("la modalità scura consuma meno batteria?", ("pc_do", {"action": "dark_mode"})),
    ("il dentista di domani alle 10 è già segnato?", ("agenda_add", {"text": "il dentista di domani alle 10"})),
    ("riordinare i documenti cancella qualcosa?", ("organize", {"folder": "Documenti"})),
])
@pytest.mark.parametrize("ai", [True, False])
def test_a_question_to_know_never_runs_an_action_that_changes_something(monkeypatch, said, action, ai):
    """Whoever read an action in it (the rules, the tiny model, the AI): Mingo asks, whatever the action is."""
    a = _mingo(monkeypatch, 1, [("niente", 0.5)])
    if not ai:
        monkeypatch.setattr(a, "llm_if_ready", lambda: None)
    intent = router.Intent(*action)
    monkeypatch.setattr(router, "route", lambda text: intent)
    monkeypatch.setattr(router, "route_many", lambda text: [])
    monkeypatch.setattr(a, "_run", lambda *args: pytest.fail("done though it was only asked"))
    assert not a._sure(said, intent)
    assert a._other_thing(said, intent)["text"] == "Vuoi che lo faccia io?"
    answer = a.handle(said)
    assert [(b["action"], b["args"].get("name")) for b in _buttons(answer)][-1] == ("answer", None)


def test_a_question_to_know_is_offered_no_action_and_no_worse_guess_instead(monkeypatch):
    top = [("make_folders", 0.5), ("fix_pc:audio", 0.2), ("remember_fact", 0.1), ("fix_pc:browser_passwords", 0.05)]
    a = _mingo(monkeypatch, 1, top)
    a._choose("si può mettere la password a una cartella?", None)
    assert [line[:3] for line in a.llm.asked[0].splitlines()[2:]] == ["1) ", "2) ", "0) "]  # the sound, in words, none


def test_every_action_counts_as_changing_something_until_it_is_said_it_only_tells():
    assert not catalog.changes("weather") and not catalog.changes("fix_pc:audio") and not catalog.changes("howto:print")
    assert catalog.changes("group_files") and catalog.changes("pc_do:dark_mode") and catalog.changes("un_pacchetto_nuovo")


def test_the_ai_answering_in_words_stops_an_action(monkeypatch):
    told = "ho provato a mettere i pdf in una cartella ma non ci riesco"
    said = router.Intent("group_files", {"kinds": [".pdf"], "folder": "Desktop"})
    a = _mingo(monkeypatch, 2, [("group_files", 0.99)])
    assert not a._sure(told, said)  # told, not asked: the tiny model agrees, and still the AI reads it
    assert a._other_thing(told, said)["text"] == "Vuoi che lo faccia io?"  # and if the AI too sees the action, Mingo asks
    assert a._choose(told, said).name == "chat"
    answer = _mingo(monkeypatch, 0, [("group_files", 0.99)])._choose(told, said)  # «none of these»: Mingo asks
    assert [b["action"] for b in _buttons(answer)] == ["as_said", "answer"]


@pytest.mark.parametrize("said, picked, does", [
    ("tappati un po' le orecchie", "listen:off", ("listen", {"on": False})),
    ("non stare a sentire quello che dico", "listen:off", ("listen", {"on": False})),  # «non»: that is what is asked
    ("non sentire quello che dico", "listen:on", ("dont_act", {})),  # … and never the opposite
    ("mi stai per caso ascoltando adesso?", "listen:asked", ("listen", {})),
    ("d'ora in poi niente voce, solo scritto", "speak_answers:off", ("speak_answers", {"on": False})),
])
def test_the_ear_and_the_voice_are_among_the_choices(monkeypatch, said, picked, does):
    """Only the rules read them: said another way («tappati le orecchie») the AI answered in words, and made it up."""
    a = _mingo(monkeypatch, 1, [("fix_pc:audio", 0.3)])
    a.llm.next_token = lambda system, user, start: {
        next(line.split(")")[0] for line in user.splitlines() if line.endswith(catalog.OWN[picked])): 1.0}
    intent = a._choose(said, None)
    assert (intent.name, intent.args) == does


def test_a_sum_is_not_offered_when_its_reader_finds_no_numbers(monkeypatch):
    a = _mingo(monkeypatch, 1, [("calc", 0.6), ("convert", 0.2), ("fix_pc:audio", 0.1), ("fix_pc:mouse", 0.05)])

    def offered(text):
        a._choose(text, None)
        return [line[3:] for line in a.llm.asked[-1].splitlines()[2:-2]]
    audio, total = catalog.choice("fix_pc:audio"), catalog.choice("calc")
    assert offered("quanto mi deve Paolo") == [audio]  # and no worse guess in its place
    assert offered("quanto fa 7 per 8") == [total, audio]
    monkeypatch.setattr(a, "tool", lambda name: None)  # a package that does not say: offered, as before
    assert offered("quanto mi deve Paolo") == [total, catalog.choice("convert"), audio]


@pytest.mark.parametrize("name, args, asks", [
    ("pc_do", {"action": "media_play"}, False),  # taken back in a word
    ("pc_do", {"action": "shutdown"}, True),
    ("group_files", {"text": "metti i pdf in una cartella"}, True),
])
def test_only_what_costs_to_undo_needs_the_ai_almost_certain(monkeypatch, name, args, asks):
    a = _mingo(monkeypatch, 1, [("fix_pc:audio", 0.3)])
    a.llm.next_token = lambda *prompt: {"1": 0.93, "2": 0.07}
    said = router.Intent(name, args)
    chosen = a._choose("me lo potresti fare adesso?", said)
    assert isinstance(chosen, dict) == asks and (asks or chosen is said)


def test_an_order_about_the_microphone_is_read_by_the_ai():
    """«spegni il microfono» with «Ascolta sempre» on ran the check of a microphone that does not work."""
    a, broken = Assistant(), router.Intent("fix_pc", {"problem": "mic"})
    assert not a._sure("spegni il microfono e non ascoltare nessuno", broken)
    assert a._sure("il microfono non funziona", broken)


def test_the_microphone_is_never_left_open_on_the_word_of_the_ai(monkeypatch):
    a = _mingo(monkeypatch, 1, [("fix_pc:audio", 0.3)])
    answer = a._choose("tieni le orecchie aperte da ora in poi", None)  # the first choice: always listening
    assert [b["label"][:2] for b in answer["blocks"][0]["buttons"]] == ["Sì", "No"] and not a.settings.job("always_listen")
    assert not catalog.own("leggimi l'ultima mail") and not catalog.own("apri word")
    assert not catalog.own("non farmi più sentire i suoni di Windows")  # it stopped listening
    assert "listen:on" in catalog.own("voglio che tu senta quello che ci diciamo a tavola")


def test_a_file_is_not_made_of_what_goes_in_a_list(monkeypatch):
    """«Aggiungi il latte alla lista della spesa» left an empty latte.txt on the desktop."""
    a = Assistant()
    assert not a.tool("can_create_file")(a, "aggiungi il latte alla lista della spesa")
    for said in ("creami la lista della spesa con latte e pane", "fai un foglio con scritto torno subito", "fammi una nota: latte"):
        assert a.tool("can_create_file")(a, said)


def test_from_now_on_is_not_a_clock_that_runs_fast():
    assert router.route("d'ora in avanti niente voce") is None and router.route("da ora in avanti rispondimi per iscritto") is None
    assert router.route("il pc è avanti di un'ora").args == {"problem": "time"}


@pytest.mark.parametrize("said, tiny, about_pc, name", [
    ("il foglio esce tutto bianco dalla stampante", ("fix_pc:printer", 0.8), 1.0, "fix_pc"),
    ("il foglio esce tutto bianco dalla stampante", ("fix_pc:printer", 0.2), 1.0, "chat"),  # the tiny model is not sure
    ("il forno non scalda più come prima", ("fix_pc:overheat", 0.8), 0.0, "chat"),  # not this computer
    ("il wifi acceso disturba il sonno?", ("fix_pc:internet", 0.8), 1.0, "chat"),  # to know
    ("metti lo schermo nero con le scritte bianche", ("fix_pc:black_screen", 0.8), 1.0, "chat"),  # an order, no fault
    ("si alza il volume quando arriva la pubblicità", ("pc_do:volume_up", 0.9), 1.0, "chat"),  # never an action
])
def test_a_problem_told_in_everyday_words_is_found_when_two_agree(monkeypatch, said, tiny, about_pc, name):
    """The AI says «in words» at 100% for what is a problem of the PC, and yes when asked if it is about the PC."""
    a = _mingo(monkeypatch, 2, [tiny])
    asked = []

    def next_token(system, user, start):
        if start != catalog.THIS_PC_START:
            return {str(len(user.splitlines()) - 3): 1.0}  # the last interpretation: in words
        asked.append(user)
        return {"1": about_pc, "2": 1 - about_pc}
    a.llm.next_token = next_token
    chosen = a._choose(said, None)
    assert chosen.name == name
    assert name == "chat" or a._other_thing(said, chosen) is None and len(asked) == 1  # asked once


@pytest.mark.parametrize("said, read, to_know", [
    ("dove si fa il passaporto?", ("find_file", {"query": "passaporto"}), True),
    ("il bluetooth acceso consuma tanto?", ("fix_pc", {"problem": "bluetooth"}), True),
    ("cercami la bolletta del telefono fisso", ("find_file", {"query": "bolletta telefono"}), False),  # asked: no doubt
    ("che tempo farà a Torino sabato sera?", ("weather", {"text": "x"}), False),  # only Mingo can tell
])
def test_a_question_to_know_is_answered_in_words_when_the_ai_says_so(monkeypatch, said, read, to_know):
    """«dove si fa il passaporto?» searched the files: rules and tiny model hear the same words (2026-12-26)."""
    read = router.Intent(*read)
    label = classifier.label_of(read) or read.name
    a = _mingo(monkeypatch, 2, [(label, 0.99)])
    assert a._sure(said, read) is not to_know
    assert a._choose(said, read).name == ("chat" if to_know else read.name)


def test_a_yes_to_what_the_rules_read_is_not_asked_again(monkeypatch):
    told = "mio figlio mette sempre i pdf del desktop in una cartella"
    a = _mingo(monkeypatch, 1, [("group_files", 0.99)])
    a.llm.next_token = lambda system, user, start: {"1": 1.0}
    monkeypatch.setattr(a, "_run", lambda intent, text, *more: {"text": intent.name})
    question = a.handle(told)
    assert question["text"] == "Vuoi che lo faccia io?"
    a.act("meant", _buttons(question)[0]["args"])
    assert a.handle(told)["text"] == "group_files"


def test_an_action_only_the_ai_saw_needs_it_surer_when_it_changes_something(monkeypatch):
    # «vado a letto, a domani» in the agenda at 0.97, «prenotami un tavolo» at 0.90; the right ones never under 0.98
    said = "cose del condominio per lunedì"
    a = _mingo(monkeypatch, 1, [("agenda_add", 0.6), ("agenda_list", 0.2)])
    a.llm.next_token = lambda system, user, start: {"1": 0.96, "3": 0.04}
    assert _buttons(a._choose(said, None))[0]["args"]["name"] == "agenda_add"
    a.llm.next_token = lambda system, user, start: {"1": 0.99, "3": 0.01}
    assert a._choose(said, None).name == "agenda_add"
    a.llm.next_token = lambda system, user, start: {"2": 0.96, "3": 0.04}
    assert a._choose(said, None).name == "agenda_list"  # it only shows: as before

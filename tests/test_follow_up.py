"""A request that leans on the conversation is written whole first, then understood as if said so (2026-12-23):
«e domani?» after the weather, «ancora» after the volume, «no, intendevo il desktop» after a tidy. The AI only
writes the request; the rules, the tiny model and the AI that chooses then read it as always. Only with the big AI."""
from mingo.core.assistant import Assistant
from mingo.understanding import catalog, classifier, context
from mingo.core.intent import Intent


def _mingo(monkeypatch, completes: str = ""):
    a = Assistant()
    asked, ran = [], []

    def chat(system, user, **k):
        if system != catalog.COMPLETE:  # the AI that reads a request alone: nothing to do on the PC
            return '{"intent": "chat", "arg": ""}'
        asked.append(user)
        assert k.get("start") == catalog.COMPLETE_START
        return completes
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "running", "chooses": True})
    monkeypatch.setattr(a.llm, "next_token", lambda *args: {})  # the AI that chooses gives no answer: the rules
    monkeypatch.setattr(a, "llm_if_ready", lambda: a.llm)
    monkeypatch.setattr(a.llm, "chat", chat)
    monkeypatch.setattr(a, "_run", lambda intent, text, *more: ran.append(intent) or {"text": "fatto", "kind": "ok"})
    return a, asked, ran


def test_ancora_after_the_volume_is_the_volume_again(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "alza il volume")
    a.conversation.add("alza il volume", {"text": "Volume al 60%."}, "pc_do")
    a.handle("ancora")
    assert "Utente: alza il volume" in asked[0] and "«ancora»" in asked[0]
    assert ran[0].name == "pc_do" and ran[0].args["action"] == "volume_up"
    assert a.conversation.turns[-1]["you"] == "alza il volume"  # what the next request leans on, whole


def test_a_correction_is_the_request_put_right(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "riordina il desktop")
    a.conversation.add("riordina la cartella documenti", {"text": "Ho messo in ordine Documenti."}, "organize")
    a.handle("no, intendevo il desktop")
    assert ran[0].name == "organize" and ran[0].args["folder"] == "Desktop"


def test_a_request_that_says_it_all_is_not_written_again(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "non deve servire")
    a.conversation.add("che tempo fa a Roma?", {"text": "A Roma sole."}, "weather")
    a.handle("che ore sono")
    assert not asked and ran[0].name == "time"


def test_without_a_conversation_nothing_is_written_again(monkeypatch):
    a, asked, ran = _mingo(monkeypatch, "non deve servire")
    a.handle("ancora")
    assert not asked


def test_follow_ups_and_corrections_are_told_apart():
    assert context.follows_on("e a Milano?") and context.follows_on("di più") and not context.follows_on("che ore sono")
    assert context.corrects("no, la cartella download") and not context.corrects("no grazie")


def test_the_open_document_has_the_catalog_labels():
    assert classifier.label_of(Intent("doc_work", {"mode": "outline"})) == "doc_outline"
    assert classifier.label_of(Intent("doc_work", {"mode": "correct"})) == "doc_correct"


def test_the_ai_can_pick_every_action_people_ask_for():
    ids = {s.id for s in catalog.available(Assistant())}
    assert {"set_city", "reminders_cancel", "read_page", "check_url", "send_to_phone", "drive_upload", "privacy",
            "what_i_did", "empty_folder", "dictation", "doc_live_stop"} <= ids


def test_and_also_is_written_whole_even_when_the_rules_read_something(monkeypatch):
    # alone «e anche il bluetooth» is a bluetooth problem for the rules; after «accendi il wifi» it is switching it on
    a, asked, ran = _mingo(monkeypatch, "accendi il bluetooth")
    a.conversation.add("accendi il wifi", {"text": "Wi-Fi acceso."}, "pc_do")
    a.handle("e anche il bluetooth")
    assert asked and ran[0].name == "pc_do" and ran[0].args["action"] == "bluetooth_on"


def test_do_it_yourself_after_a_guide_does_it(monkeypatch):
    a, asked, ran = _mingo(monkeypatch)
    a.conversation.add("come si attiva la luce notturna?", {"text": "Apri Impostazioni…"}, "howto")
    done = []
    monkeypatch.setattr(a, "_do_it", lambda request: done.append(request) or {"text": "fatto"})
    a.handle("fallo tu")
    assert done == ["come si attiva la luce notturna?"]


def test_do_it_yourself_after_doing_it_says_so(monkeypatch):
    a, asked, ran = _mingo(monkeypatch)
    a.conversation.add("metti i pdf del desktop in una cartella", {"text": "Fatto: 2 file in «File PDF»."}, "group_files")
    answer = a.handle("fallo tu")
    assert not ran and "già fatto" in answer["text"] and "File PDF" in answer["text"]

"""What the round of every feature on the real PC (2026-12-08) got wrong, said in simple words: each test is the
general fix, with a sentence of the round and one never used to write it."""
from types import SimpleNamespace

from mingo.core.assistant import Assistant
from mingo.understanding import context, problems, router
from mingo.understanding.router import Intent


def test_the_rules_stand_when_only_a_word_looks_like_the_conversation():
    # «di prima», «questo», «-lo» sent these to the AI with the conversation: it read them as «cosa ricordi di…»
    for said, name in [("torna alla canzone di prima", "pc_do"), ("è sicuro questo sito www.amaz0n-offerte.xyz?", "check_url"),
                       ("il codice dell'allarme è 4512, ricordatelo", "remember_fact"),
                       ("il wifi lascialo stare", "dont_act")]:
        intent = router.route(said)
        assert intent.name == name and context.refers(said) and context.stands_alone(said, intent), said
    for said in ["correggilo", "spegnilo", "convertilo in pdf"]:  # about what was said before: the AI reads them
        assert not context.stands_alone(said, router.route(said)), said


def test_a_question_about_privacy_is_answered_by_mingo():
    for said in ["ma i miei dati li mandi a qualcuno?", "ma tu le mie cose le mandi su internet?", "mi spii?"]:
        assert router.route(said).name == "privacy", said
    assert (router.route("mi mandi il pdf del contratto?") or Intent("x")).name != "privacy"  # a request, not privacy


def test_a_question_the_ai_took_for_the_memory_gets_an_answer():
    from mingo.packages import memory

    asked = []
    mem = SimpleNamespace(recall=lambda q: [], recall_loose=lambda q: [], find_place=lambda q: None, links=lambda: {},
                          facts=lambda: [])
    core = SimpleNamespace(memory=mem, llm_if_ready=lambda: None,
                           handler=lambda name: (lambda text: asked.append(text) or {"text": "Dante"}) if name == "chat" else None)
    assert memory.do_recall(core, "divina commedia", asked="chi ha scritto la divina commedia?")["text"] == "Dante"
    assert asked == ["chi ha scritto la divina commedia?"]
    assert "Non ho niente" in memory.do_recall(core, "commercialista")["text"]  # asked by the rules: as before


def test_the_problems_said_in_other_words():
    for said, pid in [("sento solo da una parte delle cuffie", "audio_balance"), ("l'audio lo sento solo a destra", "audio_balance"),
                      ("la rotella del mouse va troppo veloce", "mouse_scroll"), ("non riesco a togliere la chiavetta", "usb_eject"),
                      ("la chiavetta non si toglie, dice che è in uso", "usb_eject"),
                      ("quando scrivo mi cancella le lettere davanti", "overwrite_mode"),
                      ("scrivo e le lettere a destra spariscono", "overwrite_mode"),
                      ("internet va su edge ma su chrome no", "browser_only"),
                      ("su firefox internet funziona ma su chrome no", "browser_only"),
                      ("chrome non si ricorda più le password", "browser_passwords"),
                      ("il computer non vede più la chiavetta", "usb"), ("non sento niente dalle cuffie", "audio")]:
        assert problems.match(said) == pid, said
    for said, topic in [("mi è arrivato un sms delle poste con un link", "scam_link"),
                        ("mi è arrivato un messaggio della banca con un link", "scam_link"),
                        ("mi è arrivato un file fattura.pdf.exe", "dangerous_file"),
                        ("mi hanno mandato documento.doc.exe", "dangerous_file")]:
        assert router.route(said) == Intent("howto", {"topic": topic}), said


def test_two_guides_to_read_of_one_area_are_not_asked_about():
    same = Assistant._same_area
    assert same(Intent("howto", {"topic": "scam"}), Intent("fix_pc", {"problem": "strange_mail"}))
    assert not same(Intent("fix_pc", {"problem": "internet"}), Intent("fix_pc", {"problem": "browser_only"}))  # a check
    assert not same(Intent("howto", {"topic": "scam"}), Intent("fix_pc", {"problem": "mouse_scroll"}))  # two areas


def test_a_check_nearby_that_found_nothing_is_left_out(monkeypatch):
    # «il bluetooth non va» turned the muted speakers on (the audio was its «related»); the keyboard's answer had
    # the Bluetooth steps under it
    assert "related" not in problems.entry("bluetooth")
    a = Assistant.__new__(Assistant)
    a.tool = lambda name: None
    main = {"id": "keyboard", "fix": lambda core: {"text": "lingua", "blocks": [], "kind": "info"}, "related": ["bluetooth"]}
    near = {"id": "bluetooth", "fix": lambda core: {"text": "passi del bluetooth", "blocks": [], "kind": "info"}}
    monkeypatch.setattr(problems, "entry", lambda pid: {"keyboard": main, "bluetooth": near}.get(pid))
    monkeypatch.setattr("mingo.core.assistant.fixit.IS_WINDOWS", True)
    monkeypatch.setattr("mingo.core.assistant.packages.switched_off", lambda core, name: None)
    assert "bluetooth" not in a.do_fix_pc("keyboard")["text"]


def test_a_code_that_opens_something_is_not_written_down():
    from mingo.packages import memory

    saved = []
    core = SimpleNamespace(memory=SimpleNamespace(remember_fact=saved.append))
    for fact in ["il codice dell'allarme è 4512", "la combinazione della cassaforte è 1 2 3", "il pin della bici è 3344"]:
        assert "non li scrivo" in memory.do_remember_fact(core, fact)["text"], fact
    memory.do_remember_fact(core, "il numero del dottor Rossi è 035 223344")  # a phone number: written
    assert saved == ["il numero del dottor Rossi è 035 223344"]


def test_the_pc_audio_stops_even_when_nothing_plays(monkeypatch):
    # Windows sends nothing from a silent PC: the read waited for ever and «basta ascoltare» never stopped it
    import sys
    import threading
    import types

    from mingo.audio import live

    class Stream:
        def get_read_available(self):
            return 0  # silence: nothing to read

        def read(self, *a, **k):
            raise AssertionError("a read would wait for ever")

        def stop_stream(self):
            pass

        def close(self):
            pass

    class PyAudio:
        def get_default_wasapi_loopback(self):
            return {"maxInputChannels": 2, "defaultSampleRate": 48000, "index": 0}

        def open(self, **k):
            return Stream()

        def terminate(self):
            pass

    monkeypatch.setitem(sys.modules, "pyaudiowpatch", types.SimpleNamespace(PyAudio=PyAudio, paInt16=8))
    stop = threading.Event()
    threading.Timer(0.2, stop.set).start()
    assert list(live.pc_blocks(stop)) == []  # it ends when told, with nothing heard

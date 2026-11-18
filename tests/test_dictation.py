import array
import threading

import pytest

from mingo.core import assistant as assistant_module
from mingo.core.assistant import Assistant
from mingo.audio.dictation import Dictation, format_phrase
from mingo.audio.voice import BLOCK, PhraseDetector


def _type_all(phrases):
    written = ""
    for heard in phrases:
        text, cmd = format_phrase(heard, written)
        written = written[:-1] + text[1:] if text.startswith("\b") else written + text
    return written


def test_phrases_become_a_tidy_text():
    assert _type_all(["Gentile dottor Rossi,", "le scrivo per confermare l'appuntamento di lunedì.", "A capo.",
                      "Cordiali saluti", "virgola", "Mario Bianchi."]) == \
        "Gentile dottor Rossi, le scrivo per confermare l'appuntamento di lunedì.\nCordiali saluti, Mario Bianchi."
    assert _type_all(["Ciao Marco virgola come stai punto interrogativo", "nuovo paragrafo", "e poi basta punto"]) == \
        "Ciao Marco, come stai?\n\nE poi basta."


@pytest.mark.parametrize("heard,command", [("Fine dettatura.", "stop"), ("Cancella.", "undo"), ("cancella l'ultima frase", "undo")])
def test_spoken_commands(heard, command):
    assert format_phrase(heard, "Testo")[1] == command


def _block(loud: bool) -> bytes:
    return array.array("h", [3000 if loud else 20] * BLOCK).tobytes()


def test_a_pause_ends_a_phrase_and_the_next_one_starts():
    d = PhraseDetector(silence_after_speech=0.5, max_seconds=10)
    ends = [d.feed(_block(False)) for _ in range(4)]  # room noise
    ends += [d.feed(_block(True)) for _ in range(8)]  # speech
    ends += [d.feed(_block(False)) for _ in range(5)]  # 0.5 s of pause
    assert ends[-1] and not any(ends[:-1])
    assert len(d.wav()) > 44
    d.reset()
    assert not d.feed(_block(False)) and not d.spoke


class FakeRecorder:
    def __init__(self, n):
        self.n, self.stopped = n, threading.Event()
        self.active = False

    def phrases(self):
        for i in range(self.n):
            if self.stopped.is_set():
                return
            yield f"wav{i}".encode()

    def stop(self):
        self.stopped.set()


class FakeWhisper:
    def __init__(self, said):
        self.said = list(said)
        self.prompts = []

    def transcribe(self, wav, prompt="", raw=False):
        self.prompts.append(prompt)
        return self.said.pop(0)


def _dictate(said):
    typed, deleted, changes = [], [], []
    done = threading.Event()
    whisper = FakeWhisper(said)

    def on_change(active, message):
        changes.append((active, message))
        if not active:
            done.set()

    d = Dictation(FakeRecorder(len(said)), lambda: whisper, typed.append, deleted.append, on_change)
    d.start()
    assert done.wait(5)
    return typed, deleted, changes, whisper


def test_dictation_writes_phrase_by_phrase_and_obeys():
    typed, deleted, changes, whisper = _dictate(["Buongiorno a tutti.", "Errore da togliere.", "Cancella.",
                                                 "Oggi parliamo del bilancio.", "Fine dettatura.", "Questo non va scritto."])
    assert typed == ["Buongiorno a tutti.", " Errore da togliere.", " Oggi parliamo del bilancio."]
    assert deleted == [len(" Errore da togliere.")]
    assert changes[0][0] is True and changes[-1] == (False, "Dettatura finita: ho scritto 7 parole.")
    assert "Buongiorno a tutti." in whisper.prompts[-1] or whisper.prompts[-1].startswith("Testo dettato")


def test_toggle_from_the_shortcut(monkeypatch):
    a = Assistant()
    assert a.act("dictation_toggle", {})["kind"] == "warn" or not assistant_module.IS_WINDOWS  # Linux: Windows only
    monkeypatch.setattr(assistant_module, "IS_WINDOWS", True)
    monkeypatch.setattr(a.whisper, "status", lambda: {"state": "ready"})
    started = []
    monkeypatch.setattr(a.dictation, "start", lambda: started.append(True))
    assert a.act("dictation_toggle", {})["silent"] and started == [True]
    a.dictation.active = True
    stopped = []
    monkeypatch.setattr(a.dictation, "stop", lambda: stopped.append(True))
    a.act("dictation_toggle", {})
    assert stopped == [True]
    assert "dettatura" in a.listen()["error"]


def test_correct_the_selected_text_in_any_program(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(assistant_module, "IS_WINDOWS", True)
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "ready"})
    clip = {"text": "appunti di prima", "seq": 1}
    pasted, notes = [], []

    class User32:
        def GetClipboardSequenceNumber(self):
            return clip["seq"]

    def press(letter):
        if letter == "c":  # the program copies the selection
            clip.update(text="Domani vado a lavoro in bici, perche fa bel tempo", seq=clip["seq"] + 1)
        else:
            pasted.append(clip["text"])

    monkeypatch.setattr(assistant_module.winsys, "_dlls", lambda: (User32(), None))
    monkeypatch.setattr(assistant_module.winsys, "read_clipboard", lambda u, k: clip["text"])
    monkeypatch.setattr(assistant_module.winsys, "write_clipboard", lambda u, k, t: clip.update(text=t) or True)
    monkeypatch.setattr(assistant_module.winsys, "press_ctrl", press)
    monkeypatch.setattr(assistant_module.writing, "rewrite",
                        lambda llm, text, mode: "Domani vado al lavoro in bici, perché fa bel tempo")
    monkeypatch.setattr(assistant_module.time, "sleep", lambda s: None)
    a.notify = lambda title, text: notes.append((title, text))
    a._correct_selection(from_menu=False)
    assert pasted == ["Domani vado al lavoro in bici, perché fa bel tempo"]
    assert clip["text"] == "appunti di prima"  # the clipboard is given back
    assert notes[-1][0] == "Testo corretto" and "2 parole" in notes[-1][1]


def test_nothing_selected_is_said(monkeypatch):
    a = Assistant()
    notes = []

    class User32:
        def GetClipboardSequenceNumber(self):
            return 7  # nothing was copied

    monkeypatch.setattr(assistant_module.winsys, "_dlls", lambda: (User32(), None))
    monkeypatch.setattr(assistant_module.winsys, "read_clipboard", lambda u, k: "vecchio")
    monkeypatch.setattr(assistant_module.winsys, "press_ctrl", lambda letter: None)
    monkeypatch.setattr(assistant_module.time, "sleep", lambda s: None)
    a.notify = lambda title, text: notes.append(title)
    a._correct_selection(from_menu=False)
    assert notes == ["Niente da correggere"]


def test_the_clipboard_comes_back_when_the_ai_fails(monkeypatch):
    a = Assistant()
    clip, notes = {"text": "appunti di prima", "seq": 1}, []

    class User32:
        def GetClipboardSequenceNumber(self):
            return clip["seq"]

    def timeout(llm, text, mode):
        raise TimeoutError("the AI took too long")

    monkeypatch.setattr(assistant_module.winsys, "_dlls", lambda: (User32(), None))
    monkeypatch.setattr(assistant_module.winsys, "read_clipboard", lambda u, k: clip["text"])
    monkeypatch.setattr(assistant_module.winsys, "write_clipboard", lambda u, k, t: clip.update(text=t) or True)
    monkeypatch.setattr(assistant_module.winsys, "press_ctrl",
                        lambda letter: clip.update(text="testo selezionato", seq=clip["seq"] + 1))
    monkeypatch.setattr(assistant_module.writing, "rewrite", timeout)
    monkeypatch.setattr(assistant_module.time, "sleep", lambda s: None)
    a.notify = lambda title, text: notes.append(title)
    a._correct_selection(from_menu=False)
    assert clip["text"] == "appunti di prima" and notes == ["Non riesco a correggere"]

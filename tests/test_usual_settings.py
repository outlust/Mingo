"""The person's own settings of Windows, seen at the first start and put back when something is strange (2026-12-31)."""
from dataclasses import replace

import pytest

from mingo.core.assistant import Assistant
from mingo.packages.screen import usual
from mingo.tools import fixit, pcdo
from mingo.understanding import router


@pytest.fixture
def pc(monkeypatch):
    """A Windows in a dictionary: nothing of the real one is read or written."""
    values = {s.id: s.usual for s in usual.SETTINGS} | {"wallpaper": "mare.jpg", "theme": 0, "speed": 14}
    fake = [replace(s, read=lambda i=s.id: values[i], write=lambda v, i=s.id: values.__setitem__(i, v)) for s in usual.SETTINGS]
    monkeypatch.setattr(usual, "SETTINGS", fake)
    monkeypatch.setattr(usual, "BY_ID", {s.id: s for s in fake})
    monkeypatch.setattr(fixit, "IS_WINDOWS", True)
    monkeypatch.setattr(pcdo, "IS_WINDOWS", True)
    usual.first_look()
    return values


def buttons(answer):
    return {b["label"]: b for block in answer["blocks"] for b in block.get("buttons", [])}


def test_black_and_white_goes_back_to_colours_and_can_be_undone(pc):
    a = Assistant()
    pc["colors"] = 1
    answer = a.handle("Lo schermo è tutto bianco e nero")
    assert answer["text"] == "Fatto: ho rimesso a posto i colori dello schermo." and pc["colors"] == 0
    undo = buttons(answer)["Annulla"]
    a.act(undo["action"], undo["args"])
    assert pc["colors"] == 1 and "colors" not in usual.changed()  # wanted so: not put right again


def test_theirs_is_put_back_not_the_one_of_a_new_windows(pc):
    pc["speed"] = 20
    Assistant().handle("il mouse va troppo veloce")
    assert pc["speed"] == 14


def test_on_by_mistake_since_before_mingo(pc):
    pc["colors"] = 1
    usual.save()  # it was already so at the first look
    Assistant().handle("non si vedono più i colori")
    assert pc["colors"] == 0 and not usual.changed()


def test_more_things_changed_are_chosen(pc):
    pc.update(contrast=1, magnifier=1, wallpaper="altro.jpg")
    a = Assistant()
    answer = a.handle("il computer non è più come prima")
    assert [i["title"] for i in answer["blocks"][0]["items"]] == ["Il contrasto elevato", "La lente d'ingrandimento"]
    everything = buttons(answer)["Rimetti tutto"]
    a.act(everything["action"], everything["args"])
    assert pc["contrast"] == pc["magnifier"] == 0 and pc["wallpaper"] == "altro.jpg"


def test_a_known_problem_may_be_a_setting(pc):
    pc["magnifier"] = 1
    assert "lente" in Assistant().handle("tutto è enorme")["text"] and pc["magnifier"] == 0


def test_nothing_changed_is_said_and_new_habits_are_kept(pc):
    a = Assistant()
    assert "come li tieni di solito" in a.handle("lo schermo è strano")["text"]
    pc["trails"] = 5
    a.handle("le impostazioni vanno bene così")
    assert not usual.changed()


def test_a_setting_windows_does_not_take_is_not_said_done(pc, monkeypatch):
    pc["colors"] = 1
    monkeypatch.setitem(usual.BY_ID, "colors", replace(usual.BY_ID["colors"], write=lambda v: None))
    assert "Non sono riuscito" in Assistant().handle("lo schermo è grigio")["text"]


@pytest.mark.parametrize("said, name", [
    ("sistema i colori dello schermo", "put_back_settings"), ("ridammi i colori", "put_back_settings"), ("rimetti le impostazioni come prima", "put_back_settings"),
    ("tieni queste impostazioni", "keep_settings"), ("windows è diventato tutto scuro", "fix_pc"),
    ("la stampa è in bianco e nero", None), ("la foto è in bianco e nero", None), ("il file è strano", None), ("rimetti i file come prima", "undo_last")])
def test_what_is_a_setting(said, name):
    intent = router.route(said)
    assert (intent and intent.name) == name


@pytest.mark.parametrize("said", [
    "le icone della barra sono a sinistra", "la barra in basso è spostata a sinistra", "rimetti le icone al centro", "il tasto start è a sinistra",
    "le app in basso si sono spostate", "le icone in basso non sono più al centro", "il menu start si è spostato", "la barra delle applicazioni è cambiata",
    "perché i programmi sotto sono tutti a sinistra?", "windows ha spostato le icone, rimettile a posto", "sistema la barra in basso, è diversa"])
def test_what_changed_says_what_is_meant(pc, said):
    pc["bar_side"] = 0
    Assistant().handle(said)
    assert pc["bar_side"] == 1


def test_words_alone_change_nothing(pc):
    before = dict(pc)
    for said in ("le icone della barra sono a sinistra", "non vedo più le icone sul desktop", "il file è nascosto?"):
        Assistant().handle(said)
    assert pc == before


def test_another_setting_changed_is_not_touched(pc):
    pc["bar_side"] = 0
    Assistant().handle("il mouse va troppo veloce")
    Assistant().handle("apri word")
    assert pc["bar_side"] == 0


def test_the_bar_is_moved_when_asked_and_stays(pc):
    a = Assistant()
    a.handle("sposta le icone della barra a sinistra")
    assert pc["bar_side"] == 0 and not usual.changed()


@pytest.mark.parametrize("said, setting, start, end", [
    ("lo schermo si spegne troppo presto", "screen_off", [180, 60], [1800, 1800]), ("il pc va in standby da solo", "sleep", [600, 300], [0, 1800]),
    ("il pc non si spegne quando chiudo il coperchio", "lid", [0, 1], [1, 1]), ("non voglio che si spenga quando chiudo il coperchio", "lid", [1, 1], [0, 1]),
    ("il proxy blocca internet", "proxy", 1, 0), ("le cartelle si aprono con un clic solo", "one_click", 1, 0), ("il puntatore è piccolissimo", "pointer_size", 32, 64),
    ("il puntatore è diventato enorme", "pointer_size", 128, 32), ("lo screensaver parte sempre", "screensaver", 1, 0), ("gli effetti di animazione sono spariti", "animations", 0, 1),
    ("togli le pubblicità da windows", "ads", [1, 1], [0, 0]), ("scrive tutto in maiuscolo", "caps", 1, 0), ("il blocco maiuscole è attivo", "caps", 1, 0),
    ("il tastierino numerico non scrive i numeri", "num", 0, 1), ("il cestino è sparito dal desktop", "bin_icon", 1, 0), ("manca questo pc dal desktop", "pc_icon", 1, 0),
    ("esplora file si apre su onedrive", "explorer_page", 2, 1), ("il tasto stamp apre il ritaglio", "print_key", 1, 0), ("mostrami i secondi nell'orologio", "clock_seconds", 0, 1),
    ("mostra le estensioni dei file", "extensions", 1, 0), ("mostrami i file nascosti", "hidden_files", 2, 1), ("i sottotitoli compaiono sullo schermo", "captions", 1, 0),
    ("si apre la tastiera sullo schermo", "screen_keyboard", 1, 0), ("il pc fa bip quando scrivo", "lock_beeps", 1, 0)])
def test_what_is_wanted_is_done_and_undone(pc, said, setting, start, end):
    pc[setting] = start
    usual.save()  # it was already so: the picture does not help
    a = Assistant()
    answer = a.handle(said)
    assert pc[setting] == end, answer["text"]
    undo = buttons(answer)["Annulla"]
    a.act(undo["action"], undo["args"])
    assert pc[setting] == start


def test_the_usual_printer_comes_back(pc):
    pc["printer"] = "Cucina"
    usual.save()
    pc["printer"] = "PDF"
    a = Assistant()
    assert "come li tieni" in a.handle("lo schermo è strano")["text"]  # Windows changes it by itself: only when named
    a.handle("la stampante predefinita è cambiata")
    assert pc["printer"] == "Cucina"


@pytest.mark.parametrize("said", ["scrivi una lettera in maiuscolo", "come si fa a mostrare le estensioni dei file?", "svuota il cestino", "cos'è un proxy?",
                                  "metti un'animazione nelle slide", "spegni lo schermo", "sospendi il pc", "il tasto stamp non funziona"])
def test_other_requests_touch_no_setting(pc, monkeypatch, said):
    pc["caps"] = 1
    usual.save()
    written = []
    monkeypatch.setattr(usual, "put_back", lambda values: written.append(values) or [])
    from mingo.packages.screen import setting_said
    setting_said(Assistant(), said)
    assert not written


def test_only_the_setting_is_clear_so_it_is_asked(pc):
    pc["sleep"] = [600, 300]
    usual.save()
    a = Assistant()
    yes = buttons(a.handle("il computer si sospende mentre guardo un film"))["Sì, cambiala"]
    assert pc["sleep"] == [600, 300]
    a.act(yes["action"], yes["args"])
    assert pc["sleep"] == [0, 1800]

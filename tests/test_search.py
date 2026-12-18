import os
import time
from pathlib import Path

from mingo.core.config import user_folders
from mingo.tools import files


def _file(path: Path, days: float = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * 100)
    past = time.time() - days * 86400
    os.utime(path, (past, past))
    return path


def _index() -> files.FileIndex:
    index = files.FileIndex(files.allowed_roots)
    index.build()
    return index


def _names(results) -> list[str]:
    return [r["name"] for r in results]


def test_plural_typos_and_case_are_forgiven():
    _file(user_folders()["Documenti"] / "bolletta_enel_marzo.pdf")
    index = _index()
    for query in ("bollette", "boletta", "la bolletta", "BOLLETTA", "bolleta"):
        assert _names(index.search(query))[:1] == ["bolletta_enel_marzo.pdf"], query


def test_everyday_words_find_the_names_people_use():
    docs = user_folders()["Documenti"]
    _file(docs / "Enel_2024_03.pdf")
    _file(docs / "ricetta_torta.pdf")
    _file(docs / "cedolino_maggio.pdf")
    index = _index()
    assert _names(index.search("la bolletta della luce")) == ["Enel_2024_03.pdf"]
    assert _names(index.search("busta paga")) == ["cedolino_maggio.pdf"]
    assert _names(index.search("stipendio")) == ["cedolino_maggio.pdf"]


def test_the_folder_counts_too():
    _file(user_folders()["Documenti"] / "Bollette" / "scan_0012.pdf")
    assert _names(_index().search("bolletta")) == ["scan_0012.pdf"]


def test_best_match_first_then_the_closest_ones():
    docs = user_folders()["Documenti"]
    _file(docs / "contratto_affitto_2023.pdf", days=400)
    _file(docs / "contratto_lavoro.pdf")
    _file(docs / "affitto_ricevuta.pdf")
    index = _index()
    assert _names(index.search("contratto affitto")) == ["contratto_affitto_2023.pdf"]  # older, but the only full match
    # no file has both words: rather than "not found", the closest ones
    assert set(_names(index.search("contratto garage"))) == {"contratto_affitto_2023.pdf", "contratto_lavoro.pdf"}


def test_months_push_up_without_hiding():
    docs = user_folders()["Documenti"]
    _file(docs / "bolletta_gennaio.pdf", days=2)
    _file(docs / "bolletta_marzo.pdf", days=30)
    results = _names(_index().search("la bolletta di marzo"))
    assert results == ["bolletta_marzo.pdf", "bolletta_gennaio.pdf"]


def test_kind_place_and_camel_case():
    docs, downloads = user_folders()["Documenti"], user_folders()["Download"]
    _file(downloads / "preventivo cucina.pdf")
    _file(docs / "preventivo cucina.docx")
    _file(user_folders()["Immagini"] / "CartaIdentitaFronte.jpg")
    index = _index()
    assert _names(index.search("preventivo pdf")) == ["preventivo cucina.pdf"]
    assert _names(index.search("il docx del preventivo")) == ["preventivo cucina.docx"]
    assert index.search("preventivo nei download")[0]["folder"] == str(downloads)
    assert _names(index.search("carta d'identità")) == ["CartaIdentitaFronte.jpg"]


def test_unrelated_files_stay_out():
    docs = user_folders()["Documenti"]
    _file(docs / "vacanze sardegna.docx")
    _file(docs / "lista spesa.txt")
    assert _index().search("dichiarazione dei redditi") == []


def test_a_word_of_the_user_folder_path_does_not_hide_an_old_file(tmp_path, monkeypatch):
    """«trova il CV di Mario Rossi» with the Windows user «rossi»: every path has «rossi» in it. The old CV must
    still be found, not dropped for thousands of newer files (the search keeps 3000 candidates)."""
    root = tmp_path / "rossi" / "Desktop"
    cv = _file(root / "lavoro" / "CV_rossi_mario.pdf", days=400)
    for i in range(3100):  # newer files, under the same user folder
        _file(root / "progetto" / f"modulo{i}.py", days=1)
    index = files.FileIndex(lambda: [root])
    index.build()
    assert _names(index.search("il cv di Mario Rossi"))[0] == cv.name


def test_curriculum_finds_the_cv_and_documents_come_before_program_files(tmp_path):
    root = tmp_path / "Desktop"
    _file(root / "app" / "data" / "cv", days=1)  # a program's data file, newer
    _file(root / "CV_mario.pdf", days=300)
    index = files.FileIndex(lambda: [root])
    index.build()
    assert _names(index.search("il mio curriculum"))[0] == "CV_mario.pdf"


def test_a_file_made_after_the_index_is_found_and_the_exact_name_on_the_desktop_first(tmp_path):
    """«trasforma il file appunti sul desktop»: appunti.txt was made a minute ago (the index is rebuilt every
    few hours) and older «appunti_…» files sit in Desktop/ITS/…: the new one on the Desktop itself comes first."""
    desktop = user_folders()["Desktop"]
    for i in range(3):
        _file(desktop / "ITS" / "Linux" / f"appunti_GOAT_{i}.md", days=2)
    index = _index()
    index.last_build = time.time() - 3600  # built an hour ago...
    fresh = _file(desktop / "appunti.txt", days=0)  # ...and the file made now
    for q in ("appunti sul desktop", "appunti", "il file appunti.txt"):
        assert _names(index.search(q))[0] == fresh.name, q


def test_a_folder_is_found_by_its_name():
    docs = user_folders()["Documenti"]
    _file(docs / "Scuola" / "Compiti" / "tema.docx")
    _file(docs / "Scuola" / "Vecchi" / "scuola" / "pagella.pdf")
    _file(docs / "Fatture" / "2024" / "enel.pdf")
    _file(docs / "Foto del mare" / "spiaggia.jpg")
    index = _index()
    assert [r["path"] for r in index.folders("la cartella scuola")][:2] == [
        str(docs / "Scuola"), str(docs / "Scuola" / "Vecchi" / "scuola")]  # the shallower first
    assert _names(index.folders("cartella delle foto del mare")) == ["Foto del mare"]  # «foto» is a name here
    assert _names(index.folders("compiti di scuola"))[0] == "Compiti"  # «scuola» from the folder above
    assert index.folders("cartella delle ricette") == [] and index.folders("cartella") == []
    assert index.folders("la cartella fatture")[0]["is_folder"]


def test_asking_for_a_folder_shows_the_folders_then_the_files():
    from mingo.core.assistant import Assistant

    docs = user_folders()["Documenti"]
    _file(docs / "Scuola" / "tema.docx")
    _file(docs / "scuola_iscrizione.pdf")
    a = Assistant()
    a.index = _index()
    asked = a.handle("trova la cartella scuola")
    assert asked["text"] == "Ho trovato 1 cartella:" and asked["blocks"][0]["items"][0]["title"] == "📁 Scuola"
    loose = a.handle("trova scuola")
    assert loose["text"].startswith("Ho trovato 1 cartella e ")
    titles = [i["title"] for i in loose["blocks"][0]["items"]]
    assert titles[0] == "📁 Scuola" and "scuola_iscrizione.pdf" in titles

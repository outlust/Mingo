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

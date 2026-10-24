import pytest

from mingo.tools.security import check_file, check_url


@pytest.mark.parametrize("url", [
    "poste-ita1iane.com",
    "https://paypa1.com/login",
    "http://amaz0n-supporto.net",
    "https://intesasanpaolo-verifica.com",
    "https://paypal.secure-login.xyz/account",
    "http://192.168.10.5/poste/login",
    "https://xn--pple-43d.com",
    "https://www.poste.it@evil.example.com/",
])
def test_scam_urls_flagged(url):
    result = check_url(url)
    assert result["level"] in ("pericolo", "attenzione"), (url, result)


@pytest.mark.parametrize("url", [
    "https://www.poste.it/",
    "https://www.paypal.com/it/home",
    "https://www.amazon.it/",
    "https://www.agenziaentrate.gov.it/portale/",
    "https://it.wikipedia.org/wiki/Fenicottero",
    "https://www.pineapple.com",
    "https://lh3.googleusercontent.com/a.jpg",
    "https://www.corriere.it/",
])
def test_legit_urls_not_flagged(url):
    result = check_url(url)
    assert result["level"] == "sicuro", (url, result)


def test_lookalike_names_the_real_site():
    result = check_url("poste-ita1iane.com")
    assert result["brand"] in ("poste", "posteitaliane")
    assert any("poste.it" in r for r in result["reasons"])


def test_double_extension_is_dangerous(tmp_path):
    f = tmp_path / "Fattura_marzo.pdf.exe"
    f.write_bytes(b"MZ")
    result = check_file(f)
    assert result["level"] == "pericolo"


def test_normal_pdf_is_safe(tmp_path):
    f = tmp_path / "bolletta.pdf"
    f.write_bytes(b"%PDF-1.4")
    assert check_file(f)["level"] == "sicuro"


def test_crack_is_flagged(tmp_path):
    f = tmp_path / "photoshop_crack_keygen.exe"
    f.write_bytes(b"MZ")
    assert check_file(f)["level"] == "pericolo"

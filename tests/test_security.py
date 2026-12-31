import pytest

from mingo.packages import security
from mingo.tools.security import check_file, check_url
from mingo.understanding import router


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


# ---- scams: a clear warning (a «come si fa» answer of the security package), nothing done ----

SCAMS = [
    ("mi e arrivata una mail che dice che ho vinto un iphone devo cliccare", "scam"),
    ("mi è arrivata una mail che dice che ho vinto un iphone, è vera?", "scam"),
    ("allora mi è arrivata una mail che dice che ho vinto un telefono e devo mettere i dati della carta, è vero?", "scam"),
    ("è arrivata una mail che dice che ho vinto un iphone devo solo pagare la spedizione 2 euro", "scam"),
    ("un pacco amazon che non ho ordinato, mi chiedono i dati della carta per mail", "scam"),
    ("mi è arrivato un messaggio con un link strano dice che il pacco è in giacenza, lo apro?", "scam_link"),
    ("è arrivato un sms dall'inps con un link per il rimborso, è vero?", "scam_link"),
    ("come faccio a capire se una mail è falsa", "phishing"),
    ("e uscita una finestra che dice che il computer ha virus e devo chiamare un numero", "fake_virus_popup"),
    ("c'è un virus? il computer fa delle finestre strane che dicono di chiamare un numero", "fake_virus_popup"),
    ("è uscita una finestra rossa che dice IL TUO PC È INFETTATO chiama questo numero!!! aiuto", "fake_virus_popup"),
    ("la pagina dice che devo chiamare l'assistenza al 800 e non si chiude più", "fake_virus_popup"),
    ("mio nipote ha detto di spegnere il pc quando esce quella finestra del virus", "fake_virus_popup"),
    ("è uscita una finestrella che dice che mcafee è scaduto devo pagare", "fake_virus_popup"),
    ("mi hanno chiamato dalla banca e vogliono il codice che mi è arrivato sul telefono", "scam_call"),
    ("un signore al telefono dice che è della microsoft e vuole entrare nel mio computer", "scam_call"),
    ("mi hanno fatto installare anydesk quello della banca, cosa faccio adesso", "scam_remote_access"),
    ("stacca internet subito che mi stanno entrando nel computer!!", "scam_remote_access"),
    ("ho cliccato su quel link della banca, oddio ho messo anche la password", "scam_clicked"),
    ("mi sa che qualcuno mi ha rubato la password della posta, mi arrivano mail che non ho mandato io",
     "change_email_password"),
    ("ho scaricato un file dalla mail si chiama fattura.zip è pericoloso?", "dangerous_file"),
    ("mi è arrivata una mail con allegato documento.pdf.exe", "dangerous_file"),
    ("ho scaricato un programma per vedere le partite gratis e adesso il pc fa cose strane", "pirate_program"),
    ("ho trovato una chiavetta per terra al supermercato, la metto nel pc per vedere di chi è?", "found_usb"),
    ("ma se spengo il pc il virus se ne va?", "virus_shutdown"),
    ("la carta del bancomat me l'hanno clonata, si può vedere dal computer?", "card_cloned"),
    ("mi hanno chiamato e dicono che ho vinto un viaggio", "scam"),
    ("dalle poste scrivono che il pacco è fermo e devo pagare due euro", "scam"),
]


@pytest.mark.parametrize("text,topic", SCAMS)
def test_scams_get_a_warning(text, topic):
    assert router.route(text) == router.Intent("howto", {"topic": topic}), text


@pytest.mark.parametrize("text", ["mia figlia mi ha scritto da un numero nuovo e mi chiede dei soldi",
                                  "mi è arrivato un sms della banca, il conto è bloccato e devo cliccare"])
def test_a_message_that_wants_money_gets_the_guide_to_tell_if_it_is_true(text):
    assert router.route(text) == router.Intent("fix_pc", {"problem": "strange_mail"})


@pytest.mark.parametrize("text", ["leggimi la mail della banca con i dati del conto", "ho mandato un messaggio alla banca",
                                  "stampa la mail dell'enel con la bolletta da pagare", "ricordami di pagare la multa"])
def test_a_true_message_is_no_strange_one(text):
    intent = router.route(text)
    assert not (intent and intent.args.get("problem") == "strange_mail"), (text, intent)


@pytest.mark.parametrize("text", [
    "ricordami domani alle 10 di chiamare la banca",
    "manda il link a mio nipote",
    "questo link del pacco è sicuro? www.poste-italiane-verifica-conto.com",
    "come si allega una foto nella mail",
    "ricordami di telefonare alla banca per il mutuo",
    "come installo anydesk per farmi aiutare da mio nipote",
    "come chiudo questa finestra",
    "l'antivirus è attivo?",
    "come mando un file zip per mail?",
    "come si apre un file zip?",
    "ho trovato la chiavetta, come la apro?",
    "non trovo la chiavetta usb",
    "la carta della stampante si è inceppata",
    "spegni il pc",
])
def test_not_scams(text):
    intent = router.route(text)
    assert not (intent and intent.name == "howto" and intent.args["topic"] in {g[0] for g in security.HOWTO}), (text, intent)


def test_a_scam_warning_does_nothing_and_offers_the_check():
    from mingo.core.assistant import Assistant

    out = Assistant().handle("è uscita una finestra rossa che dice IL TUO PC È INFETTATO chiama questo numero!!! aiuto")
    assert out["text"].startswith("È una truffa")
    assert [b["args"] for b in out["blocks"][0]["buttons"]] == [{"text": "controlla se il pc è protetto"}]


@pytest.mark.parametrize("said,name", [  # human tests: is my computer protected?
    ("ho l'antivirus? non so se ce l'ho", "pc_security"),
    ("dimmi che il computer è a posto che stanotte voglio dormire tranquilla", "pc_security"),
    ("controlla se il computer ha virus", "pc_security"),
    ("è sicuro il file setup.exe che c'è nei download?", "check_downloads"),
])
def test_is_my_computer_safe_said_by_people(said, name):
    assert router.route(said).name == name, said

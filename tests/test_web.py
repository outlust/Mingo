"""Answers from the internet: the search, the sentences that fit, the AI's short answer, when the chat looks it up.
No test asks DuckDuckGo: the pages are written here (conftest.py gives the search none)."""
import email.message
import io
import urllib.error
import urllib.request

import pytest

from mingo.core.assistant import Assistant
from mingo.core.memory import normalize
from mingo.engines.engine import EngineUnavailable
from mingo.packages import conversation, everyday
from mingo.packages.everyday import web
from mingo.tools import browser

# DuckDuckGo's two pages without JavaScript, cut short, each with an ad
LIGHT = """<table>
<tr class="result-sponsored"><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fduckduckgo.com%2Fy.js%3Fad%3D1" class='result-link'>Pubblicità</a></td></tr>
<tr class="result-sponsored"><td class='result-snippet'>Compra ora</td></tr>
<tr><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.poste.it%2Fuffici&amp;rut=abc" class='result-link'>Uffici <b>postali</b></a></td></tr>
<tr><td>&nbsp;</td><td class='result-snippet'>
  Il sabato gli uffici chiudono alle <b>12:35</b>.
</td></tr>
</table>"""
OTHER = """<div class="result results_links results_links_deep result--ad "><a rel="nofollow" class="result__a"
href="https://annuncio.example/x">Annuncio</a><a class="result__snippet" href="x">Offerta</a></div>
<div class="result results_links results_links_deep web-result "><div class="links_main"><h2><a rel="nofollow"
class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fit.wikipedia.org%2Fwiki%2FPassaporto&amp;rut=1">Passaporto
- Wikipedia</a></h2><a class="result__snippet" href="y">Il passaporto costa 116,20 &euro; in tutto.</a></div></div>"""
PASSPORT = [{"title": "Truffa", "url": "http://paypa1-login.top/x", "text": "Il passaporto costa 5 euro, paga qui subito."},
            {"title": "Passaporto", "url": "https://www.poliziadistato.it/passaporto",
             "text": "Il passaporto costa 116,20 euro in tutto. Si chiede in Questura."}]


class Brain:
    """The AI: says whether to search (`internet`, the chance of «1») and gives `answer` to everything else."""

    def __init__(self, internet=0.9, answer="Costa 116,20 euro."):
        self.internet, self.answer, self.calls = internet, answer, []

    def status(self):
        return {"state": "ready"}

    def next_token(self, system, user, start):
        self.calls.append(("judge", user))
        return {"1": self.internet, "0": 1 - self.internet}

    def chat(self, system, user, **kw):
        self.calls.append(("chat", system, user))
        return self.answer


def test_the_results_are_read_without_the_ads():
    assert browser.search_results(LIGHT) == [
        {"title": "Uffici postali", "url": "https://www.poste.it/uffici", "text": "Il sabato gli uffici chiudono alle 12:35."}]
    assert browser.search_results(OTHER) == [
        {"title": "Passaporto - Wikipedia", "url": "https://it.wikipedia.org/wiki/Passaporto",
         "text": "Il passaporto costa 116,20 € in tutto."}]
    assert browser.search_results("<html>Sei un robot?</html>") == []


def test_the_search_tries_the_other_page_when_the_first_refuses(monkeypatch):
    class Page(io.BytesIO):
        headers = email.message.Message()  # no charset said: utf-8

    pages = {"https://uno/?q=passaporto+costo": "<html>Sei un robot?</html>", "https://due/?q=passaporto+costo": OTHER}
    monkeypatch.setattr(browser, "SEARCH_PAGES", ("https://uno/?q={q}", "https://due/?q={q}"))
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: Page(pages[req.full_url].encode()))
    assert [r["url"] for r in browser.search("passaporto costo")] == ["https://it.wikipedia.org/wiki/Passaporto"]

    def down(req, timeout):
        raise urllib.error.URLError("no network")
    monkeypatch.setattr(urllib.request, "urlopen", down)
    with pytest.raises(OSError):  # no page answered: the network error, for network_problem()
        browser.search("passaporto costo")


def test_the_ai_reads_only_the_sentences_that_fit():
    found = [{"title": "a", "url": "https://www.a.it/x", "text": "Parliamo di cucina. Il passaporto costa 116 euro. Fine."},
             {"title": "b", "url": "https://b.it", "text": "Per il passaporto serve la prenotazione online."}]
    assert web.best("quanto costa il passaporto?", found) == [(0, "Il passaporto costa 116 euro."),
                                                            (1, "Per il passaporto serve la prenotazione online.")]
    assert web.best("quanto costa il passaporto?", found, words=6) == [(0, "Il passaporto costa 116 euro.")]
    assert web.best("chi ha vinto lo scudetto?", found) == []  # nothing about it: nothing to read
    assert web.prompt("quanto costa?", [(0, "Costa 116 euro.")], found).startswith("Risultati di internet:\n[a.it] Costa")


def test_asked_to_search_mingo_answers_here_with_the_pages(monkeypatch):
    monkeypatch.setattr(browser, "search", lambda query, limit=8: PASSPORT)
    monkeypatch.setattr(browser, "default_browser_id", lambda: "ChromeHTML")
    opened = []
    monkeypatch.setattr(browser, "open_in_browser", opened.append)
    a = Assistant()
    a.llm = Brain()
    # «su internet» would do as well, but the tiny model already doubted it before (the internet that does not work):
    # without the big AI's choice Mingo would ask. The big AI picks the search (measured with the real one)
    out = a.handle("cerca su google quanto costa il passaporto")
    assert out["text"] == "Costa 116,20 euro." and opened == []
    read = [c for c in a.llm.calls if c[0] == "chat"][-1][2]
    assert "[poliziadistato.it] Il passaporto costa 116,20 euro in tutto." in read and "paga qui" not in read  # a scam is not read
    pages, more = out["blocks"]
    assert pages["title"] == "Da internet" and [p["subtitle"] for p in pages["items"]] == ["poliziadistato.it"]
    assert pages["items"][0]["buttons"][0]["args"] == {"url": "https://www.poliziadistato.it/passaporto"}
    assert more["buttons"][0]["label"] == "Cerca su Google" and "q=quanto+costa+il+passaporto" in more["buttons"][0]["args"]["url"]

    class NoAI(Brain):
        def chat(self, system, user, **kw):
            raise EngineUnavailable("missing")
    a.llm = NoAI()
    out = a.handle("cerca su google quanto costa il passaporto")  # no AI yet: what the page says
    assert out["text"].startswith("Ecco cosa dice internet:") and "116,20 euro in tutto. (poliziadistato.it)" in out["text"]


def test_a_number_the_pages_do_not_say_is_never_told(monkeypatch):
    monkeypatch.setattr(browser, "search", lambda query, limit=8: PASSPORT)
    a = Assistant()
    a.llm = Brain(answer="Chiama l'800 434 320, costa 95 euro.")
    out = conversation.do_chat(a, "quanto costa il passaporto?")
    assert "800" not in out["text"] and "95 euro" not in out["text"]
    assert out["text"].startswith("Ecco cosa dice internet:") and "116,20 euro" in out["text"]


def test_a_question_about_the_world_is_looked_up(monkeypatch):
    asked = []
    monkeypatch.setattr(browser, "search", lambda query, limit=8: asked.append(query) or PASSPORT)
    a = Assistant()
    a.llm = Brain(internet=0.95)
    out = conversation.do_chat(a, "quanto costa il passaporto?")
    assert asked == ["quanto costa il passaporto?"] and out["text"] == "Costa 116,20 euro."
    assert out["blocks"][0]["title"] == "Da internet"


@pytest.mark.parametrize("asked, sent", [
    ("quanto costa il cardiologo per mia mamma Teresa Bianchi che ha 80 anni?", "quanto costa il cardiologo per mia mamma che ha 80 anni?"),
    ("mio marito giorgio può andare in pensione a 64 anni?", "mio marito può andare in pensione a 64 anni?"),
    ("Mi chiamo Franco Neri e ho 80 anni, quando scade la patente?", "ho 80 anni, quando scade la patente?"),
    ("Sono Teresa Bianchi, a che ora apre l'INPS?", "a che ora apre l'INPS?"),
    ("abito in via Garibaldi 12 a Bologna, che scuole ci sono vicino?", "abito in via Garibaldi a Bologna, che scuole ci sono vicino?"),
    ("casa mia è in viale dei Tigli, n. 8/b: chi porta via i mobili?", "casa mia è in viale dei Tigli: chi porta via i mobili?"),
    ("viviamo in corso Italia da 12 anni, quanto vale la casa?", "viviamo in corso Italia da 12 anni, quanto vale la casa?"),
    ("per la signora Teresa Bianchi serve la delega?", "per la signora serve la delega?"),
    ("mia madre teresa bianchi ha 80 anni, le spetta il bonus?", "mia madre ha 80 anni, le spetta il bonus?"),
    ("i miei figli Luca, Marta e Paolo hanno diritto al bonus?", "i miei figli hanno diritto al bonus?"),
    ("il codice fiscale è BNCLCU15A01L781K, che documenti servono?", "il codice fiscale, che documenti servono?"),
    ("il mio IBAN è IT60X0542811101000000123456, quanto ci mette un bonifico?", "il mio IBAN, quanto ci mette un bonifico?"),
    ("la mail teresa.bianchi@example.it è scaduta, come la riapro?", "la mail è scaduta, come la riapro?"),
    ("il mio numero è 333 1234567, che operatore è?", "il mio numero, che operatore è?"),
    ("la mia carta 4000 1234 5678 9010 non funziona, chi chiamo?", "la mia carta non funziona, chi chiamo?"),
    ("mio padre che si chiama Aldo Neri può guidare a 85 anni?", "mio padre può guidare a 85 anni?"),
    ("mia figlia si chiama Anna Bianchi, che scuola può fare?", "mia figlia, che scuola può fare?"),
    ("mio cugino di Napoli Ciro Esposito può avere il passaporto?", "mio cugino di Napoli può avere il passaporto?"),
    ("Marco Rossi, mio figlio, può votare?", "mio figlio, può votare?"),
    ("la targa della mia macchina è AB123CD, quando pago il bollo?", "la targa della mia macchina, quando pago il bollo?"),
    ("la password è Gatto1234, è sicura?", "la password è sicura?"),
    ("sono nato il 3 marzo 1950, quando vado in pensione?", "sono nato nel 1950, quando vado in pensione?"),
    *[(q, q) for q in ("chi era Giuseppe Garibaldi?", "chi sono Paolo e Francesca?", "chi ha scritto La signora Dalloway?",
                       "sono Roma e Milano collegate dal treno veloce?", "mio figlio può votare a 16 anni?",
                       "quanto valgono 1.000.000.000 di lire in euro?", "di chi è il numero 045 1234567?", "la mia banca è aperta il 24.12.2026?",
                       "chi ha vinto lo scudetto nel 1990 1991?",
                       # what it is asked about, not who
                       "chi era la signora Maria Curie?", "mio figlio DSA ha diritto al sostegno?", "mio figlio Down ha diritto alla 104?",
                       "mia madre ISEE 9000 ha diritto al bonus?")]])
def test_names_and_codes_do_not_leave_the_pc(monkeypatch, asked, sent):
    searched = []
    monkeypatch.setattr(browser, "search", lambda query, limit=8: searched.append(query) or PASSPORT)
    a = Assistant()
    a.llm = Brain(internet=0.95)
    out = everyday.web_answer(a, asked)
    assert searched == [sent] and (not out or browser.search_url(sent) in str(out["blocks"]))
    a.handle("cerca su google Teresa Bianchi poesie")  # just that was asked for
    assert searched[1:] == ["Teresa Bianchi poesie"]


def test_a_chat_the_computer_or_the_setting_off_are_never_looked_up(monkeypatch):
    asked = []
    monkeypatch.setattr(browser, "search", lambda query, limit=8: asked.append(query) or PASSPORT)
    a = Assistant()
    a.llm = Brain(internet=0.05, answer="Sto bene, grazie!")
    assert conversation.do_chat(a, "come stai?")["text"] == "Sto bene, grazie!"
    a.llm = Brain(internet=0.95, answer="Pulisci le ventole.")
    conversation.do_chat(a, "perché il computer si scalda?")  # the AI would search: Mingo knows the computer
    assert not [c for c in a.llm.calls if c[0] == "judge"]
    a.settings.jobs["web_answers"] = False
    assert conversation.do_chat(a, "quanto costa il passaporto?")["text"] == "Pulisci le ventole."
    assert asked == []
    a.settings.jobs["web_answers"] = True
    a.llm = Brain(internet=0.95, answer="Garibaldi nacque a Nizza nel 1807...")
    assert conversation.do_chat(a, "dimmi di più su Garibaldi")["text"].startswith("Garibaldi nacque")  # told whole
    assert asked == []
    for said in ("che documenti servono per il passaporto?", "chi ha scritto i promessi sposi?", "a che ora apre la posta?"):
        assert not conversation.COMPUTER.search(normalize(said)), said  # not the computer: for the internet


def test_no_internet_the_ai_answers_with_what_it_knows(monkeypatch):
    def down(query, limit=8):
        raise urllib.error.URLError("no network")
    monkeypatch.setattr(browser, "search", down)
    a = Assistant()
    a.llm = Brain(internet=0.95, answer="Mi sembra 116 euro, ma controlla.")
    assert conversation.do_chat(a, "quanto costa il passaporto?")["text"] == "Mi sembra 116 euro, ma controlla."

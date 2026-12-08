"""Requests said as people say them (pauses, repeats, swapped letters, a site by its name, a text after a colon)
and what follows a list of files: each one found in the corpora (packaging/*_corpus.py) or by trying Mingo."""
import pytest

from mingo.understanding import heard, router


@pytest.mark.parametrize("said, name, args", [
    # «niente», «tipo» as a pause in the middle; the cleaning repeated until nothing changes
    ("come trovo la password niente del wifi", "howto", {"topic": "wifi_password"}),
    ("accendi la rete niente uifi", "pc_do", {"action": "wifi_on"}),
    ("eh cerca niente su internet la ricetta della carbonara", "web_search", {"query": "la ricetta della carbonara"}),
    ("niente bingo mostrami la tesina di storia", "find_file", {"query": "la tesina di storia"}),
    ("per niente favore ritrovami ritrovami il modulo dell'iscrizione subito", "find_file",
     {"query": "il modulo dell'iscrizione"}),
    ("metti in niente sospensione il computer", "pc_do", {"action": "sleep"}),
    ("Blocca il tipo tipo pc subito.", "pc_do", {"action": "lock"}),
    ("Mingò come posso fare gli aggiornamenti di tipo windows.", "howto", {"topic": "update"}),
    ("grazie mille mille bingo", "thanks", {}),
    ("Ciao mingo?", "greeting", {}),
    ("Più piano piano adesso.", "pc_do", {"action": "volume_down"}),
    # a number said and written again, a preposition heard apart, the apostrophe one letter late
    ("Quatno fa trentasette 37 per 12 please.", "calc", {"text": "Quanto fa 37 per 12"}),
    ("insomma, mingo quanto fa quindici diviso 4 4 please", "calc", {"text": "quanto fa 15 diviso 4"}),
    ("fai un mmm po' po' di oridne nel i documenti", "organize", {"folder": "Documenti"}),
    ("help, la'pp è congelata", "fix_pc", {"problem": "frozen_app"}),
    # swapped letters that make a real word, after an apostrophe, in short words
    ("quanti gironi mancano a pasqua", "countdown", {}),
    ("cosa hai slavato sul wifi", "recall", {"query": "wifi"}),
    ("l'aggionramento è fallito", "fix_pc", {"problem": "updates"}),
    ("la batterai finisce subito", "fix_pc", {"problem": "battery"}),
    ("uffa l'pap è congelata", "fix_pc", {"problem": "frozen_app"}),
    ("il pc ha l'roa sballata", "fix_pc", {"problem": "time"}),
    ("non riesco ad aggiornare windosw", "fix_pc", {"problem": "updates"}),
    # a fact keeps the names as said
    ("ricordati che mirco è allergico alle noci", "remember_fact", {"fact": "mirco è allergico alle noci"}),
    ("tienilo a mente: il codice del cancello è 4521", "remember_fact", {"fact": "il codice del cancello è 4521"}),
    # the text after the colon is the text, not the request
    ("correggi questo testo: io sono andato a casa e o mangiato la pasta", "write",
     {"mode": "correggi", "text": "io sono andato a casa e o mangiato la pasta"}),
    ("correggi questo testo: il tipo tipo che ho visto", "write", {"text": "il tipo tipo che ho visto"}),
    ("riassumi https://example.com/articolo", "read_page", {"url": "https://example.com/articolo"}),
    # sites by their name, the dictation, a file to the phone, a new file, a scam
    ("apri youtube", "open_site", {"url": "https://www.youtube.com"}),
    ("portami sul sito delle poste", "open_site", {"url": "https://www.poste.it"}),
    ("apri il sito dell'inps", "open_site", {"url": "https://www.inps.it"}),
    ("detta nel documento", "dictation", {"stop": False}),
    ("fine dettatura", "dictation", {"stop": True}),
    ("manda il file contratto sul telefono", "drive_upload", {"query": "il file contratto"}),
    ("crea un file sul desktop", "create_file", {"folder": "Desktop"}),
    ("mi hanno chiesto di installare anydesk", "howto", {"topic": "scam_remote_access"}),
    # a Word file, its name also after «chiamato» typed in a hurry; a file named is not a new file
    ("crea un file word chiamto appunti", "create_file", {"name": "appunti", "ext": ".docx"}),
    ("nuovo file word appunti", "create_file", {"name": "appunti", "ext": ".docx"}),
    ("fai un file word che chiami appunti", "create_file", {"name": "appunti", "ext": ".docx"}),
    ("fammi lo schema di tesina.docx", "doc_work", {"mode": "outline"}),
    # the document you work on: notes made of it, its mistakes, with or without its name
    ("modifica il file facendo degli apputni", "doc_work", {"mode": "outline", "query": None}),
    ("modifica il file biologia facendo degli appunti", "doc_work", {"mode": "outline", "query": "biologia"}),
    ("ci sono errori in quello che ho scritto?", "doc_work", {"mode": "correct"}),
    # words to write where you were writing: in quotes as they are, the apostrophe at the end kept
    ('scrivi qui "d\'accordo"', "type_here", {"text": "d'accordo"}),
    ('scrivi "un po\'"', "type_here", {"text": "un po'"}),
    ('scrivi la frase "a me piace"', "type_here", {"text": "a me piace"}),
    ("come si scrive po'?", "spell", {"text": "po'"}),
])
def test_understood(said, name, args):
    intent = router.route(said)
    assert intent is not None and intent.name == name, (said, intent)
    for k, v in args.items():
        assert intent.args.get(k) == v, (said, intent.args)


@pytest.mark.parametrize("said, meant", [
    ("non sento niente dalle casse", "non sento niente dalle casse"),
    ("se niente funziona", "se niente funziona"),
    ("fa niente lascia stare", "fa niente lascia stare"),
    ("vai la' dentro", "vai la' dentro"),
    ("windosw", "windosw"),  # a sound is replaced only as a whole word (it became «windowsw»)
])
def test_what_means_something_stays(said, meant):
    assert heard.fix(said) == meant


def test_a_town_or_a_name_is_not_a_typo():
    assert heard.swaps("fa freddo a torino") == "fa freddo a torino"
    assert heard.swaps("il dottor binachi") == "il dottor binachi"


@pytest.mark.parametrize("said, expected", [
    ("aprilo", {"n": 1}),
    ("apri pure grazie", {"n": 1}),
    ("il 2", {"n": 2}),
    ("l'ultimo", {"n": 5}),
    ("l'ultimo dov'è", {"n": 5, "where": True}),
    ("in che cartella si trova", {"n": 1, "where": True}),
    ("mostramelo nella cartella", {"n": 1, "where": True}),
    # they name something else: a new request, not the file of the list
    ("apri la cartella documenti", None),
    ("dov'è il file curriculum", None),
    ("apri l'ultimo file scaricato", None),
    ("dove va a finire l'allegato?", None),
    ("trova la seconda bolletta", None),
])
def test_what_follows_a_list(said, expected):
    intent = router.route_followup(said, 5)
    if expected is None:
        assert intent is None, said
    else:
        assert intent is not None and intent.name == "open_shown", said
        for k, v in expected.items():
            assert intent.args.get(k) == v, (said, intent.args)


def test_the_internet_not_answering_is_said_in_plain_words():
    import socket
    import ssl
    import urllib.error

    from mingo.tools.browser import network_problem

    assert "certificato" in network_problem(urllib.error.URLError(ssl.SSLCertVerificationError("x")))
    assert "non risponde" in network_problem(urllib.error.URLError(socket.timeout("x")))
    assert "non lascia leggere" in network_problem(urllib.error.HTTPError("u", 403, "no", {}, None))
    assert "Wi-Fi" in network_problem(urllib.error.URLError(socket.gaierror("x")))
    assert network_problem(ValueError("x")) is None


def test_good_news_even_when_short():
    from mingo.core.assistant import Assistant

    out = Assistant().handle("mio nipote si è laureato!")
    assert out["text"].startswith("Che bella notizia!")


def test_dictation_from_the_chat_when_it_is_not_on():
    from mingo.core.assistant import Assistant

    out = Assistant().handle("fine dettatura")
    assert "non è attiva" in out["text"]


@pytest.mark.parametrize("said, problem", [
    ("lo schermo è tutto blu", "blue_screen"), ("il computer non si spegne", "wont_shutdown"),
    ("chrome non si apre", "app_wont_open"), ("google chrome non va", "frozen_app"),
    ("ho cancellato un file per sbaglio", "deleted_by_mistake"), ("non riesco a entrare nella mail", "mail_login"),
    ("mi è arrivata una mail strana dalle poste", "strange_mail"), ("ho cliccato su un link strano", "clicked_link"),
    ("mi hanno rubato la password", "stolen_password"), ("il computer fa un rumore strano", "strange_noise"),
    ("mi chiede di attivare windows", "windows_activation"), ("il pc si scalda troppo", "overheat"),
    ("il wifi va piano", "internet"), ("internet va a singhiozzo", "internet"),
])
def test_problems_told_as_they_happened(said, problem):
    intent = router.route(said)
    assert intent is not None and intent.name == "fix_pc" and intent.args["problem"] == problem, (said, intent)


@pytest.mark.parametrize("said, name", [
    ("come si fa per attivare non disturbare su windows?", "howto"),  # not the activation of Windows
    ("come si spegne il computer? no non spegnerlo adesso, voglio solo sapere", "howto"),
    ("come faccio a fare una videochiamata", "howto"), ("come mi collego a zoom", "howto"),
    ("che temperatura c'è fuori", "weather"), ("sei bravo", "thanks"), ("il pc va piano", "performance"),
    ("che novità ci sono?", "what_i_did"), ("cosa hai fatto oggi?", "what_i_did"),
])
def test_more_ways_of_asking(said, name):
    intent = router.route(said)
    assert intent is not None and intent.name == name, (said, intent)


def test_vat_in_euros():
    from mingo.packages.everyday import everyday

    assert everyday.calculate("quanto fa 15 euro più iva") == "15,00 € più IVA al 22% fa 18,30 € (di cui IVA 3,30 €)."
    assert everyday.calculate("quanto fa 122 euro senza iva").startswith("Senza IVA (22%) 122,00 € diventa 100,00 €")
    assert "55,00 €" in everyday.calculate("calcola l'iva al 10% su 50")
    assert router.route("quanto fa 122 euro senza iva").name == "calc"  # «senza» is not a broken keyboard


def test_what_mingo_did_lists_its_actions_with_undo(isolated_home):
    from mingo.core.assistant import Assistant

    a = Assistant()
    assert "non ho fatto niente" in a.handle("cosa hai fatto oggi?")["text"]
    src = isolated_home / "Downloads" / "bolletta.pdf"
    src.write_bytes(b"x")
    batch = a.log.begin("organize", "Ho messo in ordine «Download»: 1 file sistemato")
    batch.move(src, isolated_home / "Downloads" / "Bollette")
    batch.commit()
    out = a.handle("che novità ci sono?")
    item = out["blocks"][0]["items"][0]
    assert item["title"] == "Ho messo in ordine «Download»: 1 file sistemato"
    assert item["buttons"][0]["action"] == "undo"

import pytest

from mingo.tools import italian
from mingo.tools.italian import common_mistakes, tidy, typos


@pytest.mark.parametrize("wrong,right", [
    ("Qual'è il tuo libro?", "Qual è il tuo libro?"),
    ("Ho comprato un'altro quaderno.", "Ho comprato un altro quaderno."),
    ("Io o fatto i compiti.", "Io ho fatto i compiti."),
    ("Loro anno detto di sì.", "Loro hanno detto di sì."),
    ("Il professore a spiegato tutto.", "Il professore ha spiegato tutto."),
    ("Napoleone a vinto ad Austerlitz.", "Napoleone ha vinto ad Austerlitz."),
    ("Non cè nessuno, perchè è tardi.", "Non c'è nessuno, perché è tardi."),
    ("Bevo un pò di tè.", "Bevo un po' di tè."),
    ("Sono daccordo, la cosa piu bella.", "Sono d'accordo, la cosa più bella."),
    ("Ci vediamo venerdi.", "Ci vediamo venerdì."),
])
def test_classic_mistakes(wrong, right):
    assert common_mistakes(wrong) == right


@pytest.mark.parametrize("right", [
    "Vado a Roma a fare la spesa.", "Il libro a destra è suo.", "Io o te, decidi tu.", "La Terra gira intorno al Sole.",
    "Ci sono tante cose da fare, però non ho tempo.", "Hanno detto che arriva un po' più tardi.", "Il quaderno è qui.",
])
def test_right_sentences_stay_as_they_are(right):
    assert tidy(right) == right


def test_curly_apostrophes_as_word_writes_them():  # seen on the real PC: «un’altro», «qual’è» stayed in Word
    assert tidy("Un’altro esempio: qual’è la differenza? Ce n’è un pò.") == \
        "Un altro esempio: qual è la differenza? Ce n’è un po’."
    assert tidy("per la fase oscura ce bisogno dell’ATP") == "per la fase oscura c’è bisogno dell’ATP"
    assert tidy("Hanno detto che arriva un po’ più tardi.") == "Hanno detto che arriva un po’ più tardi."


def test_typos_only_when_a_letter_was_forgotten():
    # "sopratutto" is in LibreOffice's dictionary: the rules fix it, the dictionary the rest
    assert typos("Sopratutto la guera, il propio dovere.") == "Sopratutto la guerra, il proprio dovere."
    assert tidy("Sopratutto la guera.") == "Soprattutto la guerra."
    assert tidy("il propio dovere.") == "Il proprio dovere."
    assert typos("La tesina di Robespierre e di Giulio Cesare.") == "La tesina di Robespierre e di Giulio Cesare."


@pytest.mark.parametrize("wrong,right", [
    ("mi piace molto leeggere libri.", "Mi piace molto leggere libri."),  # a letter typed twice, small first letter
    ("Il proprio dvoere è importante.", "Il proprio dovere è importante."),  # two letters swapped
    ("La citta' e' bella e il papa' dorme.", "La città è bella e il papà dorme."),  # accents as apostrophes
    ("Lui puo venire giu domani perche' piove.", "Lui può venire giù domani perché piove."),
    ("La guerra e stata lunga.", "La guerra è stata lunga."),
])
def test_more_mistakes_without_the_ai(wrong, right):
    assert tidy(wrong) == right


@pytest.mark.parametrize("right", ["Vado da' Mario.", "Il pane e burro.", "iPhone è un telefono.", "Ho visto un po' di gente.",
                                   "La tesina di Robespierre."])
def test_still_left_alone(right):
    assert tidy(right) == right



@pytest.mark.parametrize("right", [
    # right sentences the first version spoiled (found in the 10 000-sentence test)
    "Sono andate direttamente a letto.", "Il dottore mi ha ordinato di restare a letto.", "Lei è la donna che sposerò.",
    "Io non li impressiono.", "Tom issò la bandiera.", "David ha così tanti amici.", "Le x barrate rappresentano dei suoni.",
    "Al campo estivo lei era l'istruttrice della mia squadra.", "Stava piovendo così tanto che dovemmo rinviare.",
    "Non avete il passaporto ungherese.", "Portami la pistola grande.", "Si dice che loro si sposeranno.",
    "È veramente un antidoto per la mia malinconia.", "Meglio vivere senza debiti, ma a credito.",
    "Ho mangiato e bevuto troppo.", "Ce la faccio da solo.", "Ce ne sono tanti.",
])
def test_right_sentences_found_in_the_big_test_stay(right):
    assert tidy(right) == right


@pytest.mark.parametrize("wrong,right", [
    ("Tom e andato allo zoo.", "Tom è andato allo zoo."), ("In vita lui si e rivelato una cara persona.", "In vita lui si è rivelato una cara persona."),
    ("ce qualcosa di insolito?", "C'è qualcosa di insolito?"), ("Non ce alcun modo di fermarlo.", "Non c'è alcun modo di fermarlo."),
    ("Non c'e molto vino.", "Non c'è molto vino."), ("è la loro casa?", "È la loro casa?"), ("Le ragazze sono anddate.", "Le ragazze sono andate."),
    ("Meglio vivere modstamente.", "Meglio vivere modestamente."),
])
def test_mistakes_found_in_the_big_test(wrong, right):
    assert tidy(wrong) == right


def test_words_that_sound_the_same_learnt_from_sentences():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parents[1] / "packaging"))
    import italian_corpus

    seen = (["Lui è stato qui.", "Il pane e il burro.", "Lei ha mangiato.", "Io e te.", "Gli ostaggi sono liberi."] * 30
            + ["Io ho un amico che è vegetariano."] * 3)
    table = italian_corpus.build_table(*italian_corpus.count_contexts(seen), 2, 0.9, 20, 0.98)
    model = italian.SoundAlike(table)
    assert model.fix("Lui e stato qui.") == "Lui è stato qui."
    assert model.fix("Lei a mangiato.") == "Lei ha mangiato."
    assert model.fix("Ho un amico che e vegetariano.") == "Ho un amico che è vegetariano."
    assert model.fix("Li ostaggi sono liberi.") == "Gli ostaggi sono liberi."
    assert model.fix("Il pane e il burro. Io e te.") == "Il pane e il burro. Io e te."
    assert italian_corpus.score(table, ["Lui è stato qui.", "Il pane e il burro."]) == (1, 1, 0, 1)


@pytest.mark.parametrize("wrong,right", [  # LibreOffice's dictionary: every verb form, and only sure fixes
    ("Dovemmo partire presto.", "Dovemmo partire presto."),
    ("Lo sposerò a maggio.", "Lo sposerò a maggio."),
    ("Il mio gatto è gande.", "Il mio gatto è grande."),
    ("Le giiraffe sono alte.", "Le giraffe sono alte."),
    ("Non laciare che ti spaventi.", "Non lasciare che ti spaventi."),
    ("Non ti ho mai vista piagere.", "Non ti ho mai vista piagere."),  # piacere or piangere: the AI decides
    ("David ha parlato.", "David ha parlato."),
])
def test_the_dictionary_knows_the_words(wrong, right):
    assert tidy(wrong) == right


@pytest.mark.parametrize("right", ["Questa carne è halal.", "Il miso è buono.", "Millie ha un gatto.",
                                   "La centrale di Fukushima Dai-ichi."])
def test_foreign_words_and_names_are_not_typos(right):  # found in the 10 000 sentences
    assert tidy(right) == right


@pytest.mark.parametrize("right", ["Ne parla socrate qui.", "Lo disse giovanni ieri.", "Studia platone."])
def test_names_written_small_are_not_typos(right):  # found in the outline test: "socrate" became "scorate"
    assert tidy(right) == right[:1].upper() + right[1:]


def test_the_classic_spelling_slips_are_fixed_without_the_ai():
    """m before p and b, k for ch/c, a double letter typed once: the words that are not Italian only."""
    from mingo.packages.documents import review

    text = ("Oggi ho fatto la spesa e ho conprato il pane, il latte e qualke mela.\n"
            "Domani devo andare dal dotore alle nove e poi tornare a casa per studdiare.")
    assert review.sure_fix(text)[0] == (
        "Oggi ho fatto la spesa e ho comprato il pane, il latte e qualche mela.\n"
        "Domani devo andare dal dottore alle nove e poi tornare a casa per studiare.")
    for wrong, right in [("inpossibile", "impossibile"), ("kasa", "casa"), ("aqua", "acqua"), ("abiamo", "abbiamo"),
                         ("machina", "macchina")]:
        assert italian.spelling_fix(wrong) == right
    for word in ("spesa", "sono", "latte", "tavolo", "miso"):
        assert italian.spelling_fix(word) is None  # Italian words stay as they are
    assert italian.spelling_fix("dark") is None and italian.spelling_fix("pulisic") is None  # never a letter cut


def test_a_letter_too_many_in_a_long_word_and_a_common_word_with_its_capital():
    """«fortosintesi», «prievilegi», «evaporazionde»: one Italian word a letter away. «la Rivoluione francese»:
    not a name. A real name in the middle of a sentence stays as written."""
    assert typos("La fase oscura della fortosintesi produce glucosio.") == "La fase oscura della fotosintesi produce glucosio."
    assert typos("I prievilegi di nobiltà e clero.") == "I privilegi di nobiltà e clero."
    assert typos("Le fasi: evaporazionde e condensazione.") == "Le fasi: evaporazione e condensazione."
    assert typos("La Rivoluione francese inizia nel 1789.") == "La Rivoluzione francese inizia nel 1789."
    assert typos("Il Terrore di Robespiere dura un anno.") == "Il Terrore di Robespierre dura un anno."  # LibreOffice knows it
    assert typos("Ne parlavo con Gianni e con Kowalczyk.") == "Ne parlavo con Gianni e con Kowalczyk."  # a name stays


def test_gl_written_l_and_the_double_on_the_wrong_letter():
    assert typos("La presa della Bastilia.") == "La presa della Bastiglia."
    assert typos("La fase luminosa produce ATP e osiggeno.") == "La fase luminosa produce ATP e ossigeno."
    assert italian.spelling_fix("miso") is None and italian.spelling_fix("spesa") is None

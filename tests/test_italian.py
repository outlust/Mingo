import pytest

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


def test_typos_only_when_a_letter_was_forgotten():
    assert typos("Sopratutto la guera, il propio dovere.") == "Soprattutto la guerra, il propio dovere."  # by the rules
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

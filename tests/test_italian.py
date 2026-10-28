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
    assert typos("Sopratutto la guera, il propio dovere.") == "Soprattutto la guerra, il proprio dovere."
    assert typos("La tesina di Robespierre e di Giulio Cesare.") == "La tesina di Robespierre e di Giulio Cesare."

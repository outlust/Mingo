"""What two people agree on, found in what is heard around the PC: the day in one phrase and the hour in another, the last
word that wins, and silence on everything that is nobody's plan here. No microphone and no AI: phrases written down."""
from datetime import datetime

import pytest

from mingo.engines.engine import EngineUnavailable
from mingo.packages.everyday import overheard

NOW = datetime(2026, 10, 14, 16, 0)  # a Wednesday afternoon


@pytest.mark.parametrize("phrases,start,title", [
    # in one phrase, in pieces, with nobody saying who speaks
    (["Sì, domani alle cinque ci vediamo."], "2026-10-15T17:00", "Incontro"),
    (["Ci vediamo domani?", "Sì dai.", "A che ora?", "Alle cinque.", "Perfetto."], "2026-10-15T17:00", "Incontro"),
    (["Ci vediamo domani alle cinque? Sì dai perfetto a domani."], "2026-10-15T17:00", "Incontro"),
    (["allora domani alle cinque ci vediamo al bar", "ok va bene"], "2026-10-15T17:00", "Incontro al bar"),
    (["Che fai stasera?", "Niente, perché?", "Ci mangiamo una pizza?", "Volentieri! Alle otto?", "Alle otto."], "2026-10-14T20:00", "Pizza"),
    (["Domenica veniamo a pranzo da voi, va bene?", "Benissimo, mezzogiorno e mezzo?", "Sì, a domenica."], "2026-10-18T12:30", "Pranzo"),
    (["Lo studio, buongiorno.", "Vorrei prenotare una visita.", "Posso darle giovedì ventidue alle dieci e quaranta.",
      "Va bene, grazie."], "2026-10-22T10:40", "Visita"),
    # one's own, said aloud
    (["Giovedì alle dieci ho il dentista."], "2026-10-15T10:00", "Dentista"),
    (["Viene l'idraulico lunedì alle otto e mezza."], "2026-10-19T08:30", "Idraulico"),
    (["L'assemblea di condominio è convocata per martedì alle venti e trenta."], "2026-10-20T20:30", "Assemblea di condominio"),
    # somebody else's, taken up
    (["Nonna domani alle nove ha la visita.", "La accompagno io."], "2026-10-15T09:00", "Visita"),
    (["Atterro sabato alle ventidue e dieci.", "Ti vengo a prendere io."], "2026-10-17T22:10", "Incontro"),
    # told by who comes, or by who was called
    (["Ha chiamato il tecnico, mi ha detto domani alle dieci.", "Ci sono io in casa."], "2026-10-15T10:00", "Tecnico"),
    (["Ho chiamato l'idraulico.", "E quando viene?", "Giovedì mattina alle nove e mezza."], "2026-10-15T09:30", "Idraulico"),
    (["Hai sentito l'elettricista?", "Sì, passa venerdì alle tre."], "2026-10-16T15:00", "Elettricista"),
    (["Mi hanno detto che la visita è lunedì alle otto e venti."], "2026-10-19T08:20", "Visita"),
    # the last word wins
    (["Ci vediamo domani alle cinque.", "Anzi, facciamo alle sei.", "Ok."], "2026-10-15T18:00", "Incontro"),
    (["Ci vediamo giovedì alle tre.", "Giovedì non riesco, venerdì?", "Venerdì va bene, stessa ora."], "2026-10-16T15:00", "Incontro"),
    (["Cena domani alle otto?", "No, meglio venerdì.", "Va bene, venerdì."], "2026-10-16T20:00", "Cena"),
    (["La cena di stasera salta, la facciamo domani alle otto.", "Va bene."], "2026-10-15T20:00", "Cena"),
    # the part of the day, with its hour or in another phrase
    (["Domani mattina alle sette ho il treno.", "Ti porto io."], "2026-10-15T07:00", "Treno"),
    (["Ci vediamo domani mattina?", "Domani mattina no, facciamo alle sette.", "Va bene."], "2026-10-15T19:00", "Incontro"),
    (["Ci vediamo questa sera alle otto?", "Sì."], "2026-10-14T20:00", "Incontro"),
    (["Sabato notte alle due ho il volo."], "2026-10-18T02:00", "Volo"),
    # as the recogniser writes it
    (["Ehm, allora, domani, cioè, domani pomeriggio ci vediamo tipo alle quattro?", "Sì sì, ok."], "2026-10-15T16:00", "Incontro"),
    (["Ci vediamo domani alle nove è mezza?", "Si, va bene."], "2026-10-15T09:30", "Incontro"),
    (["Domani alle 15 o il dentista."], "2026-10-15T15:00", "Dentista"),
    (["civediamo domani allecinque", "ok"], "2026-10-15T17:00", "Incontro"),
    # as it is said around Italy
    (["Oh, domani se vedemo?", "Daje, a che ora?", "Alle nove e mezza ar solito posto."], "2026-10-15T09:30", "Incontro"),
    (["Sabato si va a cena?", "Si va si va, alle otto dal Bianchi."], "2026-10-17T20:00", "Cena"),
    # the hour with no day: the next one there is
    (["Ci vediamo alle 18 al bar."], "2026-10-14T18:00", "Incontro al bar"),
    (["Ci vediamo alle 15 al bar."], "2026-10-15T15:00", "Incontro al bar"),
    (["Alle otto da me.", "Ok."], "2026-10-14T20:00", "Incontro"),
    (["Allora facciamo le 20.10 da me."], "2026-10-14T20:10", "Incontro"),
    (["Passo a prenderti alle sei.", "Va bene."], "2026-10-14T18:00", "Incontro"),
    (["Ceniamo insieme?", "Sì dai.", "Alle otto e mezza?", "Perfetto."], "2026-10-14T20:30", "Cena"),
    # who comes stays in the name, who one speaks to does not, and an article alone is no name
    (["Sabato sera alle nove pizza con i ragazzi.", "Ok."], "2026-10-17T21:00", "Pizza con i ragazzi"),
    (["Allora ragazzi, sabato alle otto cena da me.", "Va bene."], "2026-10-17T20:00", "Cena"),
    (["Domani alle otto cena con i.", "Con chi?"], "2026-10-15T20:00", "Cena"),
    # one's own thing and a meeting of the same day are two
    (["Domani alle undici ho il dentista.", "E la sera ci vediamo?", "Sì, alle otto al bar."], "2026-10-15T20:00", "Incontro"),
    (["Domani alle undici ho il dentista.", "E la sera ci vediamo?", "No, la sera non posso."], "2026-10-15T11:00", "Dentista"),
])
def test_an_agreement_is_found(phrases, start, title):
    event = overheard.appointment(phrases, NOW)
    assert event, phrases
    assert (event["start"].strftime("%Y-%m-%dT%H:%M"), event["title"]) == (start, title)
    assert set(event) == {"title", "start", "end", "all_day", "remind", "heard"} and event["end"] > event["start"]


SETTLED = ["Allora ci vediamo sabato alle nove di mattina?", "Perfetto.", "Hai comprato il pane?", "Sì, l'ho preso dal fornaio."]


@pytest.mark.parametrize("phrases,start,title", [
    # booked on the phone: what it is in one phrase, the hour among other numbers, which of the two meals
    (["Vorrei un tavolo per sabato sera.", "Per quante persone?", "Quattro, alle otto e mezza.", "Perfetto, a che nome?"], "2026-10-17T20:30", "Tavolo"),
    (["Buonasera, volevo prenotare per venerdì.", "Pranzo o cena?", "Cena, siamo in sei, alle nove.", "A posto, vi aspettiamo."], "2026-10-16T21:00", "Cena"),
    (["Mi serve un taglio, quando hai posto?", "Sabato alle tre e mezza.", "Ok, segnami."], "2026-10-17T15:30", None),
    # the part of the day beside the hour, or in the phrase before
    (["Giochiamo a carte sabato?", "Sì, dopo cena, alle nove."], "2026-10-17T21:00", "Carte"),
    (["Sabato sera teniamo noi i bambini.", "Ok, ve li portiamo alle sette."], "2026-10-17T19:00", None),
    # put right a moment later
    (["Domani alle quattro dal notaio.", "Veramente è alle quattro e mezza.", "Ah sì, giusto."], "2026-10-15T16:30", "Notaio"),
    (["Sabato alle otto a cena da noi.", "Alle otto?", "Anzi no, alle nove, che Marco lavora.", "Perfetto."], "2026-10-17T21:00", "Cena"),
    (["Venerdì alle tre dal dentista.", "Alle tre hai la riunione!", "Hai ragione, allora lo sposto alle cinque."], "2026-10-16T17:00", "Dentista"),
    (["Ci vediamo giovedì alle tre.", "Scusa, ho sbagliato, volevo dire venerdì.", "Ok, venerdì alle tre."], "2026-10-16T15:00", "Incontro"),
    (["Passo a prenderti sabato alle dieci.", "Facciamo un po' prima, alle nove e mezza?", "Va bene."], "2026-10-17T09:30", "Incontro"),
    # asked and answered in pieces
    (["Il ragazzo della caldaia passa giovedì ventidue.", "A che ora, che devo esserci?", "Ha detto tra le due e le tre."], "2026-10-22T14:00", None),
    (["Devo passare dal commercialista entro venerdì.", "Vai domani alle dodici che c'è.", "Buona idea, vado domani alle dodici."], "2026-10-15T12:00", "Commercialista"),
    (["Ciao, mi fai la piega sabato?", "Sabato ho solo alle otto e mezza di mattina.", "Va benissimo."], "2026-10-17T08:30", "Piega"),
    (["Venerdì compio quarant'anni, vi aspetto alle otto.", "Non manchiamo!"], "2026-10-16T20:00", None),
    (["Ci vediamo sabato alle otto da Gigi?", "Sì dai."], "2026-10-17T20:00", "Da Gigi"),
    (["Vado lunedì alle otto da Rossi per i freni.", "Ok."], "2026-10-19T08:00", "Da Rossi"),
    # who is not there, or on holiday, is somebody else: they still meet
    (["Domani alle tre passo da te.", "Sì. Mio marito non c'è, quindi stiamo tranquille."], "2026-10-15T15:00", None),
    (["Cena sabato alle otto?", "Sì, Marta è in ferie ma io ci sono."], "2026-10-17T20:00", "Cena"),
    (["Ci vediamo venerdì alle sei, non c'è problema?", "Nessun problema."], "2026-10-16T18:00", "Incontro"),
    (["Ci vediamo alle sette e mezza davanti al cinema, domani.", "Ok."], "2026-10-15T19:30", None),
    (["Venerdì vengo alle dieci e un quarto direttamente in ufficio.", "Perfetto."], "2026-10-16T10:15", None),
    (["Ci vediamo lunedì alle dieci?", "Sì, alle tre e mezza, se per te è uguale."], "2026-10-19T15:30", "Incontro"),
    # another thing at another hour changes nothing
    (["Viene il tecnico martedì alle nove.", "Hai ragione, e alle undici arriva la spesa."], "2026-10-20T09:00", "Tecnico"),
    # the supper of a holiday is on its eve
    (["Il veglione di Capodanno lo facciamo da Paolo, alle nove.", "Che bello, ci siamo."], "2026-12-31T21:00", None),
])
def test_booked_put_right_or_said_in_two_pieces(phrases, start, title):
    event = overheard.appointment(phrases, NOW)
    assert event and event["start"].isoformat(timespec="minutes") == start
    assert title is None or event["title"] == title


@pytest.mark.parametrize("phrases,start,title", [
    # relief is a yes to who comes here
    (["L'idraulico, l'ho sentito, mi ha detto che può venire venerdì, venerdì alle nove.", "Menomale."], "2026-10-16T09:00", "Idraulico"),
    (["Possono consegnare il divano giovedì ventidue alle dieci.", "Oh, finalmente!"], "2026-10-22T10:00", "Consegna del divano"),
    # to it again; like the other time, which is not when
    (["Giovedì torniamo in palestra?", "Alle sette e mezza come l'altra volta?", "Sì."], "2026-10-15T19:30", "Palestra"),
    (["Lunedì torniamo dal dentista alle quattro.", "Ok."], "2026-10-19T16:00", "Dentista"),
    # somebody was to book it, and has
    (["Chiama la banca, volevano fissare un appuntamento.", "Già fatto, giovedì ventidue alle dieci e un quarto."], "2026-10-22T10:15", "Appuntamento"),
    (["Ti sei ricordato di prenotare dal gommista?", "Già prenotato, lunedì alle otto."], "2026-10-19T08:00", "Gommista"),
    # a plan, whatever its tense
    (["Ma non dovevamo vederci domani?", "Sì, alle due e mezza al solito bar."], "2026-10-15T14:30", "Incontro"),
    (["Scusa, ma non dovevi andare dal medico venerdì?", "Sì, alle dieci."], "2026-10-16T10:00", "Medico"),
    (["Per il compleanno di papà abbiamo pensato domenica a pranzo, all'una, da Berto.", "Che bello, ci siamo tutti."], "2026-10-18T13:00", "Compleanno di papà"),
    (["Pensavo di andare al museo domenica alle quattro, vieni?", "Volentieri."], "2026-10-18T16:00", "Museo"),
    # who picks somebody up has something to do
    (["Mio fratello torna mercoledì ventuno, atterra alle sei di sera a Malpensa.", "E lo vai a prendere?", "Sì, vado io."],
     "2026-10-21T18:00", "Andare a prendere mio fratello"),
    (["Domani i bambini escono alle dodici e mezza.", "Li vai a prendere tu?", "Sì."], "2026-10-15T12:30", "Andare a prendere i bambini"),
    (["Il treno di Marco arriva venerdì alle undici.", "Chi lo va a prendere?", "Vado io a prenderlo."], "2026-10-16T11:00", "Andare a prendere Marco"),
    # given by who receives; «let me know how it goes» puts nothing off
    (["Il maestro mi ha dato la lezione di prova giovedì ventidue alle diciotto e trenta.", "Fammi sapere com'è."], "2026-10-22T18:30", "Lezione di prova"),
    (["Il dottore mi ha fissato la risonanza venerdì alle otto.", "Poi fammi sapere come va."], "2026-10-16T08:00", "Risonanza"),
    # a question about what was just said is not about something else
    (["Giovedì sera teatro, ti ricordi?", "Giusto! Inizia alle nove?", "Alle nove meno dieci bisogna essere lì."], "2026-10-15T20:50", "Teatro"),
    (["Il dentista ha chiamato, dice che si è liberato un posto domani alle tre e mezza, che faccio?", "Prendilo!", "Ok, confermo."],
     "2026-10-15T15:30", "Dentista"),
    # about when, then exactly
    (["Tra due settimane c'è il matrimonio, sabato trentuno alle undici in chiesa.", "Ho già comprato il vestito."], "2026-10-31T11:00", "Matrimonio"),
])
def test_other_ways_of_saying_yes_or_of_telling_a_plan(phrases, start, title):
    event = overheard.appointment(phrases, NOW)
    assert event and (event["start"].isoformat(timespec="minutes"), event["title"]) == (start, title)


@pytest.mark.parametrize("phrases", [
    ["L'ufficio anagrafe è aperto?", "Domani dalle otto e trenta alle dodici e trenta.", "Meno male."],
    ["Il temporale arriva domani alle nove.", "Meno male, fa un caldo."],
    ["L'idraulico può venire venerdì alle nove.", "Meno male che ci sei tu, io non ci sono."],
    ["Torniamo dal mare domenica alle sei.", "Guidate piano."],
    ["Domenica torniamo a casa alle otto."],
    ["Hai chiamato la banca?", "Già fatto, ieri alle dieci."],
    ["Hai stirato?", "Già fatto, stamattina alle otto."],
    ["La visita?", "Già fatta, lunedì alle nove, tutto a posto."],
    ["Ma non dovevamo vederci ieri?", "Sì, scusa, me ne sono dimenticata."],
    ["Non dovevano venire alle tre?", "Eh sì, ma sono in ritardo."],
    ["Pensavamo sabato alle otto da noi.", "Sabato non riusciamo, mi dispiace."],
    ["Ho pensato a te domenica alle tre, durante la partita."],
    ["Mio fratello torna mercoledì alle sei di sera.", "E lo vai a prendere?", "No, prende il treno."],
    ["Domani la nonna torna alle cinque.", "Vai a prendere il giornale, per favore.", "Sì, vado."],
    ["Potrei andare dal nuovo dentista domani alle nove, non so.", "Fammi sapere come ti organizzi."],
    ["Ci vediamo sabato alle otto, fammi sapere com'è messa Laura."],
    ["Il dottore mi ha dato le gocce, alle otto e alle venti.", "Fammi sapere come va."],
    ["Ci vediamo domani alle cinque?", "Ti ricordi di Paolo?", "Sì."],
    ["Dal dentista si è liberato un posto domani alle tre, che faccio?", "Lascia perdere, è troppo presto."],
    ["Ci vediamo domani alle cinque?", "Prendila, la giacca, che fa freddo."],
    ["Luca e Sara si sposano sabato alle undici a Parma.", "Che bello."],
])
def test_the_same_words_that_make_no_plan(phrases):
    assert overheard.appointment(phrases, NOW) is None


@pytest.mark.parametrize("phrases", [
    ["Vorrei un tavolo per sabato sera alle nove.", "Mi dispiace, siamo al completo."],
    ["C'è il dottore domani alle dieci?", "No, domani non c'è."],
    ["Posso venire giovedì alle quattro?", "Giovedì il dottore è a un congresso.", "Va bene, richiamo la settimana prossima."],
    ["Mio fratello parte lunedì alle otto e arriva alle undici."],
    ["Cena sabato alle otto?", "Non c'è posto, siamo pieni."],
    ["Domani alle quattro dal dottore.", "Il dottore è malato, richiami lunedì."],
    ["Solo fino a domenica, dalle nove alle venti, sconti del cinquanta per cento.", "Vi aspettiamo in negozio!"],
])
def test_full_closed_or_away_is_no_agreement(phrases):
    assert overheard.appointment(phrases, NOW) is None


@pytest.mark.parametrize("more,start", [
    # what is said of something else does not move it
    (["Io la pastiglia la prendo alle otto."], "2026-10-17T09:00"),
    (["Domenica alle tre gioca la Roma."], "2026-10-17T09:00"),
    (["Quello anche venerdì, tanto si tiene."], "2026-10-17T09:00"),
    (["Il caffè alle cinque non mi fa dormire."], "2026-10-17T09:00"),
    (["Venerdì mattina passa la nettezza urbana."], "2026-10-17T09:00"),
    (["No, il latte no."], "2026-10-17T09:00"),
    (["Non posso mangiare glutine."], "2026-10-17T09:00"),
    # what names it again does
    (["Anzi, facciamo alle dieci."], "2026-10-17T10:00"),
    (["Ci vediamo alle nove e mezza, così dormo.", "Ok."], "2026-10-17T09:30"),
    (["Ti va bene se ci vediamo alle dieci?", "Sì."], "2026-10-17T10:00"),
    (["Possiamo spostare a domenica?", "Sì, stessa ora."], "2026-10-18T09:00"),
    (["Senti, sabato non posso più."], None),
    (["Per sabato lascia stare, sto male."], None),
    (["Ah, sabato lavoro, me n'ero dimenticato."], None),
    (["Scusa ma annulliamo, ho un impegno."], None),
])
def test_the_talk_that_goes_on_after_an_agreement(more, start):
    event = overheard.appointment(SETTLED + more, NOW)
    assert (event and event["start"].strftime("%Y-%m-%dT%H:%M")) == start


@pytest.mark.parametrize("before", [
    ["Arriva, questo è il dodici.", "Dopo di lei."],  # a bus
    ["Il trentuno dicembre, ultimo giorno."],
    ["Quindi il cinque novembre abbiamo un'altra rata.", "Non dirmelo."],
    ["Dice che lo installa stanotte alle tre.", "Allora lascialo acceso."],
    ["Eh, ci alzavamo alle cinque per andare nei campi.", "Davanti alla chiesa, alle sei, eravamo già tutti lì."],
    ["Dicono che la sera viene il marciume."],
    ["Nonna, ma la televisione l'avevate?"],
])
def test_the_talk_that_came_before(before):
    event = overheard.appointment(before + ["Mamma, giovedì torno tardi, ho allenamento alle sei e mezza.", "Va bene."], NOW)
    assert (f"{event['start']:%Y-%m-%dT%H:%M}", event["title"]) == ("2026-10-15T18:30", "Allenamento")


@pytest.mark.parametrize("phrases", [
    ["Ieri alle cinque ci siamo visti al bar."],
    ["Stamattina alle nove ero dal dentista."],
    ["Ogni lunedì alle sei ho palestra."],
    ["Il martedì alle sei ho yoga, lo sai.", "Ah già, è vero."],
    ["Domenica alle tre gioca il Napoli col Milan.", "Stavolta perdiamo."],
    ["La farmacia domani apre alle otto e mezza.", "Grazie."],
    ["Il treno per Milano parte domani alle sette e dieci."],
    ["Domani sera alle venti e trenta in diretta la finale di Champions.", "Non perdetevela."],
    ["E lui le dice: ci vediamo domani alle cinque alla stazione. E poi non si presenta!", "Che finale triste."],
    ["Mio fratello domani alle sei ha la partita.", "Bravissimo."],
    ["Potremmo vederci sabato alle tre, che dici?", "Non lo so, ti faccio sapere."],
    ["Ci vediamo domani alle cinque?"],  # nobody answers
    ["Ci vediamo domani alle cinque?", "No, non posso."],
    ["Ci vediamo domani alle cinque.", "Va bene.", "Ah no, domani non posso proprio."],
    ["Giovedì alle nove ho il dentista.", "Ma non l'avevi disdetto?", "Ah sì, è vero, l'ho disdetto."],
    ["Sono già le cinque!", "Domani partiamo prima."],
    ["A domani, buonanotte.", "Notte, dormi bene."],
    ["Domani alle cinque non c'è nessuno in ufficio."],
    ["Domani siamo in cinque a tavola.", "Allora compro più pane."],
    # an hour with no day and nobody who meets, or meets every day
    ["Che ore sono?", "Le quattro.", "Ci vediamo dopo."],
    ["A che ora torni?", "Alle sei.", "Compra il pane."],
    ["Ogni sera ci vediamo alle nove al bar."],
    ["Noi ci vediamo alle tredici e trenta, sempre su Rai Uno."],
    ["Vi aspettiamo in negozio dalle nove alle venti."],
    ["Alle otto comincia la partita, sbrighiamoci."],
    ["Mi passi il sale?", "Tieni.", "Sono le otto."],
    # the television, a recipe, the shop, where something happened
    ["Domani il presidente del consiglio sarà a Bruxelles, l'incontro con i leader europei è previsto alle quindici."],
    ["Quindi se la mangi domenica a pranzo la fai sabato sera.", "Esatto, sabato verso le nove, e poi in frigo."],
    ["I panini all'olio li sforniamo domani mattina verso le sette e mezza, oggi sono finiti."],
    ["Hanno rubato la bici a Matteo.", "Un'altra volta?", "Davanti alla stazione, giovedì, tra le otto e le otto e mezza."],
    ["E lui cosa ti ha detto?", "Mi ha detto: domani alle tre ti aspetto alla fontana."],
    ["E poi domenica alle sette di mattina mi chiama e mi dice che ha perso le chiavi."],
    ["Ti va una birra domani alle sette?", "Domani guarda proprio no."],
    ["Giulia ha detto che domani alle cinque va dal parrucchiere."],
    ["Scusi, che ore sono?", "Le cinque e dieci.", "Grazie, a domani."],
    ["Un giorno o l'altro dobbiamo fare quella cena, magari sabato alle otto.", "Eh, dici sempre così."],
    # a lesson, a speech: a day and an hour are in it, a plan is not
    ["quindi domani alle nove quando arriviamo a prendere la seconda equazione moltiplichiamo i termini della prima riga per il "
     "coefficiente trovato e sommiamo il risultato alla terza colonna della matrice"],
])
def test_nobody_agreed_on_anything(phrases):
    assert overheard.appointment(phrases, NOW) is None


@pytest.mark.parametrize("phrases", [None, [], [""], [None, 5, "domani"], ["|" * 300], ["?!…"], ["alle 99 domani"], ["il 31 febbraio alle 5 ci vediamo"],
                                     ["domani alle"] * 50, ["\x00\ud800 domani alle cinque"], ["🎉 domani 🎉"], ["domani alle cinque ci vediamo " * 2000]])
def test_any_text_may_come_in(phrases):
    overheard.appointment(phrases, NOW)  # nothing goes up


class Brain:
    """The AI: `sure`, the chance of «1»; with an error, it goes up."""

    def __init__(self, sure=0.9, error=None):
        self.sure, self.error, self.read = sure, error, []

    def next_token(self, system, user, start):
        if self.error:
            raise self.error
        self.read.append(user)
        return {"1": self.sure, "0": 1 - self.sure}


def test_the_ai_looks_at_what_the_rules_found():
    said = ["Ci vediamo domani alle cinque?", "Sì dai."]
    event = overheard.appointment(said, NOW)
    brain = Brain(0.9)
    assert overheard.agreed(brain, said, event) == event
    assert "Sì dai." in brain.read[0]
    assert overheard.agreed(Brain(0.1), said, event) is None
    with pytest.raises(EngineUnavailable):  # the caller then trusts the rules
        overheard.agreed(Brain(error=EngineUnavailable("no")), said, event)

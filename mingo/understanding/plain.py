"""The words of every day put into Mingo's words, before the rules read the request.

People who do not know the names of the parts of the PC describe them: «la freccina» (the mouse pointer), «la
tavoletta sotto la tastiera» (the touchpad), «la televisione del computer» (the screen), «la riga in basso con le
icone» (the taskbar), «il programma per scrivere» (Word), «la spazzatura» (the bin), «è diventato una lumaca» (it is
slow). Each line below says one of them as the rules already understand it.

Only for understanding: router.route reads the request translated, but what is kept (a file's name to look for, a
fact, a text) is taken from the words as they were said (router.KEEP_AS_SAID_PLAIN).
"""
import re

# (what people say, what the rules understand). In order: the longer, more specific ones first.
_PLAIN = [
    # «apri il coso delle foto», «avvia quella cosa per scrivere»: the program for that
    (r"^(\W*(?:apri|aprimi|avvia|avviami|lancia|fammi\s+partire)\s+)(?:il|quel|quello|la|quella|l'?)\s*(?:coso|cosa|cosino|affare|"
     r"aggeggio|robo)\s+(?=(?:per|dei|delle|della|del|dello|di)\b)", r"\1il programma "),
    # the mouse and the touchpad
    (r"\b(?:la\s+)?(?:freccetta|freccina|freccia)\s+(?:del|sul)\s+(?:computer|pc|portatile)\b", "la freccina"),
    (r"\bnon\s+si\s+sposta(?:no)?\b", "non si muove"),
    (r"\bcassettin[ea]\b", "casse"),
    (r"\b(casse|cuffie|cuffiette|altoparlanti)\s+non\s+suona(?:no)?\b", r"\1 non funzionano"),  # «il pc non suona»: already known
    (r"\b(?:la\s+)?(?:barra|riga|striscia)\s+(?:in\s+fondo\s+allo\s+schermo|in\s+fondo|di\s+sotto|giù\s+in\s+basso)\b",
     "la barra delle applicazioni"),
    (r"^(?:lo\s+)?schermo\s+non\s+si\s+vede\s+(?:più|piu|niente)\W*$", "il pc si accende ma lo schermo è nero"),
    (r"\b(?:la\s+)?(?:voce|musica|audio|suono)\s+(?:è|e)\s+troppo\s+bass[ao]\b.*", "alza il volume"),
    (r"\b(?:la\s+)?(?:voce|musica|audio|suono|il\s+volume)\s+(?:è|e)\s+troppo\s+(?:alt[oa]|fort[e])\b.*", "abbassa il volume"),
    (r"\bil\s+volume\s+(?:è|e)\s+troppo\s+bass[o]\b.*", "alza il volume"),
    (r"\b(?:togli|leva|spegni)\s+(?:la\s+)?voce\b", "togli l'audio"),
    (r"\b(?:la\s+)?calcolatrice\s+per\s+(?:fare\s+)?(?:i\s+)?conti\b", "la calcolatrice"),
    (r"\bdomattina\b", "domani mattina"),
    # said with a «not», and it is an order to do it
    (r"\bnon\s+(?:far|lasciar)(?:mi|ci)\s+(?:dimenticar|scordar)(?:e|mi|ci)\b|\bnon\s+(?:dimenticar|scordar)(?:e|ti)\s+di\s+ricordarmi\b", "ricordami"),
    (r"\bcom['’ ]?\s?(?:è|e)\s+il\s+tempo\b(?!\s+(?:libero|passato))", "che tempo fa"),
    (r"\bfa(?:mmi|i)\s+(?:un|il|questo)\s+(?:conto|calcolo)\W+(?=\d|\w+\s+(?:per|più|meno|diviso)\b)", "quanto fa "),
    (r"\b(?:il\s+coso|la\s+cosa|l'?\s?aggeggio|quello|quella\s+cosa)\s+(?:per|che\s+serve\s+per|con\s+cui\s+(?:si\s+)?)\s*"
     r"muove(?:re)?\s+la\s+(?:freccia|freccina|freccetta)\b", "il mouse"),
    (r"\b(?:il\s+)?topo(?:lino)?\s+(?:del|per\s+il)\s+(?:computer|pc|portatile)\b|\btopolino\b", "il mouse"),
    (r"\b(?:la\s+|il\s+)?(?:tavoletta|quadratino|quadrato|rettangolino|piastrina|tappetino)\s+(?:che\s+c'?\s?è\s+|che\s+ce\s+)?"
     r"(?:sotto\s+(?:alla\s+|la\s+)?tastiera|per\s+muovere\s+la\s+(?:freccia|freccina)|che\s+muove\s+la\s+(?:freccia|freccina)|"
     r"del\s+portatile)\b", "il touchpad"),
    (r"\b(?:la\s+)?freccia\s+(?:sullo|dello|nello|che\s+c'?\s?(?:è|e)\s+sullo)\s+schermo\b", "la freccina"),
    # «il computer non sente la mia voce», «in videochiamata non mi vede»
    (r"\b(?:il\s+)?(?:computer|pc|portatile)\s+non\s+(?:mi\s+)?sente\b(?:\s+(?:la\s+mia\s+voce|quando\s+parlo|cosa\s+dico))?",
     "il microfono non funziona"),
    (r"\bnon\s+mi\s+(?:vede|vedono|vedete)\b(?=.*\b(?:videochiamat\w*|chiamat\w*|zoom|teams|meet|skype|whatsapp)\b)|"
     r"\b(?:videochiamat\w*|chiamat\w*|zoom|teams|meet|skype)\b.*\bnon\s+mi\s+(?:vede|vedono|vedete)\b",
     "la webcam non funziona"),
    # the webcam, the screen
    (r"\btelecamerin[ae]\b|\bl'?\s?occhio\s+del\s+(?:computer|pc)\b|\bla\s+camera\s+del\s+(?:computer|pc|portatile)\b",
     "la webcam"),
    (r"\b(?:la\s+|il\s+)?(?:televisione|televisore|tivù|tivu|tv|vetro)\s+del\s+(?:computer|pc|portatile)\b", "lo schermo"),
    (r"^(?:lo\s+|il\s+)?(schermo|monitor)\s+non\s+si\s+accende(?:\s+più|\s+piu)?\W*$", r"il pc si accende ma lo \1 è nero"),
    (r"^(?:(?:ma|eh|ecco)\s+)?(?:si\s+vede\s+(?:poco|pochissimo)|(?:è|e)\s+tutto\s+(?:buio|scuro|nero\s+e\s+non\s+si\s+vede))\b",
     "lo schermo è troppo scuro"),
    (r"\bpiccolin[oaie]\b|\bmicroscopic[oaie]\b", "piccolissimo"),
    # the taskbar, the icons, the Start button, the windows
    (r"\b(?:la\s+)?(?:barra|riga|striscia)\s+(?:con|dove\s+c'?\s?(?:è|e))\s+l'?\s?(?:orologio|ora)\b", "la barra delle applicazioni"),
    (r"\b(?:la\s+)?(?:riga|striscia|barra|barretta|fascia|fila)\s+(?:in\s+basso|sotto|di\s+sotto|giù|giu)"
     r"(?:\s+(?:con|delle|dove\s+ci\s+sono)\s+(?:le\s+)?(?:icone|figurine|programmi))?\b", "la barra delle applicazioni"),
    (r"\b(?:le\s+)?(?:figurine|disegnini|iconcine|simbolini|immaginette|quadratini)\b(?!\s+(?:sul|del|dal|della|sulla|dalla)\s+"
     r"(?:desktop|scrivania))", "le icone del desktop"),
    (r"\b(?:figurine|disegnini|iconcine|simbolini|immaginette|quadratini)\b", "icone"),
    (r"\b(?:il\s+)?(?:pulsante|tasto|bottone)\s+(?:di\s+windows|con\s+la\s+(?:bandierina|finestrella|finestra))"
     r"(?:\s+in\s+basso(?:\s+a\s+sinistra)?)?|\bla\s+bandierina\s+in\s+basso\b", "il menu start"),
    (r"\bfinestrell(?:a|e)\b|\bfinestrin(?:a|e)\b", "finestra"),
    # internet and the router
    (r"\b(?:la\s+|il\s+|l'\s?)?(?:scatoletta|scatola|scatolina|aggeggio|apparecchio|apparecchietto|coso|cosino)\s+"
     r"(?:di|del|dell'?|della|per)\s*(?:internet|wifi|wi-fi|rete)\b", "il router"),
    (r"\b(?:non\s+)?prende\s+(?:più\s+|piu\s+)?(?:internet|la\s+rete|il\s+wifi)\b", "non va internet"),
    # the printer
    (r"\bnon\s+(?:mi\s+)?(?:tira|butta|fa)\s+(?:fuori|uscire)\s+(?:i\s+|il\s+|la\s+|nessun\s+)?(?:fogli?o?|carta|niente)\b|"
     r"\bnon\s+esce\s+(?:il\s+|nessun\s+)?foglio\b", "non stampa"),
    # the keyboard
    (r"\bchiocciolin\w*", "chiocciola"),
    # a program stuck, a slow PC, a full disk
    (r"\b(?:la\s+|il\s+)?(?:rotellina|cerchietto|cerchio|pallina|clessidra|ruota|girandola)(?!\s+del\s+mouse)\s+(?:che\s+)?"
     r"gira(?:\s+e\s+basta|\s+sempre|\s+all'?\s?infinito|\s+senza\s+fermarsi)?\b", "il programma è bloccato"),
    (r"\b(?:è|e)\s+diventat[oa]\s+una\s+(?:lumaca|tartaruga)|\b(?:è|e)\s+una\s+(?:lumaca|tartaruga)\b|\barranc\w*|"
     r"\bci\s+mette\s+(?:una\s+vita|un\s+secolo|un'?\s?eternit[aà]|tantissimo)\s+a\s+fare\s+tutto|"
     r"\bci\s+mette\s+(?:una\s+vita|un\s+secolo|un'?\s?eternit[aà])(?!\s+ad?\s+(?:accendersi|partire|avviarsi))",
     "è lento"),
    (r"\bva\s+(?:a\s+rilento|al\s+rallentatore|a\s+passo\s+d'?\s?uomo|pianissimo|lentissimo)\b|"
     r"\b(?:è|e)\s+(?:diventat[oa]\s+)?(?:pesant\w*|lentissim\w*|un\s+bradipo|una\s+moviola)\b|\bsi\s+trascina\b", "è lento"),
    (r"\bstrapien[oa]\b|\bstracolm[oa]\b|\bpien[oa]\s+zepp[oa]\b|\bpien[oa]\s+come\s+un\s+uovo\b", "pieno"),
    (r"\b(?:il\s+)?(?:computer|pc|portatile)\s+(?:è|e)\s+(?:tutto\s+)?pien[oa]\b", "il disco è pieno"),
    (r"\bfa(?:mmi|i)?\s+(?:un\s+po'?\s+(?:di\s+)?)?(?:posto|spazio)\b(?:\s+(?:sul|nel)\s+(?:computer|pc|disco))?", "libera spazio"),
    (r"\bnon\s+ho\s+(?:più|piu)\s+posto\b|\bnon\s+c'?\s?(?:è|e)\s+più\s+(?:posto|spazio)|\bnon\s+ce\s+più\s+(?:posto|spazio)|\bnon\s+c'?\s?(?:è|e)\s+piu\s+posto",
     "non ho più spazio"),
    (r"\b(?:la\s+)?memoria\s+(?:è|e)\s+(?:tutta\s+)?piena\b", "il disco è pieno"),
    (r"\bvuole\s+(?:sempre\s+)?aggiornar(?:si|e|lo)(?:\s+sempre)?\b", "l'aggiornamento non finisce mai"),
    # «non gira», «è impazzito», «fa i capricci»: it does not work
    (r"\b(?:non\s+gira|fa\s+i\s+capricci|fa\s+le\s+bizze|(?:è|e)\s+impazzit[oa]|non\s+d[aà]\s+segni\s+di\s+vita)\b",
     "non funziona"),
    (r"\b(mouse|computer|pc|portatile|tastiera|stampante|schermo|monitor|chiavetta|batteria|cuffie|casse|webcam)\s+"
     r"(?:è|e)\s+mort[oa]\b", r"\1 non funziona"),
    # the sound, the light of the screen
    (r"\b(alza|abbassa|aumenta|diminuisci)\s+(?:un\s+po'?\s+|un\s+pochino\s+)?(?:la\s+)?voce\b", r"\1 il volume"),
    (r"^\W*(?:più|piu)\s+forte\b", "alza il volume"),
    (r"\b(?:metti|fai|tieni|rendi)\s+(?:la\s+voce|il\s+volume|l'?\s?audio|il\s+suono|la\s+musica)\s+(?:un\s+po'?\s+)?"
     r"(?:più|piu)\s+(?:alt[oa]|fort[e]|su)\b", "alza il volume"),
    (r"\b(?:metti|fai|tieni|rendi)\s+(?:la\s+voce|il\s+volume|l'?\s?audio|il\s+suono|la\s+musica)\s+(?:un\s+po'?\s+)?"
     r"(?:più|piu)\s+(?:bass[oa]|piano|giù|giu)\b", "abbassa il volume"),
    (r"\bfa(?:llo|lla|i)\s+stare\s+zitt[oa](?:\s+il\s+(?:computer|pc))?|\bsilenzia(?:lo)?\b|\bmetti\s+(?:il\s+)?silenzio\b",
     "togli l'audio"),
    (r"\bschiarisci\w*|\bfai\s+(?:più|piu)\s+(?:luce|luminoso)", "alza la luminosità di"),
    (r"\bscurisci\w*", "abbassa la luminosità di"),
    (r"\b(?:una\s+|la\s+)?(?:foto|fotografia|fotina|istantanea)\s+(?:dello|allo|dell'|di\s+quello\s+che\s+c'?\s?(?:è|e)\s+sullo)\s*"
     r"schermo\b", "uno screenshot"),
    (r"\bfotografa\w*\s+(?:lo\s+schermo|quello\s+che\s+vedo|la\s+pagina|quello\s+che\s+c'?\s?(?:è|e)\s+sullo\s+schermo)",
     "fammi uno screenshot"),
    # the bin
    (r"\b(?:la\s+|il\s+|lo\s+|l'\s?)?(?:spazzatura|pattumiera|immondizia|secchio|secchiello|rusco|rumenta)\b", "il cestino"),
    (r"\b(?:butta|getta|cancella)\s+via\s+(?:le\s+cose|tutto|quello|la\s+roba)\s+(?:che\s+c'?\s?(?:è|e)\s+)?(?:nel|del|dal)\s+cestino\b",
     "svuota il cestino"),
    # programs said by what they do
    (r"\bprogrammino\b", "programma"),
    (r"\b(?:il\s+)?programma\s+(?:per|che\s+serve\s+per|con\s+cui)\s+scrivere(?:\s+le\s+lettere)?\b", "word"),
    (r"\b(?:il\s+)?programma\s+(?:per|che\s+serve\s+per)\s+(?:disegnare|colorare|dipingere|pitturare|(?:fare\s+)?i\s+disegni)\b", "paint"),
    (r"\b(cuffi\w+|auricolar\w+)\s+(?:senza\s+(?:il\s+)?fil[oi]|wireless)(?=\s+(?:non|si|fanno|danno|sono)\b)", r"\1 bluetooth"),
    (r"\bla\s+voce\s+(al|del)\s+(computer|pc|portatile)\b", r"il volume \1 \2"),
    (r"\b(?:il\s+)?programma\s+(?:per|dei|delle|che\s+fa\s+i)\s+(?:fare\s+)?(?:i\s+|le\s+)?(?:conti|tabelle|calcoli)\b", "excel"),
    (r"\b(?:il\s+)?programma\s+(?:per|della|di)\s+(?:la\s+)?posta\b", "la posta"),
    (r"\b(?:il\s+)?programma\s+(?:per|delle|di|dove\s+(?:si\s+vedono|vedo))\s+(?:vedere\s+|guardare\s+)?(?:le\s+)?(?:mie\s+)?"
     r"(?:foto|fotografie|immagini)\b", "foto"),
    (r"\b(?:il\s+)?programma\s+(?:per|di)\s+(?:internet|navigare|andare\s+su\s+internet)\b", "internet"),
    (r"^(?:fammi\s+vedere|mostrami|apri(?:mi)?)\s+(?:tutte\s+)?le\s+mie\s+(?:foto|fotografie)\W*$", "apri la cartella immagini"),
    # files and folders said in everyday words
    (r"\bdove\s+(?:sono|stanno|trovo|vanno|finiscono)\s+(?:(?:le\s+)?cose|i\s+file|la\s+roba)\s+(?:che\s+(?:ho\s+)?scarica\w*|scaricat\w*)\b",
     "dove vanno a finire i file scaricati"),
    (r"\b(?:le\s+)?cose\s+(?:che\s+(?:ho\s+)?scarica(?:to|te|ti|o)|scaricate)\b|\bla\s+roba\s+scaricata\b", "i download"),
    (r"\bmezzo\s+(chilo|litro|metro|etto)\b", r"0,5 \1"),
    # «le cuffie senza fili» are bluetooth (a «mouse senza fili» may have its own little USB key, «wireless» is the Wi-Fi)
    (r"\b(cuffie|cuffiette|auricolari|casse|cassa|cassetta)\s+senza\s+fili\b", r"\1 bluetooth"),
]
_PLAIN_RE = [(re.compile(a, re.I), b) for a, b in _PLAIN]


def translate(text: str) -> str:
    """«la freccina si è bloccata» stays (the rules know it); «la tavoletta sotto la tastiera non va» → «il touchpad
    non va»; «il computer è diventato una lumaca» → «il computer è lento»."""
    s = text
    for pattern, words in _PLAIN_RE:
        s = pattern.sub(words, s)
    return re.sub(r"\s{2,}", " ", s).strip()

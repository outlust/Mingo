"""Does Mingo understand what people ask? Requests said in many everyday ways, each with the action it must
start. Measures the instant rules (mingo/understanding/router.py) and, with a model, the AI that reads what the rules miss.

A wrong action is worse than none (Mingo then asks again or lets the AI decide): both are counted.

Usage: python packaging/intent_bench.py                                   rules only (instant)
       python packaging/intent_bench.py <llama-server> <model.gguf>        rules, then the AI on what they miss
"""
import collections
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")

# (what is said, the action, a word the main argument must contain or None)
CASES = [
    # looking for a file, said as people say it
    ("trovami la bolletta della luce", "find_file", "bolletta"),
    ("dov'è il contratto d'affitto", "where_is", "contratto"),
    ("mi serve il pdf della banca di marzo", "find_file", "banca"),
    ("non trovo più la foto del passaporto", "find_file", "passaporto"),
    ("cerca il file del preventivo", "find_file", "preventivo"),
    ("apri la tesina di storia", "find_file", "tesina"),
    ("dove ho messo il curriculum", "where_is", "curriculum"),
    ("che fine ha fatto la ricevuta dell'assicurazione", "find_file", "ricevuta"),
    ("ho scaricato ieri un pdf del comune, dov'è?", "find_file", "comune"),
    ("recuperami il documento della riunione", "find_file", "riunione"),
    ("fammi vedere le foto di natale", "find_file", "natale"),
    ("mi ritrovi quel file excel delle spese", "find_file", "spese"),
    ("dov'è finito il cedolino di gennaio", "where_is", "cedolino"),
    ("c'è da qualche parte la garanzia della lavatrice?", "find_file", "garanzia"),
    # tidying, space, speed
    ("metti in ordine i download", "organize", None),
    ("sistemami il desktop che è un casino", "organize", None),
    ("fai un po' di ordine nei documenti", "organize", None),
    ("riordina tutto", "organize", None),
    ("il disco è pieno", "space", None),
    ("ho finito lo spazio sul pc", "space", None),
    ("cosa occupa più spazio?", "space", None),
    ("libera un po' di memoria sul computer", "space", None),
    ("il computer va lentissimo", "performance", None),
    ("perché il pc è così lento?", "performance", None),
    ("la ventola fa un rumore pazzesco", "performance", None),
    ("cosa sta rallentando il computer", "performance", None),
    ("ci sono file doppi?", "duplicates", None),
    ("trova i doppioni nelle foto", "duplicates", None),
    ("chiudi chrome", "close_program", "chrome"),
    ("chiudi spotify che consuma troppo", "close_program", "spotify"),
    # safety
    ("questo sito è sicuro? www.poste-it-verifica.com", "check_url", None),
    ("controlla i file scaricati", "check_downloads", None),
    ("ho scaricato un programma, ha virus?", "check_downloads", None),
    ("il mio pc è protetto?", "pc_security", None),
    ("ho l'antivirus attivo?", "pc_security", None),
    ("controlla la sicurezza del computer", "pc_security", None),
    ("mi è arrivata una mail strana che chiede la password della banca", "chat", None),
    # memory
    ("ricordati che le bollette sono nella cartella documenti", "remember_place", "bollette"),
    ("ricorda che il dentista è martedì alle 10", "reminder", None),  # a time: a reminder
    ("segnati che la password del wifi è sul frigo", "remember_fact", "wifi"),
    ("cosa sai del commercialista?", "recall", "commercialista"),
    ("cosa ti avevo detto sul dentista", "recall", "dentista"),
    ("ti ricordi cosa ti ho detto della macchina?", "recall", "macchina"),
    # writing and documents
    ("correggi il documento che ho aperto", "doc_work", None),
    ("controlla gli errori nel file che sto scrivendo", "doc_work", None),
    ("schematizza i miei appunti", "doc_work", None),
    ("rendi più formale questo testo: ciao prof non vengo", "write", None),
    ("riassumi: oggi la riunione è stata lunga e abbiamo deciso di spostare la consegna", "write", None),
    ("correggi: o mangiato la pizza", "write", None),
    # internet
    ("cerca su internet gli orari della farmacia", "web_search", "farmacia"),
    ("cerca online come si fa il pane in casa", "web_search", "pane"),
    ("googla ricetta tiramisù", "web_search", "tiramisù"),
    ("che tempo fa domani a milano", "weather", None),
    ("serve l'ombrello oggi?", "weather", None),
    ("piove a roma?", "weather", None),
    # time and numbers
    ("che ore sono", "time", None),
    ("che giorno è oggi", "date", None),
    ("quanto manca a natale", "countdown", None),
    ("quanti giorni mancano al mio compleanno il 12 marzo", "countdown", None),
    ("ricordami tra 10 minuti di togliere la pasta", "reminder", None),
    ("svegliami alle 7", "reminder", None),
    ("quanto fa il 22% di 150", "calc", None),
    ("quanto fa 37 per 12", "calc", None),
    ("quanti centimetri sono 3 pollici", "convert", None),
    # study and lessons
    ("trascrivi la lezione", "live_start", None),
    ("registra la riunione e scrivi tutto", "live_start", None),
    ("ferma la trascrizione", "live_stop", None),
    ("fammi il riassunto della lezione", "live_summary", None),
    ("interrogami sulla lezione", "quiz_start", None),
    ("cosa vuol dire fotosintesi", "explain", "fotosintesi"),
    ("spiegami cos'è l'inflazione", "explain", "inflazione"),
    # small talk and help
    ("scrivimi Chanel", "type_here", "Chanel"),
    ("come si scrive Schwarzenegger?", "spell", "Schwarzenegger"),
    ("ciao mingo", "greeting", None),
    ("cosa sai fare?", "help", None),
    ("annulla", "undo_last", None),
    ("come stai?", "how_are_you", None),
    ("scrivimi una mail per chiedere un giorno di ferie", "chat", None),
    ("grazie mille", "thanks", None),
]

# Written after the rules were tuned on CASES, never used to tune them: the honest measure.
HELD_OUT = [
    ("devo ritrovare la multa che mi è arrivata", "find_file", "multa"),
    ("dove sta il file con le password", "where_is", "password"),
    ("cercami la dichiarazione dei redditi del 2023", "find_file", "dichiarazione"),
    ("mi apri il foglio delle presenze?", "find_file", "presenze"),
    ("riesci a trovare la scansione della carta d'identità?", "find_file", "carta"),
    ("non riesco a trovare il referto delle analisi", "find_file", "referto"),
    ("mettimi a posto la cartella scaricati", "organize", None),
    ("il desktop è pieno di roba, sistemalo", "organize", None),
    ("non ho più spazio", "space", None),
    ("il portatile è diventato lentissimo", "performance", None),
    ("perché si blocca sempre il pc", "performance", None),
    ("ho delle foto ripetute, puoi trovarle?", "duplicates", None),
    ("chiudi word", "close_program", "word"),
    ("è affidabile amaz0n-offerte.shop?", "check_url", None),
    ("ricordati che il codice del cancello è 4512", "remember_fact", "cancello"),
    ("le fatture le tengo nella cartella documenti, ricordatelo", "remember_place", "fatture"),
    ("cosa ricordi del cancello?", "recall", "cancello"),
    ("sistemami gli errori nel documento aperto", "doc_work", None),
    ("fammi uno schema degli appunti che ho aperto", "doc_work", None),
    ("rendi più semplice: la presente per comunicarle che la sua istanza è stata rigettata", "write", None),
    ("cerca su google il numero della guardia medica", "web_search", "guardia"),
    ("domani nevica a torino?", "weather", None),
    ("che giorno cade il 2 giugno", "date", None),
    ("tra un'ora ricordami di chiamare la mamma", "reminder", None),
    ("quanto fa 15 diviso 4", "calc", None),
    ("quanti chili sono 5 libbre", "convert", None),
    ("ascolta la riunione e prendi appunti", "live_start", None),
    ("basta registrare", "live_stop", None),
    ("che significa resilienza", "explain", "resilienza"),
    ("buongiorno mingo", "greeting", None),
    ("ti ringrazio", "thanks", None),
    ("cosa puoi fare per me?", "help", None),
]

# memory by meaning: what was remembered, and questions asked with other words (the right line, or none)
FACTS = ["il commercialista si chiama Rossi e riceve il martedì", "la password del wifi è scritta sul frigo",
         "il dentista è il dottor Bianchi in via Roma", "le chiavi di riserva sono dalla vicina Anna",
         "la caldaia va revisionata a ottobre", "il codice del cancello è 4512", "Luca è allergico alle noci",
         "il meccanico è Gino, in fondo a via Verdi", "la scadenza del bollo auto è a maggio",
         "il pediatra riceve senza appuntamento il giovedì"]
MEMORY_CASES = [("chi è il mio ragioniere?", 1), ("come entro in internet a casa?", 2), ("chi mi cura i denti?", 3),
                ("se perdo le chiavi?", 4), ("quando faccio il controllo del riscaldamento?", 5),
                ("come apro il portone?", 6), ("cosa non può mangiare Luca?", 7), ("chi mi ripara la macchina?", 8),
                ("quando pago la tassa dell'auto?", 9), ("che giorno c'è il dottore dei bambini?", 10),
                ("qual è il mio colore preferito?", None), ("dove ho parcheggiato?", None)]


def measure_memory(client) -> None:
    import json

    from mingo.core.assistant import Assistant

    numbered = "\n".join(f"{i}. {f}" for i, f in enumerate(FACTS, 1))
    right = wrong = 0
    for question, want in MEMORY_CASES:
        raw = client.chat(Assistant.RECALL_SYSTEM, f"Domanda: {question}\n\nCose da ricordare:\n{numbered}",
                          max_tokens=60, temperature=0, schema=Assistant.RECALL_SCHEMA)
        got = [n for n in json.loads(raw).get("righe", []) if isinstance(n, int)]
        ok = (got[:1] == [want]) if want else not got
        right += ok
        wrong += bool(got) and (want not in got)
        print(f"   {'✓' if ok else '✗'} {question!r}: {got} (should be {want})")
    print(f"===== MEMORIA PER SIGNIFICATO: {right}/{len(MEMORY_CASES)} right, {wrong} wrong memories shown")


def main() -> None:
    from mingo.understanding import router

    client = proc = None
    if len(sys.argv) > 2:
        from brain_bench import Client, start_server

        proc, port = start_server(sys.argv[1], sys.argv[2])
        client = Client(port, qwen="qwen3" in sys.argv[2].lower())
    try:
        for label, cases in (("frasi usate per tarare le regole", CASES), ("FRASI MAI VISTE", HELD_OUT)):
            measure(router, client, label, cases)
        if client is not None:
            measure_memory(client)
    finally:
        if proc:
            proc.terminate()


def measure(router, client, label: str, cases: list) -> None:
    by = collections.Counter()
    wrong, missed = [], []
    if True:
        for text, want, arg in cases:
            intent, how = router.route(text), "regole"
            if intent is None and client is not None:
                import json

                raw = client.chat(router.LLM_SYSTEM, router.clean(text), max_tokens=120, temperature=0, schema=router.LLM_SCHEMA)
                intent, how = router.intent_from_llm(json.loads(raw)), "IA"
            got = intent.name if intent else None
            args = " ".join(str(v) for v in (intent.args.values() if intent else []))
            ok = got == want and (arg is None or arg.lower() in args.lower())
            by["ok" if ok else ("none" if got is None else "wrong")] += 1
            by[f"ok_{how}"] += ok
            if got is None:
                missed.append((text, want))
            elif not ok:
                wrong.append((text, want, got, args, how))
    n = len(cases)
    print(f"\n===== CAPIRE, {label}: {n} requests ({'regole + IA' if client else 'solo regole'})")
    print(f"understood: {by['ok']}/{n} = {by['ok'] / n:.0%}  (rules {by['ok_regole']}, AI {by['ok_IA']})")
    print(f"WRONG action: {by['wrong']}   not understood: {by['none']}")
    for text, want, got, args, how in wrong:
        print(f"   ✗ [{how}] {text!r}: {got} ({args}) instead of {want}")
    for text, want in missed:
        print(f"   ? {text!r}: nothing (should be {want})")


if __name__ == "__main__":
    main()

"""Conversazione: saluti, «aiuto», «grazie», «come stai» e due chiacchiere libere con l'IA. Leggi README.md."""
from datetime import datetime

from mingo.core.answer import HELP_EXAMPLES, reply, say_date

NAME = "conversation"
TITLE = "Conversazione"
EXAMPLES = ["ciao", "cosa sai fare?", "grazie mille", "come stai?", "chi era Garibaldi?"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

CHAT_LIVE = (
    "Oggi è {today}, sono le {now}.{city} Se ti chiedono notizie recenti, prezzi, risultati sportivi o altre cose "
    "che cambiano e non le sai, dillo e suggerisci di scrivere «cerca su internet» seguito dalla domanda."
)
CHAT_SYSTEM = (
    "Sei Mingo, un amico esperto di computer che aiuta persone non tecniche su Windows. "
    "Rispondi in un italiano corretto, semplice e naturale, con frasi complete, in massimo 5 frasi, senza termini "
    "tecnici. "
    "Non inventare informazioni: se non sai una cosa dillo. Non dire mai di aver fatto azioni sul PC. /no_think"
)


def do_greeting(core) -> dict:
    return reply("Ciao! Sono qui. Dimmi cosa ti serve, a voce o scrivendo.",
                 {"type": "chips", "items": HELP_EXAMPLES[:6]})


def do_thanks(core) -> dict:
    return reply("Di niente! Se ti serve altro, sono qui.")


def do_how_are_you(core) -> dict:
    return reply("Tutto bene, grazie! Il tuo PC è tranquillo e io sono pronto. Cosa facciamo?",
                 {"type": "chips", "items": HELP_EXAMPLES[:4]})


def do_help(core) -> dict:
    return reply(
        "Ecco cosa so fare. Tutto resta sul tuo PC: niente abbonamenti, niente dati mandati in giro.",
        {"type": "list", "items": [{"title": t, "chip": t} for t in HELP_EXAMPLES]},
    )


def do_chat(core, text: str) -> dict:
    now = datetime.now()
    live = CHAT_LIVE.format(today=say_date(now.date(), now.date()) + f" {now.year}",
                            now=f"{now.hour}:{now.minute:02d}",
                            city=f" L'utente abita a {core.settings.city}." if core.settings.city else "")
    short = (" Ti ha chiesto a voce: rispondi in una o due frasi brevi, senza elenchi; se serve dire di più, "
             "dillo nella seconda frase in poche parole.") if core.voice_mode else ""
    answer = core.llm.chat(CHAT_SYSTEM.replace(" /no_think", " ") + live + short + " /no_think", text,
                           max_tokens=160 if core.voice_mode else 400, temperature=0.4)
    return reply(answer)

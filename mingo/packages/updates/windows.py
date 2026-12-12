"""Windows Update: fix_updates(core) says the steps and opens the Windows Update page."""
from mingo.core.answer import btn, reply, settings_btn


# it was the Assistant's _fix_updates, then in the pc package
def fix_updates(core) -> dict:
    return reply("Gli aggiornamenti bloccati di solito ripartono così: 1) riavvia il PC; 2) nella pagina che ti apro "
                 "premi «Verifica disponibilità aggiornamenti»; 3) lascia il PC acceso e collegato alla corrente. Se è "
                 "fermo da ore sulla stessa percentuale, spegnilo tenendo premuto il tasto e riaccendilo. Se non "
                 "basta, posso rimettere a nuovo Windows Update.",
                 {"type": "buttons", "buttons": [settings_btn("Windows Update", "update"),
                                                 btn("Rimetti a nuovo Windows Update", "update_reset")]})

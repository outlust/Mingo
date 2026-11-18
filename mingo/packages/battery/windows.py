"""The battery: fix_battery(core) says the steps and opens the Battery page of Windows."""
from mingo.core.answer import reply, settings_btn


# it was the Assistant's _fix_battery, then in the pc package
def fix_battery(core) -> dict:
    return reply("Per la batteria: controlla che il caricabatterie sia quello giusto e ben inserito (la spia si "
                 "accende?), poi attiva «Risparmio batteria» e abbassa la luminosità. Se resta ferma a una percentuale, "
                 "a volte è voluto: alcuni PC si fermano all'80% per proteggerla.",
                 {"type": "buttons", "buttons": [settings_btn("Batteria", "battery")]})

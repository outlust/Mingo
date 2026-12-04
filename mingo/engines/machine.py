"""Mingo adapts to the PC it runs on: which AI and voice models, how many cores, how long engines stay loaded.

The goal is the best answers the PC can give without ever slowing down what you are doing: engines run at
low priority (your programs come first), leave one core free, use half the cores on battery, and the smarter AI
is used where there is memory for it (and the light one whenever memory is short). Then the real speed is
measured while you use Mingo: if a model turns out too slow on this PC, it moves to the lighter one.
"""
from dataclasses import dataclass

import psutil

BIG_AI_MIN_RAM_GB = 11.5  # "12 GB" PCs: the smarter AI needs about 4.6 GB, Windows and your programs the rest
PROFILES = {
    "auto": "Automatico",
    "leggero": "Leggero",
    "medio": "Bilanciato",
    "forte": "Potente",
}
PROFILE_HINTS = {
    "leggero": "IA e voce leggere, memoria liberata subito: per PC con poca RAM o vecchi.",
    "medio": "IA leggera e voce precisa: veloce sui PC da lavoro con 8 GB.",
    "forte": "IA intelligente (capisce e scrive meglio l'italiano, corregge anche i concetti difficili) e voce "
             "precisa: per PC con almeno 12 GB.",
}


@dataclass
class Machine:
    cores: int
    ram_gb: float
    on_battery: bool = False

    @classmethod
    def now(cls) -> "Machine":
        battery = None
        try:
            battery = psutil.sensors_battery()
        except Exception:
            pass
        return cls(cores=psutil.cpu_count(logical=False) or 2,
                   ram_gb=psutil.virtual_memory().total / 1024**3,
                   on_battery=bool(battery and not battery.power_plugged))

    def tier(self) -> str:
        if self.ram_gb < 7.5 or self.cores < 4:  # "8 GB" PCs report about 7.8
            return "leggero"
        if self.ram_gb >= 15 and self.cores >= 6:
            return "forte"
        return "medio"

    def describe(self) -> str:
        return f"{self.cores} core, {round(self.ram_gb)} GB di RAM"


@dataclass
class Plan:
    tier: str
    brain: str  # key of config.LLM_MODELS
    voice: str  # key of config.VOICE_MODELS
    context: int
    idle_seconds: int


def plan(machine: Machine, profile: str = "auto") -> Plan:
    tier = machine.tier() if profile not in ("leggero", "medio", "forte") else profile
    return Plan(
        tier=tier,
        brain=("large" if profile == "forte" else "small") if profile in ("leggero", "medio", "forte")
        else ("large" if machine.ram_gb >= BIG_AI_MIN_RAM_GB and machine.cores >= 4 else "small"),
        voice={"leggero": "small", "medio": "medium", "forte": "turbo"}[tier],
        context=8192 if tier == "forte" else 4096,
        idle_seconds={"leggero": 120, "medio": 300, "forte": 600}[tier],
    )


def engine_threads(machine: Machine | None = None, cap: int = 8) -> int:
    """Cores for an engine, decided each time it starts: one core stays free for you, half on battery."""
    m = machine or Machine.now()
    threads = m.cores - 1 if m.cores >= 4 else m.cores
    if m.on_battery:
        threads //= 2
    return max(1, min(threads, cap))


def free_ram_gb() -> float:
    return psutil.virtual_memory().available / 1024**3

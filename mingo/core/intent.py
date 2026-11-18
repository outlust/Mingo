"""What the router understood: an intent name and its arguments.
In its own file so that packages can import it without importing router.py."""
from dataclasses import dataclass, field


@dataclass
class Intent:
    name: str
    args: dict = field(default_factory=dict)
    confidence: float = 1.0

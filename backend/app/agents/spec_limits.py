"""Per-role step ceilings. Kept beside the role specs so a loop can never run unbounded."""

from .spec import ROLE_SPECS


def max_steps_for(role: str) -> int:
    return ROLE_SPECS[role].max_steps

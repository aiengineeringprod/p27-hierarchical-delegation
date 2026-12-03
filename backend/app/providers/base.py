"""Provider-neutral planner interface. The runtime depends on this protocol, never on a vendor SDK."""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ProposalRequest:
    role: str
    subject: str
    goal: str
    depth: int
    budget_available: int
    observations: tuple[str, ...] = ()
    # Fixture mode only: the next scripted proposal for this subject, or None when the script is exhausted.
    scripted: dict[str, Any] | None = field(default=None, compare=False)


class Planner(Protocol):
    name: str

    async def propose(self, request: ProposalRequest) -> str:
        """Return the model's raw reply. It must be a JSON object; the runtime validates it before use."""
        ...


def dumps(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True)

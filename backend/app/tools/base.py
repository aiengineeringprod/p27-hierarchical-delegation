"""Tool contract. One file per tool; each tool declares its cost and whether it has side effects."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

# Context passed to a tool: the run's tenant, the idempotency namespace and a store handle.
ToolCall = Callable[[dict[str, Any], "ToolContext"], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolContext:
    tenant_id: str
    idempotency_scope: str | None  # "<client key>:<subject>" for side-effecting tools, else None
    store: Any


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    cost: int
    side_effect: bool
    run: ToolCall

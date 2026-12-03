"""Shared shape of an agent role. Each role lives in its own module and exports one SPEC."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RoleSpec:
    name: str
    depth_rule: str
    may_delegate_to: frozenset[str]
    tools: frozenset[str]
    summary: str
    instructions: str
    max_steps: int = 4

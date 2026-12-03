"""Per-run and per-node runtime state. Mutable on purpose: one run owns its context for its whole life."""

import time
from dataclasses import dataclass, field
from typing import Any

from .. import budget as budget_math


@dataclass(frozen=True)
class NodeOutcome:
    status: str  # "completed" | "failed"
    reason: str | None = None
    answer: str | None = None


@dataclass
class NodeState:
    id: str
    parent_id: str | None
    depth: int
    role: str
    subject: str
    goal: str
    budget_total: int
    ancestors: tuple[str, ...]  # subjects from the root down to and including this node
    spent: int = 0
    reserved: int = 0
    tool_calls: int = 0
    steps: int = 0
    observations: list[str] = field(default_factory=list)

    @property
    def available(self) -> int:
        return budget_math.available(self.budget_total, self.spent, self.reserved)


# Stop codes end the whole run, not just one node.
RUN_STOP_CODES = frozenset({"RUN_CANCELLED", "DEADLINE_EXCEEDED"})


@dataclass
class RunContext:
    run_id: str
    tenant_id: str
    idempotency_key: str | None
    max_depth: int
    max_fanout: int
    max_retries: int
    deadline_at: float  # monotonic seconds
    attempt_timeout: float
    backoff_base: float
    fault_injection: bool
    faults: list[dict[str, Any]]
    scripts: dict[str, list[dict[str, Any]]]
    planner: Any
    store: Any
    engine: Any = None
    cancel_requested: bool = False
    stop_code: str | None = None
    audit_seq: int = 0
    span_seq: int = 0
    hop_seq: int = 0
    tool_retries: int = 0
    _fault_uses: dict[tuple[str, str], int] = field(default_factory=dict)

    def checkpoint(self) -> str | None:
        """The run-level stop reason, if any. Checked before each model call and each tool attempt."""
        if self.stop_code is None and self.cancel_requested:
            self.stop_code = "RUN_CANCELLED"
        if self.stop_code is None and self.deadline_passed():
            self.stop_code = "DEADLINE_EXCEEDED"
        return self.stop_code

    def remaining_seconds(self) -> float:
        return max(0.0, self.deadline_at - time.monotonic())

    def deadline_passed(self) -> bool:
        return self.remaining_seconds() <= 0.005

    def next_script(self, subject: str) -> dict[str, Any] | None:
        queue = self.scripts.get(subject, [])
        return queue.pop(0) if queue else None

    def fault_for(self, subject: str, tool: str) -> dict[str, Any] | None:
        """The configured fault that applies to this attempt, honouring `times`. Only active in fixture mode."""
        if not self.fault_injection:
            return None
        for fault in self.faults:
            if fault.get("subject") != subject or fault.get("tool") != tool:
                continue
            key = (subject, tool + ":" + fault["kind"])
            used = self._fault_uses.get(key, 0)
            limit = fault.get("times")
            if limit is None or used < limit:
                self._fault_uses[key] = used + 1
                return fault
        return None

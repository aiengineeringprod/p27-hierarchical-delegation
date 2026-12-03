"""Deterministic delegation guards. Pure functions: no database, no model, no clock.

Every delegation hop (parent -> child) passes these checks in a fixed order. The first failing check
decides the denial code, which is written to the hop record and the audit trail.
"""

from enum import StrEnum

from .agents.spec import ROLE_SPECS


class Denial(StrEnum):
    ROLE_DELEGATION_DENIED = "ROLE_DELEGATION_DENIED"
    DEPTH_LIMIT_EXCEEDED = "DEPTH_LIMIT_EXCEEDED"
    FANOUT_LIMIT_EXCEEDED = "FANOUT_LIMIT_EXCEEDED"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    BUDGET_INHERITANCE_VIOLATION = "BUDGET_INHERITANCE_VIOLATION"


def check_hop(
    *,
    parent_role: str,
    child_role: str,
    parent_depth: int,
    max_depth: int,
    child_index: int,
    max_fanout: int,
    subject: str,
    ancestor_subjects: tuple[str, ...],
    requested_budget: int,
    parent_available: int,
) -> Denial | None:
    """Return the first violated rule for one proposed child, or None when the hop may proceed.

    `ancestor_subjects` is the path from the root down to and including the parent.
    `parent_available` is parent budget minus spend minus reserved budget at the moment of delegation.
    """
    if child_role not in ROLE_SPECS[parent_role].may_delegate_to:
        return Denial.ROLE_DELEGATION_DENIED
    if parent_depth + 1 > max_depth:
        return Denial.DEPTH_LIMIT_EXCEEDED
    if child_index >= max_fanout:
        return Denial.FANOUT_LIMIT_EXCEEDED
    if subject in ancestor_subjects:
        return Denial.CYCLE_DETECTED
    if requested_budget < 1 or requested_budget > parent_available:
        return Denial.BUDGET_INHERITANCE_VIOLATION
    return None


def inherited_budget(parent_available: int, requested_budget: int) -> int:
    """The budget a child actually receives. Only a request that passes check_hop is ever granted."""
    if requested_budget < 1 or requested_budget > parent_available:
        return 0
    return requested_budget

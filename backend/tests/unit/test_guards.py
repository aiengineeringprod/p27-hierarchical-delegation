"""Deterministic delegation guards: depth, fan-out, cycles, role edges and budget inheritance."""

import pytest

from app.guards import Denial, check_hop, inherited_budget

BASE = dict(
    parent_role="sub_manager",
    child_role="worker",
    parent_depth=1,
    max_depth=2,
    child_index=0,
    max_fanout=3,
    subject="leaf",
    ancestor_subjects=("root", "lead"),
    requested_budget=5,
    parent_available=10,
)


def hop(**overrides):
    return check_hop(**{**BASE, **overrides})


def test_a_valid_hop_is_accepted():
    assert hop() is None


# ---- depth limit (boundary: child depth == max_depth is allowed, max_depth + 1 is not) ----------


def test_child_at_max_depth_is_allowed():
    assert hop(parent_depth=1, max_depth=2) is None


def test_child_one_past_max_depth_is_denied():
    assert hop(parent_depth=2, max_depth=2) is Denial.DEPTH_LIMIT_EXCEEDED


def test_depth_one_tree_allows_only_direct_children_of_root():
    assert hop(parent_role="manager", child_role="worker", parent_depth=0, max_depth=1) is None
    assert hop(parent_role="worker", child_role="worker", parent_depth=1, max_depth=1) is Denial.ROLE_DELEGATION_DENIED


# ---- fan-out (boundary: index max_fanout - 1 is allowed, index max_fanout is not) --------------


def test_last_allowed_child_index_passes():
    assert hop(child_index=2, max_fanout=3) is None


def test_child_index_at_fanout_limit_is_denied():
    assert hop(child_index=3, max_fanout=3) is Denial.FANOUT_LIMIT_EXCEEDED


# ---- cycle detection ---------------------------------------------------------------------------


def test_delegating_back_to_an_ancestor_is_a_cycle():
    assert hop(subject="root") is Denial.CYCLE_DETECTED


def test_delegating_to_the_parent_itself_is_a_cycle():
    assert hop(subject="lead") is Denial.CYCLE_DETECTED


def test_a_new_subject_is_not_a_cycle():
    assert hop(subject="fresh-leaf") is None


# ---- role edges --------------------------------------------------------------------------------


def test_workers_cannot_delegate_at_all():
    assert hop(parent_role="worker", child_role="worker") is Denial.ROLE_DELEGATION_DENIED


def test_sub_managers_may_delegate_to_sub_managers_and_workers():
    assert hop(child_role="sub_manager", subject="new-lead", parent_depth=0) is None
    assert hop(child_role="worker", subject="new-worker") is None


def test_no_role_may_delegate_to_another_root_manager():
    # 'manager' is not in any delegation edge set, so a root can only be created by the run itself.
    for parent in ("manager", "sub_manager"):
        assert hop(parent_role=parent, child_role="manager", subject="new-root") is Denial.ROLE_DELEGATION_DENIED


# ---- budget inheritance (boundary: child == parent available passes, +1 is denied) -------------


def test_child_budget_equal_to_parent_available_passes():
    assert hop(requested_budget=10, parent_available=10) is None


def test_child_budget_above_parent_available_is_denied():
    assert hop(requested_budget=11, parent_available=10) is Denial.BUDGET_INHERITANCE_VIOLATION


@pytest.mark.parametrize("requested", [0, -1])
def test_non_positive_budget_is_denied(requested):
    assert hop(requested_budget=requested) is Denial.BUDGET_INHERITANCE_VIOLATION


def test_the_first_violated_rule_decides_the_denial():
    # Role is checked first, then depth, fan-out, cycle, and budget last.
    assert (
        hop(
            parent_role="worker",
            child_role="worker",
            parent_depth=9,
            child_index=9,
            subject="root",
            requested_budget=999,
            parent_available=1,
        )
        is Denial.ROLE_DELEGATION_DENIED
    )
    assert (
        hop(parent_depth=2, child_index=9, subject="root", requested_budget=999, parent_available=1)
        is Denial.DEPTH_LIMIT_EXCEEDED
    )
    assert hop(subject="root", requested_budget=999, parent_available=1) is Denial.CYCLE_DETECTED


def test_inherited_budget_is_zero_for_a_violation_and_exact_otherwise():
    assert inherited_budget(10, 10) == 10
    assert inherited_budget(10, 11) == 0
    assert inherited_budget(10, 0) == 0

"""API contract boundaries: budget ceilings, identity shape and strict fields."""

import pytest
from pydantic import ValidationError

from app.contracts import DelegationRequest, RunCreate, role_at_least


def base(**overrides):
    values = {
        "tenant_id": "learning-lab",
        "caller_id": "local-operator",
        "purpose": "Plan a leave answer",
        "goal": "Answer how annual leave accrues",
    }
    values.update(overrides)
    return values


def test_defaults_are_valid():
    assert RunCreate(**base()).budget.max_depth == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_depth", 0),
        ("max_depth", 5),
        ("max_fanout", 9),
        ("root_budget", 4),
        ("root_budget", 501),
        ("deadline_seconds", 61),
        ("max_retries", 4),
    ],
)
def test_budget_outside_the_ceilings_is_rejected(field, value):
    with pytest.raises(ValidationError):
        DelegationRequest(**{field: value})


@pytest.mark.parametrize(
    "field,value", [("max_depth", 1), ("max_depth", 4), ("max_fanout", 8), ("root_budget", 5), ("root_budget", 500)]
)
def test_budget_at_the_ceilings_is_accepted(field, value):
    assert getattr(DelegationRequest(**{field: value}), field) == value


def test_unknown_request_fields_are_rejected():
    with pytest.raises(ValidationError):
        RunCreate(**base(), role="manager")


def test_scenario_names_must_be_slugs():
    with pytest.raises(ValidationError):
        RunCreate(**base(scenario="../../etc/passwd"))


def test_role_ordering_is_reader_operator_steward():
    assert role_at_least("steward", "operator")
    assert role_at_least("operator", "operator")
    assert not role_at_least("reader", "operator")

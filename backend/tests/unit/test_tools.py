"""Tool contracts: least-privilege gating, arithmetic without eval, and read-only lookups."""

import pytest

from app.agents.spec import ROLE_SPECS
from app.errors import DependencyError
from app.tools.base import ToolContext
from app.tools.calculator import SPEC as CALCULATOR
from app.tools.policy_lookup import SPEC as POLICY
from app.tools.registry import TOOLS, tool_allowed, tool_catalogue

CTX = ToolContext(tenant_id="learning-lab", idempotency_scope=None, store=None)


@pytest.mark.parametrize(
    "role,tool,expected",
    [
        ("worker", "policy_lookup", True),
        ("worker", "publish_summary", True),
        ("sub_manager", "calculator", True),
        ("sub_manager", "policy_lookup", False),
        ("sub_manager", "publish_summary", False),
        ("manager", "calculator", False),
        ("worker", "shell", False),
    ],
)
def test_tool_gate_is_deny_by_default(role, tool, expected):
    assert tool_allowed(role, tool) is expected


def test_every_tool_named_by_a_role_is_registered():
    for spec in ROLE_SPECS.values():
        assert spec.tools <= set(TOOLS)


async def test_calculator_evaluates_arithmetic():
    assert await CALCULATOR.run({"expression": "18 * 1.5"}, CTX) == {"value": 27.0}
    assert await CALCULATOR.run({"expression": "-(2 + 3) / 4"}, CTX) == {"value": -1.25}


@pytest.mark.parametrize("expression", ["__import__('os')", "2 ** 3", "open('x')", "", "1" * 61, "2 +"])
async def test_calculator_rejects_anything_that_is_not_plain_arithmetic(expression):
    with pytest.raises(DependencyError):
        await CALCULATOR.run({"expression": expression}, CTX)


async def test_policy_lookup_returns_a_passage_or_a_clear_miss():
    found = await POLICY.run({"topic": "annual-leave"}, CTX)
    assert found["found"] is True and "1.5 days" in found["text"]
    missing = await POLICY.run({"topic": "unknown-topic"}, CTX)
    assert missing == {"found": False, "text": "No passage matches that topic."}


def test_catalogue_lists_roles_and_side_effects():
    catalogue = {tool["name"]: tool for tool in tool_catalogue()}
    assert catalogue["publish_summary"]["side_effect"] is True
    assert catalogue["policy_lookup"]["side_effect"] is False
    assert "worker" in catalogue["policy_lookup"]["roles"]

"""Run context: fault consumption, cancellation and deadline checkpoints."""

import time

from app.agents.context import NodeState, RunContext


def make_context(**overrides) -> RunContext:
    values = dict(
        run_id="r",
        tenant_id="t",
        idempotency_key=None,
        max_depth=2,
        max_fanout=3,
        max_retries=1,
        deadline_at=time.monotonic() + 60,
        attempt_timeout=2.0,
        backoff_base=0.01,
        fault_injection=True,
        faults=[],
        scripts={},
        planner=None,
        store=None,
    )
    values.update(overrides)
    return RunContext(**values)


def test_a_transient_fault_applies_only_for_its_configured_times():
    fault = {"subject": "w", "tool": "policy_lookup", "kind": "transient", "times": 1}
    ctx = make_context(faults=[fault])
    assert ctx.fault_for("w", "policy_lookup") == fault
    assert ctx.fault_for("w", "policy_lookup") is None


def test_faults_are_scoped_to_their_subject_and_tool():
    ctx = make_context(faults=[{"subject": "w", "tool": "policy_lookup", "kind": "latency", "latency_ms": 5}])
    assert ctx.fault_for("other", "policy_lookup") is None
    assert ctx.fault_for("w", "calculator") is None


def test_faults_are_ignored_when_fault_injection_is_disabled():
    ctx = make_context(
        fault_injection=False, faults=[{"subject": "w", "tool": "policy_lookup", "kind": "transient", "times": 1}]
    )
    assert ctx.fault_for("w", "policy_lookup") is None


def test_cancellation_is_a_checkpoint_reason():
    ctx = make_context()
    assert ctx.checkpoint() is None
    ctx.cancel_requested = True
    assert ctx.checkpoint() == "RUN_CANCELLED"


def test_an_expired_deadline_is_a_checkpoint_reason():
    ctx = make_context(deadline_at=time.monotonic() - 1)
    assert ctx.checkpoint() == "DEADLINE_EXCEEDED"
    assert ctx.stop_code == "DEADLINE_EXCEEDED"


def test_node_available_budget_accounts_for_spend_and_reservations():
    node = NodeState(
        id="n",
        parent_id=None,
        depth=0,
        role="manager",
        subject="root",
        goal="g",
        budget_total=10,
        ancestors=("root",),
        spent=2,
        reserved=3,
    )
    assert node.available == 5


def test_scripts_are_consumed_in_order_per_subject():
    ctx = make_context(scripts={"a": [{"action": "finish", "answer": "1"}, {"action": "finish", "answer": "2"}]})
    assert ctx.next_script("a")["answer"] == "1"
    assert ctx.next_script("a")["answer"] == "2"
    assert ctx.next_script("a") is None

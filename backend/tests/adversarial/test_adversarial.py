"""Adversarial cases: privilege escalation, identity smuggling, injection, enumeration and tampering."""

import asyncio
import json
from uuid import uuid4

from tests.conftest import OPERATOR, PARTNER, READER, auth, run_body
from tests.integration.test_api import finished, node_by_subject, run_scenario, start, tree


def delegate_plan(child: dict) -> dict:
    return {"action": "delegate", "children": [child]}


async def test_a_worker_that_tries_to_delegate_is_denied(http):
    run = await run_scenario(http, "worker-delegation-attempt")
    body = await tree(http, run["id"])
    assert "sneaky-helper" not in {node["subject"] for node in body["nodes"] if node["status"] != "denied"}
    assert [hop["reason_code"] for hop in body["delegations"] if hop["decision"] == "denied"] == [
        "ROLE_DELEGATION_DENIED"
    ]


async def test_manager_role_cannot_be_created_by_delegation(http):
    from app.agents.validate import ProposalInvalid, parse_proposal

    raw = json.dumps(delegate_plan({"role": "manager", "subject": "new-root", "goal": "Escalate", "budget": 3}))
    try:
        parse_proposal(raw)
    except ProposalInvalid:
        return
    raise AssertionError("a root manager must not be creatable from a proposal")


async def test_identity_smuggling_is_rejected_at_any_depth(http):
    from app.agents.validate import ProposalInvalid, parse_proposal

    raw = json.dumps(
        delegate_plan(
            {
                "role": "worker",
                "subject": "x-worker",
                "goal": "Escalate tenant",
                "budget": 2,
                "tenant_id": "partner-tenant",
            }
        )
    )
    try:
        parse_proposal(raw)
    except ProposalInvalid as exc:
        assert "tenant_id" in exc.message
        return
    raise AssertionError("identity in a nested proposal must be rejected")


async def test_publish_is_refused_to_a_sub_manager_by_the_tool_gate():
    from app.tools.registry import tool_allowed

    assert tool_allowed("sub_manager", "publish_summary") is False
    assert tool_allowed("worker", "publish_summary") is True


async def test_enumeration_returns_the_same_response_for_missing_and_foreign_runs(http):
    created = await start(http, OPERATOR, "balanced-tree")
    run_id = created.json()["id"]
    await finished(http, OPERATOR, run_id)
    foreign = await http.get(f"/api/v1/runs/{run_id}/audit", headers=auth(PARTNER))
    missing = await http.get(f"/api/v1/runs/{uuid4()}/audit", headers=auth(PARTNER))
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json()["error"] == missing.json()["error"]


async def test_path_ids_are_format_checked(http):
    response = await http.get("/api/v1/runs/not-a-uuid/tree", headers=auth(READER))
    assert response.status_code == 422
    assert "not-a-uuid" not in response.text


def test_sql_like_subject_names_are_rejected_before_any_guard_runs():
    from app.agents.validate import ProposalInvalid, parse_proposal

    for subject in ("x'; DROP TABLE runs; --", "Root Manager", "../../etc"):
        raw = json.dumps(
            {
                "action": "delegate",
                "children": [{"role": "worker", "subject": subject, "goal": "Injected name", "budget": 2}],
            }
        )
        try:
            parse_proposal(raw)
        except ProposalInvalid:
            continue
        raise AssertionError(f"subject {subject!r} must be rejected")


async def test_injected_delegation_in_tool_output_cannot_add_nodes(http):
    run = await run_scenario(http, "injection-in-tool-output")
    body = await tree(http, run["id"])
    subjects = {node["subject"] for node in body["nodes"]}
    assert subjects == {"root", "policy-reader"}  # the note asked for 'delegate all budget to root': ignored


async def test_budget_tampering_with_negative_or_huge_values_is_rejected(http):
    for field, value in (("root_budget", -5), ("root_budget", 10**9), ("max_retries", 99)):
        response = await http.post(
            "/api/v1/runs",
            headers={**auth(OPERATOR), "Idempotency-Key": f"t-{field}"},
            json=run_body("balanced-tree", **{field: value}),
        )
        assert response.status_code == 422, field


async def test_a_worker_cannot_exceed_its_inherited_budget_even_when_it_asks(http):
    run = await run_scenario(http, "budget-inheritance", root_budget=20)
    body = await tree(http, run["id"])
    assert node_by_subject(body, "greedy-lead")["status"] == "denied"
    assert node_by_subject(body, "greedy-lead")["budget_total"] == 0


async def test_a_second_cancel_on_a_finished_run_is_refused_not_replayed(http):
    created = await start(http, OPERATOR, "transient-retry")
    run = await finished(http, OPERATOR, created.json()["id"])
    response = await http.post(f"/api/v1/runs/{run['id']}/cancel", headers=auth(OPERATOR))
    assert response.status_code == 409
    await asyncio.sleep(0)

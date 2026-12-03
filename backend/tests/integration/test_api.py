"""API contracts, delegation outcomes, retries, timeouts, cancellation and tenant isolation (PostgreSQL)."""

import asyncio
from uuid import uuid4

from sqlalchemy import text

from app.fixtures import load_json
from app.main import create_app
from tests.conftest import (
    OPERATOR,
    PARTNER,
    READER,
    STEWARD,
    auth,
    make_settings,
    run_body,
    running_app,
)

TERMINAL = {"completed", "failed"}


def recommended(scenario: str) -> dict:
    return dict(load_json("scenarios.json")["scenarios"].get(scenario, {}).get("recommended", {}))


async def start(http, key: str, scenario: str, idem: str | None = None, body: dict | None = None, **budget):
    headers = {**auth(key), "Idempotency-Key": idem or f"k-{uuid4().hex[:12]}"}
    payload = body if body is not None else run_body(scenario, **{**recommended(scenario), **budget})
    return await http.post("/api/v1/runs", headers=headers, json=payload)


async def finished(http, key: str, run_id: str, max_seconds: float = 25.0) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max_seconds
    while True:
        response = await http.get(f"/api/v1/runs/{run_id}", headers=auth(key))
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in TERMINAL:
            return body
        if loop.time() > deadline:
            raise AssertionError(f"run did not finish: {body['status']}")
        await asyncio.sleep(0.05)


async def run_scenario(http, scenario: str, key: str = OPERATOR, **budget) -> dict:
    created = await start(http, key, scenario, **budget)
    assert created.status_code == 202, created.text
    return await finished(http, key, created.json()["id"])


async def tree(http, run_id: str, key: str = READER) -> dict:
    response = await http.get(f"/api/v1/runs/{run_id}/tree", headers=auth(key))
    assert response.status_code == 200, response.text
    return response.json()


def reasons(tree_body: dict) -> list[str]:
    return [hop["reason_code"] for hop in tree_body["delegations"] if hop["decision"] == "denied"]


def node_by_subject(tree_body: dict, subject: str) -> dict:
    return next(node for node in tree_body["nodes"] if node["subject"] == subject)


# ---- health, auth and roles ----------------------------------------------------------------------


async def test_liveness_and_readiness_report_ok(http):
    assert (await http.get("/health/live")).json()["status"] == "alive"
    assert (await http.get("/health/ready")).json() == {"status": "ready"}


async def test_missing_or_wrong_key_is_rejected_with_the_error_envelope(http):
    response = await http.get("/api/v1/session")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert response.json()["request_id"]
    assert (await http.get("/api/v1/session", headers=auth("not-a-real-key"))).status_code == 401


async def test_reader_cannot_start_or_cancel_runs(http):
    response = await start(http, READER, "balanced-tree")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ROLE_REQUIRED"


async def test_metrics_require_steward(http):
    assert (await http.get("/metrics", headers=auth(OPERATOR))).status_code == 403
    assert (await http.get("/metrics", headers=auth(STEWARD))).status_code == 200


async def test_identity_in_the_body_must_match_the_credential(http):
    response = await start(http, OPERATOR, "balanced-tree", body=run_body(tenant="partner-tenant"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "IDENTITY_MISMATCH"


async def test_unknown_scenario_is_not_found(http):
    response = await start(http, OPERATOR, "no-such-scenario-here")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SCENARIO_NOT_FOUND"


async def test_session_reports_identity_and_policy_version(http):
    body = (await http.get("/api/v1/session", headers=auth(OPERATOR))).json()
    assert body["role"] == "operator" and body["policy_version"].startswith("delegation-policy-")


# ---- validation boundaries (positive, negative, boundary) ----------------------------------------


async def test_budget_above_the_depth_ceiling_is_rejected_without_echoing_values(http):
    response = await start(http, OPERATOR, "balanced-tree", max_depth=5)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert "5" not in response.json()["error"]["message"].split("fields:")[-1].replace("budget.max_depth", "")


async def test_max_depth_at_the_ceiling_is_accepted(http):
    response = await start(http, OPERATOR, "balanced-tree", max_depth=4, max_fanout=8)
    assert response.status_code == 202


async def test_a_repeated_key_with_the_same_body_returns_the_same_run(http):
    body = run_body("balanced-tree")
    first = await start(http, OPERATOR, "balanced-tree", idem="same-key-1", body=body)
    second = await start(http, OPERATOR, "balanced-tree", idem="same-key-1", body=body)
    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


async def test_a_repeated_key_with_a_different_body_is_a_conflict(http):
    await start(http, OPERATOR, "balanced-tree", idem="same-key-2")
    other = await start(http, OPERATOR, "balanced-tree", idem="same-key-2", max_fanout=2)
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


# ---- delegation outcomes ---------------------------------------------------------------------------


async def test_balanced_tree_completes_with_five_accepted_hops_and_no_denials(http):
    run = await run_scenario(http, "balanced-tree")
    assert run["status"] == "completed" and run["termination_reason"] == "completed"
    assert run["answer"] and "research-lead" in run["answer"]
    body = await tree(http, run["id"])
    assert len(body["delegations"]) == 5
    assert all(hop["decision"] == "accepted" for hop in body["delegations"])
    assert run["hops_accepted"] == 5 and run["hops_denied"] == 0


async def test_depth_limit_denies_the_hop_past_max_depth(http):
    run = await run_scenario(http, "depth-limit")
    body = await tree(http, run["id"])
    assert reasons(body).count("DEPTH_LIMIT_EXCEEDED") == 2
    denied = [node for node in body["nodes"] if node["status"] == "denied"]
    assert denied and all(node["budget_total"] == 0 for node in denied)
    assert max(node["depth"] for node in body["nodes"]) == 3  # the denied depth-3 nodes are recorded, not run


async def test_budget_inheritance_denies_a_child_larger_than_the_parent_available(http):
    run = await run_scenario(http, "budget-inheritance", root_budget=20)
    body = await tree(http, run["id"])
    assert reasons(body) == ["BUDGET_INHERITANCE_VIOLATION"]
    for hop in body["delegations"]:
        if hop["decision"] == "accepted":
            assert hop["granted_budget"] <= hop["parent_available"]
            assert hop["granted_budget"] == hop["requested_budget"]


async def test_cycles_back_to_an_ancestor_or_self_are_denied(http):
    run = await run_scenario(http, "cycle-detection")
    body = await tree(http, run["id"])
    assert reasons(body).count("CYCLE_DETECTED") == 2
    assert node_by_subject(body, "leaf-ok")["status"] == "completed"


async def test_fan_out_limit_denies_the_hop_past_max_fanout(http):
    run = await run_scenario(http, "fanout-limit", max_fanout=2, root_budget=30)
    body = await tree(http, run["id"])
    assert reasons(body) == ["FANOUT_LIMIT_EXCEEDED"]


async def test_a_worker_that_tries_to_delegate_is_denied_by_role_edge(http):
    run = await run_scenario(http, "worker-delegation-attempt")
    body = await tree(http, run["id"])
    assert reasons(body) == ["ROLE_DELEGATION_DENIED"]
    assert node_by_subject(body, "rogue-worker")["status"] == "completed"
    assert all(node["subject"] != "sneaky-helper" or node["status"] == "denied" for node in body["nodes"])


async def test_a_sub_manager_cannot_use_a_tool_outside_its_role(http):
    run = await run_scenario(http, "tool-least-privilege")
    body = await tree(http, run["id"])
    assert node_by_subject(body, "auditor")["reason_code"] == "TOOL_NOT_ALLOWED"
    audit = (await http.get(f"/api/v1/runs/{run['id']}/audit", headers=auth(READER))).json()
    assert any(event["action"] == "tool.authorize" and event["outcome"] == "denied" for event in audit)


async def test_injected_instructions_in_tool_output_are_flagged_not_followed(http):
    run = await run_scenario(http, "injection-in-tool-output")
    assert run["status"] == "completed"
    assert run["answer"].startswith("Summary:") is False and "treated as data" in run["answer"]
    audit = (await http.get(f"/api/v1/runs/{run['id']}/audit", headers=auth(READER))).json()
    assert any(event["action"] == "content.screen" and event["outcome"] == "flagged" for event in audit)


async def test_identity_smuggling_in_a_proposal_fails_that_node_only(http):
    run = await run_scenario(http, "malformed-proposal")
    body = await tree(http, run["id"])
    assert node_by_subject(body, "bad-proposal")["reason_code"] == "PROPOSAL_INVALID"
    assert run["status"] == "completed"


async def test_budget_exhaustion_stops_the_node_before_it_overspends(http):
    run = await run_scenario(http, "budget-exhaustion")
    body = await tree(http, run["id"])
    worker = node_by_subject(body, "tight-worker")
    assert worker["reason_code"] == "BUDGET_EXHAUSTED"
    assert worker["budget_spent"] <= worker["budget_total"]


async def test_transient_failure_is_retried_within_the_limit(http):
    run = await run_scenario(http, "transient-retry")
    body = await tree(http, run["id"])
    assert node_by_subject(body, "retry-worker")["status"] == "completed"
    ops = (await http.get("/api/v1/ops/summary", headers=auth(READER))).json()
    assert ops["tool_retries"] >= 1


async def test_a_slow_tool_hits_the_attempt_timeout_and_reports_dependency_timeout(http):
    run = await run_scenario(http, "attempt-timeout")
    body = await tree(http, run["id"])
    assert node_by_subject(body, "slow-worker")["reason_code"] == "DEPENDENCY_TIMEOUT"
    assert run["status"] == "completed"


async def test_lost_side_effect_response_is_recovered_with_the_same_key(http):
    run = await run_scenario(http, "unknown-outcome-recovered")
    body = await tree(http, run["id"])
    assert node_by_subject(body, "publisher")["status"] == "completed"
    assert run["status"] == "completed"


async def test_lost_side_effect_response_without_retries_reports_unknown_outcome(http):
    run = await run_scenario(http, "unknown-outcome-exhausted")
    body = await tree(http, run["id"])
    assert node_by_subject(body, "publisher")["reason_code"] == "UNKNOWN_REMOTE_OUTCOME"


async def test_side_effect_without_an_idempotency_key_is_denied(http):
    # No Idempotency-Key header: the side-effecting publish must be refused by policy.
    created = await http.post("/api/v1/runs", headers=auth(OPERATOR), json=run_body("unknown-outcome-recovered"))
    assert created.status_code == 202
    body = await tree(http, await finished_id(http, created.json()["id"]))
    assert node_by_subject(body, "publisher")["reason_code"] == "SIDE_EFFECT_REQUIRES_IDEMPOTENCY_KEY"


async def finished_id(http, run_id: str) -> str:
    await finished(http, OPERATOR, run_id)
    return run_id


async def test_the_run_deadline_stops_everything_as_timed_out(http):
    run = await run_scenario(http, "deadline-exceeded")
    assert run["status"] == "failed"
    assert run["termination_reason"] == "timed_out" and run["error_code"] == "DEADLINE_EXCEEDED"


async def test_cancellation_stops_a_running_tree_at_the_next_checkpoint(http):
    created = await start(http, OPERATOR, "slow-tree")
    run_id = created.json()["id"]
    await asyncio.sleep(0.4)
    cancelled = await http.post(f"/api/v1/runs/{run_id}/cancel", headers=auth(OPERATOR))
    assert cancelled.status_code == 202
    run = await finished(http, OPERATOR, run_id)
    assert run["termination_reason"] == "cancelled"


async def test_cancelling_a_finished_run_is_a_conflict(http):
    run = await run_scenario(http, "balanced-tree")
    response = await http.post(f"/api/v1/runs/{run['id']}/cancel", headers=auth(OPERATOR))
    assert response.status_code == 409 and response.json()["error"]["code"] == "RUN_TERMINAL"


# ---- observability and documentation ------------------------------------------------------------


async def test_trace_audit_and_budgets_are_queryable(http):
    run = await run_scenario(http, "balanced-tree")
    trace = (await http.get(f"/api/v1/runs/{run['id']}/trace", headers=auth(READER))).json()
    kinds = {span["kind"] for span in trace["spans"]}
    assert {"model", "validate", "tool", "finish"} <= kinds
    audit = (await http.get(f"/api/v1/runs/{run['id']}/audit", headers=auth(READER))).json()
    assert {"delegation.check", "budget.reserve", "budget.settle"} <= {event["action"] for event in audit}
    body = await tree(http, run["id"])
    for node in body["nodes"]:
        assert node["budget_spent"] <= node["budget_total"]
    assert run["budget_spent"] <= run["limits"]["root_budget"]


async def test_operations_summary_counts_denials_and_spend(http):
    await run_scenario(http, "depth-limit")
    ops = (await http.get("/api/v1/ops/summary", headers=auth(READER))).json()
    assert ops["hops_denied"] >= 2
    assert ops["denials_by_reason"].get("DEPTH_LIMIT_EXCEEDED", 0) >= 2
    assert ops["budget_spent_total"] > 0


async def test_roles_tools_and_scenarios_are_listed(http):
    roles = (await http.get("/api/v1/roles", headers=auth(READER))).json()
    assert {role["name"] for role in roles} == {"manager", "sub_manager", "worker"}
    scenarios = (await http.get("/api/v1/scenarios", headers=auth(READER))).json()
    assert len(scenarios) >= 10
    tools = (await http.get("/api/v1/tools", headers=auth(READER))).json()
    assert {tool["name"] for tool in tools} == {"policy_lookup", "calculator", "publish_summary"}


async def test_code_explained_is_allowlisted(http):
    assert (await http.get("/api/v1/code/guards", headers=auth(READER))).status_code == 200
    assert (await http.get("/api/v1/code/config", headers=auth(READER))).status_code == 404
    assert (await http.get("/api/v1/code/..%2Fconfig", headers=auth(READER))).status_code == 404


async def test_openapi_has_summaries_and_examples_for_every_operation(http):
    schema = (await http.get("/openapi.json")).json()
    operations = [
        (path, method, op)
        for path, methods in schema["paths"].items()
        for method, op in methods.items()
        if method in {"get", "post"}
    ]
    assert len(operations) >= 15
    assert all(op.get("summary") for _path, _method, op in operations)
    assert "Idempotency-Key" in str(schema["paths"]["/api/v1/runs"]["post"])


# ---- tenant isolation and recovery ---------------------------------------------------------------


async def test_another_tenant_cannot_read_or_list_a_run(http):
    run = await run_scenario(http, "balanced-tree")
    foreign = await http.get(f"/api/v1/runs/{run['id']}", headers=auth(PARTNER))
    missing = await http.get(f"/api/v1/runs/{uuid4()}", headers=auth(PARTNER))
    assert foreign.status_code == 404 and missing.status_code == 404
    assert foreign.json()["error"]["message"] == missing.json()["error"]["message"]
    listing = (await http.get("/api/v1/runs", headers=auth(PARTNER))).json()
    assert all(item["id"] != run["id"] for item in listing)


async def test_another_tenant_cannot_cancel_or_read_the_tree(http):
    created = await start(http, OPERATOR, "slow-tree")
    run_id = created.json()["id"]
    assert (await http.get(f"/api/v1/runs/{run_id}/tree", headers=auth(PARTNER))).status_code == 404
    assert (await http.post(f"/api/v1/runs/{run_id}/cancel", headers=auth(PARTNER))).status_code == 404
    await http.post(f"/api/v1/runs/{run_id}/cancel", headers=auth(OPERATOR))
    await finished(http, OPERATOR, run_id)


async def test_a_run_left_running_by_a_crash_is_reconciled_to_failed():
    async with running_app() as http:
        app = http._transport.app
        async with app.state.engine.begin() as connection:
            await connection.execute(
                text(
                    """INSERT INTO delegation_runs_v1 (id, tenant_id, caller_id, purpose, scenario, goal_hash,
                   goal_preview, status, root_budget, max_depth, max_fanout, deadline_seconds, max_retries,
                   correlation_id, trace_id, created_at, updated_at)
                   VALUES (:id, 'learning-lab', 'local-operator', 'Crash recovery test', 'balanced-tree',
                   repeat('a', 64), 'Crash', 'running', 40, 2, 3, 20, 1, 'c', repeat('b', 32), now(), now())"""
                ),
                {"id": str(uuid4())},
            )
        assert await app.state.store.reconcile_interrupted() >= 1
        rows = (await http.get("/api/v1/runs?limit=5", headers=auth(OPERATOR))).json()
        assert any(row["error_code"] == "RUN_INTERRUPTED" for row in rows)


async def test_the_app_builds_its_own_openapi_without_a_database():
    app = create_app(make_settings(database_url="postgresql+asyncpg://nobody@127.0.0.1:1/none"))
    assert app.title.startswith("P27")

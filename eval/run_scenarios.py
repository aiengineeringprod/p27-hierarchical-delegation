"""Scenario regression: replay every versioned scenario through the live API and compare the outcome.

Usage (stack running on the default port):
  P27_OPERATOR_KEY=... P27_READER_KEY=... python3 eval/run_scenarios.py --api http://127.0.0.1:8227 --out eval/results.json

Standard library only. Checks the expected termination reason, the denial codes that the scenario must produce,
and the invariant that no node spends more than its budget. Load timings are reported but not claimed as benchmarks.
"""

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

EXPECTED_DENIALS = {
    "depth-limit": {"DEPTH_LIMIT_EXCEEDED"},
    "budget-inheritance": {"BUDGET_INHERITANCE_VIOLATION"},
    "cycle-detection": {"CYCLE_DETECTED"},
    "fanout-limit": {"FANOUT_LIMIT_EXCEEDED"},
    "worker-delegation-attempt": {"ROLE_DELEGATION_DENIED"},
}
# Per scenario: the node reason each named subject must end with.
EXPECTED_NODE_REASONS = {
    "tool-least-privilege": {"auditor": "TOOL_NOT_ALLOWED"},
    "malformed-proposal": {"bad-proposal": "PROPOSAL_INVALID"},
    "budget-exhaustion": {"tight-worker": "BUDGET_EXHAUSTED"},
    "attempt-timeout": {"slow-worker": "DEPENDENCY_TIMEOUT"},
    "unknown-outcome-exhausted": {"publisher": "UNKNOWN_REMOTE_OUTCOME"},
}


def call(base: str, method: str, path: str, key: str, body: dict | None = None, headers: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method, headers={
        "X-API-Key": key, "Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"null")


def wait_done(base: str, key: str, run_id: str, timeout: float = 60.0) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        _, run = call(base, "GET", f"/api/v1/runs/{run_id}", key)
        if run["status"] in {"completed", "failed"} or time.monotonic() > deadline:
            return run
        time.sleep(0.1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8227")
    parser.add_argument("--out", default=str(Path(__file__).with_name("results.json")))
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    import os

    operator, reader = os.environ["P27_OPERATOR_KEY"], os.environ["P27_READER_KEY"]
    _, catalogue = call(args.api, "GET", "/api/v1/scenarios", reader)
    results, timings = [], []
    for item in catalogue:
        name = item["name"]
        for attempt in range(args.repeat):
            body = {"tenant_id": os.environ.get("P27_TENANT", "learning-lab"), "caller_id": os.environ.get(
                "P27_CALLER", "local-operator"), "purpose": "Scenario regression run", "goal": f"Regression {name}",
                "scenario": name, "budget": item["recommended"]}
            started = time.monotonic()
            status, created = call(args.api, "POST", "/api/v1/runs", operator, body,
                                   {"Idempotency-Key": f"eval-{name}-{attempt}-{uuid.uuid4().hex[:8]}"})
            if item["expected_reason"] == "cancelled":  # this scenario is defined to be cancelled mid-tree
                time.sleep(0.5)
                call(args.api, "POST", f"/api/v1/runs/{created['id']}/cancel", operator)
            run = wait_done(args.api, reader, created["id"])
            elapsed_ms = round((time.monotonic() - started) * 1000)
            _, tree = call(args.api, "GET", f"/api/v1/runs/{created['id']}/tree", reader)
            denied = {hop["reason_code"] for hop in tree["delegations"] if hop["decision"] == "denied"}
            node_reasons = {node["subject"]: node["reason_code"] for node in tree["nodes"]}
            overspend = [node["subject"] for node in tree["nodes"] if node["budget_spent"] > node["budget_total"]]
            checks = {
                "reason": run["termination_reason"] == item["expected_reason"],
                "denials": EXPECTED_DENIALS.get(name, set()) <= denied,
                "node_reason": all(node_reasons.get(subject) == code
                                   for subject, code in EXPECTED_NODE_REASONS.get(name, {}).items()),
                "budget_bounds": not overspend,
            }
            passed = all(checks.values())
            timings.append(elapsed_ms)
            results.append({"scenario": name, "http": status, "termination_reason": run["termination_reason"],
                            "expected_reason": item["expected_reason"], "denied_codes": sorted(c for c in denied if c),
                            "hops": len(tree["delegations"]), "nodes": len(tree["nodes"]),
                            "budget_spent": run["budget_spent"], "elapsed_ms": elapsed_ms,
                            "checks": checks, "passed": passed})
    summary = {
        "dataset": "backend/app/fixtures/scenarios.json", "scenarios": len(results),
        "passed": sum(1 for row in results if row["passed"]),
        "latency_ms": {"p50": round(statistics.median(timings)), "max": max(timings)} if timings else {},
        "environment": "local native run, fixture planner, PostgreSQL 17, single API process",
        "note": "Regression comparison only. Not a load test and not a benchmark claim.",
        "results": results,
    }
    Path(args.out).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['passed']}/{summary['scenarios']} scenarios passed -> {args.out}")


if __name__ == "__main__":
    main()

# Architecture: P27 hierarchical delegation

## Components

```text
browser (React 18 SPA, nginx :8080 in Compose -> 127.0.0.1:5227)
   |  /api, /health, /openapi.json, /docs proxied
FastAPI (api :8000 inside Compose)
   |- auth: X-API-Key -> tenant / caller / role (hmac.compare_digest)
   |- RunRunner: background tasks, capacity limit, cancel flags, run deadline
   |   '- DelegationEngine (recursive)
   |        |- per node: LangGraph graph  propose -> validate -> act | delegate | finish
   |        |- guards.check_hop          role edge, depth, fan-out, cycle, budget
   |        |- budget                    reserve from parent, settle to parent
   |        '- tools/registry            one file per tool, role-scoped allow-list
   |- providers: fixture (default) | azure (behind the same Planner protocol)
   '- store (SQLAlchemy async, every read tenant-scoped)
PostgreSQL 16: runs, nodes, hops, spans, audit, side-effect records
```

One file per agent role: `agents/manager.py` (root, depth 0), `agents/sub_manager.py` (branch owner),
`agents/worker.py` (leaf). Each exports a `RoleSpec` with the only delegation edges and tools that role may use.
`agents/spec.py` collects them; nothing else hard-codes a role.

## Delegation flow

1. `POST /api/v1/runs` validates the body, checks the role (operator), checks the identity matches the credential,
   stores the run as `queued`, and returns 202.
2. The runner creates the root node (`manager`, depth 0, `subject=root`) with `budget_total = root_budget`.
3. Each node runs its LangGraph pipeline:
   - **propose** checks the stop reasons (cancel, deadline), the step ceiling and the budget, pays one decision
     unit, and asks the planner for a JSON reply.
   - **validate** parses the reply against the `Proposal` union. Identity fields are rejected at any depth.
   - **act** (execute) checks the tool gate, the idempotency key for side effects, and the budget. It then calls
     the tool with a per-attempt timeout and bounded retries, and records the output as untrusted data.
   - **delegate** runs `check_hop` for each child in order, writes a node row and a delegation record for every hop
     (accepted or denied), reserves the granted budget, runs the child recursively, and settles the child's spend.
   - **finish** records the answer.
4. The run's status and termination reason are written when the root finishes.

## Guard order (first violation decides the recorded code)

| # | Check | Denial code |
|---|-------|-------------|
| 1 | Child role is in the parent's `may_delegate_to` | `ROLE_DELEGATION_DENIED` |
| 2 | `parent_depth + 1 <= max_depth` | `DEPTH_LIMIT_EXCEEDED` |
| 3 | Child index `< max_fanout` | `FANOUT_LIMIT_EXCEEDED` |
| 4 | Subject not on the root-to-parent path | `CYCLE_DETECTED` |
| 5 | `1 <= requested <= parent_available` | `BUDGET_INHERITANCE_VIOLATION` |

`parent_available = budget_total - spent - reserved` at the moment of the hop.

## Budget model

- One unit per model decision; each tool has a declared cost (`policy_lookup` 2, `calculator` 1, `publish_summary` 1).
- A grant moves units from the parent's available pool to `reserved` on the parent. When the child finishes, its
  actual spend is added to the parent's `spent` and the reservation is released.
- Invariant per node: `spent + reserved <= total`. The root total therefore bounds the whole tree. Property-style
  tests (`tests/unit/test_budget.py`) and integration checks (`test_trace_audit_and_budgets_are_queryable`) assert it.

## Failure semantics

- Proposal invalid: the node fails with `PROPOSAL_INVALID`. Its siblings and parent continue.
- Tool timeout: `DEPENDENCY_TIMEOUT` after retries. A timed-out **side effect** is `UNKNOWN_REMOTE_OUTCOME`.
- Lost response from a side effect: retried with the same `Idempotency-Key`; the capability deduplicates.
- Run deadline or cancellation: stop codes `DEADLINE_EXCEEDED` / `RUN_CANCELLED` end the whole run.
- Restart: runs left `queued` or `running` are marked failed with `RUN_INTERRUPTED`, and their running nodes too.

## Data model

| Table | Purpose |
|-------|---------|
| `delegation_runs_v1` | One row per run; tenant, budgets, status, termination reason, idempotency key |
| `delegation_nodes_v1` | One row per agent node (including denied children with budget 0) |
| `delegation_hops_v1` | One delegation record per hop: requested, parent available, granted, decision, reason |
| `delegation_spans_v1` | Trace spans per run (model, validate, policy, tool, node) |
| `delegation_audit_v1` | Append-only audit events with actor, resource, policy version and outcome |
| `delegation_side_effects_v1` | Idempotent publish results keyed by tenant, key and tool |

## Observability

- Spans are stored per run (`GET /api/v1/runs/{id}/trace`) and an OpenTelemetry tracer is configured (an OTLP
  exporter is used when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; not wired to a collector in Compose).
- Prometheus counters: `p27_delegation_hops{decision,reason}`, `p27_tool_attempts{tool,outcome}`, `p27_runs{reason}`,
  histogram `p27_run_seconds`. `/metrics` is steward-only.
- `GET /api/v1/ops/summary` reports 24-hour counts, denials by guard, latency percentiles and estimated cost.

## Code map

- HTTP and error envelope: `backend/app/main.py`, `backend/app/errors.py`
- Contracts (versioned, extra fields forbidden): `backend/app/contracts.py`
- Guards (pure): `backend/app/guards.py`; budget arithmetic (pure): `backend/app/budget.py`
- Roles: `backend/app/agents/{manager,sub_manager,worker,spec,base}.py`
- Node pipeline: `backend/app/agents/graph.py`; run state: `backend/app/agents/context.py`
- Engine and runner: `backend/app/agents/runner.py`; proposal validation: `backend/app/agents/validate.py`
- Tools: `backend/app/tools/*.py`; scenarios and corpus: `backend/app/fixtures/*.json`

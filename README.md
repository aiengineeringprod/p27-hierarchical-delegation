# P27 | Hierarchical Delegation

**Primary run path (Docker Compose):**

```bash
cp .env.example .env            # then replace every value with: openssl rand -hex 32 (and a DB password)
docker compose up --build -d
open http://127.0.0.1:5227      # UI; API docs at http://127.0.0.1:5227/docs
curl -s http://127.0.0.1:5227/health/ready   # proxied to the API: {"status":"ready"}
```

Use `P27_OPERATOR_KEY` from `.env` to start runs, or `P27_READER_KEY` to read them. Tests:
`docker compose --profile test run --rm tests` and `docker compose --profile test run --rm ui-tests`.

> **Verification status:** in this build the Docker engine did not respond (`docker info` returned an error and was not
> restarted), so **`docker compose` was not run**. The stack was verified natively instead: API on port 8227, UI preview
> on port 5227 proxying to the API, PostgreSQL 17 on port 55451. See [docs/verification.md](docs/verification.md).

## Screenshots

| Delegation Lab: tree with budgets and status | Depth limit: denied hops with reasons |
|---|---|
| ![Delegation tree](docs/screenshots/delegation-tree.png) | ![Depth limit denials](docs/screenshots/depth-limit-denials.png) |
| **Budget inheritance: child above parent is refused** | **Operations: denials by guard and latency** |
| ![Budget inheritance](docs/screenshots/budget-inheritance.png) | ![Operations](docs/screenshots/operations.png) |
| **Knowledge Base: About** | **Code Explained** |
| ![Knowledge base](docs/screenshots/knowledge-base.png) | ![Code explained](docs/screenshots/code-explained.png) |
| **API Explorer** | **Check My Understanding** |
| ![API explorer](docs/screenshots/api-explorer.png) | ![Understanding](docs/screenshots/understanding.png) |
| **Delegation Lab (full page)** | **Phone width (390 px)** |
| ![Delegation lab](docs/screenshots/delegation-lab.png) | ![Mobile](docs/screenshots/mobile.png) |

## What it does

A root manager receives a goal and a budget. It delegates to sub-managers, which delegate to workers. Every hop goes
through deterministic guards and is recorded:

- **Depth limit.** A child deeper than `max_depth` (1 to 4) is denied with `DEPTH_LIMIT_EXCEEDED`.
- **Fan-out limit.** More than `max_fanout` children per parent is denied with `FANOUT_LIMIT_EXCEEDED`.
- **Budget inheritance.** A child may ask for at most the parent's *available* units. Granted units are reserved,
  then settled against actual spend. The root total bounds the whole tree.
- **Cycle detection.** A subject already on the path from the root is denied with `CYCLE_DETECTED`.
- **Role edges.** Workers are leaves. No role may create another root manager (`ROLE_DELEGATION_DENIED`).
- **Least privilege.** Each role lists its tools. A call outside the list is denied (`TOOL_NOT_ALLOWED`).
- **Untrusted content.** Model replies are schema-checked and identity fields are rejected. Tool output that reads
  like an instruction is flagged and kept as data.
- **Unknown outcomes.** A lost response from a side effect is retried with the same idempotency key, or reported as
  `UNKNOWN_REMOTE_OUTCOME`. It is never reported as success.
- **Timeouts, retries, deadlines and cancellation** have their own stop reasons and tests.

The planner is a fixture by default: deterministic scripted proposals per scenario (16 versioned scenarios in
`backend/app/fixtures/scenarios.json`). An Azure OpenAI adapter sits behind the same protocol but is not verified live.

## Architecture

See [docs/architecture.md](docs/architecture.md). One file per agent role (`backend/app/agents/manager.py`,
`sub_manager.py`, `worker.py`), one file per tool (`backend/app/tools/`). Decisions are in [docs/ADR](docs/ADR):
the recursive engine with a LangGraph pipeline per node, budget reservation and settlement, and deterministic guards
outside the model.

## Local development without Docker

```bash
cd backend && python3.11 -m venv .venv && . .venv/bin/activate && pip install -e '.[test]'
export DATABASE_URL=postgresql+asyncpg://USER:PASS@127.0.0.1:5432/p27
export TEST_DATABASE_URL=postgresql+asyncpg://USER:PASS@127.0.0.1:5432/p27_test
export AUTH_KEYS='{"<steward key>":{"tenant_id":"learning-lab","caller_id":"local-steward","role":"steward"},"<operator key>":{"tenant_id":"learning-lab","caller_id":"local-operator","role":"operator"},"<reader key>":{"tenant_id":"learning-lab","caller_id":"local-reader","role":"reader"},"<partner key>":{"tenant_id":"partner-tenant","caller_id":"partner-engineer","role":"operator"}}'
uvicorn app.main:app --port 8227
cd ../frontend && npm ci && npm run build && P27_API_PORT=8227 node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5227
```

Keys must be at least 32 characters and must not start with `replace-`.

## Tests

| Suite | Command | Count (this build) |
|-------|---------|--------------------|
| Backend unit: guards, budget, validation, contracts, tools, roles, context, graph | `pytest tests/unit` | 91 |
| Backend integration: API, delegation outcomes, retries, timeouts, cancellation, tenancy (real PostgreSQL) | `pytest tests/integration` | 38 |
| Backend adversarial: escalation, identity smuggling, injection, enumeration, tampering | `pytest tests/adversarial` | 11 |
| Frontend unit: tree logic, budget shares, invariants, validation, quiz | `npm test` (from a path without `:`) | 14 |
| Frontend types and build | `npm run build` (tsc + vite) | pass |
| Scenario regression (16 scenarios x 3 repeats) | `python3 eval/run_scenarios.py --repeat 3` | see `eval/results.json` |
| Browser smoke and screenshots | `P27_OPERATOR_KEY=... node node_modules/@playwright/test/cli.js test` | 1 |

Backend tests need `TEST_DATABASE_URL`. The UI unit tests must run from a path without a colon, because Vitest's jsdom
environment cannot resolve modules under a path that contains `:` (the workspace path in this build has one).

## Security

- Authentication: `X-API-Key` maps to tenant, caller and role via `AUTH_KEYS`. Keys are compared in constant time.
- Keys and the database password live in `.env` (never committed). Responses never echo keys or connection strings.
- Cross-tenant runs return the same 404 as a missing run. Path IDs are format-checked.
- Model output and tool output are untrusted. Identity fields in proposals are rejected at any depth.
- Full STRIDE analysis and residual risks: [security/threat-model.md](security/threat-model.md).

## Troubleshooting

- **`401 AUTHENTICATION_REQUIRED` on every call:** `.env` was not loaded, or the key is not one of the four configured keys.
- **`403 ROLE_REQUIRED` when starting a run:** use the operator key. The reader key can only read.
- **`403 IDENTITY_MISMATCH`:** the body's `tenant_id` and `caller_id` must match the key's identity.
- **`422 VALIDATION_FAILED`:** a budget is outside its range (root budget 5-500, depth 1-4, fan-out 1-8,
  deadline 1-60 s, retries 0-3). The error names the field, never the value.
- **A node ends `denied` in the tree:** read its `reason_code`. That is the guard that refused the hop.
- **`409 IDEMPOTENCY_CONFLICT`:** the same `Idempotency-Key` was sent with a different body.
- **`429 CAPACITY_EXHAUSTED`:** at most `max_concurrent_runs` (default 4) run at once. Wait or cancel.
- **Runs stuck in `running` after a crash:** on restart they are reconciled to `failed` with `RUN_INTERRUPTED`.
- **Vitest cannot resolve modules on macOS:** run the UI tests from a copy of `frontend/` under a path without `:`.

## Known limitations and deferred controls

- The fixture planner is scripted, so the tree shapes are fixed per scenario. The Azure planner is implemented but
  **not verified live**; real decomposition quality is not measured here.
- Children run sequentially. There is no parallel fan-out and no resumable runs; a crash fails the run.
- Single API process with in-memory task registry. No queue, no horizontal scaling.
- Cost is an estimate from budget units and a configured price, not billing data.
- The OpenTelemetry exporter is configured by environment variable but no collector is included in Compose.
- No load test. The regression script reports timings only and makes no benchmark claim.
- The Azure Bicep template is a reference and was not deployed or validated against Azure.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p27
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->

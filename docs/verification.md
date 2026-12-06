# Verification: P27 hierarchical delegation

## Current fixture container release (2026-12-06)

The isolated Compose runner passed configuration, image builds, service readiness,
HTTP/OpenAPI/Swagger smoke checks, **140 backend, 15 frontend and 1 browser test**,
with no skipped tests and successful owned-stack cleanup. Ten working captures
are refreshed in `docs/screenshots/` and linked from the README. The browser suite
checks newly submitted balanced-tree, depth-limit and budget-inheritance runs,
their denial reasons, live code/API pages, all eight questions in the selected
quiz track, and phone-width overflow of at most one pixel. Knowledge Base navigation
has a component regression test.

Evidence: [`results.json`](../../../quality/ci-checks/p27-browser-release/results.json).
Initial failed browser assertions and their redacted logs are retained alongside
the final report; the API contract returns HTTP 202, and the quiz exceeds seven
questions rather than containing exactly seven. Repeat from the project root:

```bash
python3 .github/scripts/compose_ci.py --project-id p27 --browser
```

This is source-fingerprinted, fixture-only worktree evidence using temporary
credentials and databases. Clean-checkout reproduction, hosted Actions, live Azure,
load thresholds and independent acceptance remain unverified. Existing databases
were preserved.

## Historical native verification

Environment for this run: macOS (Darwin 27.2), Python 3.14 venv (the Docker image targets 3.11), Node 26, PostgreSQL 17
(native, port 55451), React 18.3.1, Vite 7, Vitest 5.1.2, Playwright 1.65 with the cached Chromium.

## What was run

| Step | Result |
|------|--------|
| `timeout 15 docker info` (once) | No response (exit 1). Docker was **not** restarted. **`docker compose` was not run.** |
| Backend `pytest` (unit, integration, adversarial) against PostgreSQL 17 | 140 passed |
| Backend `ruff check` | clean |
| Frontend `tsc --noEmit` | pass |
| Frontend `vite build` (`npm run build` runs tsc then vite) | pass |
| Frontend Vitest, from a colon-free mirror under the project scratchpad | 14 passed (3 quiz, 11 logic) |
| Live API on 127.0.0.1:8227, UI preview on 127.0.0.1:5227 proxying `/api` | ready, session and runs verified |
| `eval/run_scenarios.py --repeat 3` against the live API | see the results file: all scenarios pass their checks |
| OpenAPI export | `api/openapi.json` from the running app |
| Playwright screenshots (`node` directly) | captured into `docs/screenshots/` |

Vitest must run from a colon-free path: the workspace path contains `:`, which breaks Vitest's jsdom suites.

## Acceptance criteria (PRD section 12) mapped to tests

| Criterion | Evidence |
|-----------|----------|
| Setup and execution work from a clean checkout using documented commands | Native steps above ran. Compose run path **not verified** (Docker unresponsive) |
| API contracts and configuration are versioned | `POLICY_VERSION`, `API_VERSION`, `scenarios-2026.12-v1`, `corpus-2026.12-v1`; `api/openapi.json`; `test_openapi_has_summaries_and_examples_for_every_operation` |
| At least 10 positive, negative and boundary tests | Boundaries: `test_child_at_max_depth_is_allowed`, `test_child_one_past_max_depth_is_denied`, `test_last_allowed_child_index_passes`, `test_child_index_at_fanout_limit_is_denied`, `test_child_budget_equal_to_parent_available_passes`, `test_child_budget_above_parent_available_is_denied`, `test_budget_at_the_boundaries_is_accepted`, `test_budget_above_the_depth_ceiling_is_rejected_without_echoing_values`, `test_max_depth_at_the_ceiling_is_accepted`, `test_budget_outside_the_allowed_range_is_rejected` (parametrised). Negative and positive: `test_balanced_tree_completes_with_five_accepted_hops_and_no_denials`, `test_missing_or_wrong_key_is_rejected_with_the_error_envelope`, `test_a_repeated_key_with_a_different_body_is_a_conflict` |
| Authorization and tenant isolation tests pass | `test_reader_cannot_start_or_cancel_runs`, `test_identity_in_the_body_must_match_the_credential`, `test_another_tenant_cannot_read_or_list_a_run`, `test_another_tenant_cannot_cancel_or_read_the_tree`, `test_enumeration_returns_the_same_response_for_missing_and_foreign_runs` |
| Timeout, retry and unknown-outcome behaviour is demonstrated | `test_transient_failure_is_retried_within_the_limit`, `test_a_slow_tool_hits_the_attempt_timeout_and_reports_dependency_timeout`, `test_lost_side_effect_response_is_recovered_with_the_same_key`, `test_lost_side_effect_response_without_retries_reports_unknown_outcome`, `test_the_run_deadline_stops_everything_as_timed_out`, `test_cancellation_stops_a_running_tree_at_the_next_checkpoint` |
| Traces and operational metrics are queryable | `test_trace_audit_and_budgets_are_queryable`, `test_operations_summary_counts_denials_and_spend`, `test_metrics_require_steward`; `/api/v1/runs/{id}/trace`, `/api/v1/ops/summary` |
| README includes architecture, local run, test, security and troubleshooting | `README.md` sections |
| Known limitations and deferred controls are documented | `README.md` "Known limitations"; `docs/verification.md` (this file); `security/threat-model.md` "Not covered" |

## PRD functional requirements mapped to tests

| Requirement | Tests |
|-------------|-------|
| Hierarchy: manager delegates to sub-managers, which delegate to workers | `test_balanced_tree_completes_with_five_accepted_hops_and_no_denials` |
| Depth limit | Unit: `test_child_one_past_max_depth_is_denied`, `test_depth_one_tree_allows_only_direct_children_of_root`. Integration: `test_depth_limit_denies_the_hop_past_max_depth`. Adversarial: `test_manager_role_cannot_be_created_by_delegation` |
| Budget inheritance (child cannot exceed parent) | Unit: `test_child_budget_above_parent_available_is_denied`, `test_random_reservations_never_let_spend_exceed_the_root_budget`. Integration: `test_budget_inheritance_denies_a_child_larger_than_the_parent_available`, `test_trace_audit_and_budgets_are_queryable` (node spend ≤ total). Adversarial: `test_a_worker_cannot_exceed_its_inherited_budget_even_when_it_asks` |
| Cycle detection | Unit: `test_delegating_back_to_an_ancestor_is_a_cycle`, `test_delegating_to_the_parent_itself_is_a_cycle` in `test_guards.py`. Integration: `test_cycles_back_to_an_ancestor_or_self_are_denied` |
| Delegation record per hop | `test_balanced_tree_...` (5 records), `test_depth_limit_...`, `test_budget_inheritance_...` read `/tree` delegations |
| Fan-out limit | `test_fan_out_limit_denies_the_hop_past_max_fanout`, `test_last_allowed_child_index_passes` |
| Least privilege tools and roles | `test_a_sub_manager_cannot_use_a_tool_outside_its_role`, `test_publish_is_refused_to_a_sub_manager_by_the_tool_gate`, `test_tool_gate_is_deny_by_default` |
| Worker cannot delegate | `test_a_worker_that_tries_to_delegate_is_denied_by_role_edge`, `test_a_worker_that_tries_to_delegate_is_denied` |
| Untrusted output and identity smuggling | `test_identity_smuggling_in_a_proposal_fails_that_node_only`, `test_identity_smuggling_is_rejected_at_any_depth`, `test_injected_instructions_in_tool_output_are_flagged_not_followed`, `test_injected_delegation_in_tool_output_cannot_add_nodes` |
| Side effects need an idempotency key | `test_side_effect_without_an_idempotency_key_is_denied`, `test_a_repeated_key_with_the_same_body_returns_the_same_run` |
| Replayable scenarios | `eval/run_scenarios.py` (16 scenarios x 3 repeats) |

## Frontend

- Logic (tree building, budget shares, invariants, validation boundaries, reason labels): `logic.test.ts`, 11 tests.
- Quiz: at least four tracks, at least seven questions each, grading, reset and the no-credit-for-wrong rule: `Quiz.test.tsx`, 3 tests.
- Browser: Playwright screenshots were captured with `node` against the running stack. The connected e2e smoke test
  in `frontend/e2e/project.spec.ts` was run with `P27_OPERATOR_KEY` set (see the run note below).
- Mobile: at 390 px the document scroll width equals the viewport width (no horizontal page scroll). Wide trees
  scroll inside their own box.

## Not verified

- **Docker Compose**: `docker compose config`, `up --build` and the `test` profiles were not run (Docker unresponsive).
  The Dockerfiles and compose file were written but not built.
- **Live Azure**: no Azure OpenAI call was made. The `azure` planner is unverified. The Bicep template was not deployed or built.
- **Load and latency claims**: none. Timings in `eval/results.json` are a local single-process regression observation.
- **Real model decomposition quality**: not measured; plans are scripted.
- **Chromium on other platforms**: screenshots were taken on macOS only.
- **OpenTelemetry collector**: spans are stored in PostgreSQL and the OTLP exporter is configured by environment,
  but no collector was run.

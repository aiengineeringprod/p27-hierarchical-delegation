"""Delegation engine and run runner.

DelegationEngine: recursive execution of one tree. Each hop is checked by guards.check_hop, reserved from the parent's
budget, persisted as a delegation record, and settled when the child finishes.

RunRunner: background execution with a capacity limit, cancellation flags and a run-level deadline.
"""

import asyncio
import logging
import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from ..config import Settings
from ..contracts import DECISION_COST, POLICY_VERSION, DelegateProposal, ExecuteProposal
from ..errors import DependencyError, DomainError
from ..guards import Denial, check_hop, inherited_budget
from ..providers.base import ProposalRequest
from ..telemetry import hops as hop_counter
from ..telemetry import run_seconds, runs_finished, tool_attempts, tracer
from ..tools.base import ToolContext
from ..tools.registry import TOOLS, tool_allowed
from .context import NodeOutcome, NodeState, RunContext
from .graph import NODE_GRAPH
from .validate import screen_untrusted

logger = logging.getLogger("p27")
MAX_OBSERVATION_CHARS = 300
MAX_ANSWER_CHARS = 600

TERMINATION = {
    "RUN_CANCELLED": "cancelled",
    "DEADLINE_EXCEEDED": "timed_out",
    "BUDGET_EXHAUSTED": "budget_exhausted",
    "STEP_LIMIT_EXCEEDED": "budget_exhausted",
    "PROPOSAL_INVALID": "validation_failed",
    "TOOL_ARGUMENT_INVALID": "validation_failed",
    "UNKNOWN_REMOTE_OUTCOME": "unknown_outcome",
    "DEPENDENCY_UNAVAILABLE": "dependency_failed",
    "DEPENDENCY_TIMEOUT": "dependency_failed",
    "TOOL_NOT_ALLOWED": "policy_denied",
    "SIDE_EFFECT_REQUIRES_IDEMPOTENCY_KEY": "policy_denied",
}


def termination_for(code: str | None) -> str:
    if code is None:
        return "completed"
    return TERMINATION.get(code, "internal_failure")


def _now() -> datetime:
    return datetime.now(UTC)


class DelegationEngine:
    def __init__(self, settings: Settings, store: Any, planner: Any):
        self.settings = settings
        self.store = store
        self.planner = planner

    # ---- persistence and audit ----------------------------------------------------------------
    async def audit(
        self,
        ctx: RunContext,
        node: NodeState | None,
        action: str,
        outcome: str,
        resource: str,
        detail: str | None = None,
    ) -> None:
        ctx.audit_seq += 1
        actor = f"{node.role}:{node.subject}" if node else "run"
        await self.store.insert_audit(
            {
                "run_id": ctx.run_id,
                "seq": ctx.audit_seq,
                "node_id": node.id if node else None,
                "action": action,
                "actor": actor[:80],
                "resource": (resource + (f" {detail}" if detail else ""))[:120],
                "policy_version": POLICY_VERSION,
                "outcome": outcome,
                "created_at": _now(),
            }
        )

    async def progress(self, ctx: RunContext, node: NodeState) -> None:
        await self.store.update_node(
            node.id, budget_spent=node.spent, budget_reserved=node.reserved, tool_calls=node.tool_calls
        )

    async def span(
        self,
        ctx: RunContext,
        name: str,
        kind: str,
        status: str,
        started: datetime,
        started_mono: float,
        attributes: dict[str, Any],
    ) -> None:
        ctx.span_seq += 1
        await self.store.insert_span(
            {
                "run_id": ctx.run_id,
                "span_id": uuid4().hex[:16],
                "parent_span_id": None,
                "seq": ctx.span_seq,
                "name": name,
                "kind": kind,
                "status": status,
                "started_at": started,
                "duration_ms": int((time.monotonic() - started_mono) * 1000),
                "attributes": attributes,
            }
        )

    async def instant_span(self, ctx: RunContext, name: str, kind: str, status: str, attributes: dict[str, Any]):
        await self.span(ctx, name, kind, status, _now(), time.monotonic(), attributes)

    async def ask_planner(self, ctx: RunContext, node: NodeState, request: ProposalRequest) -> str:
        started, mono = _now(), time.monotonic()
        with tracer.start_as_current_span("delegation.model.propose"):
            try:
                raw = await self.planner.propose(request)
            except DependencyError:
                await self.span(
                    ctx,
                    f"model.propose:{node.subject}",
                    "model",
                    "error",
                    started,
                    mono,
                    {"role": node.role, "depth": node.depth},
                )
                raise
        await self.span(
            ctx,
            f"model.propose:{node.subject}",
            "model",
            "ok",
            started,
            mono,
            {"role": node.role, "depth": node.depth, "provider": self.planner.name},
        )
        return raw

    # ---- tool execution -----------------------------------------------------------------------
    async def _invoke(self, ctx: RunContext, node: NodeState, spec: Any, arguments: dict, scope: str | None):
        fault = ctx.fault_for(node.subject, spec.name)
        kind = fault["kind"] if fault else None
        if kind == "latency":
            await asyncio.sleep(fault["latency_ms"] / 1000)
        if kind == "transient":
            raise DependencyError("DEPENDENCY_UNAVAILABLE", "Simulated transient dependency failure")
        result = await spec.run(arguments, ToolContext(ctx.tenant_id, scope, self.store))
        if kind == "lost_response":  # the write happened, but the caller never sees the reply
            raise DependencyError("UNKNOWN_REMOTE_OUTCOME", "Response lost after the side effect")
        return result

    async def execute_tool(self, ctx: RunContext, node: NodeState, proposal: ExecuteProposal) -> NodeOutcome | None:
        name = proposal.tool
        resource = f"tool:{name}"
        if not tool_allowed(node.role, name):
            await self.audit(ctx, node, "tool.authorize", "denied", resource, f"role={node.role}")
            await self.instant_span(ctx, f"policy.{name}", "policy", "denied", {"subject": node.subject})
            tool_attempts.labels(name, "denied").inc()
            return NodeOutcome("failed", "TOOL_NOT_ALLOWED")
        spec = TOOLS[name]
        if spec.side_effect and not ctx.idempotency_key:
            await self.audit(ctx, node, "tool.authorize", "denied", resource, "idempotency key required")
            return NodeOutcome("failed", "SIDE_EFFECT_REQUIRES_IDEMPOTENCY_KEY")
        await self.audit(ctx, node, "tool.authorize", "allowed", resource)
        await self.instant_span(ctx, f"policy.{name}", "policy", "allowed", {"subject": node.subject})
        scope = f"{ctx.idempotency_key}:{node.subject}" if spec.side_effect else None
        attempts = 1 + ctx.max_retries
        last_code = "DEPENDENCY_UNAVAILABLE"
        for attempt in range(attempts):
            stop = ctx.checkpoint()
            if stop:
                return NodeOutcome("failed", stop)
            if node.available < spec.cost:
                return NodeOutcome("failed", "BUDGET_EXHAUSTED")
            node.spent += spec.cost
            node.tool_calls += 1
            started, mono = _now(), time.monotonic()
            timeout = min(ctx.attempt_timeout, ctx.remaining_seconds())
            try:
                result = await asyncio.wait_for(self._invoke(ctx, node, spec, proposal.arguments, scope), timeout)
            except TimeoutError:
                if ctx.deadline_passed():
                    ctx.stop_code = "DEADLINE_EXCEEDED"
                    return NodeOutcome("failed", "DEADLINE_EXCEEDED")
                last_code = "UNKNOWN_REMOTE_OUTCOME" if spec.side_effect else "DEPENDENCY_TIMEOUT"
            except DependencyError as exc:
                if exc.code == "TOOL_ARGUMENT_INVALID":
                    return NodeOutcome("failed", exc.code)
                last_code = (
                    "UNKNOWN_REMOTE_OUTCOME"
                    if (spec.side_effect and exc.code == "UNKNOWN_REMOTE_OUTCOME")
                    else exc.code
                )
            else:
                tool_attempts.labels(name, "ok").inc()
                await self.span(
                    ctx,
                    f"tool.{name}",
                    "tool",
                    "ok",
                    started,
                    mono,
                    {
                        "subject": node.subject,
                        "attempt": attempt + 1,
                        "deduplicated": result.get("deduplicated", False),
                    },
                )
                await self.audit(ctx, node, "tool.execute", "recorded", resource, f"attempt={attempt + 1}")
                text = str(result)[:MAX_OBSERVATION_CHARS]
                if screen_untrusted(text):
                    await self.audit(ctx, node, "content.screen", "flagged", resource, "instruction-like output")
                node.observations.append(f"untrusted tool output: {text}")
                await self.progress(ctx, node)
                return None
            tool_attempts.labels(name, "error").inc()
            await self.span(
                ctx,
                f"tool.{name}",
                "tool",
                "error",
                started,
                mono,
                {"subject": node.subject, "attempt": attempt + 1, "code": last_code},
            )
            await self.progress(ctx, node)
            if attempt + 1 < attempts:
                ctx.tool_retries += 1
                await asyncio.sleep(ctx.backoff_base * (2**attempt))
        await self.audit(ctx, node, "tool.execute", "denied", resource, last_code)
        return NodeOutcome("failed", last_code)

    # ---- delegation ----------------------------------------------------------------------------
    async def delegate(self, ctx: RunContext, node: NodeState, proposal: DelegateProposal) -> NodeOutcome:
        summaries: list[str] = []
        for index, child in enumerate(proposal.children):
            if ctx.checkpoint():
                break
            available_now = node.available
            denial: Denial | None = check_hop(
                parent_role=node.role,
                child_role=child.role,
                parent_depth=node.depth,
                max_depth=ctx.max_depth,
                child_index=index,
                max_fanout=ctx.max_fanout,
                subject=child.subject,
                ancestor_subjects=node.ancestors,
                requested_budget=child.budget,
                parent_available=available_now,
            )
            granted = 0 if denial else inherited_budget(available_now, child.budget)
            ctx.hop_seq += 1
            child_id = str(uuid4())
            stamp = _now()
            await self.store.insert_node(
                {
                    "id": child_id,
                    "run_id": ctx.run_id,
                    "parent_id": node.id,
                    "depth": node.depth + 1,
                    "role": child.role,
                    "subject": child.subject,
                    "goal_preview": child.goal[:120],
                    "status": "denied" if denial else "running",
                    "reason_code": denial.value if denial else None,
                    "budget_total": granted,
                    "created_at": stamp,
                    "finished_at": stamp if denial else None,
                }
            )
            await self.store.insert_hop(
                {
                    "run_id": ctx.run_id,
                    "tenant_id": ctx.tenant_id,
                    "hop_seq": ctx.hop_seq,
                    "parent_node_id": node.id,
                    "child_node_id": child_id,
                    "parent_depth": node.depth,
                    "child_depth": node.depth + 1,
                    "child_role": child.role,
                    "subject": child.subject,
                    "requested_budget": child.budget,
                    "parent_available": available_now,
                    "granted_budget": granted,
                    "decision": "denied" if denial else "accepted",
                    "reason_code": denial.value if denial else None,
                    "created_at": stamp,
                }
            )
            hop_counter.labels("denied" if denial else "accepted", denial.value if denial else "").inc()
            await self.audit(
                ctx,
                node,
                "delegation.check",
                "denied" if denial else "allowed",
                f"subject:{child.subject}",
                denial.value if denial else f"granted={granted}",
            )
            if denial:
                summaries.append(f"{child.subject} denied ({denial.value})")
                continue
            node.reserved += granted
            await self.audit(ctx, node, "budget.reserve", "recorded", f"subject:{child.subject}", f"units={granted}")
            child_node = NodeState(
                id=child_id,
                parent_id=node.id,
                depth=node.depth + 1,
                role=child.role,
                subject=child.subject,
                goal=child.goal,
                budget_total=granted,
                ancestors=node.ancestors + (child.subject,),
            )
            outcome = await self.run_node(ctx, child_node)
            node.reserved -= granted
            node.spent += child_node.spent
            await self.audit(
                ctx,
                node,
                "budget.settle",
                "recorded",
                f"subject:{child.subject}",
                f"spent={child_node.spent} released={granted - child_node.spent}",
            )
            label = outcome.answer or outcome.reason or outcome.status
            summaries.append(f"{child.subject} {outcome.status}: {label}")
        stop = ctx.checkpoint()
        if stop:
            return NodeOutcome("failed", stop)
        answer = " | ".join(summaries) if summaries else "No delegation was needed."
        return NodeOutcome("completed", None, answer[:MAX_ANSWER_CHARS])

    # ---- node and tree ------------------------------------------------------------------------
    async def run_node(self, ctx: RunContext, node: NodeState) -> NodeOutcome:
        started, mono = _now(), time.monotonic()
        final = await NODE_GRAPH.ainvoke({"ctx": ctx, "node": node, "raw": None, "proposal": None, "outcome": None})
        outcome: NodeOutcome = final.get("outcome") or NodeOutcome("failed", "INTERNAL_FAILURE")
        await self.store.update_node(
            node.id,
            status=outcome.status,
            reason_code=outcome.reason,
            answer=outcome.answer,
            budget_spent=node.spent,
            budget_reserved=0,
            tool_calls=node.tool_calls,
            finished_at=_now(),
        )
        await self.span(
            ctx,
            f"node.{node.role}",
            "finish" if outcome.status == "completed" else "validate",
            outcome.status,
            started,
            mono,
            {"subject": node.subject, "depth": node.depth, "reason": outcome.reason or ""},
        )
        return outcome

    async def run_tree(self, ctx: RunContext, root: NodeState) -> NodeOutcome:
        await self.store.insert_node(
            {
                "id": root.id,
                "run_id": ctx.run_id,
                "parent_id": None,
                "depth": 0,
                "role": root.role,
                "subject": root.subject,
                "goal_preview": root.goal[:120],
                "status": "running",
                "reason_code": None,
                "budget_total": root.budget_total,
                "created_at": _now(),
                "finished_at": None,
            }
        )
        return await self.run_node(ctx, root)


class RunRunner:
    """Background execution with a capacity limit. The API returns 202 and clients poll the run."""

    def __init__(self, engine: DelegationEngine, max_concurrent: int):
        self.engine = engine
        self.max_concurrent = max_concurrent
        self._tasks: dict[str, asyncio.Task] = {}
        self._contexts: dict[str, RunContext] = {}

    @property
    def active(self) -> int:
        return len(self._tasks)

    def submit(self, run: dict[str, Any], goal: str, scenario: dict[str, Any], faults: list[dict[str, Any]]) -> None:
        if self.active >= self.max_concurrent:
            raise DomainError(429, "CAPACITY_EXHAUSTED", "Too many runs are active. Retry after a run finishes.")
        run_id = run["id"]
        ctx = RunContext(
            run_id=run_id,
            tenant_id=run["tenant_id"],
            idempotency_key=run["idempotency_key"],
            max_depth=run["max_depth"],
            max_fanout=run["max_fanout"],
            max_retries=run["max_retries"],
            deadline_at=time.monotonic() + run["deadline_seconds"],
            attempt_timeout=self.engine.settings.attempt_timeout_seconds,
            backoff_base=self.engine.settings.backoff_base_seconds,
            fault_injection=self.engine.settings.fault_injection,
            faults=faults,
            scripts={subject: [dict(item) for item in items] for subject, items in scenario["plans"].items()},
            planner=self.engine.planner,
            store=self.engine.store,
            engine=self.engine,
        )
        root = NodeState(
            id=str(uuid4()),
            parent_id=None,
            depth=0,
            role="manager",
            subject="root",
            goal=goal,
            budget_total=run["root_budget"],
            ancestors=("root",),
        )
        self._contexts[run_id] = ctx
        task = asyncio.create_task(self._execute(ctx, root, goal))
        self._tasks[run_id] = task
        task.add_done_callback(lambda _task, key=run_id: self._forget(key))

    def _forget(self, run_id: str) -> None:
        self._tasks.pop(run_id, None)
        self._contexts.pop(run_id, None)

    def cancel(self, run_id: str) -> bool:
        ctx = self._contexts.get(run_id)
        if ctx is None:
            return False
        ctx.cancel_requested = True
        return True

    async def _execute(self, ctx: RunContext, root: NodeState, goal: str) -> None:
        store = self.engine.store
        started = _now()
        begun = time.monotonic()
        await store.update_run(ctx.run_id, status="running", started_at=started)
        try:
            outcome = await self.engine.run_tree(ctx, root)
            stop = ctx.stop_code
            if stop:
                status, reason, code = "failed", termination_for(stop), stop
                answer = None
            elif outcome.status == "completed":
                status, reason, code, answer = "completed", "completed", None, outcome.answer
            else:
                status, reason, code = "failed", termination_for(outcome.reason), outcome.reason
                answer = None
            await store.update_run(
                ctx.run_id,
                status=status,
                termination_reason=reason,
                error_code=code,
                error_message=(f"Run ended: {reason}" if code else None),
                answer=answer,
                budget_spent=root.spent,
                tool_retries=ctx.tool_retries,
                finished_at=_now(),
            )
        except Exception:  # never leave a run stuck in running
            logger.exception("run_failed run_id=%s", ctx.run_id)
            await store.update_run(
                ctx.run_id,
                status="failed",
                termination_reason="internal_failure",
                error_code="INTERNAL_FAILURE",
                error_message="See server logs",
                finished_at=_now(),
            )
            reason = "internal_failure"
        runs_finished.labels(reason).inc()
        run_seconds.observe(time.monotonic() - begun)

    async def cancel_all(self) -> None:
        for ctx in self._contexts.values():
            ctx.cancel_requested = True
        tasks = list(self._tasks.values())
        if tasks:
            await asyncio.wait(tasks, timeout=5)


__all__ = ["DelegationEngine", "RunRunner", "termination_for", "DECISION_COST"]

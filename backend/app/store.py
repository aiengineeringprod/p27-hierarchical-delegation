"""Tenant-scoped persistence. Every read of a run is filtered by tenant; other tenants see 'not found'."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


def _row(mapping: Any) -> dict[str, Any]:
    data = dict(mapping)
    for key, value in list(data.items()):
        if key in {"id", "run_id", "parent_id", "node_id", "child_node_id", "parent_node_id"} and value is not None:
            data[key] = str(value)
    return data


class DelegationStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    async def _all(self, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        async with self.engine.connect() as connection:
            result = await connection.execute(text(sql), params)
            return [_row(row) for row in result.mappings().all()]

    async def _one(self, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
        rows = await self._all(sql, params)
        return rows[0] if rows else None

    async def _write(self, sql: str, params: dict[str, Any]) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(text(sql), params)

    # ---- runs --------------------------------------------------------------------------------
    async def insert_run(self, row: dict[str, Any]) -> None:
        await self._write(
            """INSERT INTO delegation_runs_v1 (id, tenant_id, caller_id, purpose, scenario, goal_hash, goal_preview,
               status, root_budget, max_depth, max_fanout, deadline_seconds, max_retries, idempotency_key, fingerprint,
               correlation_id, trace_id, created_at, updated_at)
               VALUES (:id, :tenant_id, :caller_id, :purpose, :scenario, :goal_hash, :goal_preview, 'queued',
               :root_budget, :max_depth, :max_fanout, :deadline_seconds, :max_retries, :idempotency_key,
               :fingerprint, :correlation_id, :trace_id, :created_at, :created_at)""",
            row,
        )

    async def get_run(self, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        return await self._one(
            "SELECT * FROM delegation_runs_v1 WHERE tenant_id = :tenant AND id = CAST(:id AS uuid)",
            {"tenant": tenant_id, "id": run_id},
        )

    async def list_runs(self, tenant_id: str, limit: int) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT * FROM delegation_runs_v1 WHERE tenant_id = :tenant ORDER BY created_at DESC LIMIT :limit",
            {"tenant": tenant_id, "limit": limit},
        )

    async def find_by_idempotency(self, tenant_id: str, key: str) -> dict[str, Any] | None:
        return await self._one(
            "SELECT * FROM delegation_runs_v1 WHERE tenant_id = :tenant AND idempotency_key = :key",
            {"tenant": tenant_id, "key": key},
        )

    async def update_run(self, run_id: str, **fields: Any) -> None:
        assignments = ", ".join(f"{name} = :{name}" for name in fields)
        await self._write(
            f"UPDATE delegation_runs_v1 SET {assignments}, updated_at = :now WHERE id = CAST(:id AS uuid)",
            {**fields, "now": datetime.now(UTC), "id": run_id},
        )

    async def request_cancel(self, tenant_id: str, run_id: str) -> None:
        await self._write(
            "UPDATE delegation_runs_v1 SET cancel_requested = true, updated_at = :now "
            "WHERE tenant_id = :tenant AND id = CAST(:id AS uuid)",
            {"tenant": tenant_id, "id": run_id, "now": datetime.now(UTC)},
        )

    async def reconcile_interrupted(self) -> int:
        async with self.engine.begin() as connection:
            result = await connection.execute(
                text(
                    """UPDATE delegation_runs_v1 SET status = 'failed', termination_reason = 'internal_failure',
                   error_code = 'RUN_INTERRUPTED', error_message = 'The service restarted during this run',
                   finished_at = :now, updated_at = :now WHERE status IN ('queued','running')"""
                ),
                {"now": datetime.now(UTC)},
            )
            await connection.execute(
                text(
                    """UPDATE delegation_nodes_v1 SET status = 'failed', reason_code = 'RUN_INTERRUPTED', 
                    finished_at = :now
                   WHERE status = 'running'"""
                ),
                {"now": datetime.now(UTC)},
            )
            return result.rowcount or 0

    async def runs_since(self, tenant_id: str, hours: int) -> list[dict[str, Any]]:
        since = datetime.now(UTC) - timedelta(hours=hours)
        return await self._all(
            "SELECT * FROM delegation_runs_v1 WHERE tenant_id = :tenant AND created_at >= :since",
            {"tenant": tenant_id, "since": since},
        )

    async def run_counts(self, run_id: str) -> dict[str, int]:
        rows = await self._all(
            """SELECT (SELECT count(*) FROM delegation_nodes_v1 WHERE run_id = CAST(:run AS uuid)) AS nodes,
                      (SELECT count(*) FROM delegation_hops_v1 WHERE run_id = CAST(:run AS uuid)
                         AND decision = 'accepted') AS accepted,
                      (SELECT count(*) FROM delegation_hops_v1 WHERE run_id = CAST(:run AS uuid)
                         AND decision = 'denied') AS denied,
                      (SELECT budget_spent FROM delegation_nodes_v1 WHERE run_id = CAST(:run AS uuid)
                         AND parent_id IS NULL) AS root_spent,
                      (SELECT budget_reserved FROM delegation_nodes_v1 WHERE run_id = CAST(:run AS uuid)
                         AND parent_id IS NULL) AS root_reserved""",
            {"run": run_id},
        )
        row = rows[0]
        return {
            "nodes": int(row["nodes"]),
            "accepted": int(row["accepted"]),
            "denied": int(row["denied"]),
            "root_spent": int(row["root_spent"] or 0),
            "root_reserved": int(row["root_reserved"] or 0),
        }

    async def insert_node(self, row: dict[str, Any]) -> None:
        await self._write(
            """INSERT INTO delegation_nodes_v1 (id, run_id, parent_id, depth, role, subject, goal_preview, status,
               reason_code, budget_total, budget_spent, budget_reserved, tool_calls, answer, created_at, finished_at)
               VALUES (CAST(:id AS uuid), CAST(:run_id AS uuid), CAST(:parent_id AS uuid), :depth, :role, :subject,
               :goal_preview, :status, :reason_code, :budget_total, 0, 0, 0, NULL, :created_at, :finished_at)""",
            {"parent_id": None, "reason_code": None, "finished_at": None, **row},
        )

    async def update_node(self, node_id: str, **fields: Any) -> None:
        assignments = ", ".join(f"{name} = :{name}" for name in fields)
        await self._write(
            f"UPDATE delegation_nodes_v1 SET {assignments} WHERE id = CAST(:id AS uuid)", {**fields, "id": node_id}
        )

    async def list_nodes(self, run_id: str) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT * FROM delegation_nodes_v1 WHERE run_id = CAST(:run AS uuid) ORDER BY created_at, id",
            {"run": run_id},
        )

    async def insert_hop(self, row: dict[str, Any]) -> None:
        await self._write(
            """INSERT INTO delegation_hops_v1 (run_id, tenant_id, hop_seq, parent_node_id, child_node_id, parent_depth,
               child_depth, child_role, subject, requested_budget, parent_available, granted_budget, decision,
               reason_code, created_at)
               VALUES (CAST(:run_id AS uuid), :tenant_id, :hop_seq, CAST(:parent_node_id AS uuid),
               CAST(:child_node_id AS uuid), :parent_depth, :child_depth, :child_role, :subject,
               :requested_budget, :parent_available, :granted_budget, :decision, :reason_code, :created_at)""",
            row,
        )

    async def list_hops(self, run_id: str) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT * FROM delegation_hops_v1 WHERE run_id = CAST(:run AS uuid) ORDER BY hop_seq", {"run": run_id}
        )

    async def hops_since(self, tenant_id: str, hours: int) -> list[dict[str, Any]]:
        since = datetime.now(UTC) - timedelta(hours=hours)
        return await self._all(
            "SELECT * FROM delegation_hops_v1 WHERE tenant_id = :tenant AND created_at >= :since",
            {"tenant": tenant_id, "since": since},
        )

    # ---- spans, audit, side effects ----------------------------------------------------------
    async def insert_span(self, row: dict[str, Any]) -> None:
        await self._write(
            """INSERT INTO delegation_spans_v1 (run_id, span_id, parent_span_id, seq, name, kind, status, started_at,
               duration_ms, attributes) VALUES (CAST(:run_id AS uuid), :span_id, :parent_span_id, :seq, :name, :kind,
               :status, :started_at, :duration_ms, CAST(:attributes AS jsonb))""",
            {**row, "attributes": json.dumps(row["attributes"], sort_keys=True, default=str)},
        )

    async def list_spans(self, run_id: str) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT * FROM delegation_spans_v1 WHERE run_id = CAST(:run AS uuid) ORDER BY seq", {"run": run_id}
        )

    async def insert_audit(self, row: dict[str, Any]) -> None:
        await self._write(
            """INSERT INTO delegation_audit_v1 (run_id, seq, node_id, action, actor, resource, policy_version, outcome,
               created_at) VALUES (CAST(:run_id AS uuid), :seq, CAST(:node_id AS uuid), :action, :actor, :resource,
               :policy_version, :outcome, :created_at)""",
            {"node_id": None, **row},
        )

    async def list_audit(self, run_id: str) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT * FROM delegation_audit_v1 WHERE run_id = CAST(:run AS uuid) ORDER BY seq", {"run": run_id}
        )

    async def audit_denials_since(self, tenant_id: str, hours: int) -> int:
        since = datetime.now(UTC) - timedelta(hours=hours)
        rows = await self._all(
            """SELECT count(*) AS n FROM delegation_audit_v1 a JOIN delegation_runs_v1 r ON r.id = a.run_id
               WHERE r.tenant_id = :tenant AND a.outcome = 'denied' AND a.created_at >= :since""",
            {"tenant": tenant_id, "since": since},
        )
        return int(rows[0]["n"]) if rows else 0

    async def side_effect_result(self, tenant_id: str, key: str, tool: str) -> dict[str, Any] | None:
        return await self._one(
            "SELECT result FROM delegation_side_effects_v1 WHERE tenant_id = :tenant AND "
            "idempotency_key = :key AND tool = :tool",
            {"tenant": tenant_id, "key": key, "tool": tool},
        )

"""Side-effecting publish. Idempotent: a repeated call with the same key returns the stored result."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text

from .base import ToolContext, ToolSpec


async def _run(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    if context.idempotency_scope is None:  # defensive: the policy gate already denies this case
        raise ValueError("publish requires an idempotency scope")
    summary = str(arguments.get("summary", ""))[:300]
    result = {"stored": True, "summary_chars": len(summary)}
    async with context.store.engine.begin() as connection:
        inserted = await connection.scalar(
            text(
                """
                INSERT INTO delegation_side_effects_v1 (tenant_id, idempotency_key, tool, result, created_at)
                VALUES (:tenant, :key, 'publish_summary', CAST(:result AS jsonb), :now)
                ON CONFLICT DO NOTHING RETURNING 1
                """
            ),
            {
                "tenant": context.tenant_id,
                "key": context.idempotency_scope,
                "result": _json(result),
                "now": datetime.now(UTC),
            },
        )
    return {**result, "deduplicated": inserted is None}


def _json(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value, sort_keys=True)


SPEC = ToolSpec(
    name="publish_summary",
    description="Publish a short summary. Side effect: needs the run's Idempotency-Key. Arguments: summary (string).",
    cost=1,
    side_effect=True,
    run=_run,
)

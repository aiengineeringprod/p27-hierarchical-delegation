"""Engine construction and schema. Created at startup with explicit SQL (no generated migrations)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

# Each statement runs separately (asyncpg rejects multi-statement prepared SQL).
SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS delegation_runs_v1 (
      id uuid PRIMARY KEY,
      tenant_id varchar(80) NOT NULL,
      caller_id varchar(80) NOT NULL,
      purpose varchar(200) NOT NULL,
      scenario varchar(64) NOT NULL,
      goal_hash char(64) NOT NULL,
      goal_preview varchar(120) NOT NULL,
      status varchar(16) NOT NULL CHECK (status IN ('queued','running','completed','failed')),
      termination_reason varchar(32),
      error_code varchar(64),
      error_message varchar(300),
      answer varchar(600),
      root_budget integer NOT NULL CHECK (root_budget BETWEEN 1 AND 500),
      max_depth integer NOT NULL CHECK (max_depth BETWEEN 1 AND 4),
      max_fanout integer NOT NULL CHECK (max_fanout BETWEEN 1 AND 8),
      deadline_seconds integer NOT NULL,
      max_retries integer NOT NULL,
      budget_spent integer NOT NULL DEFAULT 0,
      tool_retries integer NOT NULL DEFAULT 0,
      idempotency_key varchar(128),
      fingerprint char(64),
      correlation_id varchar(64) NOT NULL,
      trace_id char(32) NOT NULL,
      cancel_requested boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL,
      started_at timestamptz,
      finished_at timestamptz,
      updated_at timestamptz NOT NULL,
      CONSTRAINT uq_delegation_run_idempotency UNIQUE (tenant_id, idempotency_key)
    )
    """,
    "CREATE INDEX IF NOT EXISTS delegation_runs_tenant_created_idx ON delegation_runs_v1 (tenant_id, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS delegation_nodes_v1 (
      id uuid PRIMARY KEY,
      run_id uuid NOT NULL REFERENCES delegation_runs_v1(id) ON DELETE CASCADE,
      parent_id uuid,
      depth integer NOT NULL CHECK (depth >= 0),
      role varchar(16) NOT NULL CHECK (role IN ('manager','sub_manager','worker')),
      subject varchar(40) NOT NULL,
      goal_preview varchar(120) NOT NULL,
      status varchar(16) NOT NULL CHECK (status IN ('running','completed','failed','denied')),
      reason_code varchar(40),
      budget_total integer NOT NULL CHECK (budget_total >= 0),
      budget_spent integer NOT NULL DEFAULT 0,
      budget_reserved integer NOT NULL DEFAULT 0,
      tool_calls integer NOT NULL DEFAULT 0,
      answer varchar(600),
      created_at timestamptz NOT NULL,
      finished_at timestamptz
    )
    """,
    "CREATE INDEX IF NOT EXISTS delegation_nodes_run_idx ON delegation_nodes_v1 (run_id, created_at)",
    """
    CREATE TABLE IF NOT EXISTS delegation_hops_v1 (
      run_id uuid NOT NULL REFERENCES delegation_runs_v1(id) ON DELETE CASCADE,
      tenant_id varchar(80) NOT NULL,
      hop_seq integer NOT NULL,
      parent_node_id uuid NOT NULL,
      child_node_id uuid NOT NULL,
      parent_depth integer NOT NULL,
      child_depth integer NOT NULL,
      child_role varchar(16) NOT NULL,
      subject varchar(40) NOT NULL,
      requested_budget integer NOT NULL,
      parent_available integer NOT NULL,
      granted_budget integer NOT NULL,
      decision varchar(8) NOT NULL CHECK (decision IN ('accepted','denied')),
      reason_code varchar(40),
      created_at timestamptz NOT NULL,
      PRIMARY KEY (run_id, hop_seq)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS delegation_spans_v1 (
      run_id uuid NOT NULL REFERENCES delegation_runs_v1(id) ON DELETE CASCADE,
      span_id char(16) NOT NULL,
      parent_span_id char(16),
      seq integer NOT NULL,
      name varchar(64) NOT NULL,
      kind varchar(16) NOT NULL,
      status varchar(16) NOT NULL,
      started_at timestamptz NOT NULL,
      duration_ms integer NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
      attributes jsonb NOT NULL DEFAULT '{}',
      PRIMARY KEY (run_id, span_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS delegation_audit_v1 (
      id bigserial PRIMARY KEY,
      run_id uuid NOT NULL REFERENCES delegation_runs_v1(id) ON DELETE CASCADE,
      seq integer NOT NULL,
      node_id uuid,
      action varchar(64) NOT NULL,
      actor varchar(80) NOT NULL,
      resource varchar(120) NOT NULL,
      policy_version varchar(40) NOT NULL,
      outcome varchar(16) NOT NULL,
      created_at timestamptz NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS delegation_side_effects_v1 (
      tenant_id varchar(80) NOT NULL,
      idempotency_key varchar(200) NOT NULL,
      tool varchar(64) NOT NULL,
      result jsonb NOT NULL,
      created_at timestamptz NOT NULL,
      PRIMARY KEY (tenant_id, idempotency_key, tool)
    )
    """,
)


def create_engine_for(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_timeout=5,
        connect_args={"timeout": 5, "command_timeout": 10},
    )


async def initialize_schema(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        for statement in SCHEMA_STATEMENTS:
            await connection.execute(text(statement))


async def database_ready(engine: AsyncEngine) -> bool:
    async with engine.connect() as connection:
        return await connection.scalar(text("SELECT 1")) == 1

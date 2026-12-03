"""Shared fixtures. Integration tests run against a real PostgreSQL database (TEST_DATABASE_URL)."""

import os
from contextlib import asynccontextmanager

import httpx
import pytest
from sqlalchemy import text

from app.config import Settings
from app.contracts import Principal
from app.main import create_app

STEWARD = "steward-key-" + "x" * 30
OPERATOR = "operator-key-" + "x" * 29
READER = "reader-key-" + "x" * 31
PARTNER = "partner-key-" + "x" * 29
TENANT = "learning-lab"
PARTNER_TENANT = "partner-tenant"
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "postgresql+asyncpg://p27:p27@127.0.0.1:55451/p27_test")


def auth(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


def auth_keys() -> dict[str, Principal]:
    return {
        STEWARD: Principal(tenant_id=TENANT, caller_id="local-steward", role="steward"),
        OPERATOR: Principal(tenant_id=TENANT, caller_id="local-operator", role="operator"),
        READER: Principal(tenant_id=TENANT, caller_id="local-reader", role="reader"),
        PARTNER: Principal(tenant_id=PARTNER_TENANT, caller_id="partner-engineer", role="operator"),
    }


def make_settings(**overrides) -> Settings:
    values = {
        "database_url": TEST_DATABASE_URL,
        "auth_keys": auth_keys(),
        "provider": "fixture",
        "fault_injection": True,
        "attempt_timeout_seconds": 2.0,
        "backoff_base_seconds": 0.01,
    }
    values.update(overrides)
    return Settings(**values)


def run_body(
    scenario: str = "balanced-tree", *, tenant: str = TENANT, caller: str = "local-operator", **budget
) -> dict:
    limits = {"root_budget": 40, "max_depth": 2, "max_fanout": 3, "deadline_seconds": 20, "max_retries": 1}
    limits.update(budget)
    return {
        "tenant_id": tenant,
        "caller_id": caller,
        "purpose": "Exercise the delegation tree",
        "goal": "Answer how annual leave accrues",
        "scenario": scenario,
        "budget": limits,
    }


@asynccontextmanager
async def running_app(settings: Settings | None = None):
    """A FastAPI app with lifespan (schema created, tables emptied) and an in-process HTTP client."""
    app = create_app(settings or make_settings())
    async with app.router.lifespan_context(app):
        async with app.state.engine.begin() as connection:
            await connection.execute(text("TRUNCATE delegation_side_effects_v1, delegation_runs_v1 CASCADE"))
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=30) as http:
            yield http


@pytest.fixture
async def http():
    async with running_app() as client:
        yield client

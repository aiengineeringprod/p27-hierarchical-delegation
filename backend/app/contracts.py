"""Versioned API and domain contracts. Extra fields are rejected everywhere.

Model-generated proposals use the `Proposal` union, which forbids identity fields: tenant and caller
always come from the authenticated credential, never from model output.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

API_VERSION = "v1"
POLICY_VERSION = "delegation-policy-2026.12-v1"
TENANT_PATTERN = r"^[A-Za-z0-9._-]{1,80}$"
SUBJECT_PATTERN = r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"

# Hard ceilings enforced by the server regardless of request values.
MAX_DEPTH_CEILING = 4
MAX_FANOUT_CEILING = 8
MAX_ROOT_BUDGET = 500
DECISION_COST = 1  # every model proposal spends one budget unit before it is validated


class Role(StrEnum):
    READER = "reader"
    OPERATOR = "operator"
    STEWARD = "steward"


# Ordered from least to most privileged. Index comparison is the rule.
ROLE_ORDER: tuple[Role, ...] = (Role.READER, Role.OPERATOR, Role.STEWARD)


def role_at_least(role: str, required: str) -> bool:
    return ROLE_ORDER.index(Role(role)) >= ROLE_ORDER.index(Role(required))


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    tenant_id: str = Field(pattern=TENANT_PATTERN)
    caller_id: str = Field(pattern=r"^[A-Za-z0-9._@-]{1,80}$")
    role: Role


class TerminationReason(StrEnum):
    COMPLETED = "completed"
    BUDGET_EXHAUSTED = "budget_exhausted"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    POLICY_DENIED = "policy_denied"
    DEPENDENCY_FAILED = "dependency_failed"
    UNKNOWN_OUTCOME = "unknown_outcome"
    VALIDATION_FAILED = "validation_failed"
    INTERNAL_FAILURE = "internal_failure"


class ChildSpec(BaseModel):
    """One delegation the model proposes. The child role is restricted to the two non-root roles."""

    model_config = ConfigDict(extra="forbid")
    role: Literal["sub_manager", "worker"]
    subject: str = Field(pattern=SUBJECT_PATTERN, examples=["research-lead"])
    goal: str = Field(min_length=3, max_length=300)
    budget: int = Field(ge=1, le=MAX_ROOT_BUDGET)


class DelegateProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["delegate"]
    children: list[ChildSpec] = Field(min_length=1, max_length=8)


class ExecuteProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["execute"]
    tool: str = Field(pattern=r"^[a-z_]{3,40}$")
    arguments: dict[str, str | int | float] = Field(default_factory=dict, max_length=8)


class FinishProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["finish"]
    answer: str = Field(min_length=1, max_length=600)


Proposal = Annotated[DelegateProposal | ExecuteProposal | FinishProposal, Field(discriminator="action")]


class DelegationRequest(BaseModel):
    """Budget and shape limits for one run. The server caps every value."""

    model_config = ConfigDict(extra="forbid")
    root_budget: int = Field(default=40, ge=5, le=MAX_ROOT_BUDGET)
    max_depth: int = Field(default=2, ge=1, le=MAX_DEPTH_CEILING)
    max_fanout: int = Field(default=3, ge=1, le=MAX_FANOUT_CEILING)
    deadline_seconds: int = Field(default=20, ge=1, le=60)
    max_retries: int = Field(default=1, ge=0, le=3)


class RunCreate(BaseModel):
    """Request to start one hierarchical delegation run."""

    model_config = ConfigDict(extra="forbid")
    tenant_id: str = Field(pattern=TENANT_PATTERN, examples=["learning-lab"])
    caller_id: str = Field(pattern=r"^[A-Za-z0-9._@-]{1,80}$", examples=["local-operator"])
    purpose: str = Field(min_length=5, max_length=200, examples=["Plan a leave-policy answer"])
    goal: str = Field(min_length=5, max_length=500, examples=["Answer how annual leave accrues"])
    scenario: str = Field(default="balanced-tree", pattern=r"^[a-z0-9-]{3,64}$")
    budget: DelegationRequest = Field(default_factory=DelegationRequest)
    correlation_id: str | None = Field(default=None, max_length=64, pattern=r"^[\w.-]+$")


class CancelResponse(BaseModel):
    run_id: str
    cancel_requested: bool
    status: str


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


class BudgetLimits(BaseModel):
    root_budget: int
    max_depth: int
    max_fanout: int
    deadline_seconds: int
    max_retries: int


class RunView(BaseModel):
    id: str
    tenant_id: str
    caller_id: str
    purpose: str
    goal_preview: str
    scenario: str
    status: Literal["queued", "running", "completed", "failed"]
    termination_reason: str | None
    error_code: str | None
    error_message: str | None
    answer: str | None
    limits: BudgetLimits
    budget_spent: int
    budget_remaining: int
    nodes_total: int
    hops_accepted: int
    hops_denied: int
    idempotency_key: str | None
    correlation_id: str
    trace_id: str
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    policy_version: str


class NodeView(BaseModel):
    id: str
    parent_id: str | None
    depth: int
    role: str
    subject: str
    goal_preview: str
    status: Literal["running", "completed", "failed", "denied"]
    reason_code: str | None
    budget_total: int
    budget_spent: int
    budget_reserved: int
    budget_remaining: int
    tool_calls: int
    answer: str | None
    created_at: datetime
    finished_at: datetime | None


class HopView(BaseModel):
    hop_seq: int
    parent_node_id: str
    child_node_id: str
    parent_depth: int
    child_depth: int
    child_role: str
    subject: str
    requested_budget: int
    parent_available: int
    granted_budget: int
    decision: Literal["accepted", "denied"]
    reason_code: str | None
    created_at: datetime


class TreeView(BaseModel):
    run_id: str
    status: str
    root_node_id: str | None
    max_depth: int
    max_fanout: int
    nodes: list[NodeView]
    delegations: list[HopView]


class SpanView(BaseModel):
    span_id: str
    parent_span_id: str | None
    seq: int
    name: str
    kind: str
    status: str
    offset_ms: int
    duration_ms: int
    attributes: dict[str, Any]


class TraceView(BaseModel):
    run_id: str
    trace_id: str
    spans: list[SpanView]


class AuditEvent(BaseModel):
    seq: int
    node_id: str | None
    action: str
    actor: str
    resource: str
    policy_version: str
    outcome: Literal["allowed", "denied", "recorded", "flagged"]
    created_at: datetime


class SessionView(BaseModel):
    tenant_id: str
    caller_id: str
    role: Role
    provider: str
    fault_injection: bool
    policy_version: str
    api_version: str


class RoleView(BaseModel):
    name: str
    depth_rule: str
    may_delegate_to: list[str]
    tools: list[str]
    summary: str


class ToolView(BaseModel):
    name: str
    description: str
    cost: int
    side_effect: bool
    roles: list[str]


class ScenarioView(BaseModel):
    name: str
    description: str
    expected_reason: str
    node_count: int
    recommended: dict[str, Any]


class OpsSummary(BaseModel):
    window: str
    runs_total: int
    runs_running: int
    by_reason: dict[str, int]
    latency_ms: dict[str, float]
    hops_accepted: int
    hops_denied: int
    denials_by_reason: dict[str, int]
    budget_spent_total: int
    policy_denials: int
    tool_retries: int
    estimated_cost_usd: float

// Mirrors the backend contracts (backend/app/contracts.py). The UI never invents budget or tenant values.
export type Role = "reader" | "operator" | "steward";
export type RunStatus = "queued" | "running" | "completed" | "failed";
export type NodeStatus = "running" | "completed" | "failed" | "denied";
export type Decision = "accepted" | "denied";
export type Reason = string;

export type Session = {
  tenant_id: string; caller_id: string; role: Role; provider: string;
  fault_injection: boolean; policy_version: string; api_version: string;
};
export type Limits = {
  root_budget: number; max_depth: number; max_fanout: number; deadline_seconds: number; max_retries: number;
};
export type Run = {
  id: string; tenant_id: string; caller_id: string; purpose: string; goal_preview: string; scenario: string;
  status: RunStatus; termination_reason: Reason | null; error_code: string | null; error_message: string | null;
  answer: string | null; limits: Limits; budget_spent: number; budget_remaining: number; nodes_total: number;
  hops_accepted: number; hops_denied: number; idempotency_key: string | null; correlation_id: string;
  trace_id: string; cancel_requested: boolean; created_at: string; started_at: string | null;
  finished_at: string | null; policy_version: string;
};
export type NodeView = {
  id: string; parent_id: string | null; depth: number; role: string; subject: string; goal_preview: string;
  status: NodeStatus; reason_code: string | null; budget_total: number; budget_spent: number;
  budget_reserved: number; budget_remaining: number; tool_calls: number; answer: string | null;
  created_at: string; finished_at: string | null;
};
export type HopView = {
  hop_seq: number; parent_node_id: string; child_node_id: string; parent_depth: number; child_depth: number;
  child_role: string; subject: string; requested_budget: number; parent_available: number; granted_budget: number;
  decision: Decision; reason_code: string | null; created_at: string;
};
export type TreeView = {
  run_id: string; status: RunStatus; root_node_id: string | null; max_depth: number; max_fanout: number;
  nodes: NodeView[]; delegations: HopView[];
};
export type Span = {
  span_id: string; parent_span_id: string | null; seq: number; name: string; kind: string; status: string;
  offset_ms: number; duration_ms: number; attributes: Record<string, unknown>;
};
export type Trace = { run_id: string; trace_id: string; spans: Span[] };
export type AuditEvent = {
  seq: number; node_id: string | null; action: string; actor: string; resource: string; policy_version: string;
  outcome: "allowed" | "denied" | "recorded" | "flagged"; created_at: string;
};
export type RoleInfo = {
  name: string; depth_rule: string; may_delegate_to: string[]; tools: string[]; summary: string;
};
export type ToolInfo = {
  name: string; description: string; cost: number; side_effect: boolean; roles: string[];
};
export type ScenarioInfo = {
  name: string; description: string; expected_reason: string; node_count: number;
  recommended: Partial<Limits>;
};
export type OpsSummary = {
  window: string; runs_total: number; runs_running: number; by_reason: Record<string, number>;
  latency_ms: { p50: number; p95: number; p99: number }; hops_accepted: number; hops_denied: number;
  denials_by_reason: Record<string, number>; budget_spent_total: number; policy_denials: number;
  tool_retries: number; estimated_cost_usd: number;
};
export type ApiOperation = { path: string; method: string; summary: string };

export const isActive = (run: Pick<Run, "status">): boolean => run.status === "queued" || run.status === "running";

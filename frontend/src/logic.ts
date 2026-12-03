// Pure logic for the delegation tree, budgets and form validation. No React imports: unit-tested with Vitest.
import type { HopView, NodeView, Run } from "./types";

export type TreeNode = NodeView & { children: TreeNode[] };

const REASON_LABELS: Record<string, string> = {
  completed: "Completed",
  budget_exhausted: "Budget exhausted",
  timed_out: "Timed out",
  cancelled: "Cancelled",
  policy_denied: "Policy denied",
  dependency_failed: "Dependency failed",
  unknown_outcome: "Unknown outcome",
  validation_failed: "Proposal rejected",
  internal_failure: "Internal failure",
  ROLE_DELEGATION_DENIED: "Role may not delegate there",
  DEPTH_LIMIT_EXCEEDED: "Depth limit",
  FANOUT_LIMIT_EXCEEDED: "Fan-out limit",
  CYCLE_DETECTED: "Cycle detected",
  BUDGET_INHERITANCE_VIOLATION: "Budget above parent",
  BUDGET_EXHAUSTED: "Budget exhausted",
  TOOL_NOT_ALLOWED: "Tool not allowed for role",
  PROPOSAL_INVALID: "Proposal rejected",
  DEPENDENCY_TIMEOUT: "Dependency timeout",
  DEPENDENCY_UNAVAILABLE: "Dependency unavailable",
  UNKNOWN_REMOTE_OUTCOME: "Unknown remote outcome",
  SIDE_EFFECT_REQUIRES_IDEMPOTENCY_KEY: "Side effect needs a key",
  DEADLINE_EXCEEDED: "Deadline exceeded",
  RUN_CANCELLED: "Run cancelled",
  STEP_LIMIT_EXCEEDED: "Step limit",
  RUN_INTERRUPTED: "Interrupted by restart",
  INTERNAL_FAILURE: "Internal failure",
};

export function formatReason(reason: string | null | undefined): string {
  if (!reason) return "-";
  return REASON_LABELS[reason] ?? reason.replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
}

export function formatStatus(status: string): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

export function shortId(id: string): string {
  return id.slice(0, 8);
}

export function formatMs(value: number): string {
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${Math.round(value)} ms`;
}

export function inRange(value: number, min: number, max: number): boolean {
  return Number.isFinite(value) && value >= min && value <= max;
}

/** Nested tree from the flat node list. Orphans (parent not in the list) become roots, so nothing is hidden. */
export function buildForest(nodes: NodeView[]): TreeNode[] {
  const byId = new Map<string, TreeNode>();
  for (const node of nodes) byId.set(node.id, { ...node, children: [] });
  const roots: TreeNode[] = [];
  for (const node of nodes) {
    const current = byId.get(node.id);
    if (!current) continue;
    const parent = node.parent_id ? byId.get(node.parent_id) : undefined;
    if (parent) parent.children.push(current);
    else roots.push(current);
  }
  const order = (a: TreeNode, b: TreeNode) => a.created_at.localeCompare(b.created_at);
  const sortRecursive = (list: TreeNode[]) => {
    list.sort(order);
    list.forEach((child) => sortRecursive(child.children));
  };
  sortRecursive(roots);
  return roots;
}

export type BudgetShares = { spentPct: number; reservedPct: number; freePct: number };

/** Percent widths for a budget bar. Spent and reserved never exceed 100 in total. */
export function budgetShares(total: number, spent: number, reserved: number): BudgetShares {
  if (total <= 0) return { spentPct: 0, reservedPct: 0, freePct: 0 };
  const spentPct = clampPct((spent / total) * 100);
  const reservedPct = clampPct((reserved / total) * 100, 100 - spentPct);
  return { spentPct, reservedPct, freePct: Math.max(0, 100 - spentPct - reservedPct) };
}

function clampPct(value: number, max = 100): number {
  return Math.min(Math.max(0, value), max);
}

export type TreeSummary = {
  nodes: number; completed: number; failed: number; running: number; denied: number;
  accepted: number; deniedHops: number; maxDepth: number; spent: number;
};

export function summarizeTree(nodes: NodeView[], hops: HopView[]): TreeSummary {
  const summary: TreeSummary = {
    nodes: nodes.length, completed: 0, failed: 0, running: 0, denied: 0,
    accepted: 0, deniedHops: 0, maxDepth: 0, spent: 0,
  };
  for (const node of nodes) {
    if (node.status === "completed") summary.completed += 1;
    else if (node.status === "failed") summary.failed += 1;
    else if (node.status === "running") summary.running += 1;
    else if (node.status === "denied") summary.denied += 1;
    summary.maxDepth = Math.max(summary.maxDepth, node.depth);
  }
  for (const hop of hops) {
    if (hop.decision === "accepted") summary.accepted += 1;
    else summary.deniedHops += 1;
  }
  summary.spent = nodes.filter((node) => node.parent_id === null).reduce((sum, node) => sum + node.budget_spent, 0);
  return summary;
}

/**
 * Invariants the backend promises, checked on the client as a visible self-test.
 * Returns human-readable violations; an empty list means the tree is consistent.
 */
export function invariantViolations(nodes: NodeView[], hops: HopView[]): string[] {
  const problems: string[] = [];
  for (const node of nodes) {
    if (node.budget_spent + node.budget_reserved > node.budget_total) {
      problems.push(`${node.subject} spends more than its budget`);
    }
  }
  for (const hop of hops) {
    if (hop.decision === "accepted" && hop.granted_budget > hop.parent_available) {
      problems.push(`${hop.subject} was granted more than its parent had available`);
    }
    if (hop.decision === "accepted" && hop.child_depth > hop.parent_depth + 1) {
      problems.push(`${hop.subject} skipped a depth level`);
    }
  }
  return problems;
}

export function describeOutcome(run: Run): string {
  if (run.status === "completed") return `Completed. ${run.hops_accepted} delegations accepted, ${run.hops_denied} denied.`;
  if (run.status === "failed") return `Stopped: ${formatReason(run.termination_reason)}.`;
  return run.status === "queued" ? "Queued. Waiting for a free slot." : "Running. Delegations appear as they are checked.";
}

export function validateGoal(goal: string): string | null {
  if (goal.trim().length < 5) return "Goal must be at least 5 characters.";
  if (goal.length > 500) return "Goal must be 500 characters or fewer.";
  return null;
}

export function validatePurpose(purpose: string): string | null {
  if (purpose.trim().length < 5) return "Purpose must be at least 5 characters.";
  if (purpose.length > 200) return "Purpose must be 200 characters or fewer.";
  return null;
}

export type LimitForm = { rootBudget: number; maxDepth: number; maxFanout: number; deadline: number; retries: number };

export function limitProblem(limits: LimitForm): string | null {
  if (!inRange(limits.rootBudget, 5, 500)) return "Root budget must be 5 to 500 units.";
  if (!inRange(limits.maxDepth, 1, 4)) return "Max depth must be 1 to 4.";
  if (!inRange(limits.maxFanout, 1, 8)) return "Max fan-out must be 1 to 8.";
  if (!inRange(limits.deadline, 1, 60)) return "Deadline must be 1 to 60 seconds.";
  if (!inRange(limits.retries, 0, 3)) return "Retries must be 0 to 3.";
  return null;
}

import { describe, expect, test } from "vitest";
import {
  budgetShares, buildForest, formatReason, invariantViolations, limitProblem, summarizeTree, validateGoal,
  validatePurpose,
} from "./logic";
import type { HopView, NodeView } from "./types";

const node = (overrides: Partial<NodeView> & { id: string }): NodeView => ({
  parent_id: null, depth: 0, role: "manager", subject: "root", goal_preview: "g", status: "completed",
  reason_code: null, budget_total: 10, budget_spent: 0, budget_reserved: 0, budget_remaining: 10, tool_calls: 0,
  answer: null, created_at: "2026-12-03T10:00:00Z", finished_at: null, ...overrides,
});

const hop = (overrides: Partial<HopView>): HopView => ({
  hop_seq: 1, parent_node_id: "p", child_node_id: "c", parent_depth: 0, child_depth: 1, child_role: "worker",
  subject: "w", requested_budget: 4, parent_available: 9, granted_budget: 4, decision: "accepted",
  reason_code: null, created_at: "2026-12-03T10:00:00Z", ...overrides,
});

describe("buildForest", () => {
  test("nests children under their parent and keeps orphans visible as roots", () => {
    const forest = buildForest([
      node({ id: "r" }),
      node({ id: "a", parent_id: "r", depth: 1, role: "sub_manager", subject: "lead", created_at: "2026-12-03T10:00:01Z" }),
      node({ id: "b", parent_id: "a", depth: 2, role: "worker", subject: "leaf", created_at: "2026-12-03T10:00:02Z" }),
      node({ id: "orphan", parent_id: "missing", subject: "lost" }),
    ]);
    expect(forest.map((item) => item.id)).toEqual(["r", "orphan"]);
    expect(forest[0].children[0].children[0].subject).toBe("leaf");
  });

  test("orders siblings by creation time", () => {
    const forest = buildForest([
      node({ id: "r" }),
      node({ id: "late", parent_id: "r", depth: 1, created_at: "2026-12-03T10:00:09Z" }),
      node({ id: "early", parent_id: "r", depth: 1, created_at: "2026-12-03T10:00:01Z" }),
    ]);
    expect(forest[0].children.map((child) => child.id)).toEqual(["early", "late"]);
  });
});

describe("budgetShares", () => {
  test("splits a budget into spent, reserved and free without exceeding 100 percent", () => {
    expect(budgetShares(10, 2, 3)).toEqual({ spentPct: 20, reservedPct: 30, freePct: 50 });
  });

  test("a zero budget shows no fill", () => {
    expect(budgetShares(0, 0, 0)).toEqual({ spentPct: 0, reservedPct: 0, freePct: 0 });
  });

  test("overspend is clamped rather than overflowing the bar", () => {
    const shares = budgetShares(10, 12, 5);
    expect(shares.spentPct).toBe(100);
    expect(shares.reservedPct).toBe(0);
    expect(shares.freePct).toBe(0);
  });
});

describe("summarizeTree and invariants", () => {
  test("counts statuses, accepted and denied hops, and the root spend", () => {
    const nodes = [
      node({ id: "r", budget_spent: 13 }),
      node({ id: "a", parent_id: "r", depth: 1, status: "denied", reason_code: "CYCLE_DETECTED" }),
      node({ id: "b", parent_id: "r", depth: 2, status: "failed" }),
      node({ id: "c", parent_id: "r", depth: 1, status: "running" }),
    ];
    const hops = [hop({ decision: "accepted" }), hop({ hop_seq: 2, decision: "denied", reason_code: "CYCLE_DETECTED" })];
    const summary = summarizeTree(nodes, hops);
    expect(summary).toMatchObject({ nodes: 4, denied: 1, failed: 1, running: 1, accepted: 1, deniedHops: 1, maxDepth: 2, spent: 13 });
  });

  test("a consistent tree reports no violations", () => {
    expect(invariantViolations([node({ id: "r", budget_spent: 4, budget_total: 10 })], [hop({})])).toEqual([]);
  });

  test("overspend and over-granted children are reported", () => {
    const problems = invariantViolations(
      [node({ id: "r", budget_spent: 11, budget_total: 10 })],
      [hop({ granted_budget: 9, parent_available: 4 })],
    );
    expect(problems).toHaveLength(2);
  });
});

describe("formatting and validation", () => {
  test("reason codes map to plain labels", () => {
    expect(formatReason("DEPTH_LIMIT_EXCEEDED")).toBe("Depth limit");
    expect(formatReason("timed_out")).toBe("Timed out");
    expect(formatReason(null)).toBe("-");
  });

  test("goal and purpose length boundaries", () => {
    expect(validateGoal("abcd")).not.toBeNull();
    expect(validateGoal("abcde")).toBeNull();
    expect(validateGoal("a".repeat(501))).not.toBeNull();
    expect(validatePurpose("abcde")).toBeNull();
  });

  test("budget limit boundaries match the backend ceilings", () => {
    const base = { rootBudget: 40, maxDepth: 2, maxFanout: 3, deadline: 20, retries: 1 };
    expect(limitProblem(base)).toBeNull();
    expect(limitProblem({ ...base, rootBudget: 4 })).not.toBeNull();
    expect(limitProblem({ ...base, rootBudget: 5 })).toBeNull();
    expect(limitProblem({ ...base, maxDepth: 5 })).not.toBeNull();
    expect(limitProblem({ ...base, maxDepth: 4 })).toBeNull();
    expect(limitProblem({ ...base, maxFanout: 9 })).not.toBeNull();
    expect(limitProblem({ ...base, retries: 4 })).not.toBeNull();
  });
});

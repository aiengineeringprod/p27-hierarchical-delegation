import { useMemo } from "react";
import { budgetShares, buildForest, formatReason, formatStatus } from "./logic";
import type { TreeNode } from "./logic";
import type { HopView, NodeView } from "./types";

const ROLE_LABELS: Record<string, string> = { manager: "Manager", sub_manager: "Sub-manager", worker: "Worker" };

export function BudgetBar({ total, spent, reserved }: { total: number; spent: number; reserved: number }) {
  const shares = budgetShares(total, spent, reserved);
  return <div className="budget-bar" role="img"
    aria-label={`${spent} spent, ${reserved} reserved, of ${total} units`}>
    <div className="budget-track">
      <span className="seg seg-spent" style={{ width: `${shares.spentPct}%` }} />
      <span className="seg seg-reserved" style={{ width: `${shares.reservedPct}%` }} />
    </div>
    <small>{spent} spent{reserved ? `, ${reserved} reserved` : ""} / {total}</small>
  </div>;
}

function TreeBranch({ node, hopByChild }: { node: TreeNode; hopByChild: Map<string, HopView> }) {
  const hop = hopByChild.get(node.id);
  const live = node.status === "running";
  return <li className={`tree-item ${live ? "edge-live" : ""}`}>
    <article className={`tree-node status-${node.status} ${live ? "node-live" : ""}`} data-testid="tree-node"
      data-subject={node.subject} data-status={node.status}>
      <header className="tree-head">
        <span className={`role-chip role-${node.role}`}>{ROLE_LABELS[node.role] ?? node.role}</span>
        <strong>{node.subject}</strong>
      </header>
      <p className="tree-goal">{node.goal_preview}</p>
      <BudgetBar total={node.budget_total} spent={node.budget_spent} reserved={node.budget_reserved} />
      <footer className="tree-foot">
        <span className={`status status-${node.status}`}><span />{formatStatus(node.status)}</span>
        {node.reason_code && <small className="reason">{formatReason(node.reason_code)}</small>}
        {node.tool_calls > 0 && <small>{node.tool_calls} tool call{node.tool_calls === 1 ? "" : "s"}</small>}
      </footer>
      {hop && <small className="hop-note">Hop {hop.hop_seq}: asked {hop.requested_budget}, parent had {hop.parent_available}, granted {hop.granted_budget}</small>}
    </article>
    {node.children.length > 0 && <ul className="tree-children">
      {node.children.map((child) => <TreeBranch key={child.id} node={child} hopByChild={hopByChild} />)}
    </ul>}
  </li>;
}

export default function DelegationTree({ nodes, hops, animate }: { nodes: NodeView[]; hops: HopView[]; animate: boolean }) {
  const forest = useMemo(() => buildForest(nodes), [nodes]);
  const hopByChild = useMemo(() => new Map(hops.map((hop) => [hop.child_node_id, hop])), [hops]);
  if (forest.length === 0) {
    return <div className="empty"><h3>No tree yet</h3><p>Start a run and the root manager's delegations appear here.</p></div>;
  }
  return <div className={`tree-scroll ${animate ? "" : "static"}`} role="tree" aria-label="Delegation tree">
    <ul className="tree-root">{forest.map((root) => <TreeBranch key={root.id} node={root} hopByChild={hopByChild} />)}</ul>
  </div>;
}

/** Inline SVG schematic of the delegation loop. Animation is CSS only and stops under prefers-reduced-motion. */
export function DelegationInfographic({ animate }: { animate: boolean }) {
  const steps = [["Propose", "Model returns JSON"], ["Validate", "Schema and identity"], ["Guard", "Role, depth, fan-out, cycle"], ["Reserve", "Budget from parent"], ["Settle", "Spend charged back"]];
  return <svg className={`infographic delegation-loop ${animate ? "" : "static"}`} viewBox="0 0 900 190" role="img"
    aria-label="Delegation loop: propose, validate, guard, reserve, settle">
    <path className="loop-rail" d="M60 80 H840" />
    {animate && <circle className="loop-dot" r="7"><animateMotion dur="5s" repeatCount="indefinite" path="M60 80 H840" /></circle>}
    {steps.map(([title, caption], index) => {
      const x = 60 + index * 195;
      return <g key={title} className="loop-node" style={{ animationDelay: `${index * 0.12}s` }}>
        <circle cx={x} cy="80" r="30" />
        <text x={x} y="85" textAnchor="middle">{index + 1}</text>
        <text x={x} y="134" textAnchor="middle" className="loop-title">{title}</text>
        <text x={x} y="152" textAnchor="middle" className="loop-caption">{caption}</text>
      </g>;
    })}
  </svg>;
}

/** Depth columns with the budget shrinking as it is passed down. */
export function DepthBudgetInfographic() {
  const levels = [["Depth 0", "Manager", "40 units"], ["Depth 1", "Sub-manager", "14 units"], ["Depth 2", "Worker", "5 units"]];
  return <svg className="infographic depth-budget" viewBox="0 0 900 200" role="img"
    aria-label="Depth columns: budget shrinks from 40 to 14 to 5 units as depth increases">
    {levels.map(([depth, role, budget], index) => {
      const x = 40 + index * 300;
      const width = 220 - index * 70;
      return <g key={depth} className="depth-col" style={{ animationDelay: `${index * 0.15}s` }}>
        <rect x={x} y="30" width="240" height="120" rx="10" className="depth-frame" />
        <rect x={x + 10} y="110" width={width} height="26" rx="6" className="depth-budget-bar" />
        <text x={x + 12} y="60" className="depth-label">{depth}</text>
        <text x={x + 12} y="86" className="depth-role">{role}</text>
        <text x={x + 12} y="104" className="depth-budget-text">{budget}</text>
      </g>;
    })}
    <text x="450" y="185" textAnchor="middle" className="depth-note">A child never receives more than its parent had available.</text>
  </svg>;
}

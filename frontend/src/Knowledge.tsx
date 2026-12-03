import { ArrowRight, BookOpen, CheckCircle2, Code2, Gauge, Layers, ShieldCheck } from "lucide-react";
import { DelegationInfographic, DepthBudgetInfographic } from "./DelegationTree";
import { glossary, tools } from "./knowledge-data";
import { prefersReducedMotion } from "./motion";

export const CODE_TABS: [string, string][] = [
  ["graph", "Per-node LangGraph: propose, validate, act, delegate, finish"],
  ["context", "Run and node state: budgets, stop codes and fault scripts"],
  ["runner", "Delegation engine: hops, reservations, settlement and the run runner"],
  ["manager", "Role file: the root manager (depth 0 only)"],
  ["sub_manager", "Role file: sub-managers own a branch"],
  ["worker", "Role file: leaf workers"],
  ["guards", "Deterministic hop guards in fixed order"],
  ["validate", "Proposal validation and untrusted-output screening"],
  ["budget", "Budget arithmetic (pure functions)"],
  ["store", "Tenant-scoped persistence"],
  ["tools", "Tool registry and least-privilege gating"],
  ["api", "HTTP routes, roles and error envelope"],
];

export function Architecture() {
  return <div className="architecture" aria-label="Propose, check each hop, reserve, run child, settle">
    {[["01", "Propose", "Planner returns JSON only"], ["02", "Check hop", "Role, depth, fan-out, cycle, budget"],
      ["03", "Reserve", "Child budget leaves the parent's pool"], ["04", "Settle", "Spend charged, rest released"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
      </div>)}
  </div>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  const animate = !prefersReducedMotion();
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P27</span>
      <h1>{page}</h1><p>Supervisor trees with explicit depth, fan-out and budget limits, and a record of every hop.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">THEME / MULTI-AGENT</span>
        <h2>Delegate down the tree.<br />Never grant more than you hold.</h2>
        <p>A root manager splits the goal. Sub-managers own branches and workers do the leaf tasks. Every hop is checked by fixed guards and recorded, and budget only flows down through reservations.</p></div>
        <Gauge size={100} strokeWidth={1} /></article>
      <DelegationInfographic animate={animate} />
      <div className="knowledge-grid">
        <article className="card"><Layers className="teal" /><h2>Depth and fan-out</h2>
          <p>The root is depth 0. A child past max_depth or past the fan-out limit is refused with a stable code, and the refusal is kept as a node with zero budget.</p></article>
        <article className="card"><BookOpen className="teal" /><h2>Budget inheritance</h2>
          <p>A child may ask for at most what its parent has available. Granted units are reserved, then settled against actual spend, and the unused part returns to the parent.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>Cycles and roles</h2>
          <p>A subject already on the path from the root is a cycle. Workers are leaves. No role may create another root manager.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Every hop is a record</h2>
          <p>Accepted and denied hops are both stored as delegation records with requested and granted budget, the parent's available budget and the reason.</p></article>
      </div>
      <DepthBudgetInfographic />
      <Architecture />
      <div className="card scenario-note"><Gauge className="teal" /><div><h2>Replay the scenarios</h2>
        <p>Each versioned scenario replays a fixed tree with fixed faults. Use the Delegation Lab to watch the depth-limit, budget-inheritance and cycle scenarios, then run eval/run_scenarios.py to compare reasons.</p></div></div>
    </>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend source files, read from the API. Configuration and secrets are never exposed.</p></div></div>
      <div className="tabs" role="tablist">{CODE_TABS.map(([name]) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}</button>)}</div>
      <div className="code-caption">{CODE_TABS.find(([name]) => name === module)?.[1]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}

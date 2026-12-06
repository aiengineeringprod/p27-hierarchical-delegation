import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, BookOpen, Braces, ChevronRight, CircleHelp, Code2, ExternalLink, Layers, ListTree,
  LogOut, Network, Play, ShieldCheck, Square, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import DelegationTree, { BudgetBar } from "./DelegationTree";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import {
  describeOutcome, formatMs, formatReason, formatStatus, invariantViolations, limitProblem, shortId,
  summarizeTree, validateGoal, validatePurpose,
} from "./logic";
import { prefersReducedMotion } from "./motion";
import { isActive } from "./types";
import type {
  ApiOperation, AuditEvent, HopView, NodeView, OpsSummary, Reason, Role, RoleInfo, Run, ScenarioInfo, Session,
  ToolInfo, Trace, TreeView,
} from "./types";

const KNOWLEDGE_PAGES: { label: string; icon: LucideIcon }[] = [
  { label: "About this Project", icon: BookOpen },
  { label: "From the Book", icon: BookOpen },
  { label: "Code Explained", icon: Code2 },
  { label: "Tools & Frameworks", icon: Layers },
  { label: "Term Glossary", icon: BookOpen },
  { label: "API Explorer", icon: Braces },
];
const WRITER_ROLES: Role[] = ["operator", "steward"];
const DEFAULT_LIMITS = { rootBudget: 40, maxDepth: 2, maxFanout: 3, deadline: 20, retries: 1 };

const message = (failure: unknown, fallback: string) => (failure instanceof Error ? failure.message : fallback);

function Badge({ status, reason }: { status: string; reason?: Reason | null }) {
  const tone = reason === "completed" ? "completed" : status === "failed" ? "failed" : status;
  return <span className={`status status-${tone}`}><span />{reason ? formatReason(reason) : formatStatus(status)}</span>;
}

function HopTable({ hops, nodes }: { hops: HopView[]; nodes: NodeView[] }) {
  const subjectOf = (id: string) => nodes.find((node) => node.id === id)?.subject ?? shortId(id);
  if (hops.length === 0) return <p className="muted">No delegations were checked yet.</p>;
  return <div className="table-scroll"><table className="hop-table"><thead><tr>
    <th>#</th><th>Parent</th><th>Child</th><th>Depth</th><th>Asked</th><th>Parent had</th><th>Granted</th><th>Decision</th>
  </tr></thead><tbody>{hops.map((hop) => <tr key={hop.hop_seq} className={hop.decision === "denied" ? "row-denied" : ""}>
    <td>{hop.hop_seq}</td><td>{subjectOf(hop.parent_node_id)}</td>
    <td><code>{hop.subject}</code><small>{hop.child_role.replace("_", "-")}</small></td>
    <td>{hop.parent_depth} to {hop.child_depth}</td><td>{hop.requested_budget}</td><td>{hop.parent_available}</td>
    <td>{hop.granted_budget}</td>
    <td><span className={`decision decision-${hop.decision}`}>{hop.decision}</span>
      {hop.reason_code && <small>{formatReason(hop.reason_code)}</small>}</td>
  </tr>)}</tbody></table></div>;
}

function RunDetail({ run, tree, trace, audit, writer, onCancel, animate }: {
  run: Run; tree: TreeView | null; trace: Trace | null; audit: AuditEvent[]; writer: boolean;
  onCancel: (id: string) => void; animate: boolean;
}) {
  const active = isActive(run);
  const nodes = tree?.nodes ?? [];
  const hops = tree?.delegations ?? [];
  const summary = summarizeTree(nodes, hops);
  const problems = invariantViolations(nodes, hops);
  return <>
    <div className="card-heading"><div><span className="eyebrow">RUN {shortId(run.id)} / {run.scenario}</span>
      <h2>{run.goal_preview}</h2></div><Badge status={run.status} reason={run.termination_reason} /></div>
    <p className="outcome-line" role="status">{describeOutcome(run)}</p>
    <div className="chip-row">
      <span className="chip"><strong>{summary.nodes}</strong> nodes</span>
      <span className="chip chip-ok"><strong>{summary.accepted}</strong> accepted</span>
      <span className="chip chip-deny"><strong>{summary.deniedHops}</strong> denied</span>
      <span className="chip"><strong>depth {summary.maxDepth}</strong> of {run.limits.max_depth}</span>
      <span className="chip"><strong>fan-out</strong> {run.limits.max_fanout}</span>
    </div>
    <h3 className="sub-heading">Delegation tree</h3>
    <DelegationTree nodes={nodes} hops={hops} animate={animate && active} />
    <h3 className="sub-heading">Root budget</h3>
    <div className="root-budget"><BudgetBar total={run.limits.root_budget} spent={run.budget_spent} reserved={0} />
      <small className="muted">{run.budget_remaining} units left at the root. Children are granted only from the parent's available units.</small></div>
    {problems.length > 0 && <div className="error-banner" role="alert">Invariant check failed: {problems.join("; ")}</div>}
    <div className="receipt-footer"><span>Trace {run.trace_id.slice(0, 16)} / correlation {run.correlation_id.slice(0, 12)}</span>
      {active && writer && <button className="danger small" onClick={() => onCancel(run.id)}><Square size={12} /> Cancel</button>}</div>
    {run.answer && <div className="answer-box"><span className="eyebrow">ROOT ANSWER / BUILT FROM CHILD RESULTS</span><p>{run.answer}</p></div>}
    <h3 className="sub-heading">Delegation records</h3>
    <HopTable hops={hops} nodes={nodes} />
    <div className="knowledge-grid detail-grid">
      <article className="card"><h3><ShieldCheck size={14} /> Audit</h3>
        {audit.length === 0 ? <p className="muted">No audit events yet.</p> :
          <ul className="evidence-list">{audit.slice(-14).map((event) => <li key={`${event.seq}-${event.action}`}>
            <span className={`audit-dot audit-${event.outcome}`} />
            <div><strong>{event.action}</strong><small>{event.actor} / {event.resource} / {event.outcome}</small></div></li>)}</ul>}
      </article>
      <article className="card"><h3><ListTree size={14} /> Spans</h3>
        {(trace?.spans.length ?? 0) === 0 ? <p className="muted">No spans yet.</p> :
          <ul className="evidence-list">{(trace?.spans ?? []).slice(-14).map((span) => <li key={span.seq}>
            <span className={`span-status span-${span.status}`}>{span.status}</span>
            <div><strong>{span.name}</strong><small>{span.kind} / {span.duration_ms} ms</small></div></li>)}</ul>}
        <p className="muted">Usage: {run.nodes_total} nodes, {run.hops_accepted} accepted hops, {run.hops_denied} denied hops, {run.budget_spent} units spent.</p>
      </article>
    </div>
    {!writer && <p className="muted">Your role can read runs but not start or cancel them.</p>}
  </>;
}

function RunsTable({ runs, selectedId, onSelect }: { runs: Run[]; selectedId: string; onSelect: (id: string) => void }) {
  if (runs.length === 0) return <div className="empty"><Activity /><h3>No runs yet</h3><p>Start one in the Delegation Lab to see its tree.</p></div>;
  return <table><thead><tr><th>Run</th><th>Status</th><th>Nodes</th><th>Hops</th><th>Budget</th><th>Started</th></tr></thead><tbody>
    {runs.map((run) => <tr key={run.id} className={run.id === selectedId ? "selected-row" : ""}>
      <td><button className="text-button" onClick={() => onSelect(run.id)}>{run.goal_preview}</button><small>{shortId(run.id)} / {run.scenario}</small></td>
      <td><Badge status={run.status} reason={run.termination_reason} />{run.error_code && <small>{run.error_code}</small>}</td>
      <td>{run.nodes_total}</td>
      <td>{run.hops_accepted} / {run.hops_denied} denied</td>
      <td>{run.budget_spent} / {run.limits.root_budget}</td>
      <td>{new Date(run.created_at).toLocaleTimeString()}</td>
    </tr>)}</tbody></table>;
}

export default function App() {
  const [page, setPage] = useState("Delegation Lab");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [tree, setTree] = useState<TreeView | null>(null);
  const [trace, setTrace] = useState<Trace | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [roles, setRoles] = useState<RoleInfo[]>([]);
  const [ops, setOps] = useState<OpsSummary | null>(null);
  const [purpose, setPurpose] = useState("Plan an annual-leave answer");
  const [goal, setGoal] = useState("Answer how annual leave accrues");
  const [scenario, setScenario] = useState("balanced-tree");
  const [limits, setLimits] = useState(DEFAULT_LIMITS);
  const [module, setModule] = useState("graph");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);
  const animate = !prefersReducedMotion();

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = response.status === 204 ? null : await response.json();
    if (!response.ok) throw new Error(`${data?.error?.code || response.status}: ${data?.error?.message || "Request failed"}`);
    return data as T;
  }, [key]);

  // Run list: fast polling while anything is active, slow otherwise.
  useEffect(() => {
    if (!session) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      let active = false;
      try {
        const result = await api<Run[]>("/api/v1/runs?limit=30");
        if (!disposed) { setRuns(result); active = result.some(isActive); }
      } catch (failure) { if (!disposed) setError(message(failure, "Run refresh failed")); }
      if (!disposed) timer = setTimeout(() => { void tick(); }, active ? 800 : 1500);
    };
    void tick();
    return () => { disposed = true; clearTimeout(timer); };
  }, [api, session]);

  const selectedRun = runs.find((run) => run.id === selectedId) ?? runs[0];
  const selectedActive = selectedRun ? isActive(selectedRun) : false;
  const selectedRunId = selectedRun?.id;

  // Selected run: tree, trace and audit follow the run until it finishes.
  useEffect(() => {
    if (!session || !selectedRunId) { setTree(null); setTrace(null); setAudit([]); return; }
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const [nextTree, spans, events] = await Promise.all([
          api<TreeView>(`/api/v1/runs/${selectedRunId}/tree`),
          api<Trace>(`/api/v1/runs/${selectedRunId}/trace`),
          api<AuditEvent[]>(`/api/v1/runs/${selectedRunId}/audit`),
        ]);
        if (!disposed) { setTree(nextTree); setTrace(spans); setAudit(events); }
      } catch (failure) { if (!disposed) setError(message(failure, "Tree refresh failed")); }
      if (!disposed && selectedActive) timer = setTimeout(() => { void load(); }, 500);
    };
    void load();
    return () => { disposed = true; clearTimeout(timer); };
  }, [api, session, selectedRunId, selectedActive]);

  useEffect(() => {
    if (!session) return;
    api<ScenarioInfo[]>("/api/v1/scenarios").then(setScenarios).catch((failure: unknown) => setError(message(failure, "Scenarios unavailable")));
    api<ToolInfo[]>("/api/v1/tools").then(setTools).catch((failure: unknown) => setError(message(failure, "Tools unavailable")));
    api<RoleInfo[]>("/api/v1/roles").then(setRoles).catch((failure: unknown) => setError(message(failure, "Roles unavailable")));
  }, [api, session]);

  useEffect(() => {
    if (page !== "Operations" || !session) return;
    let disposed = false;
    const load = () => api<OpsSummary>("/api/v1/ops/summary").then((summary) => { if (!disposed) setOps(summary); })
      .catch((failure: unknown) => { if (!disposed) setError(message(failure, "Summary unavailable")); });
    void load();
    const timer = setInterval(() => { void load(); }, 4000);
    return () => { disposed = true; clearInterval(timer); };
  }, [api, page, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => { if (!disposed) setSource(result.source); })
      .catch((failure: unknown) => { if (!disposed) setError(message(failure, "Source loading failed")); });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    api<{ paths: Record<string, Record<string, { summary?: string }>> }>("/openapi.json").then((schema) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post", "delete"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => { if (!disposed) setError(message(failure, "OpenAPI loading failed")); });
    return () => { disposed = true; };
  }, [api, page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(message(failure, "Connection failed")); }
    finally { setBusy(false); }
  };

  const start = async (event: FormEvent) => {
    event.preventDefault();
    if (!session) return;
    const problem = validateGoal(goal) ?? validatePurpose(purpose) ?? limitProblem({
      rootBudget: limits.rootBudget, maxDepth: limits.maxDepth, maxFanout: limits.maxFanout,
      deadline: limits.deadline, retries: limits.retries,
    });
    if (problem) { setError(problem); return; }
    setBusy(true); setError("");
    try {
      const run = await api<Run>("/api/v1/runs", {
        method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          tenant_id: session.tenant_id, caller_id: session.caller_id, purpose, goal, scenario,
          budget: {
            root_budget: limits.rootBudget, max_depth: limits.maxDepth, max_fanout: limits.maxFanout,
            deadline_seconds: limits.deadline, max_retries: limits.retries,
          },
        }),
      });
      setSelectedId(run.id);
      setRuns((previous) => [run, ...previous.filter((item) => item.id !== run.id)]);
    } catch (failure) { setError(message(failure, "Run could not start")); }
    finally { setBusy(false); }
  };

  const applyRecommended = (name: string) => {
    const found = scenarios.find((item) => item.name === name);
    setScenario(name);
    if (!found) return;
    const r = found.recommended;
    setLimits({
      rootBudget: r.root_budget ?? DEFAULT_LIMITS.rootBudget, maxDepth: r.max_depth ?? DEFAULT_LIMITS.maxDepth,
      maxFanout: r.max_fanout ?? DEFAULT_LIMITS.maxFanout, deadline: r.deadline_seconds ?? DEFAULT_LIMITS.deadline,
      retries: r.max_retries ?? DEFAULT_LIMITS.retries,
    });
  };

  const cancel = async (id: string) => {
    try {
      await api(`/api/v1/runs/${id}/cancel`, { method: "POST" });
    } catch (failure) { setError(message(failure, "Cancellation failed")); }
  };

  const writer = session ? WRITER_ROLES.includes(session.role as Role) : false;
  const activeCount = runs.filter(isActive).length;
  const lastFinished = runs.find((run) => !isActive(run));
  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;
  const detail = selectedRun ? <RunDetail run={selectedRun} tree={tree} trace={trace} audit={audit} writer={writer}
    onCancel={(id) => { void cancel(id); }} animate={animate} /> : null;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Network size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">27</span><div>Hierarchical Delegation<small>Volume 05 / Project 27</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {nav("Delegation Lab", Play)}{nav("Runs", ListTree)}{nav("Operations", Activity)}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {KNOWLEDGE_PAGES.map(({ label, icon }) => nav(label, icon, true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} / ${session.role}` : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setRuns([]); setSelectedId(""); setTree(null); setTrace(null); setAudit([]); setOps(null);
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P27</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Tenant-scoped, deny by default</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your learning workspace</strong><p>Use the key from your local .env (P27_OPERATOR_KEY or P27_READER_KEY). The key stays in memory and is cleared on refresh.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {page === "Delegation Lab" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">PROJECT 27 / SUPERVISOR TREE</span><h1>Delegate a goal. Watch every hop.</h1>
            <p>Choose a scenario and its limits. The tree grows as each hop is checked: accepted hops fill budget, denied hops show the guard that refused them.</p></div>
            <span className="chapter-tag"><Network size={14} /> {session?.provider === "azure" ? "Azure OpenAI" : "Fixture planner"}</span></div>
          <div className="stat-grid">
            {[["RUNS", String(runs.length).padStart(2, "0"), "Visible to your tenant", ListTree],
              ["ACTIVE", String(activeCount), activeCount ? "Nodes pulse while running" : "Nothing running", Activity],
              ["LAST REASON", lastFinished ? formatReason(lastFinished.termination_reason) : "-", lastFinished ? lastFinished.scenario : "No finished run", ShieldCheck],
              ["POLICY", session?.policy_version ?? "-", session ? `Role ${session.role}` : "Connect first", Braces]].map(([label, value, caption, Icon]) => {
              const MetricIcon = Icon as LucideIcon;
              return <article className="stat-card" key={String(label)}><span>{String(label)}<MetricIcon size={16} /></span><strong>{String(value)}</strong><small>{String(caption)}</small></article>;
            })}
          </div>
          <div className="lab-grid">
            <article className="card configuration">
              <div className="card-heading"><div><span className="eyebrow">01 / DELEGATE</span><h2>Start a delegation run</h2></div><Play size={20} className="teal" /></div>
              {!writer && session && <div className="notice">Your role ({session.role}) can read runs but not start them. Use an operator key.</div>}
              <form onSubmit={(event) => { void start(event); }} className="ingest-form">
                <label>Goal<textarea aria-label="Goal" rows={3} maxLength={500} value={goal} onChange={(event) => setGoal(event.target.value)} /></label>
                <div className="form-grid">
                  <label>Purpose<input aria-label="Purpose" value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
                  <label>Scenario<select aria-label="Scenario" value={scenario} onChange={(event) => applyRecommended(event.target.value)}>
                    {scenarios.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
                    {scenarios.length === 0 && <option value={scenario}>{scenario}</option>}
                  </select></label>
                </div>
                <p className="muted scenario-desc">{scenarios.find((item) => item.name === scenario)?.description ?? "Scenarios load after you connect."}</p>
                <div className="limit-grid">
                  {([["rootBudget", "Root budget", 5, 500], ["maxDepth", "Max depth", 1, 4], ["maxFanout", "Max fan-out", 1, 8],
                    ["deadline", "Deadline (s)", 1, 60], ["retries", "Retries", 0, 3]] as const).map(([field, label, min, max]) =>
                    <label key={field}>{label}<input aria-label={label} type="number" min={min} max={max} value={limits[field]}
                      onChange={(event) => setLimits({ ...limits, [field]: Number(event.target.value) })} /></label>)}
                </div>
                <button className="primary" disabled={!session || busy || !writer}><Play size={14} /> {busy ? "Starting..." : "Start run"}</button>
              </form>
              <div className="boundary-note"><ShieldCheck size={15} /><p>Every hop is checked for role, depth, fan-out, cycles and budget. A side-effecting tool sends an Idempotency-Key automatically.</p></div>
            </article>
            <article className="card evidence-panel">
              {detail ?? <div className="empty"><Activity /><h3>No run selected</h3><p>Start a run, or pick one from the list below.</p></div>}
            </article>
          </div>
          <div className="section-subheading"><div><span className="eyebrow">RECENT RUNS</span><h2>Run history</h2></div></div>
          <div className="card history-table"><RunsTable runs={runs} selectedId={selectedRun?.id ?? ""} onSelect={setSelectedId} /></div>
        </section>}

        {page === "Runs" && <section className="fade-in">
          <div className="section-heading"><span className="eyebrow">TENANT-SCOPED / TREES / RECORDS</span><h1>Runs</h1>
            <p>Every run in this tenant. Other tenants' runs are not listed or addressable.</p></div>
          <div className="history-layout">
            <div className="card history-table"><RunsTable runs={runs} selectedId={selectedRun?.id ?? ""} onSelect={setSelectedId} /></div>
            <article className="card evidence-panel">
              {detail ?? <div className="empty"><ListTree /><h3>Select a run</h3><p>Its tree, budgets, delegation records and audit appear here.</p></div>}
            </article>
          </div>
        </section>}

        {page === "Operations" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">OPERATIONS / 24 HOURS / TENANT</span><h1>Operations</h1>
            <p>Latency, hop decisions, denials by guard, budget spend and estimated cost for this tenant. Refreshes every four seconds.</p></div></div>
          {!ops ? <div className="empty card"><Activity /><h3>Loading</h3></div> : <>
            <div className="stat-grid">
              {[["P50 LATENCY", formatMs(ops.latency_ms.p50), "Finished runs"], ["P95 LATENCY", formatMs(ops.latency_ms.p95), "Finished runs"],
                ["P99 LATENCY", formatMs(ops.latency_ms.p99), "Finished runs"], ["RUNS (24H)", String(ops.runs_total), `${ops.runs_running} active`]].map(([label, value, caption]) =>
                <article className="stat-card" key={label}><span>{label}</span><strong>{value}</strong><small>{caption}</small></article>)}
            </div>
            <div className="stat-grid">
              {[["HOPS ACCEPTED", String(ops.hops_accepted), "Within every guard"], ["HOPS DENIED", String(ops.hops_denied), "Recorded with a reason"],
                ["BUDGET SPENT", String(ops.budget_spent_total), `${ops.tool_retries} tool retries`], ["COST (EST.)", `$${ops.estimated_cost_usd.toFixed(5)}`, "Fixture pricing"]].map(([label, value, caption]) =>
                <article className="stat-card" key={label}><span>{label}</span><strong>{value}</strong><small>{caption}</small></article>)}
            </div>
            <div className="card reasons-card"><h2>Denials by guard</h2>
              {Object.keys(ops.denials_by_reason).length === 0 ? <p className="muted">No denied hops in this window.</p> :
                Object.entries(ops.denials_by_reason).map(([reason, count]) => <div className="reason-row" key={reason}>
                  <span>{formatReason(reason)}</span><div className="reason-bar"><span style={{ width: `${Math.round((count / Math.max(1, ops.hops_denied)) * 100)}%` }} /></div><strong>{count}</strong>
                </div>)}
            </div>
            <div className="card reasons-card"><h2>Run termination reasons</h2>
              {Object.keys(ops.by_reason).length === 0 ? <p className="muted">No finished runs in this window.</p> :
                Object.entries(ops.by_reason).map(([reason, count]) => <div className="reason-row" key={reason}>
                  <span>{formatReason(reason)}</span><div className="reason-bar"><span style={{ width: `${Math.round((count / Math.max(1, ops.runs_total)) * 100)}%` }} /></div><strong>{count}</strong>
                </div>)}
            </div>
          </>}
          <div className="knowledge-grid ops-grid">
            <article className="card"><h2>Agent roles</h2><table className="mini-table"><tbody>
              {roles.map((role) => <tr key={role.name}><td><code>{role.name}</code></td><td>{role.depth_rule}</td>
                <td>{role.may_delegate_to.length ? `may delegate to ${role.may_delegate_to.join(", ")}` : "leaf"}</td></tr>)}
            </tbody></table></article>
            <article className="card"><h2>Tools and least-privilege roles</h2><table className="mini-table"><tbody>
              {tools.map((tool) => <tr key={tool.name}><td><code>{tool.name}</code></td><td>{tool.roles.join(", ")}</td>
                <td>{tool.side_effect ? <span className="tag">side effect / key required</span> : <span className="tag">read only</span>}</td></tr>)}
            </tbody></table></article>
            <article className="card"><h2>Scenario catalogue</h2><table className="mini-table"><tbody>
              {scenarios.map((item) => <tr key={item.name}><td><code>{item.name}</code></td><td>{formatReason(item.expected_reason)}</td>
                <td><button className="text-button" onClick={() => { applyRecommended(item.name); setPage("Delegation Lab"); }}>Use</button></td></tr>)}
            </tbody></table></article>
          </div>
        </section>}

        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every operation below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on protected routes. Swagger authorization is separate and is not persisted.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger</button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples"><article className="card"><h2>Start a delegation run</h2><pre>{JSON.stringify({
            tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-operator",
            purpose: "Plan an annual-leave answer", goal: "Answer how annual leave accrues", scenario: "balanced-tree",
            budget: { root_budget: 40, max_depth: 2, max_fanout: 3, deadline_seconds: 20, max_retries: 1 },
          }, null, 2)}</pre><p className="muted">Send an Idempotency-Key header. Repeat it with the same body to get the same run.</p></article>
          <article className="card"><h2>Termination reasons and codes</h2>
            <p><b>completed</b> (no error code)</p><p><b>budget_exhausted</b> BUDGET_EXHAUSTED, STEP_LIMIT_EXCEEDED</p><p><b>timed_out</b> DEADLINE_EXCEEDED</p>
            <p><b>cancelled</b> RUN_CANCELLED</p><p><b>policy_denied</b> TOOL_NOT_ALLOWED, SIDE_EFFECT_REQUIRES_IDEMPOTENCY_KEY</p>
            <p><b>dependency_failed</b> DEPENDENCY_TIMEOUT / DEPENDENCY_UNAVAILABLE</p><p><b>unknown_outcome</b> UNKNOWN_REMOTE_OUTCOME</p>
            <p><b>validation_failed</b> PROPOSAL_INVALID</p>
            <p><b>Hop denials</b> ROLE_DELEGATION_DENIED, DEPTH_LIMIT_EXCEEDED, FANOUT_LIMIT_EXCEEDED, CYCLE_DETECTED, BUDGET_INHERITANCE_VIOLATION</p>
            <p><b>HTTP</b> 401 AUTHENTICATION_REQUIRED, 403 ROLE_REQUIRED / IDENTITY_MISMATCH, 404 RUN_NOT_FOUND, 409 IDEMPOTENCY_CONFLICT / RUN_TERMINAL, 422 VALIDATION_FAILED, 429 CAPACITY_EXHAUSTED</p></article></div>
        </section>}

        {KNOWLEDGE_PAGES.some(({ label }) => label === page) && page !== "API Explorer" && <Knowledge page={page} module={module} setModule={setModule} source={source} />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P27 / Hierarchical Delegation</span><span>Learning project. Fixture planner by default. No production certification.</span></footer>
      </main>
    </div>
  </div>;
}

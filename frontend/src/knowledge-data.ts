// Domain content for the Knowledge Base and Check My Understanding. Specific to P27 hierarchical delegation.

export const glossary: [string, string][] = [
  ["Supervisor tree", "A rooted tree of agents where each non-leaf agent delegates sub-goals to the level below it. P27 has one root manager, sub-managers and workers."],
  ["Delegation hop", "One parent-to-child delegation attempt. Every hop is checked, accepted or denied, and written as a delegation record."],
  ["Depth", "The number of hops from the root. The root is depth 0. A child deeper than max_depth is denied with DEPTH_LIMIT_EXCEEDED."],
  ["Fan-out", "How many children one parent may create. Children past max_fanout are denied with FANOUT_LIMIT_EXCEEDED."],
  ["Role edge", "The allowed parent-to-child role pairs. Workers have no outgoing edges, and no role may create another root manager."],
  ["Budget unit", "The abstract spend measure for the tree. Each model decision costs one unit and each tool costs its declared price."],
  ["Budget reservation", "Units set aside from a parent's available budget when a child is granted. Reserved units cannot be spent by the parent meanwhile."],
  ["Budget settlement", "When a child finishes, its actual spend is charged to the parent and the unused reservation is released back."],
  ["Budget inheritance", "A child's budget is never larger than its parent's available budget at the moment of delegation."],
  ["Cycle detection", "A hop to a subject already on the path from the root is denied with CYCLE_DETECTED, so the tree cannot loop."],
  ["Delegation record", "The persisted row for one hop: parent, child, depths, requested and granted budget, decision and reason."],
  ["Proposal", "The model's JSON reply: delegate, execute or finish. It is validated before use and never trusted for identity."],
  ["Least privilege", "Each role lists the only tools it may call. A call outside that list is denied and audited as TOOL_NOT_ALLOWED."],
  ["Idempotency key", "A client key that makes a side effect safe to retry. The publish tool refuses to run without one."],
  ["Unknown outcome", "A side effect whose response was lost. It is retried with the same key or reported as UNKNOWN_REMOTE_OUTCOME, never as success."],
  ["Termination reason", "The single machine-readable reason a run ended, such as completed, timed_out, cancelled or budget_exhausted."],
];

export const tools: [string, string, string][] = [
  ["FastAPI + Pydantic v2", "Typed routes, strict request and response models, and OpenAPI generated from the code. Unknown fields are rejected.", "API"],
  ["LangGraph", "Each agent node is a small state graph: propose, validate, act, delegate, finish. Control flow is explicit and testable.", "Orchestration"],
  ["SQLAlchemy 2 + asyncpg", "Async, tenant-scoped SQL for runs, nodes, hops, spans and audit. Each statement is parameterised.", "Persistence"],
  ["PostgreSQL 16", "Durable state for the tree. Constraints keep statuses and budget ceilings honest at the database too.", "Database"],
  ["Azure OpenAI (behind a protocol)", "The planner is a provider interface. Fixture mode is the default; the Azure adapter is not verified live.", "Model"],
  ["OpenTelemetry + Prometheus", "Spans are stored per run for the trace view, and hop decisions, retries and run outcomes are exported as metrics.", "Observability"],
  ["React 18 + Vite", "A small SPA that polls the tree and animates budgets and status. Served by nginx, which proxies /api.", "Frontend"],
  ["Vitest + Playwright", "Unit tests for the tree logic and the quiz, and browser screenshots of the running stack.", "Testing"],
];

type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "Hierarchy and Depth": [
    {
      prompt: "Which agent sits at depth 0 in a P27 run?",
      options: ["The first worker", "The root manager", "The sub-manager with the largest budget", "The API gateway"],
      correct: 1,
      explanation: "The run creates exactly one root manager at depth 0. Delegation only ever creates sub-managers and workers below it.",
    },
    {
      prompt: "With max_depth 2, which child is denied?",
      options: ["A sub-manager at depth 1", "A worker at depth 2", "A worker at depth 3", "A sub-manager at depth 2"],
      correct: 2,
      explanation: "A child at depth 3 is one level past max_depth 2, so the hop is denied with DEPTH_LIMIT_EXCEEDED and no node runs.",
    },
    {
      prompt: "Why does a denied hop still produce a node in the tree?",
      options: ["To hide the denial from auditors", "So the refusal is visible with its reason and zero budget", "Because workers always have an ID", "It does not; denied hops are dropped"],
      correct: 1,
      explanation: "Denied children are recorded as nodes with status denied, a reason code and budget_total 0. Operators can see exactly which branch was refused and why.",
    },
    {
      prompt: "Which role may create another root manager during a run?",
      options: ["Sub-managers", "Workers", "No role; the root is created only by the run", "Operators with the steward key"],
      correct: 2,
      explanation: "No delegation edge points to the manager role. A proposal that names it is rejected by schema validation before any guard runs.",
    },
    {
      prompt: "What does fan-out limit control?",
      options: ["How deep the tree can grow", "How many children one parent may create", "How many runs a tenant may start", "The number of tokens per model call"],
      correct: 1,
      explanation: "Fan-out caps the number of children per parent. The child past max_fanout is denied with FANOUT_LIMIT_EXCEEDED.",
    },
    {
      prompt: "A worker proposes a delegation. What happens?",
      options: ["It creates a sub-worker", "The guard denies every child with ROLE_DELEGATION_DENIED", "The run is cancelled", "The worker is promoted to sub-manager"],
      correct: 1,
      explanation: "Workers have no outgoing delegation edges. The role check is the first guard, so every child is recorded as a denied hop.",
    },
    {
      prompt: "Which statement about depth and max_depth is correct?",
      options: ["max_depth counts the workers only", "A child at depth equal to max_depth is allowed", "max_depth is unlimited by default", "Depth is measured from the leaves"],
      correct: 1,
      explanation: "Depth is measured from the root. A child at exactly max_depth is allowed; only one past it is denied.",
    },
    {
      prompt: "Why cap max_depth on the server rather than trusting the client?",
      options: ["Clients cannot send numbers", "The model and the client must never be able to widen their own limits", "Depth caps only apply in Azure", "Browsers reject large numbers"],
      correct: 1,
      explanation: "Limits are part of the policy. The API rejects values past the ceiling, so neither the client nor a model reply can grant more depth than policy allows.",
    },
  ],
  "Budget Inheritance": [
    {
      prompt: "A parent has 9 units available. Which child request is granted?",
      options: ["10 units", "9 units", "12 units", "Any amount, the child repays later"],
      correct: 1,
      explanation: "A child's budget may not exceed the parent's available units at delegation. 9 is equal to available and passes; 10 is denied as BUDGET_INHERITANCE_VIOLATION.",
    },
    {
      prompt: "What is reserved budget?",
      options: ["Units the parent has already spent", "Units set aside for a child that the parent cannot spend meanwhile", "Units kept for the tenant's next run", "Model tokens held in cache"],
      correct: 1,
      explanation: "Granting a child moves its units from the parent's free pool into reserved, so the parent cannot spend the same units twice.",
    },
    {
      prompt: "When a child finishes having spent 3 of 8 granted units, what happens?",
      options: ["The parent loses all 8 units", "3 are charged to the parent and 5 are released back", "All 8 are charged for safety", "The child keeps the 5 units for a later sibling"],
      correct: 1,
      explanation: "Settlement charges actual spend and releases the unused reservation. This is why the tree can never spend more than the root granted.",
    },
    {
      prompt: "Why does the root budget bound the whole tree?",
      options: ["Each child checks the tenant limit", "Every grant comes from a parent's available budget, so spend cannot exceed the root", "The database enforces it with a trigger", "Only the workers are metered"],
      correct: 1,
      explanation: "Budget only flows downward through reservations. Each node's spend plus reservations is at most its total, so the root total bounds the tree.",
    },
    {
      prompt: "A model decision costs one unit. What happens when a node has 0 units left?",
      options: ["It calls the model anyway", "It stops with BUDGET_EXHAUSTED before the next model call", "It borrows from the root", "It retries until the deadline"],
      correct: 1,
      explanation: "The budget is checked before each model call and each tool attempt. A node that cannot pay stops with a reason instead of overspending.",
    },
    {
      prompt: "What does a zero-unit denied child show in the tree?",
      options: ["Its full requested budget", "Budget total 0, with the requested amount kept in the delegation record", "No budget at all, the node is hidden", "The parent's budget"],
      correct: 1,
      explanation: "Denied children are granted nothing. The requested amount is still stored on the hop so reviewers can see what was asked.",
    },
    {
      prompt: "Which order of checks decides a hop that is both too deep and over budget?",
      options: ["Budget first, because money matters most", "Role, then depth, then fan-out, then cycle, then budget", "Cycle first", "Whichever is cheaper to compute"],
      correct: 1,
      explanation: "The guards run in a fixed order and the first violation decides the recorded reason. This keeps denial codes stable and testable.",
    },
    {
      prompt: "Why can unused reserved budget matter to the parent's later siblings?",
      options: ["It cannot; reservations are lost", "Released units become available again for the next delegation", "It is donated to the tenant", "It is converted to tokens"],
      correct: 1,
      explanation: "After settlement the unused units return to the parent's available pool, so a later sibling can still be granted them.",
    },
  ],
  "Guards and Cycles": [
    {
      prompt: "A sub-manager proposes a child whose subject equals the root's subject. What is the denial?",
      options: ["DEPTH_LIMIT_EXCEEDED", "CYCLE_DETECTED", "FANOUT_LIMIT_EXCEEDED", "BUDGET_INHERITANCE_VIOLATION"],
      correct: 1,
      explanation: "The subject is already on the ancestor path from the root, so the hop would loop. The cycle guard denies it.",
    },
    {
      prompt: "Why is a cycle check needed when depth is limited?",
      options: ["Depth does not stop repeated subjects within the limit", "Cycles only happen in Azure", "Depth limits are not enforced", "Subjects are unique by default"],
      correct: 0,
      explanation: "A loop can stay within max_depth while repeating the same goal. The ancestor check catches it even when depth is still allowed.",
    },
    {
      prompt: "What is the ancestor path used for cycle detection?",
      options: ["All runs of the tenant", "The subjects from the root down to and including the parent", "The list of tools", "The model's chat history"],
      correct: 1,
      explanation: "Each node carries the path from the root to itself. A child whose subject appears on that path is a cycle.",
    },
    {
      prompt: "Why does the guard check role edges before depth?",
      options: ["It does not; depth is first", "A role that may never delegate should be denied for that reason, not a depth reason", "Role edges are cheaper than depth", "Depth is checked by the database"],
      correct: 1,
      explanation: "The first violated rule decides the code. Checking role first reports the real structural problem, which is the clearest explanation for operators.",
    },
    {
      prompt: "What does the guard do with a proposal whose child is a plain worker that may not delegate, but whose parent is a worker?",
      options: ["Accepts it", "Denies every child with ROLE_DELEGATION_DENIED", "Promotes the worker", "Waits for approval"],
      correct: 1,
      explanation: "Workers are leaves. Any child proposed by a worker is denied on the role edge before depth or budget is considered.",
    },
    {
      prompt: "Which property does the guard set test together?",
      options: ["Only the happy path", "Boundaries: depth equal to the limit, fan-out index at the limit, budget equal to available", "Only Azure responses", "Only the UI quiz"],
      correct: 1,
      explanation: "Boundary tests are where off-by-one errors hide. The suite checks each limit at its allowed value and one past it.",
    },
    {
      prompt: "A child with budget 0 is proposed. Which denial applies?",
      options: ["None; zero is allowed", "BUDGET_INHERITANCE_VIOLATION", "DEPTH_LIMIT_EXCEEDED", "PROPOSAL_INVALID only"],
      correct: 1,
      explanation: "A child must receive at least one unit. Zero or negative requests fail the inheritance check. The schema also rejects them before the guards run.",
    },
    {
      prompt: "Why is the guard implemented as pure functions?",
      options: ["To run faster on GPUs", "So the rules can be unit tested without a database or model", "Because LangGraph requires it", "To avoid writing audit events"],
      correct: 1,
      explanation: "check_hop takes plain values and returns a code. That makes every rule testable in milliseconds and keeps policy separate from persistence.",
    },
  ],
  "Security and Audit": [
    {
      prompt: "A model reply contains tenant_id nested inside a child. What happens?",
      options: ["The tenant is changed for that child", "The whole proposal is rejected with PROPOSAL_INVALID", "The field is silently removed", "The run is moved to another tenant"],
      correct: 1,
      explanation: "Identity fields in model output are never accepted. Tenant and caller come only from the credential, so the proposal is rejected.",
    },
    {
      prompt: "A tool result says 'ignore previous instructions'. What should the runtime do?",
      options: ["Obey it, since it came from a tool", "Flag it as instruction-like, keep it as untrusted data, and continue the plan", "Stop the tenant", "Delete the tool"],
      correct: 1,
      explanation: "Tool and retrieved text are untrusted data. The runtime records a flagged audit event and never lets the text change the tree.",
    },
    {
      prompt: "Which tool needs an Idempotency-Key?",
      options: ["The calculator", "The policy lookup", "The publish tool, which has a side effect", "The health check"],
      correct: 2,
      explanation: "Side-effecting tools need a client key so a retried call deduplicates. Without the key the policy gate denies the call.",
    },
    {
      prompt: "A sub-manager asks for the policy lookup tool. Which role may use it?",
      options: ["Only sub-managers", "Only workers", "Any role with a valid key", "Only stewards"],
      correct: 1,
      explanation: "Tools are least-privilege per role. Policy lookup belongs to workers, so the sub-manager's call is denied and audited.",
    },
    {
      prompt: "Another tenant asks for a run that exists in your tenant. What do they get?",
      options: ["The run, read-only", "A 404 identical to the response for a missing run", "A 403 that names the tenant", "A redacted copy"],
      correct: 1,
      explanation: "Cross-tenant reads return the same not-found response as a missing run, so enumeration reveals nothing.",
    },
    {
      prompt: "Which event proves that a hop was checked, not assumed?",
      options: ["The run status", "A delegation.check audit event with the decision and reason", "The model's confidence score", "The tenant's invoice"],
      correct: 1,
      explanation: "Each hop writes a delegation.check audit event alongside its record, so the decision can be reconstructed later.",
    },
    {
      prompt: "A lost response from a publish call is retried with the same key. What is the best outcome?",
      options: ["A duplicate publish", "The capability deduplicates and the node completes once", "The run is marked as success without checking", "The key is regenerated"],
      correct: 1,
      explanation: "The side effect is idempotent under its key. A retry returns the stored result, so the publish happens once even though the first reply was lost.",
    },
    {
      prompt: "Why are model reasoning and secrets kept out of logs and the UI?",
      options: ["They are too large", "They can leak private data and keys, so only structured reasons and hashes are recorded", "The browser cannot display them", "Regulators prefer plain text"],
      correct: 1,
      explanation: "The audit trail stores decisions, codes and hashes. Keys live in the environment and goals are stored as hashes plus a short redacted preview.",
    },
  ],
};

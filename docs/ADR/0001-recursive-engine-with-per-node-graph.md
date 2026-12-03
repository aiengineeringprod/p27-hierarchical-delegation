# ADR 0001: Recursive delegation engine with a LangGraph pipeline per node

**Status:** accepted for the P27 learning build.

## Context
A supervisor tree needs recursion (a sub-manager runs its own children) and a clear control loop inside each node
(propose, validate, act, finish). A single flat graph would have to model arbitrary depth.

## Decision
- The tree is executed by a small recursive engine (`DelegationEngine.run_node` / `delegate`). Depth is bounded by
  `max_depth` (ceiling 4), so recursion depth is bounded too.
- Each node runs one compiled LangGraph (`agents/graph.py`) with the loop `propose -> validate -> act -> propose`
  until it reaches `finish` or `delegate`, or a stop outcome. Steps per role are capped by `max_steps`.
- Side effects live in the engine (`ctx.engine.*`), not in the graph, so graph routing stays pure and testable.

## Consequences
- Control flow of a node is visible in one place and can be drawn from `get_graph()`.
- Recursion is plain Python, which is easy to reason about. Parallel fan-out is deliberately not implemented:
  children run sequentially, which keeps budget reservation simple and exact.
- Checkpointing of graph state is not used. A crash marks the run failed (`RUN_INTERRUPTED`); resumption is deferred.

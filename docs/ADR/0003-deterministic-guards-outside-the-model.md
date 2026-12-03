# ADR 0003: Structural limits are deterministic guards outside the model

**Status:** accepted.

## Context
The planner is a model. Asking it to respect depth, fan-out, cycles or roles is not a control. Any reply can
propose anything, and identity fields could be smuggled in.

## Decision
- The model proposes JSON. The runtime validates it against a closed schema (extra fields forbidden) and rejects
  identity or routing fields at any depth.
- Hop legality is decided by `guards.check_hop`, a pure function with a fixed order (role edge, depth, fan-out,
  cycle, budget). The first violation is the recorded reason.
- Role tool lists are checked when the tool is called (`tool_allowed`), not when the model names the tool.
- Limits are capped by the server (depth 4, fan-out 8, root budget 500), so a client cannot widen them.

## Consequences
- Policy is testable without a model, with boundary tests at each limit.
- The model can still be wrong inside its allowed envelope: quality of decomposition is not guaranteed. That is a
  known limitation, measured only by the scenario regression, which uses scripted (not learned) plans.

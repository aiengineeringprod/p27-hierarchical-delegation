# ADR 0002: Budget flows down by reservation and settles up on completion

**Status:** accepted.

## Context
Depth and fan-out limits alone do not bound spend: a shallow tree can still overspend if children each assume the
whole budget. Hope-based accounting ("the children will be careful") is exactly what the PRD forbids.

## Decision
- A child's budget must be at most the parent's **available** units at the moment of the hop.
- Granting reserves the units on the parent. The child runs with that total as its own ceiling.
- On completion the child's actual spend is added to the parent's `spent`, and the reservation is released.
- Every hop, including denied ones, is written as a delegation record with requested and granted units and the
  parent's available units. Every reservation and settlement is an audit event.

## Consequences
- `spent + reserved <= total` holds at every node, so the root total bounds the tree. Tests check this with random
  reservation sequences and with the real engine.
- A denied child is visible in the tree with budget 0. Its requested amount is kept on the hop record.
- Unused reservations return to the parent, so later siblings can still be funded.
- Costs are abstract budget units, not billing data. Cost in USD is an estimate from a configured price.

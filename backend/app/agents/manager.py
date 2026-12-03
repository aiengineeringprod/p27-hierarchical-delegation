"""Root manager: decomposes the goal and delegates to sub-managers or workers. Depth 0 only."""

from .base import RoleSpec

SPEC = RoleSpec(
    name="manager",
    depth_rule="Root only (depth 0). Never created by delegation.",
    may_delegate_to=frozenset({"sub_manager", "worker"}),
    tools=frozenset(),
    summary="Splits the goal into budgeted sub-goals. Holds no tools; it can only delegate or finish.",
    instructions=(
        "You are the root manager. Split the goal into at most a few sub-goals. Each child needs a role "
        "(sub_manager or worker), a subject, a goal and a budget no larger than your available budget. "
        "Reply with JSON only."
    ),
)

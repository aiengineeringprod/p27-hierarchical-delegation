"""Sub-manager: owns one branch of the tree. May delegate to further sub-managers or to workers."""

from .base import RoleSpec

SPEC = RoleSpec(
    name="sub_manager",
    depth_rule="Depth 1 up to the run's max_depth.",
    may_delegate_to=frozenset({"sub_manager", "worker"}),
    tools=frozenset({"calculator"}),
    summary="Owns one branch. Can delegate further and use the calculator. Cannot read policy or publish.",
    instructions=(
        "You are a sub-manager. Delegate the sub-goals of your branch to workers, or use the calculator "
        "for a small arithmetic check, then finish with a short answer. Reply with JSON only."
    ),
)

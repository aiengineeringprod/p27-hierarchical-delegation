"""Tool registry. A tool is callable only if it is registered AND listed in the calling role's tool set."""

from ..agents.spec import ROLE_SPECS
from .base import ToolSpec
from .calculator import SPEC as CALCULATOR
from .policy_lookup import SPEC as POLICY_LOOKUP
from .publish_summary import SPEC as PUBLISH_SUMMARY

TOOLS: dict[str, ToolSpec] = {tool.name: tool for tool in (POLICY_LOOKUP, CALCULATOR, PUBLISH_SUMMARY)}


def tool_allowed(role: str, tool_name: str) -> bool:
    return tool_name in TOOLS and tool_name in ROLE_SPECS[role].tools


def tool_catalogue() -> list[dict]:
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "cost": tool.cost,
            "side_effect": tool.side_effect,
            "roles": sorted(role for role, spec in ROLE_SPECS.items() if tool.name in spec.tools),
        }
        for tool in TOOLS.values()
    ]

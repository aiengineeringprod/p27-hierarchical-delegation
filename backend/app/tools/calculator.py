"""Arithmetic on numbers only. Parsed with an AST walk, never evaluated with eval()."""

import ast
import operator
from typing import Any

from ..errors import DependencyError
from .base import ToolContext, ToolSpec

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval(node.operand)
    raise DependencyError("TOOL_ARGUMENT_INVALID", "Only numbers and + - * / are allowed")


async def _run(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    expression = str(arguments.get("expression", ""))
    if not expression or len(expression) > 60:
        raise DependencyError("TOOL_ARGUMENT_INVALID", "Expression must be 1 to 60 characters")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise DependencyError("TOOL_ARGUMENT_INVALID", "Expression is not valid arithmetic") from exc
    return {"value": round(_eval(tree), 4)}


SPEC = ToolSpec(
    name="calculator",
    description="Exact arithmetic on numbers. Arguments: expression (for example 12 * 1.5).",
    cost=1,
    side_effect=False,
    run=_run,
)

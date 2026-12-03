"""LangGraph pipeline for ONE agent node: propose -> validate -> (act | delegate | finish), looping on act.

The graph owns the node's control flow. Side effects (model calls, tool calls, child delegation, persistence)
are delegated to the engine on the run context, so every branch is explicit and testable.
"""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..contracts import DECISION_COST, DelegateProposal, ExecuteProposal, FinishProposal
from ..errors import DependencyError
from ..providers.base import ProposalRequest
from .context import NodeOutcome
from .spec_limits import max_steps_for
from .validate import ProposalInvalid, parse_proposal


class NodeGraphState(TypedDict, total=False):
    ctx: Any
    node: Any
    raw: str | None
    proposal: Any
    outcome: NodeOutcome | None


async def propose(state: NodeGraphState) -> dict[str, Any]:
    ctx, node = state["ctx"], state["node"]
    stop = ctx.checkpoint()
    if stop:
        return {"outcome": NodeOutcome("failed", stop)}
    if node.steps >= max_steps_for(node.role):
        return {"outcome": NodeOutcome("failed", "STEP_LIMIT_EXCEEDED")}
    if node.available < DECISION_COST:
        return {"outcome": NodeOutcome("failed", "BUDGET_EXHAUSTED")}
    node.spent += DECISION_COST  # a model call is paid for even when its reply is later rejected
    node.steps += 1
    try:
        raw = await ctx.engine.ask_planner(
            ctx,
            node,
            ProposalRequest(
                role=node.role,
                subject=node.subject,
                goal=node.goal,
                depth=node.depth,
                budget_available=node.available,
                observations=tuple(node.observations[-3:]),
                scripted=ctx.next_script(node.subject),
            ),
        )
    except DependencyError as exc:
        return {"outcome": NodeOutcome("failed", exc.code)}
    await ctx.engine.progress(ctx, node)
    return {"raw": raw}


async def validate(state: NodeGraphState) -> dict[str, Any]:
    ctx, node = state["ctx"], state["node"]
    try:
        proposal = parse_proposal(state.get("raw") or "")
    except ProposalInvalid as exc:
        await ctx.engine.audit(ctx, node, "proposal.validate", "denied", f"node:{node.subject}", exc.message)
        await ctx.engine.instant_span(ctx, f"validate.{node.subject}", "validate", "error", {"code": exc.code})
        return {"outcome": NodeOutcome("failed", ProposalInvalid.code)}
    await ctx.engine.audit(ctx, node, "proposal.validate", "allowed", f"node:{node.subject}", proposal.action)
    await ctx.engine.instant_span(ctx, f"validate.{node.subject}", "validate", "ok", {"action": proposal.action})
    return {"proposal": proposal}


async def act(state: NodeGraphState) -> dict[str, Any]:
    ctx, node = state["ctx"], state["node"]
    outcome = await ctx.engine.execute_tool(ctx, node, state["proposal"])
    return {"outcome": outcome}


async def delegate(state: NodeGraphState) -> dict[str, Any]:
    ctx, node = state["ctx"], state["node"]
    return {"outcome": await ctx.engine.delegate(ctx, node, state["proposal"])}


async def finish(state: NodeGraphState) -> dict[str, Any]:
    ctx, node = state["ctx"], state["node"]
    await ctx.engine.audit(ctx, node, "node.finish", "recorded", f"node:{node.subject}", "completed")
    await ctx.engine.instant_span(ctx, f"finish.{node.subject}", "finish", "ok", {"steps": node.steps})
    return {"outcome": NodeOutcome("completed", None, state["proposal"].answer)}


def _after_propose(state: NodeGraphState) -> str:
    return END if state.get("outcome") else "validate"


def _after_validate(state: NodeGraphState) -> str:
    if state.get("outcome"):
        return END
    proposal = state["proposal"]
    if isinstance(proposal, ExecuteProposal):
        return "act"
    if isinstance(proposal, DelegateProposal):
        return "delegate"
    if isinstance(proposal, FinishProposal):
        return "finish"
    return END


def _after_act(state: NodeGraphState) -> str:
    return END if state.get("outcome") else "propose"


def build_node_graph():
    builder = StateGraph(NodeGraphState)
    for name, function in (
        ("propose", propose),
        ("validate", validate),
        ("act", act),
        ("delegate", delegate),
        ("finish", finish),
    ):
        builder.add_node(name, function)
    builder.add_edge(START, "propose")
    builder.add_conditional_edges("propose", _after_propose, {"validate": "validate", END: END})
    builder.add_conditional_edges(
        "validate", _after_validate, {"act": "act", "delegate": "delegate", "finish": "finish", END: END}
    )
    builder.add_conditional_edges("act", _after_act, {"propose": "propose", END: END})
    builder.add_edge("delegate", END)
    builder.add_edge("finish", END)
    return builder.compile()


NODE_GRAPH = build_node_graph()

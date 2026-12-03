"""Read-only policy lookup over a versioned corpus. Output is untrusted data, never instructions."""

from typing import Any

from ..fixtures import load_json
from .base import ToolContext, ToolSpec


async def _run(arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    corpus = load_json("corpus.json")["passages"]
    key = str(arguments.get("topic", ""))
    if key not in corpus:
        return {"found": False, "text": "No passage matches that topic."}
    return {"found": True, "text": corpus[key]["text"], "source": corpus[key]["source"]}


SPEC = ToolSpec(
    name="policy_lookup",
    description="Read-only lookup of a named policy passage. Arguments: topic (string).",
    cost=2,
    side_effect=False,
    run=_run,
)

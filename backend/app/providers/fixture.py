"""Deterministic planner for offline runs. It replays the scripted proposal of the scenario, byte for byte."""

from .base import ProposalRequest, dumps


class FixturePlanner:
    name = "fixture"

    async def propose(self, request: ProposalRequest) -> str:
        if request.scripted is None:
            return dumps({"action": "finish", "answer": f"{request.subject} has no further scripted step."})
        return dumps(request.scripted)

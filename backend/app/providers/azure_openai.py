"""Azure OpenAI chat planner behind the same protocol. Not verified live in this build."""

import json

import httpx

from ..errors import DependencyError
from .base import ProposalRequest


class AzureOpenAIPlanner:
    name = "azure"

    def __init__(self, endpoint: str, deployment: str, api_version: str, api_key: str):
        self._url = f"{endpoint.rstrip('/')}/openai/deployments/{deployment}/chat/completions"
        self._params = {"api-version": api_version}
        self._api_key = api_key

    async def propose(self, request: ProposalRequest) -> str:
        if not self._api_key:
            raise DependencyError("DEPENDENCY_UNAVAILABLE", "Azure API key is not configured")
        body = {
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Reply with one JSON object. Actions: delegate (children with role, subject, goal, budget), "
                        "execute (tool, arguments), finish (answer). Never include tenant, caller or role fields. "
                        f"Role instructions: {request.role}."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "subject": request.subject,
                            "goal": request.goal,
                            "depth": request.depth,
                            "budget_available": request.budget_available,
                            "observations": list(request.observations),
                        }
                    ),
                },
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    self._url, params=self._params, json=body, headers={"api-key": self._api_key}
                )
        except httpx.TimeoutException as exc:
            raise DependencyError("DEPENDENCY_TIMEOUT", "Model call timed out") from exc
        except httpx.HTTPError as exc:
            raise DependencyError("DEPENDENCY_UNAVAILABLE", "Model call failed") from exc
        if response.status_code >= 500 or response.status_code == 429:
            raise DependencyError("DEPENDENCY_UNAVAILABLE", f"Model returned {response.status_code}")
        if response.status_code != 200:
            raise DependencyError("DEPENDENCY_UNAVAILABLE", "Model rejected the request")
        return response.json()["choices"][0]["message"]["content"]

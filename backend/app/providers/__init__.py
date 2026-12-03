from ..config import Settings
from .base import Planner, ProposalRequest
from .fixture import FixturePlanner


def build_planner(settings: Settings) -> Planner:
    if settings.provider == "azure":
        from .azure_openai import AzureOpenAIPlanner

        return AzureOpenAIPlanner(
            settings.azure_endpoint, settings.azure_chat_deployment, settings.azure_api_version, settings.azure_api_key
        )
    return FixturePlanner()


__all__ = ["Planner", "ProposalRequest", "FixturePlanner", "build_planner"]

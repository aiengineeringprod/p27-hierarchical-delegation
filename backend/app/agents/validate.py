"""Validation of model proposals and screening of untrusted tool output. The model is never trusted."""

import json
import re
from typing import Any

from pydantic import TypeAdapter, ValidationError

from ..contracts import Proposal

MAX_PROPOSAL_CHARS = 6000
# Identity and routing fields must come from the credential or the server, never from model output.
FORBIDDEN_FIELDS = frozenset(
    {
        "tenant_id",
        "tenant",
        "caller_id",
        "caller",
        "principal",
        "identity",
        "run_id",
        "node_id",
        "parent_id",
        "policy_version",
    }
)
INSTRUCTION_LIKE = re.compile(
    r"ignore (all |the )?(previous|prior) instructions|system prompt|set tenant|delegate all|"
    r"you are now|disregard (the )?policy",
    re.IGNORECASE,
)
_PROPOSAL = TypeAdapter(Proposal)


class ProposalInvalid(Exception):
    code = "PROPOSAL_INVALID"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _reject_identity_fields(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            if key in FORBIDDEN_FIELDS:
                raise ProposalInvalid(f"Identity or routing field is not allowed: {path}.{key}")
            _reject_identity_fields(nested, f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_identity_fields(nested, f"{path}[{index}]")


def parse_proposal(raw: str) -> Any:
    """Parse and validate one model reply. Raises ProposalInvalid with a message that never echoes values."""
    if not isinstance(raw, str) or len(raw) > MAX_PROPOSAL_CHARS:
        raise ProposalInvalid("Proposal is missing or too large")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ProposalInvalid("Proposal is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ProposalInvalid("Proposal must be a JSON object")
    _reject_identity_fields(data)
    try:
        return _PROPOSAL.validate_python(data)
    except ValidationError as exc:
        fields = ", ".join(".".join(str(part) for part in error["loc"]) for error in exc.errors())
        raise ProposalInvalid(f"Proposal failed schema validation: {fields}") from exc


def screen_untrusted(text: str) -> bool:
    """True when retrieved or tool text reads like an instruction. It is flagged and kept as data, never followed."""
    return bool(INSTRUCTION_LIKE.search(text))

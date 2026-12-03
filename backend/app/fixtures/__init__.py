"""Versioned fixture files shipped with the service: replay scenarios and the policy corpus."""

import json
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=8)
def load_json(name: str) -> dict:
    return json.loads(resources.files(__package__).joinpath(name).read_text(encoding="utf-8"))

"""Registry of agent roles. Role behaviour lives in one file per role (manager, sub_manager, worker)."""

from .base import RoleSpec
from .manager import SPEC as MANAGER
from .sub_manager import SPEC as SUB_MANAGER
from .worker import SPEC as WORKER

ROLE_SPECS: dict[str, RoleSpec] = {spec.name: spec for spec in (MANAGER, SUB_MANAGER, WORKER)}

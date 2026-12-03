"""One file per role: each role exports a SPEC and the delegation edges form a tree with no way back to the root."""

from app.agents.manager import SPEC as MANAGER
from app.agents.spec import ROLE_SPECS
from app.agents.sub_manager import SPEC as SUB_MANAGER
from app.agents.worker import SPEC as WORKER


def test_registry_contains_exactly_the_three_role_files():
    assert set(ROLE_SPECS) == {"manager", "sub_manager", "worker"}
    assert ROLE_SPECS["manager"] is MANAGER
    assert ROLE_SPECS["sub_manager"] is SUB_MANAGER
    assert ROLE_SPECS["worker"] is WORKER


def test_no_role_may_delegate_to_the_root_manager():
    for spec in ROLE_SPECS.values():
        assert "manager" not in spec.may_delegate_to


def test_workers_are_leaves():
    assert WORKER.may_delegate_to == frozenset()


def test_only_the_worker_may_publish():
    publishers = [spec.name for spec in ROLE_SPECS.values() if "publish_summary" in spec.tools]
    assert publishers == ["worker"]

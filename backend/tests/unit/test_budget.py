"""Budget arithmetic and the reservation/settlement invariant."""

import random

from app.budget import approximate_tokens, available, estimate_cost_usd


def test_available_is_total_minus_spent_and_reserved():
    assert available(10, 3, 4) == 3


def test_available_never_goes_negative():
    assert available(5, 4, 4) == 0


def test_reserving_then_settling_releases_the_unused_part():
    parent_total, parent_spent, reserved = 40, 1, 0
    child_total = 14
    reserved += child_total
    assert available(parent_total, parent_spent, reserved) == 25
    child_spent = 8
    parent_spent += child_spent
    reserved -= child_total
    assert available(parent_total, parent_spent, reserved) == 31


def test_random_reservations_never_let_spend_exceed_the_root_budget():
    rng = random.Random(27)
    for _ in range(500):
        root_total = rng.randint(5, 100)
        spent, reserved = 1, 0
        for _child in range(rng.randint(1, 6)):
            free = available(root_total, spent, reserved)
            if free < 1:
                break
            grant = rng.randint(1, free)
            reserved += grant
            child_spent = rng.randint(0, grant)
            spent += child_spent
            reserved -= grant
            assert spent <= root_total
            assert spent + reserved <= root_total


def test_token_and_cost_helpers():
    assert approximate_tokens("") == 1
    assert approximate_tokens("abcdefgh") == 2
    assert estimate_cost_usd(4, 0.002) == 0.002
    assert estimate_cost_usd(0, 0.002) == 0.0

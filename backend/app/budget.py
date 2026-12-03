"""Budget arithmetic. Pure functions so the invariants can be tested without a database or model.

Invariant per node: spent + reserved <= total. A child's total is reserved from its parent's available budget
when it is granted. On completion the child's actual spend is charged to the parent and the unused part is
released. The root's total therefore bounds the spend of the whole tree.
"""


def available(total: int, spent: int, reserved: int) -> int:
    return max(0, total - spent - reserved)


def approximate_tokens(text: str) -> int:
    """Rough character-based estimate used for cost attribution (about four characters per token)."""
    return max(1, len(text) // 4)


def estimate_cost_usd(units: int, price_per_1k: float) -> float:
    """One budget unit is modelled as roughly 250 tokens, so cost is units * 0.25 * price per 1K tokens."""
    return round(units * 250 / 1000 * price_per_1k, 6)

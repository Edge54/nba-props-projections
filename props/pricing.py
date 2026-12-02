"""Odds math."""


def to_decimal(american: int) -> float:
    return 1 + (american / 100 if american > 0 else 100 / -american)


def implied(american: int) -> float:
    return 1 / to_decimal(american)


def to_american(prob: float) -> int:
    prob = min(max(prob, 1e-4), 1 - 1e-4)
    if prob >= 0.5:
        return int(round(-100 * prob / (1 - prob)))
    return int(round(100 * (1 - prob) / prob))


def no_vig(over: int, under: int) -> float:
    """Market's fair P(over) from a two-way price, vig removed proportionally."""
    po, pu = implied(over), implied(under)
    return po / (po + pu)


def expected_value(p_win: float, p_lose: float, american: int) -> float:
    """Profit per $1 staked. Pushes return the stake (0 profit)."""
    return p_win * (to_decimal(american) - 1) - p_lose


def fmt(american: int) -> str:
    return f"+{american}" if american > 0 else str(american)

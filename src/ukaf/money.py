"""Integer micro-dollars so partitioned costs add up with no float residue."""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal

MICRO = 1_000_000


def usd_to_micro(amount: Decimal) -> int:
    """Round half-even to the nearest 1e-6 dollar."""
    return int((amount * Decimal(MICRO)).quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def money(micro: int) -> str:
    """Format micro-dollars as $W.FFFFFF (exact, six fractional digits)."""
    sign = "-" if micro < 0 else ""
    micro = abs(micro)
    whole, frac = divmod(micro, MICRO)
    return f"{sign}${whole}.{frac:06d}"


def mul_div_half_even(numer_a: int, numer_b: int, denom: int) -> int:
    """Return numer_a * numer_b / denom, rounded half-even to an integer."""
    if denom <= 0:
        raise ZeroDivisionError("denom")
    num = numer_a * numer_b
    negative = num < 0
    num = abs(num)
    q, r = divmod(num, denom)
    twice = r * 2
    if twice > denom or (twice == denom and q % 2 == 1):
        q += 1
    return -q if negative else q

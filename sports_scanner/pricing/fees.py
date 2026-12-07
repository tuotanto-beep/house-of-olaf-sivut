"""Alustojen taker-maksut. Lähteet:
- Polymarket: docs.polymarket.com/trading/fees  ->  fee = C * feeRate * p * (1 - p), pyöristys 5 desimaaliin.
  Markkinakohtainen `feeSchedule {rate, exponent}`; eksponentti kohdistuu hintaosaan (exponent=1 -> sama kaava).
- Kalshi: fee schedule (General Trading Fees) -> fee = round_up_to_cent(M * 0.07 * C * P * (1 - P)),
  M = sarjan `fee_multiplier` (API). Maksu pyöristetään ylös koko toimeksiannolle.
"""
from __future__ import annotations

import math

from models import FeeModel

KALSHI_TAKER_RATE = 0.07


def fee_per_share(fee: FeeModel, price: float) -> float:
    """Maksu yhtä osaketta kohden ilman pyöristystä (rajakustannus)."""
    pq = price * (1 - price)
    if fee.kind == "polymarket":
        return fee.rate * pq ** fee.exponent
    if fee.kind == "kalshi":
        return fee.multiplier * KALSHI_TAKER_RATE * pq
    return 0.0


def order_fee(fee: FeeModel, fills: list[tuple[float, float]]) -> float:
    """Koko toimeksiannon maksu. fills = [(hinta, osakkeet), ...]."""
    raw = sum(fee_per_share(fee, p) * n for p, n in fills)
    if fee.kind == "kalshi":
        return math.ceil(round(raw * 100, 9)) / 100  # ylös seuraavaan senttiin
    if fee.kind == "polymarket":
        return round(raw, 5)
    return 0.0

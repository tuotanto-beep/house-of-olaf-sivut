"""Toteutettava hinta orderbookista: aina ask-puolelta, maksut mukana, syvyys huomioiden."""
from __future__ import annotations

from pydantic import BaseModel

from models import FeeModel, Level
from pricing.fees import fee_per_share, order_fee


class Fill(BaseModel):
    shares: float          # saadut osakkeet (1 osake maksaa voittaessa 1 USD)
    cost: float            # hinta ilman maksuja
    fee: float
    total: float           # cost + fee
    avg_price: float       # cost / shares
    eff_price: float       # total / shares = todellinen hinta per 1 USD voittoa
    filled_full: bool      # saatiinko koko haluttu määrä
    levels_used: int


def fill_for_stake(asks: list[Level], stake: float, fee: FeeModel) -> Fill | None:
    """Kuinka paljon `stake` USD:lla saa ostettua (maksut mukaan lukien)."""
    remaining, fills, used = stake, [], 0
    for lvl in asks:
        if remaining <= 1e-9:
            break
        per = lvl.price + fee_per_share(fee, lvl.price)
        n = min(lvl.size, remaining / per)
        if n <= 0:
            continue
        fills.append((lvl.price, n))
        remaining -= n * per
        used += 1
    if not fills:
        return None
    shares = sum(n for _, n in fills)
    cost = sum(p * n for p, n in fills)
    f = order_fee(fee, fills)
    total = cost + f
    return Fill(shares=shares, cost=cost, fee=f, total=total, avg_price=cost / shares, eff_price=total / shares,
                filled_full=remaining <= stake * 0.01 + 0.02, levels_used=used)


def cost_for_shares(asks: list[Level], shares: float, fee: FeeModel) -> Fill | None:
    """Kustannus tietylle osakemäärälle (arbitraasin jalat). None, jos syvyys ei riitä."""
    need, fills = shares, []
    for lvl in asks:
        if need <= 1e-9:
            break
        n = min(lvl.size, need)
        fills.append((lvl.price, n))
        need -= n
    if not fills or need > 1e-6:
        return None
    cost = sum(p * n for p, n in fills)
    f = order_fee(fee, fills)
    return Fill(shares=shares, cost=cost, fee=f, total=cost + f, avg_price=cost / shares,
                eff_price=(cost + f) / shares, filled_full=True, levels_used=len(fills))


def depth_usd(asks: list[Level], max_price: float) -> float:
    """Ostettavissa oleva määrä (USD) hintaan `max_price` asti."""
    return sum(l.price * l.size for l in asks if l.price <= max_price + 1e-9)


def kelly_fraction(p: float, price: float, fraction: float = 0.25, cap: float = 0.02) -> float:
    """Binäärivedon Kelly: f* = (p - c) / (1 - c), c = toteutuva hinta. Palauttaa murto-Kellyn katolla."""
    if price <= 0 or price >= 1 or p <= price:
        return 0.0
    return min(cap, fraction * (p - price) / (1 - price))

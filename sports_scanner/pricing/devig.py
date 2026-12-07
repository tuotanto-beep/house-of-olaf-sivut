"""Marginaalin poisto bookkerin kertoimista (devig).

Kaikki funktiot ottavat desimaalikertoimet ja palauttavat todennäköisyydet, joiden summa on 1.
- multiplicative: p_i = q_i / sum(q)                     (q_i = 1 / kerroin)
- power:          p_i = q_i ** k, k s.e. sum(q_i ** k) = 1 (oletus; korjaa favourite-longshot-vinoumaa)
- shin:           Shinin (1993) malli sisäpiirikaupankäynnin osuudella z:
                  p_i = (sqrt(z^2 + 4(1-z) q_i^2 / S) - z) / (2(1-z)),  S = sum(q), z s.e. sum(p) = 1
"""
from __future__ import annotations

import math
from typing import Callable, Sequence


def implied(odds: Sequence[float]) -> list[float]:
    if any(o <= 1.0 for o in odds):
        raise ValueError("Desimaalikertoimen pitää olla > 1")
    return [1.0 / o for o in odds]


def _bisect(f: Callable[[float], float], lo: float, hi: float, iters: int = 200) -> float:
    flo = f(lo)
    for _ in range(iters):
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def multiplicative(odds: Sequence[float]) -> list[float]:
    q = implied(odds)
    s = sum(q)
    return [x / s for x in q]


def power(odds: Sequence[float]) -> list[float]:
    q = implied(odds)
    if abs(sum(q) - 1) < 1e-12:
        return q
    # sum(q^k) on laskeva k:n suhteen, koska 0 < q < 1.
    k = _bisect(lambda k: sum(x ** k for x in q) - 1.0, 1e-6, 50.0)
    return [x ** k for x in q]


def shin(odds: Sequence[float]) -> list[float]:
    q = implied(odds)
    s = sum(q)
    if s <= 1.0:  # ei marginaalia (tai negatiivinen): Shin ei määritelty -> normalisoidaan
        return [x / s for x in q]

    def probs(z: float) -> list[float]:
        return [(math.sqrt(z * z + 4 * (1 - z) * x * x / s) - z) / (2 * (1 - z)) for x in q]

    z = _bisect(lambda z: sum(probs(z)) - 1.0, 0.0, 0.999)
    p = probs(z)
    t = sum(p)
    return [x / t for x in p]


METHODS: dict[str, Callable[[Sequence[float]], list[float]]] = {
    "multiplicative": multiplicative,
    "power": power,
    "shin": shin,
}


def devig(odds: Sequence[float], method: str = "power") -> list[float]:
    try:
        return METHODS[method](odds)
    except KeyError:
        raise ValueError(f"Tuntematon devig-menetelmä {method!r}; vaihtoehdot: {', '.join(METHODS)}") from None


def exchange_mid(back: Sequence[float], lay: Sequence[float]) -> list[float]:
    """Pörssin (Betfair) reilu hinta: back- ja lay-kertoimien implisiittisten tn:ien keskiarvo, normalisoitu."""
    mids = [(1 / b + 1 / l) / 2 for b, l in zip(back, lay)]
    s = sum(mids)
    return [m / s for m in mids]

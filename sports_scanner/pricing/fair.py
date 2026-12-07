"""Reilu todennäköisyys sharp-lähteiden konsensuksena.

- Bookkeri (Pinnacle ym.): marginaali poistetaan valitulla menetelmällä (oletus power).
- Pörssi (Betfair Exchange): back- ja lay-kertoimien keskikohta, jos molemmat ovat saatavilla; muuten devig.
- Saman pörssin eri alueet (betfair_ex_uk/eu/au) lasketaan yhdeksi lähteeksi.
- Konsensus: lähteiden tasapainotettu keskiarvo.
"""
from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel

from models import RefGame
from pricing.devig import devig, exchange_mid


# Järkevyysrajat: tyhjä pörssimarkkina palauttaa paikkamerkkejä (esim. back 1.01 / lay 110).
MAX_EXCHANGE_SPREAD = 0.05          # back- ja lay-tn:n ero per lopputulos
EXCHANGE_BACK_SUM = (0.97, 1.08)    # sum(1/back)
BOOK_OVERROUND = (1.0, 1.15)        # sum(1/kerroin) bookkerilla


def exchange_ok(back: list[float], lay: list[float]) -> bool:
    if any(b > l + 1e-9 for b, l in zip(back, lay)):
        return False
    if any((1 / b - 1 / l) > MAX_EXCHANGE_SPREAD for b, l in zip(back, lay)):
        return False
    s = sum(1 / b for b in back)
    return EXCHANGE_BACK_SUM[0] <= s <= EXCHANGE_BACK_SUM[1]


def book_ok(back: list[float]) -> bool:
    s = sum(1 / b for b in back)
    return BOOK_OVERROUND[0] <= s <= BOOK_OVERROUND[1]


class FairPrices(BaseModel):
    probs: dict[str, float]                     # alkuperäinen ref-lopputulosnimi -> tn
    by_source: dict[str, dict[str, float]]
    sources: list[str]
    max_disagreement: float
    oldest_update: datetime | None


def source_name(book_key: str) -> str:
    return "betfair" if book_key.startswith("betfair_ex") else book_key


def fair_prices(ref: RefGame, method: str = "power") -> FairPrices | None:
    by_source: dict[str, dict[str, float]] = {}
    updates = []
    for key, book in sorted(ref.books.items()):
        src = source_name(key)
        if src in by_source:
            continue
        names = list(book.back)
        if len(names) < 2:
            continue
        back = [book.back[n] for n in names]
        if any(o <= 1 for o in back):
            continue
        is_exchange = src == "betfair" or bool(book.lay)
        if is_exchange:
            if not (book.lay and all(n in book.lay and book.lay[n] > 1 for n in names)):
                continue  # pörssi ilman lay-puolta: ei luotettava
            lay = [book.lay[n] for n in names]
            if not exchange_ok(back, lay):
                continue
            p = exchange_mid(back, lay)
        else:
            if not book_ok(back):
                continue
            p = devig(back, method)
        by_source[src] = dict(zip(names, p))
        if book.last_update:
            updates.append(book.last_update)
    if not by_source:
        return None
    # vain lopputulokset, jotka kaikilla lähteillä on
    common = set.intersection(*(set(d) for d in by_source.values()))
    if len(common) < 2:
        first = next(iter(by_source))
        by_source = {first: by_source[first]}
        common = set(by_source[first])
    probs = {n: sum(d[n] for d in by_source.values()) / len(by_source) for n in common}
    s = sum(probs.values())
    probs = {n: v / s for n, v in probs.items()}
    dis = 0.0
    for n in common:
        vals = [d[n] for d in by_source.values()]
        dis = max(dis, max(vals) - min(vals))
    return FairPrices(probs=probs, by_source=by_source, sources=list(by_source), max_disagreement=dis,
                      oldest_update=min(updates) if updates else None)


def minutes_old(fp: FairPrices, now: datetime | None = None) -> float | None:
    if not fp.oldest_update:
        return None
    now = now or datetime.now(timezone.utc)
    return (now - fp.oldest_update).total_seconds() / 60

"""Polymarket: Gamma API (ottelut ja markkinat) + CLOB API (orderbook).

Tarkistettu: docs.polymarket.com (gamma-openapi.yaml, clob-openapi.yaml, trading/fees.md).
- GET  gamma-api.polymarket.com/sports                 -> lajikoodi -> series id
- GET  gamma-api.polymarket.com/events/keyset           -> {"events": [...], "next_cursor"}
- POST clob.polymarket.com/books  [{"token_id": ...}]   -> max 500 / kutsu
Huom: `outcomes`, `outcomePrices`, `clobTokenIds` ovat JSON-merkkijonoja.
Huom: book-vastauksessa asks laskevassa ja bids nousevassa järjestyksessä (paras lopussa).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from models import BinaryLine, FeeModel, Level, MarketGame, Quote
from net import Http
from sports import Sport

log = logging.getLogger(__name__)
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s: str | None) -> datetime | None:
    if not s:
        return None
    s = s.strip().replace(" ", "T", 1)
    if s.endswith("+00"):
        s += ":00"
    s = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _jl(v) -> list:
    if isinstance(v, list):
        return v
    try:
        return json.loads(v) if v else []
    except (TypeError, ValueError):
        return []


def fee_model(market: dict) -> FeeModel:
    if not market.get("feesEnabled"):
        return FeeModel(kind="none")
    fs = market.get("feeSchedule") or {}
    return FeeModel(kind="polymarket", rate=float(fs.get("rate", 0.05)), exponent=float(fs.get("exponent", 1)))


def book_levels(book: dict | None) -> tuple[list[Level], list[Level]]:
    """Palauttaa (asks halvin ensin, bids kallein ensin)."""
    if not book:
        return [], []
    asks = sorted(
        (Level(price=float(x["price"]), size=float(x["size"])) for x in book.get("asks", []) if float(x["size"]) > 0),
        key=lambda l: l.price,
    )
    bids = sorted(
        (Level(price=float(x["price"]), size=float(x["size"])) for x in book.get("bids", []) if float(x["size"]) > 0),
        key=lambda l: -l.price,
    )
    return asks, bids


async def series_id(http: Http, code: str) -> int | None:
    sports = await http.get(f"{GAMMA}/sports", ttl=86400)
    for s in sports:
        if s.get("sport") == code and s.get("series"):
            return int(str(s["series"]).split(",")[0])
    return None


async def fetch_events(http: Http, sid: int, start_min: datetime, start_max: datetime) -> list[dict]:
    events, cursor = [], None
    for _ in range(20):
        params = {
            "series_id": sid, "closed": "false", "limit": 50,
            "start_time_min": _iso(start_min), "start_time_max": _iso(start_max),
        }
        if cursor:
            params["after_cursor"] = cursor
        data = await http.get(f"{GAMMA}/events/keyset", params=params, ttl=60)
        events.extend(data.get("events", []))
        cursor = data.get("next_cursor")
        if not cursor or not data.get("events"):
            break
    return events


async def fetch_books(http: Http, token_ids: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    ids = list(dict.fromkeys(token_ids))
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        data = await http.post(f"{CLOB}/books", [{"token_id": t} for t in chunk])
        for b in data or []:
            out[str(b.get("asset_id"))] = b
    return out


def _quote(market: dict, idx: int, label: str, books: dict, url: str, is_draw: bool = False) -> Quote | None:
    tokens = _jl(market.get("clobTokenIds"))
    if idx >= len(tokens):
        return None
    asks, bids = book_levels(books.get(str(tokens[idx])))
    return Quote(
        platform="polymarket", market_id=str(tokens[idx]), label=label, is_draw=is_draw,
        asks=asks, bids=bids, fee=fee_model(market), volume_usd=market.get("volumeNum"),
        url=url, rules=market.get("description"), result_ref=f"{market.get('id')}:{idx}",
    )


def build_game(event: dict, sport: Sport, books: dict) -> MarketGame | None:
    markets = [m for m in event.get("markets", []) if m.get("active") and not m.get("closed")]
    ml = [m for m in markets if m.get("sportsMarketType") == "moneyline"]
    if not ml:
        return None
    url = f"https://polymarket.com/event/{event.get('slug')}"
    quotes: list[Quote] = []
    if len(ml) == 1 and _jl(ml[0].get("outcomes")) != ["Yes", "No"]:
        m = ml[0]
        for i, name in enumerate(_jl(m.get("outcomes"))):
            q = _quote(m, i, name, books, url)
            if q:
                quotes.append(q)
    else:  # kolmitie (jalkapallo): jokainen lopputulos oma Yes/No-markkina
        for m in ml:
            title = m.get("groupItemTitle") or m.get("question") or ""
            is_draw = title.lower().startswith("draw") or "draw" in (m.get("question") or "").lower()
            q = _quote(m, 0, "Draw" if is_draw else title, books, url, is_draw=is_draw)
            if q:
                quotes.append(q)

    lines: list[BinaryLine] = []
    for m in markets:
        typ = m.get("sportsMarketType")
        if typ not in ("spreads", "totals") or m.get("line") is None:
            continue
        outs = _jl(m.get("outcomes"))
        if len(outs) != 2:
            continue
        yq, nq = _quote(m, 0, outs[0], books, url), _quote(m, 1, outs[1], books, url)
        if not yq or not nq:
            continue
        if typ == "totals" and outs[0].lower() != "over":
            continue
        lines.append(BinaryLine(kind="spread" if typ == "spreads" else "total", line=float(m["line"]),
                                team=outs[0] if typ == "spreads" else None, yes=yq, no=nq))

    teams = [t.get("name") for t in event.get("teams") or [] if t.get("name")]
    if len(teams) < 2:
        teams = [q.label for q in quotes if not q.is_draw]
    return MarketGame(
        platform="polymarket", sport=sport.code, game_id=str(event.get("id")), title=event.get("title", ""),
        start_time=parse_time(event.get("startTime")) or parse_time(ml[0].get("gameStartTime")),
        teams=teams, abbrevs=[(t.get("abbreviation") or "") for t in event.get("teams") or []],
        quotes=quotes, exhaustive=bool(event.get("negRisk")) or len(quotes) == 2, lines=lines, url=url,
    )


async def fetch_games(http: Http, sport: Sport, start_min: datetime, start_max: datetime) -> list[MarketGame]:
    sid = await series_id(http, sport.code)
    if sid is None:
        log.warning("Polymarket: lajia %s ei löytynyt", sport.code)
        return []
    events = await fetch_events(http, sid, start_min, start_max)
    tokens = []
    for e in events:
        for m in e.get("markets", []):
            if m.get("sportsMarketType") in ("moneyline", "spreads", "totals"):
                tokens.extend(str(t) for t in _jl(m.get("clobTokenIds")))
    books = await fetch_books(http, tokens) if tokens else {}
    games = [g for e in events if (g := build_game(e, sport, books))]
    return games


async def fetch_quotes_now(http: Http, token_ids: list[str]) -> dict[str, tuple[float | None, float | None]]:
    """Seurantaa varten: token -> (paras ask, paras bid)."""
    books = await fetch_books(http, token_ids)
    out = {}
    for t in token_ids:
        asks, bids = book_levels(books.get(t))
        out[t] = (asks[0].price if asks else None, bids[0].price if bids else None)
    return out


async def fetch_result(http: Http, result_ref: str) -> float | None:
    """1.0 = voitti, 0.0 = hävisi, None = ei vielä ratkaistu."""
    market_id, idx = result_ref.split(":")
    m = await http.get(f"{GAMMA}/markets/{market_id}", ttl=600)
    if not m.get("closed"):
        return None
    prices = [float(x) for x in _jl(m.get("outcomePrices"))]
    if not prices or int(idx) >= len(prices):
        return None
    p = prices[int(idx)]
    if p >= 0.99:
        return 1.0
    if p <= 0.01:
        return 0.0
    return p  # 50-50 tms. erikoisratkaisu

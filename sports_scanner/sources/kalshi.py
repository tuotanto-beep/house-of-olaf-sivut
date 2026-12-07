"""Kalshi: julkinen market data API (ei kirjautumista).

Tarkistettu: docs.kalshi.com (openapi.yaml, getting_started/orderbook_responses.md, rate_limits.md).
- GET /series/{series_ticker}                         -> fee_type, fee_multiplier, title
- GET /events?series_ticker=..&with_nested_markets=true&with_milestones=true -> events + milestones
- GET /markets/orderbooks?tickers=a&tickers=b         -> max 100 / kutsu
- GET /markets/{ticker}                                -> result ("yes"/"no") ratkaisun jälkeen
Orderbook sisältää vain bidit (nouseva järjestys, paras viimeisenä): YES-ask = 1 - NO-bid.
Markkinoissa ei ole ottelun alkamisaikaa; se otetaan milestonen `start_date`-kentästä.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime

from models import DRAW, FeeModel, Level, MarketGame, Quote
from net import Http
from sources.polymarket import parse_time
from sports import Sport

log = logging.getLogger(__name__)
BASE = "https://api.elections.kalshi.com/trade-api/v2"
DRAW_LABELS = {"tie", "draw"}


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def yes_levels(ob: dict) -> tuple[list[Level], list[Level]]:
    """YES-puolen (asks halvin ensin, bids kallein ensin) Kalshin bid-only-orderbookista."""
    yes = [(float(p), float(c)) for p, c in (ob.get("yes_dollars") or [])]
    no = [(float(p), float(c)) for p, c in (ob.get("no_dollars") or [])]
    asks = sorted((Level(price=round(1 - p, 4), size=c) for p, c in no if c > 0), key=lambda l: l.price)
    bids = sorted((Level(price=p, size=c) for p, c in yes if c > 0), key=lambda l: -l.price)
    return asks, bids


def no_levels(ob: dict) -> tuple[list[Level], list[Level]]:
    yes = [(float(p), float(c)) for p, c in (ob.get("yes_dollars") or [])]
    no = [(float(p), float(c)) for p, c in (ob.get("no_dollars") or [])]
    asks = sorted((Level(price=round(1 - p, 4), size=c) for p, c in yes if c > 0), key=lambda l: l.price)
    bids = sorted((Level(price=p, size=c) for p, c in no if c > 0), key=lambda l: -l.price)
    return asks, bids


async def series_info(http: Http, ticker: str) -> dict:
    data = await http.get(f"{BASE}/series/{ticker}", ttl=86400)
    return data.get("series", {})


async def fetch_events(http: Http, series: str) -> tuple[list[dict], list[dict]]:
    events, milestones, cursor = [], [], None
    for _ in range(20):
        params = {"series_ticker": series, "status": "open", "with_nested_markets": "true",
                  "with_milestones": "true", "limit": 200}
        if cursor:
            params["cursor"] = cursor
        data = await http.get(f"{BASE}/events", params=params, ttl=60)
        events.extend(data.get("events") or [])
        milestones.extend(data.get("milestones") or [])
        cursor = data.get("cursor")
        if not cursor or not data.get("events"):
            break
    return events, milestones


async def fetch_orderbooks(http: Http, tickers: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    ids = list(dict.fromkeys(tickers))
    for i in range(0, len(ids), 100):
        chunk = ids[i:i + 100]
        data = await http.get(f"{BASE}/markets/orderbooks", params=[("tickers", t) for t in chunk])
        for ob in data.get("orderbooks") or []:
            out[ob.get("ticker")] = ob.get("orderbook_fp") or {}
    return out


def build_game(event: dict, start: datetime | None, sport: Sport, series: dict, books: dict) -> MarketGame | None:
    markets = [m for m in event.get("markets") or [] if m.get("status") in ("active", "open")]
    if not markets:
        return None
    fee = FeeModel(kind="kalshi", multiplier=float(series.get("fee_multiplier") or 1.0))
    st = series.get("ticker") or sport.kalshi_series
    url = f"https://kalshi.com/markets/{st.lower()}/{slugify(series.get('title') or sport.kalshi_title_slug)}/{event['event_ticker'].lower()}"
    quotes: list[Quote] = []
    for m in markets:
        label = m.get("yes_sub_title") or m.get("title") or m["ticker"]
        ob = books.get(m["ticker"], {})
        asks, bids = yes_levels(ob)
        try:
            vol = float(m.get("volume_fp") or 0) * float(m.get("last_price_dollars") or 0.5)
        except ValueError:
            vol = None
        rules = " ".join(x for x in (m.get("rules_primary"), m.get("rules_secondary")) if x)
        quotes.append(Quote(platform="kalshi", market_id=m["ticker"], side="yes", label=label,
                            is_draw=label.strip().lower() in DRAW_LABELS, asks=asks, bids=bids, fee=fee,
                            volume_usd=vol, url=url, rules=rules, result_ref=f"{m['ticker']}:yes"))
    # Kaksijakoisessa ottelussa "EI joukkue X" = "joukkue Y voittaa" -> lisätään vaihtoehtoinen ostotapa.
    if len(quotes) == 2 and not any(q.is_draw for q in quotes) and not sport.three_way:
        for q, other in ((quotes[0], quotes[1]), (quotes[1], quotes[0])):
            asks, bids = no_levels(books.get(q.market_id, {}))
            quotes.append(q.model_copy(update={"side": "no", "label": other.label, "asks": asks, "bids": bids,
                                               "result_ref": f"{q.market_id}:no"}))
    teams = [q.label for q in quotes if q.side == "yes" and not q.is_draw]
    abbrevs = [q.market_id.rsplit("-", 1)[-1] for q in quotes if q.side == "yes" and not q.is_draw]
    return MarketGame(platform="kalshi", sport=sport.code, game_id=event["event_ticker"], title=event.get("title", ""),
                      start_time=start, teams=teams, abbrevs=abbrevs, quotes=quotes,
                      exhaustive=bool(event.get("mutually_exclusive")), url=url)


async def fetch_games(http: Http, sport: Sport, start_min: datetime, start_max: datetime) -> tuple[list[MarketGame], int]:
    """Palauttaa (ottelut, alkamisajattomien määrä)."""
    try:
        series = await series_info(http, sport.kalshi_series)
    except Exception as e:  # noqa: BLE001
        log.warning("Kalshi: sarjaa %s ei saatu: %s", sport.kalshi_series, e)
        return [], 0
    events, milestones = await fetch_events(http, sport.kalshi_series)
    starts: dict[str, datetime] = {}
    for ms in milestones:
        t = parse_time(ms.get("start_date"))
        for et in ms.get("primary_event_tickers") or []:
            if t:
                starts[et] = t
    selected, no_time = [], 0
    for e in events:
        t = starts.get(e["event_ticker"])
        if t is None:
            no_time += 1
            continue
        if start_min <= t <= start_max:
            selected.append((e, t))
    tickers = [m["ticker"] for e, _ in selected for m in e.get("markets") or []]
    books = await fetch_orderbooks(http, tickers) if tickers else {}
    games = [g for e, t in selected if (g := build_game(e, t, sport, series, books))]
    return games, no_time


async def fetch_quotes_now(http: Http, tickers: list[str]) -> dict[str, dict]:
    return await fetch_orderbooks(http, tickers)


async def fetch_result(http: Http, result_ref: str) -> float | None:
    ticker, side = result_ref.split(":")
    data = await http.get(f"{BASE}/markets/{ticker}", ttl=600)
    m = data.get("market", {})
    res = (m.get("result") or "").lower()
    if res not in ("yes", "no"):
        return None
    return 1.0 if res == side else 0.0


__all__ = ["fetch_games", "fetch_result", "fetch_quotes_now", "yes_levels", "no_levels", "DRAW"]

"""The Odds API v4: sharp-bookkerien kertoimet (Pinnacle, Betfair Exchange).

Tarkistettu: the-odds-api.com/liveapi/guides/v4/
- Avain otsakkeessa `x-api-key` (dokumentoitu vaihtoehto query-parametrille).
- Kustannus: markkinoiden määrä x alueiden määrä; <= 10 bookkeria = 1 alue -> 1 krediitti / laji / haku.
- Kiintiö luetaan otsakkeista x-requests-remaining / x-requests-used / x-requests-last.
- Pinnaclen kertoimet tulevat julkiselta sivustolta "which may incur a delay" -> lippu, jos vanhoja.
- Betfair Exchange palauttaa h2h (back) ja h2h_lay.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from models import BookOdds, RefGame
from net import Http
from sources.polymarket import parse_time
from sports import Sport

log = logging.getLogger(__name__)
BASE = "https://api.the-odds-api.com/v4"


class OddsApi:
    def __init__(self, http: Http, api_key: str | None, bookmakers: list[str], cache_seconds: int,
                 min_remaining: int, remaining: int | None = None):
        self.http = http
        self.key = api_key
        self.bookmakers = bookmakers[:10]
        self.cache_seconds = cache_seconds
        self.min_remaining = min_remaining
        self.remaining = remaining
        self.used_this_run = 0
        self.notes: list[str] = []

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def _read_quota(self) -> None:
        h = self.http.last_headers.get("api.the-odds-api.com")
        if h is None:
            return
        try:
            self.remaining = int(float(h.get("x-requests-remaining", self.remaining)))
            self.used_this_run += int(float(h.get("x-requests-last", 0)))
        except (TypeError, ValueError):
            pass

    async def fetch(self, sport: Sport, start_min: datetime, start_max: datetime) -> list[RefGame]:
        if not self.enabled:
            return []
        if self.remaining is not None and self.remaining < self.min_remaining:
            self.notes.append(f"The Odds API -krediittejä jäljellä {self.remaining} (< {self.min_remaining}); referenssi ohitettu.")
            return []
        # Pyöristetään aikaikkuna, jotta välimuisti osuu toistoajoissa eikä krediittejä kulu turhaan.
        t0 = start_min.replace(second=0, microsecond=0) - timedelta(minutes=start_min.minute % 10)
        t1 = (start_max + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        params = {
            "markets": "h2h", "bookmakers": ",".join(self.bookmakers), "oddsFormat": "decimal", "dateFormat": "iso",
            "commenceTimeFrom": t0.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "commenceTimeTo": t1.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        before = self.http.last_headers.get("api.the-odds-api.com")
        data = await self.http.get(f"{BASE}/sports/{sport.odds_key}/odds/", params=params,
                                   ttl=self.cache_seconds, headers={"x-api-key": self.key})
        if self.http.last_headers.get("api.the-odds-api.com") is not before:
            self._read_quota()
        return [g for e in data or [] if (g := parse_event(e, sport))]

    async def fetch_scores(self, sport: Sport, days_from: int = 3) -> list[dict]:
        if not self.enabled:
            return []
        data = await self.http.get(f"{BASE}/sports/{sport.odds_key}/scores/", params={"daysFrom": days_from},
                                   ttl=1800, headers={"x-api-key": self.key})
        self._read_quota()
        return data or []


def parse_event(e: dict, sport: Sport) -> RefGame | None:
    start = parse_time(e.get("commence_time"))
    if not start:
        return None
    books: dict[str, BookOdds] = {}
    for b in e.get("bookmakers") or []:
        back = lay = None
        upd = None
        for m in b.get("markets") or []:
            prices = {o["name"]: float(o["price"]) for o in m.get("outcomes") or [] if o.get("price")}
            if m.get("key") == "h2h":
                back, upd = prices, parse_time(m.get("last_update"))
            elif m.get("key") == "h2h_lay":
                lay = prices
        if back:
            books[b["key"]] = BookOdds(back=back, lay=lay, last_update=upd or parse_time(b.get("last_update")))
    return RefGame(sport=sport.code, event_id=e["id"], home=e["home_team"], away=e["away_team"],
                   start_time=start, books=books)

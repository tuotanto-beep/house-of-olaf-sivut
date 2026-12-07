"""Yhteiset tietomallit (pydantic)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Platform = Literal["polymarket", "kalshi"]


class Level(BaseModel):
    """Yksi orderbookin taso: hinta (USD per osake, 0..1) ja määrä osakkeina."""
    price: float
    size: float


class FeeModel(BaseModel):
    """Kaupankäyntimaksu ostajalle (taker).

    polymarket: fee = C * rate * (p * (1 - p)) ** exponent   (docs.polymarket.com/trading/fees)
    kalshi:     fee = ceil_to_cent(multiplier * 0.07 * C * p * (1 - p))  (Kalshi fee schedule)
    """
    kind: Literal["polymarket", "kalshi", "none"] = "none"
    rate: float = 0.0
    exponent: float = 1.0
    multiplier: float = 1.0


class Quote(BaseModel):
    """Yhden lopputuloksen ostettava puoli yhdellä alustalla."""
    platform: Platform
    market_id: str                 # Polymarket token id / Kalshi ticker
    side: Literal["yes", "no"] = "yes"
    label: str                     # alustan oma nimi lopputulokselle ("Devils", "Tie", ...)
    is_draw: bool = False
    asks: list[Level] = Field(default_factory=list)   # halvin ensin
    bids: list[Level] = Field(default_factory=list)   # kallein ensin
    fee: FeeModel = FeeModel()
    volume_usd: float | None = None
    url: str = ""
    rules: str | None = None
    result_ref: str | None = None  # tunniste lopputuloksen hakuun (PM: market id:token index)

    @property
    def best_ask(self) -> float | None:
        return self.asks[0].price if self.asks else None

    @property
    def best_bid(self) -> float | None:
        return self.bids[0].price if self.bids else None

    @property
    def spread(self) -> float | None:
        if self.best_ask is None or self.best_bid is None:
            return None
        return self.best_ask - self.best_bid


class BinaryLine(BaseModel):
    """Sisäkkäinen markkina (Polymarket spread/total) loogisia tarkistuksia varten.

    `yes` on markkinan ensimmäinen lopputulos (esim. "Devils" kattaa -1.5 tai "Over"),
    `no` toinen (vastapuoli).
    """
    kind: Literal["spread", "total"]
    line: float
    team: str | None = None        # spread: joukkue, jota linja koskee
    yes: Quote
    no: Quote


class MarketGame(BaseModel):
    """Yksi ottelu yhdellä prediction market -alustalla."""
    platform: Platform
    sport: str
    game_id: str
    title: str
    start_time: datetime | None
    teams: list[str]
    abbrevs: list[str] = Field(default_factory=list)
    quotes: list[Quote] = Field(default_factory=list)  # voittajamarkkinan lopputulokset
    exhaustive: bool = True        # lopputulokset kattavat kaiken ja sulkevat toisensa pois
    lines: list[BinaryLine] = Field(default_factory=list)
    url: str = ""


class BookOdds(BaseModel):
    back: dict[str, float]               # lopputulos -> desimaalikerroin
    lay: dict[str, float] | None = None  # pörssin lay-kertoimet
    last_update: datetime | None = None


class RefGame(BaseModel):
    """Sharp-bookkerien kertoimet yhdelle ottelulle (The Odds API)."""
    sport: str
    event_id: str
    home: str
    away: str
    start_time: datetime
    books: dict[str, BookOdds] = Field(default_factory=dict)


class MatchedGame(BaseModel):
    key: str
    sport: str
    title: str
    start_time: datetime | None
    teams: list[str]                       # kanoniset nimet
    ref: RefGame | None = None
    games: dict[str, MarketGame] = Field(default_factory=dict)
    outcome_map: dict[str, str] = Field(default_factory=dict)  # "platform|label" -> kanoninen lopputulos
    confidence: float = 1.0
    low_confidence: bool = False
    notes: list[str] = Field(default_factory=list)

    def outcome_of(self, platform: str, label: str) -> str | None:
        return self.outcome_map.get(f"{platform}|{label}")


DRAW = "Tasapeli"


class Leg(BaseModel):
    platform: str
    outcome: str
    market_id: str
    url: str
    shares: float
    cost: float
    avg_price: float


class Finding(BaseModel):
    anomaly: Literal["A", "B", "C", "D", "E"]
    verdict: Literal["hyvä", "tarkista", "info"]
    sport: str
    game_key: str
    event: str
    start_time: datetime | None
    outcome: str
    platform: str
    market_id: str
    url: str
    ask: float | None = None          # paras ask
    eff_price: float | None = None    # toteutuva keskihinta maksuineen panoskoolla
    fair: float | None = None         # reilu todennäköisyys
    edge: float | None = None         # fair - eff_price (tai arbitraasissa 1 - kokonaishinta)
    fillable_usd: float | None = None
    filled_full: bool | None = None
    kelly: float | None = None        # osuus kassasta (informatiivinen)
    profit_per_100: float | None = None
    flags: list[str] = Field(default_factory=list)
    headline: str = ""
    explanation: str = ""
    legs: list[Leg] = Field(default_factory=list)
    details: dict = Field(default_factory=dict)

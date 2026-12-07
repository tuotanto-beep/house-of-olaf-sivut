"""Asetukset: oletusarvot + .env. API-avaimia ei koskaan kirjoiteta koodiin."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def _env_list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


class Settings(BaseModel):
    odds_api_key: str | None = Field(default_factory=lambda: os.getenv("ODDS_API_KEY") or None)
    sharp_bookmakers: list[str] = Field(
        default_factory=lambda: _env_list("SHARP_BOOKMAKERS", "pinnacle,betfair_ex_uk,betfair_ex_eu")
    )
    odds_min_remaining: int = Field(default_factory=lambda: int(os.getenv("ODDS_API_MIN_REMAINING", "20")))
    odds_cache_seconds: int = Field(default_factory=lambda: int(os.getenv("ODDS_API_CACHE_SECONDS", "300")))
    db_path: Path = Field(default_factory=lambda: ROOT / os.getenv("DB_PATH", "data/scanner.db"))
    cache_dir: Path = ROOT / ".cache" / "http"
    mappings_path: Path = ROOT / "mappings.yaml"

    # Säännöt, jotka sovittiin käyttäjän kanssa (vaihe 1, kohta "Tarvitsen päätöksesi").
    min_edge: float = 0.03          # A: reilu tn - toteutettava hinta maksuineen
    stake_usd: float = 100.0        # panoskoko syvyystarkistukseen
    devig_method: str = "power"     # multiplicative | power | shin
    kelly_fraction: float = 0.25    # neljännes-Kelly
    kelly_cap: float = 0.02         # enintään 2 % kassasta
    stale_move: float = 0.02        # D: sharp-linjan liike vähintään 2 %-yks.
    stale_minutes: int = 15         # D: ikkuna
    match_time_tolerance_min: int = 90
    wide_spread: float = 0.04       # E: leveä spread
    low_volume_usd: float = 1000.0  # E: pieni volyymi
    ref_stale_minutes: int = 15     # referenssikerroin vanhempi kuin tämä -> lippu
    ref_disagree: float = 0.03      # sharp-lähteiden ero -> lippu


def load_settings(**overrides) -> Settings:
    s = Settings()
    return s.model_copy(update={k: v for k, v in overrides.items() if v is not None})

"""Skannausputki: haku -> yhdistäminen -> hinnoittelu -> anomaliat -> tallennus."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field

from anomalies.detectors import analyze
from config import Settings
from matching.matcher import Mappings, match_games
from models import Finding
from net import Http
from sources import kalshi, polymarket
from sources.odds_api import OddsApi
from sports import Sport
from storage.db import Db

log = logging.getLogger(__name__)
VERDICT_ORDER = {"hyvä": 0, "tarkista": 1, "info": 2}
ANOMALY_ORDER = {"B": 0, "C": 1, "A": 2, "D": 3, "E": 4}


class Coverage(BaseModel):
    sport: str
    name: str
    polymarket: int = 0
    kalshi: int = 0
    reference: int = 0
    matched_both_markets: int = 0
    with_reference: int = 0
    kalshi_without_time: int = 0
    errors: list[str] = Field(default_factory=list)


class ScanResult(BaseModel):
    generated_at: datetime
    window_start: datetime
    window_end: datetime
    settings: dict
    findings: list[Finding]
    closest: list[dict]          # parhaat edget, vaikka jäisivät kynnyksen alle
    edges: list[dict] = Field(default_factory=list)  # kaikki kohteet, joille reilu hinta saatiin
    coverage: list[Coverage]
    issues: list[dict]
    notes: list[str]
    credits_used: int = 0
    credits_remaining: int | None = None
    scan_id: int | None = None

    @property
    def summary(self) -> dict:
        return {
            "hyvä": sum(f.verdict == "hyvä" for f in self.findings),
            "tarkista": sum(f.verdict == "tarkista" for f in self.findings),
            "info": sum(f.verdict == "info" for f in self.findings),
        }


def sort_findings(fs: list[Finding]) -> list[Finding]:
    return sorted(fs, key=lambda f: (VERDICT_ORDER[f.verdict], ANOMALY_ORDER[f.anomaly], -(f.edge or 0)))


async def _fetch_sport(http: Http, odds: OddsApi, sp: Sport, t0: datetime, t1: datetime, cov: Coverage):
    async def safe(coro, label):
        try:
            return await coro
        except Exception as e:  # noqa: BLE001 - yksi lähde ei saa kaataa koko skannausta
            log.warning("%s %s: %s", label, sp.code, e)
            cov.errors.append(f"{label}: {e}")
            return None

    pm, ks, refs = await asyncio.gather(
        safe(polymarket.fetch_games(http, sp, t0, t1), "Polymarket"),
        safe(kalshi.fetch_games(http, sp, t0, t1), "Kalshi"),
        safe(odds.fetch(sp, t0, t1), "The Odds API"),
    )
    ks, no_time = ks if ks else ([], 0)
    return pm or [], ks, refs or [], no_time


async def run_scan(s: Settings, sports: list[Sport], hours: float, db: Db | None, mode: str = "scan",
                   now: datetime | None = None) -> ScanResult:
    now = now or datetime.now(timezone.utc)
    t0, t1 = now, now + timedelta(hours=hours)
    mappings = Mappings.load(s.mappings_path)
    findings: list[Finding] = []
    observations: list[dict] = []
    coverage: list[Coverage] = []
    issues: list[dict] = []
    notes: list[str] = []
    remaining = None
    if db is not None and db.get_meta("odds_remaining"):
        remaining = int(db.get_meta("odds_remaining"))
    history = db.history(now - timedelta(minutes=s.stale_minutes + 1)) if db is not None else {}

    async with Http(s.cache_dir) as http:
        odds = OddsApi(http, s.odds_api_key, s.sharp_bookmakers, s.odds_cache_seconds, s.odds_min_remaining, remaining)
        if not odds.enabled:
            notes.append("ODDS_API_KEY puuttuu: reilua hintaa ei laskettu. Etsittiin vain arbitraaseja (B) ja "
                         "sisäisiä ristiriitoja (C).")
        for sp in sports:
            cov = Coverage(sport=sp.code, name=sp.name)
            pm, ks, refs, no_time = await _fetch_sport(http, odds, sp, t0, t1, cov)
            cov.polymarket, cov.kalshi, cov.reference, cov.kalshi_without_time = len(pm), len(ks), len(refs), no_time
            matched, iss = match_games(refs, pm + ks, mappings, s.match_time_tolerance_min)
            issues += [{**i, "sport": sp.code} for i in iss]
            for mg in matched:
                if len(mg.games) == 2 and not mg.low_confidence:
                    cov.matched_both_markets += 1
                res = analyze(mg, s, sp.three_way, history, now)
                cov.with_reference += res.has_fair
                findings += res.findings
                observations += res.observations
            coverage.append(cov)
        notes += odds.notes

    priced = sorted(
        ({**o, "edge": o["fair"] - o["eff_price"]} for o in observations if o["fair"] is not None and o["eff_price"]),
        key=lambda o: -o["edge"])
    closest = priced[:8]
    edges = [{k: o[k] for k in ("event", "outcome", "platform", "side", "eff_price", "fair", "edge", "url")} for o in priced]
    result = ScanResult(generated_at=now, window_start=t0, window_end=t1,
                        settings=s.model_dump(include={"min_edge", "stake_usd", "devig_method", "kelly_fraction",
                                                       "kelly_cap", "stale_move", "stale_minutes", "sharp_bookmakers"}),
                        findings=sort_findings(findings), closest=closest, edges=edges, coverage=coverage, issues=issues, notes=notes,
                        credits_used=odds.used_this_run, credits_remaining=odds.remaining)
    if db is not None:
        sid = db.add_scan(now, mode, [sp.code for sp in sports], hours, result.settings)
        db.add_findings(sid, now, result.findings if mode == "scan" else [])
        db.add_observations(sid, now, mode, observations)
        if odds.remaining is not None:
            db.set_meta("odds_remaining", odds.remaining)
        db.finish_scan(sid, odds.used_this_run, odds.remaining, result.summary)
        result.scan_id = sid
    return result

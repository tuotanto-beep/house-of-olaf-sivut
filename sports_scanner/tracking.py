"""Seuranta: sulkeutumishinnat ennen ottelun alkua ja lopputulokset ottelun jälkeen.

Sulkeutumishinta = viimeisin hintahavainto ennen ottelun alkua (skannauksista tai track.py-ajoista).
`track.py` hakee tuoreen havainnon lajeille, joilla on löydöksiä alkamassa seuraavan `close_window` minuutin sisällä.
Lopputulokset haetaan alustoilta itseltään (Polymarket Gamma / Kalshi markets) — ei kuluta Odds API -krediittejä.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from config import Settings
from engine import run_scan
from net import Http
from sources import kalshi, polymarket
from sports import SPORTS
from storage.db import Db

log = logging.getLogger(__name__)


async def capture_closing(s: Settings, db: Db, close_window_min: int = 30, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    sports = [SPORTS[c] for c in db.upcoming_tracked(now, now + timedelta(minutes=close_window_min)) if c in SPORTS]
    if not sports:
        return "Ei löydöksiä alkamassa seuraavan puolen tunnin aikana."
    res = await run_scan(s, sports, close_window_min / 60, db, mode="track", now=now)
    return (f"Sulkeutumishinnat tallennettu ({', '.join(sp.name for sp in sports)}); "
            f"krediittejä käytetty {res.credits_used}.")


async def fetch_results(s: Settings, db: Db, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    pending = db.pending_results(now)
    if not pending:
        return "Ei ratkaisemattomia otteluita."
    settled = 0
    async with Http(s.cache_dir) as http:
        for platform, ref in pending:
            try:
                if platform == "polymarket":
                    r = await polymarket.fetch_result(http, ref)
                else:
                    r = await kalshi.fetch_result(http, ref)
            except Exception as e:  # noqa: BLE001
                log.warning("Tulosta ei saatu %s %s: %s", platform, ref, e)
                continue
            db.set_result(platform, ref, r, now)
            settled += r is not None
    db.conn.commit()
    return f"Tarkistettu {len(pending)} markkinaa, ratkaistuja {settled}."


async def update_tracking(s: Settings, db: Db, fetch_closing: bool = True, close_window_min: int = 30) -> str:
    parts = []
    if fetch_closing:
        parts.append(await capture_closing(s, db, close_window_min))
    parts.append(await fetch_results(s, db))
    return " ".join(parts)

"""SQLite-tallennus: skannaukset, löydökset, hintahavainnot (myös sulkeutumishinnat) ja lopputulokset."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from anomalies.detectors import Snapshot
from models import Finding

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, mode TEXT, sports TEXT, hours REAL, params TEXT,
  credits_used INTEGER, credits_remaining INTEGER, summary TEXT
);
CREATE TABLE IF NOT EXISTS findings (
  id INTEGER PRIMARY KEY, scan_id INTEGER, ts TEXT NOT NULL, anomaly TEXT, verdict TEXT, sport TEXT,
  game_key TEXT, event TEXT, start_time TEXT, outcome TEXT, platform TEXT, market_id TEXT, url TEXT,
  ask REAL, eff_price REAL, fair REAL, edge REAL, fillable_usd REAL, filled_full INTEGER, kelly REAL,
  profit_per_100 REAL, flags TEXT, headline TEXT, explanation TEXT, legs TEXT, details TEXT,
  side TEXT, result_ref TEXT
);
CREATE INDEX IF NOT EXISTS ix_findings_ref ON findings(platform, result_ref);
CREATE TABLE IF NOT EXISTS observations (
  id INTEGER PRIMARY KEY, scan_id INTEGER, ts TEXT NOT NULL, source TEXT, game_key TEXT, sport TEXT, event TEXT,
  start_time TEXT, platform TEXT, market_id TEXT, side TEXT, outcome TEXT, best_ask REAL, best_bid REAL,
  eff_price REAL, fair REAL, result_ref TEXT, url TEXT
);
CREATE INDEX IF NOT EXISTS ix_obs_market ON observations(platform, market_id, side, ts);
CREATE INDEX IF NOT EXISTS ix_obs_game ON observations(game_key, ts);
CREATE TABLE IF NOT EXISTS results (
  platform TEXT, result_ref TEXT, result REAL, checked_ts TEXT, settled INTEGER,
  PRIMARY KEY (platform, result_ref)
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def parse(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


class Db:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()

    # --- meta ---
    def get_meta(self, key: str) -> str | None:
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r["value"] if r else None

    def set_meta(self, key: str, value) -> None:
        self.conn.execute("INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          (key, str(value)))

    # --- kirjoitus ---
    def add_scan(self, ts: datetime, mode: str, sports: list[str], hours: float, params: dict) -> int:
        cur = self.conn.execute("INSERT INTO scans(ts, mode, sports, hours, params) VALUES(?,?,?,?,?)",
                                (_iso(ts), mode, ",".join(sports), hours, json.dumps(params)))
        return int(cur.lastrowid)

    def finish_scan(self, scan_id: int, credits_used: int, credits_remaining: int | None, summary: dict) -> None:
        self.conn.execute("UPDATE scans SET credits_used=?, credits_remaining=?, summary=? WHERE id=?",
                          (credits_used, credits_remaining, json.dumps(summary, default=str), scan_id))
        self.conn.commit()

    def add_findings(self, scan_id: int, ts: datetime, findings: list[Finding]) -> None:
        rows = []
        for f in findings:
            rows.append((scan_id, _iso(ts), f.anomaly, f.verdict, f.sport, f.game_key, f.event, _iso(f.start_time),
                         f.outcome, f.platform, f.market_id, f.url, f.ask, f.eff_price, f.fair, f.edge, f.fillable_usd,
                         None if f.filled_full is None else int(f.filled_full), f.kelly, f.profit_per_100,
                         json.dumps(f.flags, ensure_ascii=False), f.headline, f.explanation,
                         json.dumps([l.model_dump() for l in f.legs], ensure_ascii=False),
                         json.dumps(f.details, ensure_ascii=False, default=str),
                         f.details.get("side"), f.details.get("result_ref")))
        self.conn.executemany(
            "INSERT INTO findings(scan_id, ts, anomaly, verdict, sport, game_key, event, start_time, outcome, platform,"
            " market_id, url, ask, eff_price, fair, edge, fillable_usd, filled_full, kelly, profit_per_100, flags,"
            " headline, explanation, legs, details, side, result_ref) VALUES(" + ",".join("?" * 27) + ")", rows)

    def add_observations(self, scan_id: int, ts: datetime, source: str, obs: list[dict]) -> None:
        self.conn.executemany(
            "INSERT INTO observations(scan_id, ts, source, game_key, sport, event, start_time, platform, market_id,"
            " side, outcome, best_ask, best_bid, eff_price, fair, result_ref, url) VALUES(" + ",".join("?" * 17) + ")",
            [(scan_id, _iso(ts), source, o["game_key"], o["sport"], o["event"], _iso(o["start_time"]), o["platform"],
              o["market_id"], o["side"], o["outcome"], o["best_ask"], o["best_bid"], o["eff_price"], o["fair"],
              o["result_ref"], o["url"]) for o in obs])

    def set_result(self, platform: str, result_ref: str, result: float | None, ts: datetime) -> None:
        self.conn.execute(
            "INSERT INTO results(platform, result_ref, result, checked_ts, settled) VALUES(?,?,?,?,?) "
            "ON CONFLICT(platform, result_ref) DO UPDATE SET result=excluded.result, checked_ts=excluded.checked_ts,"
            " settled=excluded.settled", (platform, result_ref, result, _iso(ts), int(result is not None)))

    # --- luku ---
    def history(self, since: datetime) -> dict[tuple, list[Snapshot]]:
        out: dict[tuple, list[Snapshot]] = {}
        for r in self.conn.execute("SELECT * FROM observations WHERE ts >= ?", (_iso(since),)):
            mid = None
            if r["best_ask"] is not None and r["best_bid"] is not None:
                mid = (r["best_ask"] + r["best_bid"]) / 2
            out.setdefault((r["game_key"], r["platform"], r["market_id"], r["side"]), []).append(
                Snapshot(ts=parse(r["ts"]), fair=r["fair"], mid=mid))
        return out

    def pending_results(self, now: datetime, min_age_hours: float = 2.5, limit: int = 300) -> list[tuple[str, str]]:
        """Markkinat, joiden ottelu on alkanut riittävän kauan sitten ja tulos puuttuu."""
        cutoff = _iso(now - timedelta(hours=min_age_hours))
        rows = self.conn.execute(
            "SELECT DISTINCT o.platform, o.result_ref FROM observations o LEFT JOIN results r "
            "ON r.platform=o.platform AND r.result_ref=o.result_ref "
            "WHERE o.result_ref IS NOT NULL AND o.start_time <= ? AND (r.settled IS NULL OR r.settled=0) "
            "LIMIT ?", (cutoff, limit)).fetchall()
        return [(r["platform"], r["result_ref"]) for r in rows]

    def upcoming_tracked(self, now: datetime, until: datetime) -> list[str]:
        """Lajit, joilla on löydöksiä alkamassa ikkunan sisällä (sulkeutumishinnan haku)."""
        rows = self.conn.execute("SELECT DISTINCT sport FROM findings WHERE start_time > ? AND start_time <= ?",
                                 (_iso(now), _iso(until))).fetchall()
        return [r["sport"] for r in rows]

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

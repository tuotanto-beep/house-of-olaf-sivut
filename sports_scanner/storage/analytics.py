"""Historiallinen analyysi: osumatarkkuus, CLV anomaliatyypeittäin ja kalibrointi.

CLV (closing line value) = kuinka paljon arvokkaampi löydös oli juuri ennen ottelun alkua kuin löytöhetkellä.
- clv_fair  = reilu tn sulkeutuessa - toteutuva hinta löytöhetkellä  (positiivinen = ostit halvemmalla kuin loppuarvio)
- clv_price = toteutuva hinta sulkeutuessa - toteutuva hinta löytöhetkellä (positiivinen = markkina liikkui sinun suuntaasi)
Kalibrointi: ovatko 60 %:n reilut todennäköisyydet toteutuneet noin 60 %:ssa tapauksista.
"""
from __future__ import annotations

import math

import pandas as pd

from storage.db import Db

MIN_SAMPLE = 50


def findings_frame(db: Db) -> pd.DataFrame:
    rows = db.query("""
        SELECT f.id, f.ts, f.anomaly, f.verdict, f.sport, f.event, f.start_time, f.outcome, f.platform, f.market_id,
               f.side, f.result_ref, f.ask, f.eff_price, f.fair, f.edge,
               (SELECT o.fair FROM observations o WHERE o.platform=f.platform AND o.market_id=f.market_id
                  AND o.side=f.side AND o.ts > f.ts AND o.ts < f.start_time ORDER BY o.ts DESC LIMIT 1) AS close_fair,
               (SELECT o.eff_price FROM observations o WHERE o.platform=f.platform AND o.market_id=f.market_id
                  AND o.side=f.side AND o.ts > f.ts AND o.ts < f.start_time ORDER BY o.ts DESC LIMIT 1) AS close_eff,
               r.result
        FROM findings f LEFT JOIN results r ON r.platform=f.platform AND r.result_ref=f.result_ref AND r.settled=1
        WHERE f.anomaly IN ('A','D')""")
    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        return df
    # sama markkina löytyy usein monesta skannauksesta: lasketaan vain ensimmäinen löydös per markkina ja tyyppi
    df = df.sort_values("ts").drop_duplicates(["anomaly", "platform", "market_id", "side"], keep="first")
    df["clv_fair"] = df["close_fair"] - df["eff_price"]
    df["clv_price"] = df["close_eff"] - df["eff_price"]
    df["roi"] = df.apply(lambda r: (r["result"] / r["eff_price"] - 1) if pd.notna(r["result"]) else None, axis=1)
    return df


def arbitrage_frame(db: Db) -> pd.DataFrame:
    rows = db.query("SELECT ts, anomaly, verdict, event, profit_per_100, platform FROM findings WHERE anomaly IN ('B','C')"
                    " AND verdict != 'info'")
    return pd.DataFrame([dict(r) for r in rows])


def _mean_se(s: pd.Series) -> tuple[float | None, float | None, int]:
    s = s.dropna().astype(float)
    n = len(s)
    if n == 0:
        return None, None, 0
    m = float(s.mean())
    se = float(s.std(ddof=1) / math.sqrt(n)) if n > 1 else None
    return m, se, n


def by_anomaly(df: pd.DataFrame) -> list[dict]:
    out = []
    if df.empty:
        return out
    for a, g in df.groupby("anomaly"):
        settled = g[g["result"].notna()]
        clv_m, clv_se, clv_n = _mean_se(g["clv_fair"])
        clvp_m, _, _ = _mean_se(g["clv_price"])
        roi_m, roi_se, roi_n = _mean_se(g["roi"])
        out.append({
            "anomaly": a, "count": int(len(g)), "settled": int(len(settled)),
            "hit_rate": float(settled["result"].mean()) if len(settled) else None,
            "expected_hit_rate": float(settled["fair"].mean()) if len(settled) else None,
            "avg_edge": float(g["edge"].mean()),
            "avg_clv_fair": clv_m, "clv_se": clv_se, "clv_n": clv_n, "avg_clv_price": clvp_m,
            "roi": roi_m, "roi_se": roi_se, "roi_n": roi_n,
        })
    return out


def calibration(db: Db, bins: int = 10) -> dict:
    """Sulkeutumishetken havainnot (viimeisin ennen alkua) + lopputulokset."""
    rows = db.query("""
        SELECT o.platform, o.market_id, o.side, o.fair, o.best_ask, o.best_bid, r.result FROM observations o
        JOIN results r ON r.platform=o.platform AND r.result_ref=o.result_ref AND r.settled=1
        WHERE o.fair IS NOT NULL AND o.side='yes' AND o.ts < o.start_time
          AND o.ts = (SELECT MAX(o2.ts) FROM observations o2 WHERE o2.platform=o.platform AND o2.market_id=o.market_id
                      AND o2.side=o.side AND o2.ts < o2.start_time)""")
    df = pd.DataFrame([dict(r) for r in rows])
    if df.empty:
        return {"n": 0, "curve": [], "brier_fair": None, "brier_market": None}
    df = df[df["result"].isin([0.0, 1.0])]
    df["mid"] = (df["best_ask"] + df["best_bid"]) / 2
    df["bin"] = pd.cut(df["fair"], bins=[i / bins for i in range(bins + 1)], include_lowest=True)
    curve = []
    for b, g in df.groupby("bin", observed=True):
        curve.append({"bin": str(b), "n": int(len(g)), "predicted": float(g["fair"].mean()),
                      "actual": float(g["result"].mean()), "market": float(g["mid"].mean()) if g["mid"].notna().any() else None})
    m = df.dropna(subset=["mid"])
    return {
        "n": int(len(df)), "curve": curve,
        "brier_fair": float(((m["fair"] - m["result"]) ** 2).mean()) if len(m) else None,
        "brier_market": float(((m["mid"] - m["result"]) ** 2).mean()) if len(m) else None,
    }


def verdict_text(stats: list[dict], cal: dict) -> str:
    a = next((s for s in stats if s["anomaly"] == "A"), None)
    if not a or a["clv_n"] < MIN_SAMPLE:
        n = a["clv_n"] if a else 0
        return (f"Liian vähän dataa luotettavaan johtopäätökseen: {n} löydöstä, joilla on sulkeutumishinta "
                f"(tarvitaan vähintään {MIN_SAMPLE}). Jatka skannausta ja aja track.py säännöllisesti.")
    m, se = a["avg_clv_fair"], a["clv_se"] or 0
    t = m / se if se else 0
    if m > 0 and t >= 2:
        return (f"Lupaava: löydökset ovat olleet keskimäärin {m * 100:.2f} %-yksikköä parempia kuin sulkeutumishinta "
                f"(t = {t:.1f}). Tämä viittaa todelliseen etuun eikä pelkkään kohinaan.")
    if m > 0:
        return (f"Epäselvä: CLV on positiivinen ({m * 100:.2f} %-yks.), mutta ero voi vielä olla sattumaa (t = {t:.1f}).")
    return (f"Ei näyttöä edusta: löydökset ovat olleet keskimäärin {m * 100:.2f} %-yksikköä huonompia kuin "
            f"sulkeutumishinta (t = {t:.1f}). Todennäköisesti kohinaa.")


def build_report(db: Db) -> dict:
    df = findings_frame(db)
    stats = by_anomaly(df)
    cal = calibration(db)
    arb = arbitrage_frame(db)
    scans = db.query("SELECT COUNT(*) AS n, MIN(ts) AS first, MAX(ts) AS last FROM scans WHERE mode='scan'")[0]
    return {
        "scans": dict(scans), "by_anomaly": stats, "calibration": cal,
        "arbitrage": {"count": int(len(arb)),
                      "avg_profit_per_100": float(arb["profit_per_100"].mean()) if len(arb) else None},
        "verdict": verdict_text(stats, cal),
    }

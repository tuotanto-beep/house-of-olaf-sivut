from datetime import datetime, timedelta, timezone

import pytest

from models import Finding
from storage.analytics import build_report, findings_frame
from storage.db import Db

T0 = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)
START = T0 + timedelta(hours=6)


def obs(ts_offset_h, eff, fair, ask=0.5, bid=0.49, market="tok1"):
    return dict(game_key="g", sport="nhl", event="A @ B", start_time=START, platform="polymarket", market_id=market,
                side="yes", outcome="A", best_ask=ask, best_bid=bid, eff_price=eff, fair=fair,
                result_ref="m1:0", url="u")


@pytest.fixture()
def db(tmp_path):
    d = Db(tmp_path / "t.db")
    yield d
    d.close()


def test_clv_and_hit_rate(db):
    f = Finding(anomaly="A", verdict="hyvä", sport="nhl", game_key="g", event="A @ B", start_time=START, outcome="A",
                platform="polymarket", market_id="tok1", url="u", ask=0.50, eff_price=0.5125, fair=0.56, edge=0.0475,
                details={"side": "yes", "result_ref": "m1:0"})
    sid = db.add_scan(T0, "scan", ["nhl"], 48, {})
    db.add_findings(sid, T0, [f])
    db.add_observations(sid, T0, "scan", [obs(0, 0.5125, 0.56)])
    # myöhempi havainto ennen alkua = sulkeutumishinta
    db.add_observations(sid, START - timedelta(minutes=10), "track", [obs(0, 0.545, 0.57, ask=0.53, bid=0.52)])
    # havainto ottelun alun jälkeen ei saa vaikuttaa
    db.add_observations(sid, START + timedelta(minutes=10), "track", [obs(0, 0.9, 0.9)])
    db.set_result("polymarket", "m1:0", 1.0, START + timedelta(hours=3))
    db.conn.commit()

    df = findings_frame(db)
    row = df.iloc[0]
    assert row["clv_fair"] == pytest.approx(0.57 - 0.5125)
    assert row["clv_price"] == pytest.approx(0.545 - 0.5125)
    assert row["roi"] == pytest.approx(1 / 0.5125 - 1)

    rep = build_report(db)
    a = rep["by_anomaly"][0]
    assert a["hit_rate"] == 1.0 and a["settled"] == 1
    assert "Liian vähän dataa" in rep["verdict"]
    cal = rep["calibration"]
    assert cal["n"] == 1 and cal["curve"][0]["actual"] == 1.0


def test_duplicate_findings_counted_once(db):
    f = Finding(anomaly="A", verdict="hyvä", sport="nhl", game_key="g", event="e", start_time=START, outcome="A",
                platform="polymarket", market_id="tok1", url="u", eff_price=0.5, fair=0.55, edge=0.05,
                details={"side": "yes", "result_ref": "m1:0"})
    for h in range(3):
        sid = db.add_scan(T0 + timedelta(hours=h), "scan", ["nhl"], 48, {})
        db.add_findings(sid, T0 + timedelta(hours=h), [f])
    db.conn.commit()
    assert len(findings_frame(db)) == 1


def test_pending_results(db):
    sid = db.add_scan(T0, "scan", ["nhl"], 48, {})
    db.add_observations(sid, T0, "scan", [obs(0, 0.5, 0.5)])
    db.conn.commit()
    assert db.pending_results(START + timedelta(hours=1)) == []           # ottelu kesken
    assert db.pending_results(START + timedelta(hours=3)) == [("polymarket", "m1:0")]
    db.set_result("polymarket", "m1:0", 0.0, START + timedelta(hours=3))
    assert db.pending_results(START + timedelta(hours=3)) == []

from datetime import datetime, timedelta, timezone

import pytest

from anomalies.detectors import Snapshot, analyze
from config import Settings
from matching.matcher import Mappings, match_games
from matching.normalize import abbr, best_similarity, team_similarity
from models import BinaryLine, BookOdds, FeeModel, Level, MarketGame, Quote, RefGame

NOW = datetime(2026, 12, 7, 20, 0, tzinfo=timezone.utc)
START = NOW + timedelta(hours=4)
PM_FEE = FeeModel(kind="polymarket", rate=0.05)
K_FEE = FeeModel(kind="kalshi", multiplier=1.0)
S = Settings(odds_api_key=None)


def q(platform, label, ask, bid=None, size=10000, fee=None, side="yes", mid=None, draw=False):
    return Quote(platform=platform, market_id=mid or f"{platform}-{label}-{side}", side=side, label=label, is_draw=draw,
                 asks=[Level(price=ask, size=size)] if ask is not None else [],
                 bids=[Level(price=bid if bid is not None else ask - 0.01, size=size)],
                 fee=fee or (PM_FEE if platform == "polymarket" else K_FEE), volume_usd=50000, url="https://x",
                 rules="If X wins, resolves Yes.")


def ref(odds_away, odds_home, upd=NOW):
    return RefGame(sport="nhl", event_id="e1", away="New Jersey Devils", home="New York Rangers", start_time=START + timedelta(minutes=10),
                   books={"pinnacle": BookOdds(back={"New Jersey Devils": odds_away, "New York Rangers": odds_home}, last_update=upd)})


def pm_game(a_ask, h_ask, lines=None):
    return MarketGame(platform="polymarket", sport="nhl", game_id="pm1", title="Devils vs. Rangers", start_time=START,
                      teams=["Devils", "Rangers"], abbrevs=["nj", "nyr"],
                      quotes=[q("polymarket", "Devils", a_ask), q("polymarket", "Rangers", h_ask)], lines=lines or [])


def k_game(a_ask, h_ask):
    return MarketGame(platform="kalshi", sport="nhl", game_id="KXNHLGAME-26DEC07NJNYR", title="New Jersey vs New York R",
                      start_time=START, teams=["New Jersey", "New York R"], abbrevs=["NJ", "NYR"],
                      quotes=[q("kalshi", "New Jersey", a_ask), q("kalshi", "New York R", h_ask)])


def run(refs, games, settings=S, history=None):
    matched, issues = match_games(refs, games, Mappings(), settings.match_time_tolerance_min)
    assert len(matched) == 1, matched
    return analyze(matched[0], settings, three_way=False, history=history, now=NOW), matched[0]


# ---------- normalisointi ----------
def test_team_similarity():
    assert team_similarity("Devils", "New Jersey Devils") == 100
    assert team_similarity("New York R", "New York Rangers") == 100
    assert team_similarity("New York R", "New York Islanders") < 85
    assert team_similarity("Ipswich Town FC", "Ipswich Town") == 100
    assert team_similarity("Manchester City", "Manchester United") < 85
    assert best_similarity(["Blue Jackets", abbr("cbj")], ["Columbus", abbr("CBJ")]) == 100
    assert best_similarity(["Jets"], ["Winnipeg Jets"]) == 100     # lyhyt nimi ei ole lyhenne
    assert best_similarity(["Heat", abbr("mia")], ["Miami", abbr("nyk")]) < 50


# ---------- yhdistäminen ----------
def test_match_three_sources():
    a, mg = run([ref(1.69, 2.30)], [pm_game(0.58, 0.43), k_game(0.57, 0.44)])
    assert set(mg.games) == {"polymarket", "kalshi"}
    assert mg.outcome_of("kalshi", "New York R") == "New York Rangers"
    assert mg.outcome_of("polymarket", "Devils") == "New Jersey Devils"
    assert not mg.low_confidence


def test_match_without_reference_uses_abbreviations():
    matched, _ = match_games([], [pm_game(0.58, 0.43), k_game(0.57, 0.44)], Mappings())
    assert len(matched) == 1 and set(matched[0].games) == {"polymarket", "kalshi"}


def test_no_match_when_time_far():
    g = k_game(0.57, 0.44)
    g.start_time = START + timedelta(days=1)
    matched, _ = match_games([], [pm_game(0.58, 0.43), g], Mappings())
    assert len(matched) == 2


def test_low_confidence_not_used():
    g = k_game(0.30, 0.30)
    g.teams = ["New Jersey", "New York I"]
    g.quotes = [q("kalshi", "New Jersey", 0.30), q("kalshi", "New York I", 0.30)]
    g.abbrevs = ["NJ", "NYI"]
    g.start_time = START + timedelta(minutes=60)  # yksi joukkue täsmää, mutta aika ei ole <= 30 min
    matched, issues = match_games([ref(1.69, 2.30)], [g], Mappings())
    low = [m for m in matched if m.low_confidence]
    assert low and issues
    res = analyze(low[0], S, three_way=False, now=NOW)
    assert all(f.anomaly == "E" for f in res.findings)


def test_forced_mapping():
    g = k_game(0.57, 0.44)
    g.start_time = START + timedelta(days=2)
    mp = Mappings({"force_match": [{"polymarket": "pm1", "kalshi": "KXNHLGAME-26DEC07NJNYR"}]})
    matched, _ = match_games([], [pm_game(0.58, 0.43), g], mp)
    assert len(matched) == 1


# ---------- A ----------
def test_edge_detected_after_fees():
    # fair Devils ~0.579; PM ask 0.52 -> eff ~0.5325 -> edge ~4.6 pp
    a, _ = run([ref(1.69, 2.30)], [pm_game(0.52, 0.49)])
    edges = [f for f in a.findings if f.anomaly == "A"]
    assert len(edges) == 1
    f = edges[0]
    assert f.outcome == "New Jersey Devils" and f.platform == "polymarket"
    assert f.edge == pytest.approx(0.579 - (0.52 + 0.05 * 0.52 * 0.48), abs=0.002)
    assert f.verdict == "hyvä"
    assert 0 < f.kelly <= 0.02


def test_fees_remove_small_edge():
    # mid-tason ero 2 snt, mutta maksut syövät sen -> ei löydöstä 3 pp kynnyksellä
    a, _ = run([ref(1.69, 2.30)], [pm_game(0.56, 0.45)])
    assert not [f for f in a.findings if f.anomaly == "A"]


def test_edge_flagged_when_reference_old():
    a, _ = run([ref(1.69, 2.30, upd=NOW - timedelta(minutes=40))], [pm_game(0.52, 0.49)])
    f = [f for f in a.findings if f.anomaly == "A"][0]
    assert "referenssi_vanha" in f.flags and f.verdict == "tarkista"


def test_thin_book_flagged():
    g = pm_game(0.52, 0.49)
    g.quotes[0] = q("polymarket", "Devils", 0.52, size=20)
    a, _ = run([ref(1.69, 2.30)], [g])
    f = [f for f in a.findings if f.anomaly == "A"][0]
    assert "ohut_likviditeetti" in f.flags and f.verdict == "tarkista"


# ---------- B ----------
def test_cross_arbitrage_detected():
    # Devils Kalshista 0.50 + Rangers Polymarketista 0.44 = 0.94 + maksut (~0.0175 + 0.0123) < 1
    a, _ = run([], [pm_game(0.60, 0.44), k_game(0.50, 0.55)])
    b = [f for f in a.findings if f.anomaly == "B"]
    assert len(b) == 1
    f = b[0]
    assert f.profit_per_100 > 0
    assert {l.platform for l in f.legs} == {"polymarket", "kalshi"}
    assert "säännöt_voivat_erota" in f.flags


def test_no_cross_arbitrage_when_fees_eat_it():
    # 0.57 + 0.42 = 0.99 ennen maksuja, maksujen jälkeen > 1
    a, _ = run([], [pm_game(0.60, 0.42), k_game(0.57, 0.60)])
    assert not [f for f in a.findings if f.anomaly == "B"]


# ---------- C ----------
def test_internal_ask_sum_below_one():
    a, _ = run([], [pm_game(0.45, 0.45)])
    c = [f for f in a.findings if f.anomaly == "C" and f.verdict != "info"]
    assert c and c[0].profit_per_100 > 0


def test_internal_bid_sum_above_one_is_info():
    g = pm_game(0.60, 0.50)
    g.quotes = [q("polymarket", "Devils", 0.60, bid=0.55), q("polymarket", "Rangers", 0.52, bid=0.50)]
    a, _ = run([], [g])
    c = [f for f in a.findings if f.anomaly == "C" and f.verdict == "info"]
    assert c and c[0].edge == pytest.approx(0.05)


def test_nested_spread_inconsistency():
    # "Devils -1.5" (Rangers +1.5 maksaa 0.30) + "Devils voittaa" 0.55 = 0.85 < 1 -> aina vähintään 1 takaisin
    line = BinaryLine(kind="spread", line=-1.5, team="Devils",
                      yes=q("polymarket", "Devils", 0.72, mid="sp-yes"), no=q("polymarket", "Rangers", 0.30, mid="sp-no"))
    a, _ = run([], [pm_game(0.55, 0.47, lines=[line])])
    nested = [f for f in a.findings if f.anomaly == "C" and "+" in f.outcome]
    assert nested and nested[0].profit_per_100 > 0


def test_nested_totals_inconsistency():
    lo = BinaryLine(kind="total", line=4.5, yes=q("polymarket", "Over", 0.50, mid="o45"), no=q("polymarket", "Under", 0.52, mid="u45"))
    hi = BinaryLine(kind="total", line=5.5, yes=q("polymarket", "Over", 0.60, mid="o55"), no=q("polymarket", "Under", 0.41, mid="u55"))
    a, _ = run([], [pm_game(0.58, 0.43, lines=[lo, hi])])
    assert [f for f in a.findings if f.anomaly == "C" and f.outcome.startswith("Yli 4.5")]


# ---------- D ----------
def test_stale_price_detected():
    hist = {}
    a0, mg = run([ref(1.69, 2.30)], [pm_game(0.56, 0.45)])
    obs = [o for o in a0.observations if o["outcome"] == "New Jersey Devils"][0]
    key = (mg.key, "polymarket", obs["market_id"], "yes")
    hist[key] = [Snapshot(ts=NOW - timedelta(minutes=10), fair=0.55, mid=0.555)]
    a, _ = run([ref(1.69, 2.30)], [pm_game(0.56, 0.45)], history=hist)
    d = [f for f in a.findings if f.anomaly == "D"]
    assert d and d[0].details["fair_move"] == pytest.approx(0.029, abs=0.002)


def test_stale_ignores_old_history():
    a0, mg = run([ref(1.69, 2.30)], [pm_game(0.56, 0.45)])
    obs = [o for o in a0.observations if o["outcome"] == "New Jersey Devils"][0]
    hist = {(mg.key, "polymarket", obs["market_id"], "yes"): [Snapshot(ts=NOW - timedelta(hours=3), fair=0.5, mid=0.555)]}
    a, _ = run([ref(1.69, 2.30)], [pm_game(0.56, 0.45)], history=hist)
    assert not [f for f in a.findings if f.anomaly == "D"]


# ---------- E ----------
def test_quality_flags_wide_spread():
    g = pm_game(0.58, 0.43)
    g.quotes[0] = q("polymarket", "Devils", 0.58, bid=0.50)
    a, _ = run([], [g])
    e = [f for f in a.findings if f.anomaly == "E"]
    assert e and "leveä_spread" in e[0].flags and e[0].verdict == "info"

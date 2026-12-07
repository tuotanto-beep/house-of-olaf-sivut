import math

import pytest

from models import FeeModel, Level
from pricing.devig import devig, exchange_mid, multiplicative, power, shin
from pricing.execution import cost_for_shares, depth_usd, fill_for_stake, kelly_fraction
from pricing.fees import fee_per_share, order_fee

PM = FeeModel(kind="polymarket", rate=0.05, exponent=1)
KALSHI = FeeModel(kind="kalshi", multiplier=1.0)


# ---------- devig ----------
@pytest.mark.parametrize("method", ["multiplicative", "power", "shin"])
def test_devig_sums_to_one(method):
    for odds in ([1.69, 2.30], [2.99, 3.57, 2.40], [1.36, 3.39], [1.05, 15.0]):
        p = devig(odds, method)
        assert math.isclose(sum(p), 1.0, abs_tol=1e-9)
        assert all(0 < x < 1 for x in p)


def test_multiplicative_known_value():
    p = multiplicative([1.69, 2.30])
    q = [1 / 1.69, 1 / 2.30]
    assert p[0] == pytest.approx(q[0] / sum(q))


def test_power_matches_manual_example():
    # Vaiheen 1 esimerkki: Pinnacle Devils 1.69 / Rangers 2.30 -> ~0.579 / 0.421
    p = power([1.69, 2.30])
    assert p[0] == pytest.approx(0.579, abs=0.001)


def test_power_and_shin_shift_margin_to_longshot():
    # Favourite-longshot: power ja Shin antavat favoriitille enemmän kuin multiplicative.
    odds = [1.25, 4.5]
    m, pw, sh = multiplicative(odds), power(odds), shin(odds)
    assert pw[0] > m[0]
    assert sh[0] > m[0]


def test_no_margin_returns_implied():
    p = power([2.0, 2.0])
    assert p == pytest.approx([0.5, 0.5])


def test_exchange_mid():
    p = exchange_mid([2.42, 3.15, 3.60], [2.44, 3.20, 3.65])
    assert sum(p) == pytest.approx(1.0)
    assert p[0] == pytest.approx(0.41, abs=0.005)


def test_bad_odds_raise():
    with pytest.raises(ValueError):
        devig([1.0, 2.0])
    with pytest.raises(ValueError):
        devig([2.0, 2.0], "foo")


# ---------- fees ----------
def test_polymarket_fee_matches_docs_table():
    # docs.polymarket.com/trading/fees: 100 osaketta, hinta 0.50 -> 1.25 USD; 0.30 -> 1.05 USD; 0.95 -> 0.24
    assert order_fee(PM, [(0.50, 100)]) == pytest.approx(1.25)
    assert order_fee(PM, [(0.30, 100)]) == pytest.approx(1.05)
    assert order_fee(PM, [(0.95, 100)]) == pytest.approx(0.2375, abs=1e-5)


def test_polymarket_fee_symmetric():
    assert fee_per_share(PM, 0.3) == pytest.approx(fee_per_share(PM, 0.7))


def test_kalshi_fee_rounds_up_to_cent():
    # 0.07 * 100 * 0.5 * 0.5 = 1.75 ; 0.07 * 100 * 0.1 * 0.9 = 0.63
    assert order_fee(KALSHI, [(0.50, 100)]) == pytest.approx(1.75)
    assert order_fee(KALSHI, [(0.10, 100)]) == pytest.approx(0.63)
    # 0.07 * 1 * 0.5 * 0.5 = 0.0175 -> 0.02
    assert order_fee(KALSHI, [(0.50, 1)]) == pytest.approx(0.02)


def test_kalshi_multiplier():
    half = FeeModel(kind="kalshi", multiplier=0.5)
    assert order_fee(half, [(0.50, 100)]) == pytest.approx(0.88)  # 0.875 -> 0.88


def test_no_fee():
    assert order_fee(FeeModel(), [(0.5, 100)]) == 0


# ---------- syvyys ja toteutuva hinta ----------
def test_fill_uses_ask_and_walks_book():
    asks = [Level(price=0.50, size=100), Level(price=0.52, size=1000)]
    f = fill_for_stake(asks, 100.0, FeeModel())
    assert f.filled_full
    assert f.levels_used == 2
    assert f.shares == pytest.approx(100 + 50 / 0.52)
    assert f.eff_price > 0.50


def test_fill_includes_fees_within_stake():
    asks = [Level(price=0.58, size=100000)]
    f = fill_for_stake(asks, 100.0, PM)
    assert f.total == pytest.approx(100.0, abs=0.01)
    assert f.eff_price == pytest.approx(0.58 + 0.05 * 0.58 * 0.42, abs=1e-4)


def test_fill_thin_book():
    f = fill_for_stake([Level(price=0.4, size=10)], 100.0, FeeModel())
    assert not f.filled_full
    assert f.total == pytest.approx(4.0)


def test_fill_empty_book():
    assert fill_for_stake([], 100, PM) is None


def test_cost_for_shares_insufficient_depth():
    assert cost_for_shares([Level(price=0.4, size=10)], 20, FeeModel()) is None
    c = cost_for_shares([Level(price=0.4, size=10), Level(price=0.5, size=10)], 20, FeeModel())
    assert c.cost == pytest.approx(9.0)


def test_depth_usd():
    asks = [Level(price=0.40, size=100), Level(price=0.45, size=100), Level(price=0.60, size=100)]
    assert depth_usd(asks, 0.45) == pytest.approx(85.0)


# ---------- Kelly ----------
def test_kelly_quarter_and_cap():
    assert kelly_fraction(0.55, 0.50) == pytest.approx(min(0.02, 0.25 * 0.05 / 0.5))
    assert kelly_fraction(0.90, 0.50) == pytest.approx(0.02)
    assert kelly_fraction(0.45, 0.50) == 0.0


# ---------- reilu hinta ja järkevyystarkistukset ----------
from datetime import datetime, timezone

from models import BookOdds, RefGame
from pricing.fair import fair_prices


def _ref(books):
    return RefGame(sport="nhl", event_id="x", home="H", away="A", start_time=datetime(2026, 12, 8, tzinfo=timezone.utc),
                   books=books)


def test_empty_exchange_placeholder_is_rejected():
    # Oikea havainto: tyhjä Betfair-markkina back 1.01 / lay 110
    r = _ref({"betfair_ex_uk": BookOdds(back={"A": 1.01, "H": 1.51}, lay={"A": 2.96, "H": 110.0})})
    assert fair_prices(r) is None


def test_consensus_of_pinnacle_and_betfair():
    r = _ref({"pinnacle": BookOdds(back={"A": 2.19, "H": 1.76}),
              "betfair_ex_uk": BookOdds(back={"A": 2.22, "H": 1.80}, lay={"A": 2.26, "H": 1.82}),
              "betfair_ex_eu": BookOdds(back={"A": 2.22, "H": 1.80}, lay={"A": 2.26, "H": 1.82})})
    fp = fair_prices(r)
    assert sorted(fp.sources) == ["betfair", "pinnacle"]      # betfair-alueet yhtenä lähteenä
    assert sum(fp.probs.values()) == pytest.approx(1.0)
    assert 0.44 < fp.probs["A"] < 0.45


def test_bookmaker_with_absurd_margin_rejected():
    r = _ref({"pinnacle": BookOdds(back={"A": 1.5, "H": 1.5})})   # 133 % kirja
    assert fair_prices(r) is None

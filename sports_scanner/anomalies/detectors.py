"""Anomaliat A-E yhdelle yhdistetylle ottelulle.

A  Edge reiluun hintaan: reilu tn - toteutuva hinta maksuineen >= kynnys.
B  Ristiinarbitraasi: kaikki lopputulokset ostettavissa eri alustoilta yhteishintaan < 1 maksuineen.
C  Sisäinen epäjohdonmukaisuus: saman alustan ask-summa < 1 (arbitraasi), bid-summa > 1 (info),
   ja sisäkkäiset markkinat (spread vs. voittaja, totals-portaat).
D  Vanhentunut hinta: sharp-linja liikkunut >= stale_move, mutta markkinahinta ei ole seurannut.
E  Laatuliput: ohut likviditeetti, leveä spread, pieni volyymi, epäselvät säännöt (varoituksia).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime, timezone

from anomalies import explain as ex
from config import Settings
from matching.matcher import ref_outcome_names
from models import DRAW, Finding, Leg, MatchedGame, Quote
from pricing.execution import Fill, cost_for_shares, fill_for_stake, kelly_fraction
from pricing.fair import FairPrices, fair_prices, minutes_old
from pricing.fees import fee_per_share



@dataclass
class Snapshot:
    ts: datetime
    fair: float | None
    mid: float | None


@dataclass
class GameAnalysis:
    findings: list[Finding] = field(default_factory=list)
    observations: list[dict] = field(default_factory=list)
    has_fair: bool = False


def quote_flags(q: Quote, fill: Fill | None, s: Settings) -> list[str]:
    flags = []
    if fill is None or not fill.filled_full:
        flags.append("ohut_likviditeetti")
    if q.spread is not None and q.spread > s.wide_spread + 1e-9:
        flags.append("leveä_spread")
    if q.volume_usd is not None and q.volume_usd < s.low_volume_usd:
        flags.append("pieni_volyymi")
    if not q.rules:
        flags.append("säännöt_puuttuvat")
    return flags


def verdict(flags: list[str]) -> str:
    return "tarkista" if any(f in ex.SERIOUS for f in flags) else "hyvä"


def _mid(q: Quote) -> float | None:
    if q.best_ask is None or q.best_bid is None:
        return None
    return (q.best_ask + q.best_bid) / 2


def outcomes_for(mg: MatchedGame, three_way: bool) -> list[str]:
    return list(mg.teams[:2]) + ([DRAW] if three_way else [])


def fair_for_game(mg: MatchedGame, s: Settings, three_way: bool) -> tuple[dict[str, float] | None, FairPrices | None]:
    if not mg.ref or mg.low_confidence:
        return None, None
    fp = fair_prices(mg.ref, s.devig_method)
    if fp is None:
        return None, None
    names = ref_outcome_names(mg)
    probs = {names[k]: v for k, v in fp.probs.items() if k in names}
    want = set(outcomes_for(mg, three_way))
    if set(probs) != want:
        return None, fp
    return probs, fp


def analyze(mg: MatchedGame, s: Settings, three_way: bool, history: dict[tuple, list[Snapshot]] | None = None,
            now: datetime | None = None) -> GameAnalysis:
    now = now or datetime.now(timezone.utc)
    out = GameAnalysis()
    history = history or {}
    base = dict(sport=mg.sport, game_key=mg.key, event=mg.title, start_time=mg.start_time)

    if mg.low_confidence:
        for g in mg.games.values():
            h, t = ex.explain_quality(g.platform, ["epävarma_yhdistäminen"])
            out.findings.append(Finding(anomaly="E", verdict="info", outcome="-", platform=g.platform,
                                        market_id=g.game_id, url=g.url, flags=["epävarma_yhdistäminen"],
                                        headline=h, explanation=t + " " + "; ".join(mg.notes), **base))
        return out

    fair, fp = fair_for_game(mg, s, three_way)
    out.has_fair = fair is not None
    game_flags: list[str] = []
    if fp is not None:
        age = minutes_old(fp, now)
        if age is not None and age > s.ref_stale_minutes:
            game_flags.append("referenssi_vanha")
        if fp.max_disagreement > s.ref_disagree:
            game_flags.append("lähteet_eri_mieltä")
        if len(fp.sources) == 1:
            game_flags.append("yksi_referenssi")
    if mg.start_time and (mg.start_time - now).total_seconds() < 15 * 60:
        game_flags.append("alkaa_pian")
    if mg.confidence < 1.0:
        game_flags.append("yhdistäminen_päätelty")

    # --- per lopputulos: havainnot, A, D, E ---
    quotes_by_outcome: dict[str, list[Quote]] = {}
    for platform, g in mg.games.items():
        quality: set[str] = set()
        for q in g.quotes:
            outcome = mg.outcome_of(platform, q.label)
            if outcome is None:
                continue
            quotes_by_outcome.setdefault(outcome, []).append(q)
            fill = fill_for_stake(q.asks, s.stake_usd, q.fee)
            qflags = quote_flags(q, fill, s)
            if q.side == "yes":
                quality.update(f for f in qflags if f in ("ohut_likviditeetti", "leveä_spread", "pieni_volyymi", "säännöt_puuttuvat"))
            p = fair.get(outcome) if fair else None
            out.observations.append(dict(
                game_key=mg.key, sport=mg.sport, event=mg.title, start_time=mg.start_time, platform=platform,
                market_id=q.market_id, side=q.side, outcome=outcome, best_ask=q.best_ask, best_bid=q.best_bid,
                eff_price=fill.eff_price if fill else None, fair=p, result_ref=q.result_ref, url=q.url))
            if p is None or fill is None:
                continue
            edge = p - fill.eff_price
            flags = qflags + game_flags
            common = dict(outcome=outcome, platform=platform, market_id=q.market_id, url=q.url, ask=q.best_ask,
                          eff_price=fill.eff_price, fair=p, edge=edge, fillable_usd=fill.total,
                          filled_full=fill.filled_full, kelly=kelly_fraction(p, fill.eff_price, s.kelly_fraction, s.kelly_cap),
                          profit_per_100=100 * (p / fill.eff_price - 1), **base)
            if edge >= s.min_edge:
                h, t = ex.explain_edge(outcome, platform, q.best_ask or fill.avg_price, fill.eff_price, p, s.stake_usd)
                out.findings.append(Finding(anomaly="A", verdict=verdict(flags), flags=flags, headline=h,
                                            explanation=t, details={"side": q.side, "shares": fill.shares, "result_ref": q.result_ref}, **common))
            # D: vanhentunut hinta
            hist = history.get((mg.key, platform, q.market_id, q.side)) or []
            mid = _mid(q)
            prev = [h for h in hist if 60 <= (now - h.ts).total_seconds() <= s.stale_minutes * 60
                    and h.fair is not None and h.mid is not None]
            if prev and mid is not None and edge > 0:
                h0 = min(prev, key=lambda h: h.ts)
                fm, mm = p - h0.fair, mid - h0.mid
                if fm >= s.stale_move and abs(mm) <= 0.25 * fm:
                    mins = round((now - h0.ts).total_seconds() / 60)
                    hd, t = ex.explain_stale(outcome, platform, fm, mm, mins, p, fill.eff_price)
                    out.findings.append(Finding(anomaly="D", verdict="tarkista", flags=flags, headline=hd, explanation=t,
                                                details={"fair_move": fm, "price_move": mm, "minutes": mins, "side": q.side, "result_ref": q.result_ref}, **common))
        if quality:
            fl = sorted(quality)
            h, t = ex.explain_quality(platform, fl)
            out.findings.append(Finding(anomaly="E", verdict="info", outcome="-", platform=platform, market_id=g.game_id,
                                        url=g.url, flags=fl, headline=h, explanation=t, **base))

    # --- B ja C: koko lopputulosjoukon ostaminen ---
    outs = outcomes_for(mg, three_way)
    exhaustive = all(g.exhaustive for g in mg.games.values())
    if exhaustive and all(o in quotes_by_outcome for o in outs):
        out.findings.extend(_bundle_findings(mg, outs, quotes_by_outcome, s, base, game_flags))

    # --- C: bid-summa > 1 samalla alustalla ---
    for platform, g in mg.games.items():
        yes = {mg.outcome_of(platform, q.label): q for q in g.quotes if q.side == "yes"}
        if g.exhaustive and set(yes) >= set(outs) and all(yes[o].best_bid is not None for o in outs):
            total_bid = sum(yes[o].best_bid for o in outs)
            if total_bid > 1.0 + 1e-9:
                h, t = ex.explain_bid_sum(platform, total_bid)
                out.findings.append(Finding(anomaly="C", verdict="info", outcome="kaikki", platform=platform,
                                            market_id=g.game_id, url=g.url, edge=total_bid - 1, headline=h,
                                            explanation=t, flags=game_flags, **base))

    # --- C: sisäkkäiset markkinat (Polymarket spread / totals) ---
    pm = mg.games.get("polymarket")
    if pm and pm.lines:
        out.findings.extend(_nested_findings(mg, pm, s, base, game_flags))
    return out


def _price_bundle(legs: list[Quote], stake: float) -> tuple[list[Fill], float, bool] | None:
    unit = sum((q.best_ask or 1) + fee_per_share(q.fee, q.best_ask or 1) for q in legs)
    shares = stake / unit
    limited = False
    while shares >= 1:
        fills = [cost_for_shares(q.asks, shares, q.fee) for q in legs]
        if all(fills):
            return fills, shares, limited
        shares /= 2
        limited = True
    return None


def _bundle_findings(mg, outs, quotes_by_outcome, s, base, game_flags) -> list[Finding]:
    found = []
    options = []
    for o in outs:
        qs = [q for q in quotes_by_outcome[o] if q.best_ask is not None]
        if not qs:
            return []
        options.append(qs)
    best_cross, best_single = None, {}
    for combo in itertools.product(*options):
        if len({q.market_id for q in combo}) < len(combo):
            continue  # sama markkina molemmin puolin (YES+NO) on aina >= 1
        unit = sum(q.best_ask + fee_per_share(q.fee, q.best_ask) for q in combo)
        platforms = {q.platform for q in combo}
        if len(platforms) > 1:
            if best_cross is None or unit < best_cross[0]:
                best_cross = (unit, combo)
        else:
            p = next(iter(platforms))
            if p not in best_single or unit < best_single[p][0]:
                best_single[p] = (unit, combo)
    cands = []
    if best_cross:
        cands.append(("B", best_cross[1]))
    cands += [("C", v[1]) for v in best_single.values()]
    for kind, combo in cands:
        if sum(q.best_ask for q in combo) >= 1.0:
            continue
        priced = _price_bundle(list(combo), s.stake_usd)
        if not priced:
            continue
        fills, shares, limited = priced
        total = sum(f.total for f in fills)
        if total >= shares:
            continue
        legs = [Leg(platform=q.platform, outcome=o, market_id=q.market_id, url=q.url, shares=shares, cost=f.total,
                    avg_price=f.avg_price) for q, o, f in zip(combo, outs, fills)]
        flags = list(game_flags) + (["säännöt_voivat_erota"] if kind == "B" else []) + (["syvyys_rajoitti"] if limited else [])
        h, t = ex.explain_arb(kind, [l.model_dump() for l in legs], total, shares)
        found.append(Finding(anomaly=kind, verdict=verdict(flags), outcome="kaikki lopputulokset",
                             platform=" + ".join(sorted({ex.PLATFORM[q.platform] for q in combo})),
                             market_id=",".join(q.market_id for q in combo), url=combo[0].url,
                             ask=sum(q.best_ask for q in combo), eff_price=total / shares, fair=None,
                             edge=1 - total / shares, fillable_usd=total, filled_full=not limited,
                             profit_per_100=100 * (shares / total - 1), flags=flags, headline=h, explanation=t,
                             legs=legs, **base))
    return found


def _nested_findings(mg, pm, s, base, game_flags) -> list[Finding]:
    found = []
    ml = {q.label: q for q in pm.quotes if q.side == "yes" and not q.is_draw}
    pairs: list[tuple[str, Quote, str, Quote, str]] = []
    for ln in pm.lines:
        if ln.kind != "spread" or abs(ln.line % 1) != 0.5 or ln.team not in ml:
            continue
        other = next((t for t in ml if t != ln.team), None)
        if other is None:
            continue
        if ln.line < 0:
            desc = (f"\"{ln.team} voittaa vähintään {abs(ln.line) + 0.5:.0f} maalin/pisteen erolla\" ei voi olla "
                    f"todennäköisempää kuin \"{ln.team} voittaa\".")
            pairs.append((ln.team, ml[ln.team], f"{other} {ln.line * -1:+.1f}", ln.no, desc))
        else:
            desc = f"\"{ln.team} {ln.line:+.1f}\" ei voi olla epätodennäköisempää kuin \"{ln.team} voittaa\"."
            pairs.append((f"{ln.team} {ln.line:+.1f}", ln.yes, other, ml[other], desc))
    totals = sorted([ln for ln in pm.lines if ln.kind == "total" and abs(ln.line % 1) == 0.5], key=lambda l: l.line)
    for lo, hi in itertools.combinations(totals, 2):
        desc = f"Yli {lo.line} maalia/pistettä ei voi olla epätodennäköisempää kuin yli {hi.line}."
        pairs.append((f"Yli {lo.line}", lo.yes, f"Alle {hi.line}", hi.no, desc))
    for la, qa, lb, qb, desc in pairs:
        if qa.best_ask is None or qb.best_ask is None or qa.best_ask + qb.best_ask >= 1.0:
            continue
        priced = _price_bundle([qa, qb], s.stake_usd)
        if not priced:
            continue
        fills, shares, limited = priced
        total = sum(f.total for f in fills)
        if total >= shares:
            continue
        legs = [Leg(platform="polymarket", outcome=lbl, market_id=q.market_id, url=q.url, shares=shares, cost=f.total,
                    avg_price=f.avg_price) for lbl, q, f in ((la, qa, fills[0]), (lb, qb, fills[1]))]
        flags = list(game_flags) + (["syvyys_rajoitti"] if limited else [])
        h, t = ex.explain_nested(desc, [l.model_dump() for l in legs], total, shares)
        found.append(Finding(anomaly="C", verdict=verdict(flags), outcome=f"{la} + {lb}", platform="Polymarket",
                             market_id=f"{qa.market_id},{qb.market_id}", url=qa.url, ask=qa.best_ask + qb.best_ask,
                             eff_price=total / shares, edge=1 - total / shares, fillable_usd=total,
                             filled_full=not limited, profit_per_100=100 * (shares / total - 1), flags=flags,
                             headline=h, explanation=t, legs=legs, **base))
    return found

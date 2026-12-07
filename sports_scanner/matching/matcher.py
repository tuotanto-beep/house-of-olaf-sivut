"""Saman ottelun tunnistaminen eri lähteistä.

Pisteytys ottelupareille (sama laji, alkamisajat toleranssin sisällä):
- molemmat joukkueet tunnistettu (min-samankaltaisuus >= 85)            -> varma
- toinen joukkue tunnistettu täysin (>= 95) ja alkamisaika <= 30 min      -> varma
  (joukkue ei voi pelata kahta ottelua samaan aikaan, toinen päätellään poissulkemalla)
- jotain samankaltaisuutta (>= 75)                                         -> EPÄVARMA: merkitään, ei käytetä laskennassa
mappings.yaml voi pakottaa tai estää yhdistämisiä ja lisätä nimialiaksia.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import yaml

from matching.normalize import abbr, best_similarity, normalize
from models import DRAW, MarketGame, MatchedGame, RefGame

HIGH_PAIR = 85.0
HIGH_SINGLE = 95.0
LOW = 75.0


class Mappings:
    def __init__(self, data: dict | None = None):
        data = data or {}
        self.aliases: dict[str, dict[str, str]] = {
            sport: {normalize(k): v for k, v in (m or {}).items()} for sport, m in (data.get("team_aliases") or {}).items()
        }
        self.force: list[dict] = data.get("force_match") or []
        self.ignore: set[str] = {str(x) for x in (data.get("ignore") or [])}

    @classmethod
    def load(cls, path: Path) -> "Mappings":
        if not path.exists():
            return cls()
        return cls(yaml.safe_load(path.read_text()) or {})

    def for_sport(self, sport: str) -> dict[str, str]:
        return {**self.aliases.get("all", {}), **self.aliases.get(sport, {})}

    def forced_group(self, platform: str, game_id: str) -> int | None:
        for i, grp in enumerate(self.force):
            if str(grp.get(platform)) == str(game_id):
                return i
        return None


def _minutes(a: datetime | None, b: datetime | None) -> float | None:
    if a is None or b is None:
        return None
    return abs((a - b).total_seconds()) / 60


def score_pair(teams_a: list[list[str]], teams_b: list[list[str]], aliases: dict[str, str]) -> tuple[float, float, list[int]]:
    """Palauttaa (parin min-samankaltaisuus, paras yksittäinen, kohdistus b->a)."""
    if len(teams_a) < 2 or len(teams_b) < 2:
        return 0.0, 0.0, []
    s = [[best_similarity(x, y, aliases) for x in teams_a[:2]] for y in teams_b[:2]]
    straight = min(s[0][0], s[1][1])
    swapped = min(s[0][1], s[1][0])
    single = max(max(r) for r in s)
    if straight >= swapped:
        return straight, single, [0, 1]
    return swapped, single, [1, 0]


class Anchor:
    def __init__(self, sport: str, start: datetime | None, teams: list[str], variants: list[list[str]], title: str):
        self.sport, self.start, self.teams, self.variants, self.title = sport, start, teams, variants, title
        self.ref: RefGame | None = None
        self.games: dict[str, MarketGame] = {}
        self.team_index: dict[str, dict[str, int]] = {}  # platform -> raw team -> kanoninen indeksi
        self.confidence = 1.0
        self.low = False
        self.notes: list[str] = []
        self.forced: int | None = None


def _variants(game: MarketGame) -> list[list[str]]:
    out = []
    for i, t in enumerate(game.teams[:2]):
        v = [t]
        if i < len(game.abbrevs) and game.abbrevs[i]:
            v.append(abbr(game.abbrevs[i]))
        out.append(v)
    return out


def match_games(refs: list[RefGame], games: list[MarketGame], mappings: Mappings,
                tolerance_min: int = 90) -> tuple[list[MatchedGame], list[dict]]:
    """Yhdistää ottelut. Palauttaa (yhdistetyt ottelut, epävarmat/yhdistämättömät merkinnät)."""
    anchors: list[Anchor] = []
    issues: list[dict] = []

    for r in refs:
        # Odds API: kotijoukkue ja vierasjoukkue, näytetään "vieras @ koti"
        a = Anchor(r.sport, r.start_time, [r.away, r.home], [[r.away], [r.home]], f"{r.away} @ {r.home}")
        a.ref = r
        a.forced = mappings.forced_group("odds_api", r.event_id)
        anchors.append(a)

    order = sorted(games, key=lambda g: 0 if g.platform == "polymarket" else 1)
    for g in order:
        if g.game_id in mappings.ignore:
            continue
        aliases = mappings.for_sport(g.sport)
        gv = _variants(g)
        forced = mappings.forced_group(g.platform, g.game_id)
        best, best_score = None, (-1.0, -1.0, [])
        for a in anchors:
            if a.sport != g.sport or g.platform in a.games:
                continue
            if forced is not None and a.forced == forced:
                best, best_score = a, (100.0, 100.0, score_pair(a.variants, gv, aliases)[2] or [0, 1])
                break
            dt = _minutes(a.start, g.start_time)
            if dt is None or dt > tolerance_min:
                continue
            pair, single, assign = score_pair(a.variants, gv, aliases)
            if (pair, single) > best_score[:2]:
                best, best_score = a, (pair, single, assign)
        pair, single, assign = best_score
        dt = _minutes(best.start, g.start_time) if best else None
        if best is not None and (pair >= HIGH_PAIR or (single >= HIGH_SINGLE and dt is not None and dt <= 30) or pair == 100.0):
            _attach(best, g, assign)
            best.confidence = min(best.confidence, 1.0 if pair >= HIGH_PAIR else 0.85)
        elif best is not None and max(pair, single) >= LOW:
            issues.append({"platform": g.platform, "game": g.title, "game_id": g.game_id, "candidate": best.title,
                           "score": round(max(pair, single), 1),
                           "reason": "Epävarma yhdistäminen: ei käytetä laskennassa (lisää mappings.yaml:iin, jos sama ottelu)."})
            a = Anchor(g.sport, g.start_time, g.teams[:2], gv, g.title)
            a.low = True
            a.notes.append(f"Mahdollisesti sama kuin '{best.title}' (pisteet {max(pair, single):.0f})")
            _attach(a, g, [0, 1])
            anchors.append(a)
        else:
            a = Anchor(g.sport, g.start_time, g.teams[:2], gv, g.title)
            a.forced = forced
            _attach(a, g, [0, 1])
            anchors.append(a)

    return [_finalize(a) for a in anchors if a.games], issues


def _attach(a: Anchor, g: MarketGame, assign: list[int]) -> None:
    a.games[g.platform] = g
    a.team_index[g.platform] = {t: (assign[i] if i < len(assign) else i) for i, t in enumerate(g.teams[:2])}


def _finalize(a: Anchor) -> MatchedGame:
    teams = a.teams[:2]
    out: dict[str, str] = {}
    for platform, g in a.games.items():
        idx = a.team_index[platform]
        for q in g.quotes:
            if q.is_draw:
                out[f"{platform}|{q.label}"] = DRAW
                continue
            if q.label in idx:
                out[f"{platform}|{q.label}"] = teams[idx[q.label]]
                continue
            # nimi poikkeaa joukkuelistasta: valitaan lähin
            sims = [best_similarity([q.label], [t]) for t in g.teams[:2]]
            if sims and max(sims) >= LOW:
                out[f"{platform}|{q.label}"] = teams[idx[g.teams[sims.index(max(sims))]]]
    start = a.ref.start_time if a.ref else a.start
    if a.ref:
        # käytetään prediction marketin aikaa, jos saatavilla (Odds API:n aika voi poiketa ~10 min)
        for g in a.games.values():
            if g.start_time:
                start = g.start_time
                break
    sport = a.sport
    key = f"{sport}|{start.strftime('%Y-%m-%d') if start else '?'}|{'|'.join(sorted(normalize(t) for t in teams))}"
    title = a.title if a.ref else (" – ".join(teams))
    mg = MatchedGame(key=key, sport=sport, title=title, start_time=start, teams=teams, ref=a.ref, games=a.games,
                     outcome_map=out, confidence=a.confidence, low_confidence=a.low, notes=a.notes)
    return mg


def ref_outcome_names(mg: MatchedGame) -> dict[str, str]:
    """Referenssin lopputulosnimi -> kanoninen lopputulos."""
    if not mg.ref:
        return {}
    return {mg.ref.away: mg.teams[0], mg.ref.home: mg.teams[1], "Draw": DRAW}

"""Joukkueiden nimien normalisointi ja samankaltaisuus."""
from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

STOP = {"fc", "afc", "cf", "sc", "the", "club", "de", "calcio", "ac", "ssc", "as", "vs", "v"}


def normalize(name: str, aliases: dict[str, str] | None = None) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ").replace(".", " ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if aliases and s in aliases:
        s = normalize(aliases[s])
    return s


def tokens(name: str, aliases: dict[str, str] | None = None) -> list[str]:
    return [t for t in normalize(name, aliases).split() if t not in STOP]


def _tok_match(a: str, b: str) -> bool:
    if a == b:
        return True
    if len(a) == 1:            # Kalshin "New York R" -> R vastaa sanaa Rangers
        return b.startswith(a)
    if len(a) >= 5 and len(b) >= 5 and fuzz.ratio(a, b) >= 90:  # kirjoitusasuerot
        return True
    return False


def _covered(x: list[str], y: list[str]) -> bool:
    return bool(x) and all(any(_tok_match(t, u) for u in y) for t in x)


def team_similarity(a: str, b: str, aliases: dict[str, str] | None = None) -> float:
    """0-100. Täysi osuma, jos toisen nimen kaikki sanat löytyvät toisesta ("Devils" ~ "New Jersey Devils")."""
    ta, tb = tokens(a, aliases), tokens(b, aliases)
    if not ta or not tb:
        return 0.0
    if _covered(ta, tb) or _covered(tb, ta):
        return 100.0
    score = float(fuzz.token_set_ratio(" ".join(ta), " ".join(tb)))
    # Erottavat sanat (esim. "City" vs "United", "R" vs "Islanders") ratkaisevat: jos molemmilla puolilla
    # on sanoja, joille toisella ei ole vastinetta, pisteet ovat enintään näiden sanojen samankaltaisuus.
    ua = [t for t in ta if not any(_tok_match(t, u) or _tok_match(u, t) for u in tb)]
    ub = [t for t in tb if not any(_tok_match(t, u) or _tok_match(u, t) for u in ta)]
    if ua and ub:
        score = min(score, float(fuzz.ratio(" ".join(ua), " ".join(ub))))
    return score


ABBR = "#abbr:"


def abbr(code: str) -> str:
    """Merkitsee lyhenteen, jotta sitä verrataan vain toisiin lyhenteisiin."""
    return ABBR + code


def best_similarity(names_a: list[str], names_b: list[str], aliases: dict[str, str] | None = None) -> float:
    """Suurin samankaltaisuus nimimuunnelmien välillä. Lyhenteet (abbr()) täsmäävät vain tarkasti toisiinsa."""
    best = 0.0
    for x in names_a:
        for y in names_b:
            if not x or not y:
                continue
            xa, ya = x.startswith(ABBR), y.startswith(ABBR)
            if xa or ya:
                if xa and ya and len(x) > len(ABBR) and normalize(x[len(ABBR):]) == normalize(y[len(ABBR):]):
                    best = max(best, 100.0)
                continue
            best = max(best, team_similarity(x, y, aliases))
    return best

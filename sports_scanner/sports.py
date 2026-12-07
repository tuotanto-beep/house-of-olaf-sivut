"""Lajirekisteri: sama sarja kolmessa lähteessä.

Tunnisteet on tarkistettu: Polymarket `GET /sports` (koodi), Kalshi `GET /series?category=Sports`
(ticker), The Odds API sports-lista (avain).
"""
from __future__ import annotations

from pydantic import BaseModel


class Sport(BaseModel):
    code: str             # Polymarketin /sports-koodi ja CLI-nimi
    name: str
    kalshi_series: str
    odds_key: str
    three_way: bool       # jalkapallo: koti / tasapeli / vieras
    kalshi_title_slug: str  # kalshi.com-linkin keskiosa


SPORTS: dict[str, Sport] = {
    s.code: s
    for s in [
        Sport(code="nhl", name="NHL", kalshi_series="KXNHLGAME", odds_key="icehockey_nhl", three_way=False, kalshi_title_slug="nhl-game"),
        Sport(code="nba", name="NBA", kalshi_series="KXNBAGAME", odds_key="basketball_nba", three_way=False, kalshi_title_slug="nba-game"),
        Sport(code="nfl", name="NFL", kalshi_series="KXNFLGAME", odds_key="americanfootball_nfl", three_way=False, kalshi_title_slug="nfl-game"),
        Sport(code="mlb", name="MLB", kalshi_series="KXMLBGAME", odds_key="baseball_mlb", three_way=False, kalshi_title_slug="mlb-game"),
        Sport(code="epl", name="Valioliiga", kalshi_series="KXEPLGAME", odds_key="soccer_epl", three_way=True, kalshi_title_slug="english-premier-league-game"),
        Sport(code="ucl", name="Mestarien liiga", kalshi_series="KXUCLGAME", odds_key="soccer_uefa_champs_league", three_way=True, kalshi_title_slug="ucl-game"),
        Sport(code="lal", name="La Liga", kalshi_series="KXLALIGAGAME", odds_key="soccer_spain_la_liga", three_way=True, kalshi_title_slug="la-liga-game"),
        Sport(code="bun", name="Bundesliiga", kalshi_series="KXBUNDESLIGAGAME", odds_key="soccer_germany_bundesliga", three_way=True, kalshi_title_slug="bundesliga-game"),
        Sport(code="sea", name="Serie A", kalshi_series="KXSERIEAGAME", odds_key="soccer_italy_serie_a", three_way=True, kalshi_title_slug="serie-a-game"),
        Sport(code="fl1", name="Ligue 1", kalshi_series="KXLIGUE1GAME", odds_key="soccer_france_ligue_one", three_way=True, kalshi_title_slug="ligue-1-game"),
    ]
}


def parse_sports(arg: str) -> list[Sport]:
    out = []
    for code in [x.strip().lower() for x in arg.split(",") if x.strip()]:
        if code not in SPORTS:
            raise SystemExit(f"Tuntematon laji '{code}'. Tuetut: {', '.join(SPORTS)}")
        out.append(SPORTS[code])
    return out

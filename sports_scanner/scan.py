#!/usr/bin/env python3
"""Etsii alihinnoiteltuja kohteita ja hinta-anomalioita Polymarketista ja Kalshista.

Esimerkki:  python scan.py --sport nhl,nba,epl --hours 48 --min-edge 0.03
Työkalu vain lukee julkista dataa. Se ei tee kauppoja, ei kirjaudu tileille eikä käsittele lompakoita.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from config import ROOT, load_settings
from engine import run_scan
from output.render import print_terminal, to_json, write_all
from sports import parse_sports
from storage.db import Db
from tracking import update_tracking


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sport", default="nhl,nba,epl", help="lajit pilkulla erotettuna (nhl,nba,nfl,mlb,epl,ucl,lal,bun,sea,fl1)")
    ap.add_argument("--hours", type=float, default=48, help="kuinka monen tunnin sisällä alkavat ottelut")
    ap.add_argument("--min-edge", type=float, help="A-kynnys todennäköisyytenä (0.03 = 3 %%-yksikköä)")
    ap.add_argument("--stake", type=float, help="panoskoko USD syvyystarkistukseen (oletus 100)")
    ap.add_argument("--devig", choices=["multiplicative", "power", "shin"], help="marginaalin poistomenetelmä")
    ap.add_argument("--no-ref", action="store_true", help="älä käytä The Odds API:a (säästää krediittejä)")
    ap.add_argument("--no-track", action="store_true", help="älä päivitä seurantaa (lopputulokset) skannauksen perään")
    ap.add_argument("--out", default=str(ROOT / "reports"), help="raporttikansio")
    ap.add_argument("--json-stdout", action="store_true", help="tulosta vain JSON (työpöytäsovellusta varten)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr,
                        format="%(levelname)s %(message)s")

    s = load_settings(min_edge=args.min_edge, stake_usd=args.stake, devig_method=args.devig)
    if args.no_ref:
        s = s.model_copy(update={"odds_api_key": None})
    sports = parse_sports(args.sport)
    db = Db(s.db_path)
    try:
        result = asyncio.run(run_scan(s, sports, args.hours, db))
        paths = write_all(result, Path(args.out))
        track_note = None
        if not args.no_track:
            try:
                track_note = asyncio.run(update_tracking(s, db, fetch_closing=False))
            except Exception as e:  # noqa: BLE001
                track_note = f"Seurannan päivitys epäonnistui: {e}"
    finally:
        db.close()
    if args.json_stdout:
        d = to_json(result)
        d["files"] = {k: str(v) for k, v in paths.items()}
        d["tracking"] = track_note
        print(json.dumps(d, ensure_ascii=False))
        return
    print_terminal(result)
    print(f"\nRaportit: {paths['html']}\n          {paths['csv']}")
    if track_note:
        print(f"Seuranta: {track_note}")


if __name__ == "__main__":
    main()

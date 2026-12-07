#!/usr/bin/env python3
"""Päivittää seurannan: sulkeutumishinnat (ennen ottelun alkua) ja lopputulokset (ottelun jälkeen).

Aja säännöllisesti, esim. 15 minuutin välein (cron / Tehtävien ajoitus):
    */15 * * * * cd /polku/sports_scanner && python track.py
Sulkeutumishinnan haku kuluttaa 1 Odds API -krediitin per laji vain, kun löydöksiä alkaa 30 min sisällä.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from config import load_settings
from storage.db import Db
from tracking import update_tracking


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--window", type=int, default=30, help="sulkeutumishinnan ikkuna minuutteina ennen alkua")
    ap.add_argument("--results-only", action="store_true", help="hae vain lopputulokset (ei krediittejä)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr)
    s = load_settings()
    db = Db(s.db_path)
    try:
        print(asyncio.run(update_tracking(s, db, fetch_closing=not args.results_only, close_window_min=args.window)))
    finally:
        db.close()


if __name__ == "__main__":
    main()

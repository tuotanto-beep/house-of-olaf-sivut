#!/usr/bin/env python3
"""Historiallinen raportti: onko mallilla oikeasti etua vai pelkkää kohinaa?

Näyttää osumatarkkuuden, keskimääräisen CLV:n anomaliatyypeittäin ja kalibrointikäyrän.
    python report.py            # terminaaliin
    python report.py --json     # JSON (työpöytäsovellus)
"""
from __future__ import annotations

import argparse
import json

from rich.console import Console
from rich.table import Table

from config import load_settings
from output.render import TYPE_NAME
from storage.analytics import build_report
from storage.db import Db


def p(x, d=1):
    return "–" if x is None else f"{x * 100:.{d}f} %".replace(".", ",")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    s = load_settings()
    db = Db(s.db_path)
    try:
        rep = build_report(db)
    finally:
        db.close()
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, default=str))
        return
    c = Console()
    sc = rep["scans"]
    c.print(f"[bold]Seurantaraportti[/] · skannauksia {sc['n']} ({sc['first'] or '–'} … {sc['last'] or '–'})")
    c.print(f"\n[bold]Johtopäätös:[/] {rep['verdict']}\n")
    t = Table(title="Löydökset tyypeittäin (A = alihinnoiteltu, D = hinta jäänyt jälkeen)")
    for col in ("Tyyppi", "Löydöksiä", "Ratkaistu", "Osumat", "Odotettu", "Keskim. edge", "CLV (reilu)",
                "CLV (hinta)", "Tuotto / panos"):
        t.add_column(col, justify="right")
    for r in rep["by_anomaly"]:
        t.add_row(f"{r['anomaly']} {TYPE_NAME[r['anomaly']]}", str(r["count"]), str(r["settled"]), p(r["hit_rate"]),
                  p(r["expected_hit_rate"]), p(r["avg_edge"], 2),
                  p(r["avg_clv_fair"], 2) + (f" ±{r['clv_se'] * 100:.2f}" if r["clv_se"] else ""),
                  p(r["avg_clv_price"], 2), p(r["roi"]))
    c.print(t if rep["by_anomaly"] else "Ei vielä A/D-löydöksiä.")
    arb = rep["arbitrage"]
    c.print(f"Arbitraaseja (B/C) löydetty {arb['count']} kpl"
            + (f", keskimääräinen varma tuotto {arb['avg_profit_per_100']:.2f} $ / 100 $." if arb["count"] else "."))
    cal = rep["calibration"]
    c.print(f"\n[bold]Kalibrointi[/] (sulkeutumishetken reilu tn vs. toteuma, n = {cal['n']})")
    if cal["curve"]:
        ct = Table()
        for col in ("Väli", "n", "Arvio", "Toteutui", "Markkinahinta"):
            ct.add_column(col, justify="right")
        for b in cal["curve"]:
            bar = "█" * round(b["actual"] * 20)
            ct.add_row(b["bin"], str(b["n"]), p(b["predicted"]), f"{p(b['actual'])} {bar}", p(b["market"]))
        c.print(ct)
        if cal["brier_fair"] is not None:
            better = "reilu hinta" if cal["brier_fair"] < cal["brier_market"] else "markkinahinta"
            c.print(f"Brier-pisteet (pienempi on parempi): reilu hinta {cal['brier_fair']:.4f}, markkinahinta "
                    f"{cal['brier_market']:.4f} → tarkempi on {better}.")
    else:
        c.print("Ei vielä ratkaistuja otteluita. Lopputulokset haetaan automaattisesti, kun ottelut ovat päättyneet.")


if __name__ == "__main__":
    main()

"""Tulosteet: terminaali (rich), CSV, HTML ja JSON. Kieli: selkeä suomi, ei markkinaslangia."""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from anomalies.explain import FLAG_TEXT, PLATFORM, outcome_text
from engine import ScanResult
from models import Finding

TZ = ZoneInfo("Europe/Helsinki")
TYPE_NAME = {
    "A": "Alihinnoiteltu",
    "B": "Varma voitto (2 alustaa)",
    "C": "Hintaristiriita",
    "D": "Hinta jäänyt jälkeen",
    "E": "Laatuvaroitus",
}
VERDICT_NAME = {"hyvä": "HYVÄ MAHDOLLISUUS", "tarkista": "TARKISTA ENSIN", "info": "Tiedoksi"}


def fmt_time(dt: datetime | None) -> str:
    if not dt:
        return "?"
    return dt.astimezone(TZ).strftime("%d.%m. klo %H.%M")


def pct(x: float | None, d: int = 1) -> str:
    return "" if x is None else f"{x * 100:.{d}f} %".replace(".", ",")


def price(x: float | None) -> str:
    return "" if x is None else f"{x:.3f}".replace(".", ",")


def outcome_label(f: Finding) -> str:
    if f.anomaly in ("A", "D"):
        return outcome_text(f.outcome)
    return f.outcome


def platform_label(f: Finding) -> str:
    return PLATFORM.get(f.platform, f.platform)


def rows(result: ScanResult) -> list[dict]:
    out = []
    for f in result.findings:
        out.append({
            "Arvio": VERDICT_NAME[f.verdict],
            "Tyyppi": f"{f.anomaly} {TYPE_NAME[f.anomaly]}",
            "Tapahtuma": f.event,
            "Alkaa": fmt_time(f.start_time),
            "Lopputulos": outcome_label(f),
            "Alusta": platform_label(f),
            "Ask": f.ask,
            "Toteutuva hinta maksuineen": f.eff_price,
            "Reilu tn": f.fair,
            "Edge %-yks.": None if f.edge is None else round(f.edge * 100, 2),
            "Odotettu tuotto / 100 $": None if f.profit_per_100 is None else round(f.profit_per_100, 2),
            "Likviditeetti panoksella $": None if f.fillable_usd is None else round(f.fillable_usd, 2),
            "Koko panos mahtuu": f.filled_full,
            "1/4-Kelly % kassasta": None if f.kelly is None else round(f.kelly * 100, 2),
            "Liput": ", ".join(f.flags),
            "Linkki": f.url,
            "Selitys": f.explanation,
        })
    return out


# ---------------- terminaali ----------------
def print_terminal(result: ScanResult, console: Console | None = None) -> None:
    c = console or Console()
    s = result.settings
    good = [f for f in result.findings if f.verdict == "hyvä"]
    check = [f for f in result.findings if f.verdict == "tarkista"]
    c.print(f"[bold]Urheilumarkkinoiden skanneri[/] · {fmt_time(result.generated_at)} · "
            f"{', '.join(cv.name for cv in result.coverage)} · seuraavat "
            f"{(result.window_end - result.window_start).total_seconds() / 3600:.0f} h · panos {s['stake_usd']:.0f} $ · "
            f"kynnys {pct(s['min_edge'])}-yks.")
    if good:
        c.print(Panel(f"[bold green]LÖYTYI {len(good)} HYVÄ{'Ä' if len(good) > 1 else ''} MAHDOLLISUU{'TTA' if len(good) > 1 else 'S'}[/]",
                      border_style="green"))
        for f in good:
            c.print(f"[bold green]• {f.headline}[/] ({f.event}, {fmt_time(f.start_time)})")
            c.print(f"  {f.explanation}")
            for leg in f.legs:
                c.print(f"    - {PLATFORM.get(leg.platform, leg.platform)}: {leg.outcome}, {leg.shares:.0f} osaketta, "
                        f"{leg.cost:.2f} $ ({leg.url})")
            c.print(f"  Linkki: {f.url}\n")
    else:
        c.print(Panel("[bold]EI HYVIÄ MAHDOLLISUUKSIA JUURI NYT[/]\nTämä on tavallista: markkinat ovat yleensä "
                      "tehokkaita, ja maksut syövät pienet erot.", border_style="yellow"))
    if check:
        c.print(f"[yellow]{len(check)} löydöstä vaatii tarkistuksen (varoitusliput alla).[/]")

    t = Table(title="Löydökset (järjestys: arvio, tyyppi, edge)", show_lines=False, expand=False)
    for col in ("Arvio", "Tyyppi", "Tapahtuma", "Alkaa", "Lopputulos", "Alusta", "Ask", "Reilu tn", "Edge",
                "Likv. 100 $:lla", "1/4-Kelly", "Liput"):
        t.add_column(col, overflow="fold")
    for f in result.findings:
        if f.anomaly == "E":
            continue
        colour = {"hyvä": "green", "tarkista": "yellow", "info": "dim"}[f.verdict]
        t.add_row(f"[{colour}]{VERDICT_NAME[f.verdict]}[/]", f"{f.anomaly} {TYPE_NAME[f.anomaly]}", f.event,
                  fmt_time(f.start_time), outcome_label(f), platform_label(f), price(f.ask), pct(f.fair),
                  pct(f.edge), "" if f.fillable_usd is None else f"{f.fillable_usd:.0f} $" + ("" if f.filled_full else " (vajaa)"),
                  pct(f.kelly), ", ".join(f.flags))
    if t.row_count:
        c.print(t)
        for f in result.findings:
            if f.anomaly != "E":
                c.print(f"  [dim]{f.event} → {f.url}[/]")
    e = [f for f in result.findings if f.anomaly == "E"]
    if e:
        c.print(f"[dim]Laatuvaroituksia {len(e)} kpl (ohut likviditeetti, leveä hintaero tms.). Ne näkyvät CSV- ja HTML-raportissa.[/]")
    if result.closest:
        c.print("\n[bold]Lähimmät ehdokkaat[/] (eivät välttämättä ylitä kynnystä). Negatiivinen edge tarkoittaa ylihintaa:")
        for o in result.closest[:5]:
            c.print(f"  {o['event']}: {outcome_text(o['outcome'])} @ {PLATFORM[o['platform']]} – hinta maksuineen "
                    f"{price(o['eff_price'])}, reilu {pct(o['fair'])}, edge {pct(o['edge'])}")
    c.print("\n[bold]Kattavuus[/]")
    for cv in result.coverage:
        c.print(f"  {cv.name}: Polymarket {cv.polymarket}, Kalshi {cv.kalshi}, vertailukertoimet {cv.reference} · "
                f"molemmilla alustoilla {cv.matched_both_markets}, luotettava reilu hinta {cv.with_reference}"
                + (f" · VIRHEET: {'; '.join(cv.errors)}" if cv.errors else ""))
    for n in result.notes:
        c.print(f"  [yellow]Huom:[/] {n}")
    for i in result.issues:
        c.print(f"  [yellow]Epävarma yhdistäminen:[/] {i['game']} ({i['platform']}) ~ {i['candidate']} (pisteet {i['score']})")
    if result.credits_remaining is not None:
        c.print(f"  The Odds API: tämä ajo käytti {result.credits_used} krediittiä, jäljellä {result.credits_remaining}.")
    elif not any("ODDS_API_KEY" in n for n in result.notes):
        c.print("  The Odds API: vastaus välimuistista, 0 krediittiä käytetty.")


# ---------------- tiedostot ----------------
def write_csv(result: ScanResult, path: Path) -> None:
    pd.DataFrame(rows(result)).to_csv(path, index=False, encoding="utf-8-sig", sep=";", decimal=",")


def to_json(result: ScanResult) -> dict:
    d = result.model_dump(mode="json")
    d["summary"] = result.summary
    d["type_names"] = TYPE_NAME
    d["flag_texts"] = FLAG_TEXT
    for f, src in zip(d["findings"], result.findings):
        f["outcome_label"] = outcome_label(src)
        f["platform_label"] = platform_label(src)
        f["type_name"] = TYPE_NAME[src.anomaly]
        f["start_local"] = fmt_time(src.start_time)
    for o in d["closest"] + d["edges"]:
        o["outcome_label"] = outcome_text(o["outcome"])
        o["platform_label"] = PLATFORM[o["platform"]]
    return d


def write_json(result: ScanResult, path: Path) -> None:
    path.write_text(json.dumps(to_json(result), ensure_ascii=False, indent=1))


def write_html(result: ScanResult, path: Path) -> None:
    e = html.escape
    good = [f for f in result.findings if f.verdict == "hyvä"]
    cards = []
    for f in result.findings:
        if f.anomaly == "E":
            continue
        flags = "".join(f"<li>{e(FLAG_TEXT.get(x, x))}</li>" for x in f.flags)
        cards.append(f"""<article class="card {e(f.verdict)}">
<div class="tag">{e(VERDICT_NAME[f.verdict])} · {e(TYPE_NAME[f.anomaly])}</div>
<h3>{e(f.headline)}</h3><p class="meta">{e(f.event)} · alkaa {e(fmt_time(f.start_time))} · {e(platform_label(f))}</p>
<p>{e(f.explanation)}</p>{f'<ul class="flags">{flags}</ul>' if flags else ''}
<p><a href="{e(f.url)}">Avaa markkina</a></p></article>""")
    table = pd.DataFrame([r for r in rows(result)]).drop(columns=["Selitys"], errors="ignore")
    verdict = (f"Löytyi {len(good)} hyvä{'ä' if len(good) > 1 else ''} mahdollisuu{'tta' if len(good) > 1 else 's'}"
               if good else "Ei hyviä mahdollisuuksia juuri nyt")
    doc = f"""<!DOCTYPE html><html lang="fi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Skannausraportti {e(fmt_time(result.generated_at))}</title><style>
body{{font:16px/1.5 system-ui,sans-serif;margin:0;padding:24px;max-width:1100px;margin:auto;color:#14202b}}
h1{{font-size:30px;margin:.2em 0}} .verdict{{padding:16px 20px;border-radius:10px;background:{'#e3f6e8' if good else '#fff4d6'};font-size:20px;font-weight:600}}
.card{{border:1px solid #d5dde3;border-radius:10px;padding:14px 18px;margin:12px 0}} .card.hyvä{{border-color:#1f9d55;border-width:2px}}
.card.tarkista{{border-color:#d69e2e}} .tag{{font-size:13px;font-weight:600;color:#56636e}} .meta{{color:#56636e;font-size:14px}}
.flags{{color:#8a5a00;font-size:14px}} table{{border-collapse:collapse;font-size:13px;width:100%}} td,th{{border-bottom:1px solid #e3e8ec;padding:4px 6px;text-align:left}}
.scroll{{overflow-x:auto}}</style></head><body>
<h1>Urheilumarkkinoiden skanneri</h1><p>{e(fmt_time(result.generated_at))} · {e(', '.join(c.name for c in result.coverage))} ·
panos {result.settings['stake_usd']:.0f} $ · kynnys {result.settings['min_edge'] * 100:.1f} %-yks.</p>
<div class="verdict">{e(verdict)}</div>
{''.join(cards) or '<p>Ei löydöksiä. Markkinat olivat tällä hetkellä johdonmukaisia, tai maksut söivät pienet erot.</p>'}
<h2>Kaikki rivit</h2><div class="scroll">{table.to_html(index=False, na_rep='', escape=True) if len(table) else '<p>–</p>'}</div>
<p style="color:#56636e;font-size:13px">Työkalu vain lukee julkista dataa. Se ei tee kauppoja eikä anna sijoitussuosituksia.</p>
</body></html>"""
    path.write_text(doc)


def write_all(result: ScanResult, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = result.generated_at.astimezone(TZ).strftime("%Y%m%d-%H%M")
    paths = {"csv": out_dir / f"scan-{stamp}.csv", "html": out_dir / f"scan-{stamp}.html",
             "json": out_dir / f"scan-{stamp}.json"}
    write_csv(result, paths["csv"])
    write_html(result, paths["html"])
    write_json(result, paths["json"])
    write_json(result, out_dir / "latest.json")
    return paths

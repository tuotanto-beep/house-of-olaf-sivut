#!/usr/bin/env python3
"""Tekee build/index.html:stä julkaistavan sivun.

  python3 scripts/build_site.py              -> site/      (tuotanto, Netlify)
  python3 scripts/build_site.py --artifact   -> artifact/  (luonnoslinkki)

Tuotanto: Squarespacen kuvat ladataan kansioon site/img/ (ne katoavat, kun
Squarespace-paketti lopetetaan). Tiketin keikkakuvat jäävät Tiketin
palvelimelle, koska uusia keikkoja tulee jatkuvasti. Lisäksi syntyy
_redirects (vanhat osoitteet), robots.txt ja sitemap.xml.

Luonnos: kaikki kuvat paikallisiksi ja yläreunaan luonnosmerkintä.
"""
import hashlib
import io
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://houseofolaf.com/"
UA = "Mozilla/5.0 (compatible; HouseOfOlafSiteBot/1.0)"
SQS = r"https://images\.squarespace-cdn\.com/[^\"'\s)]+"
TIK = r"https://www\.tiketti\.fi/kuvat/[^\"'\s)]+"
LAO = r"https://(?:www\.)?(?:fullsteam|liveatolavinlinna)\.fi/fileadmin/[^\"'\s)]+"

REDIRECTS = """# Vanhat Squarespace-osoitteet uusille paikoille
/liput                            /#keikat        301
/etusivu                          /               301
/store                            /               301
/tapahtumat                       /#keikat        301
/tapahtumat/*                     /#keikat        301
/live-at-olavinlinna              /#olavinlinna   301
/live-at-olavinlinna-2027         /#olavinlinna   301
/live-at-olavinlinna-2027/*       /#olavinlinna   301
/house-of-olaf-pikkujoulut-2026   /#pikkujoulut   301
/ravintola                        /#ravintola     301
/tilavuokraus                     /#tila          301
/info                             /#info          301
/yhteys                           /#yhteys        301
/historia                         /#tarina        301
/historia-1                       /#tarina        301

# Menneen keikan sivu -> keikkalista (vain jos sivua ei enää ole)
/keikat/*                         /#keikat        302
"""

BANNER = (
    '<div style="position:relative;z-index:70;background:#e8873a;color:#0d0b0a;'
    "text-align:center;font:700 13px/1.4 Archivo,system-ui,sans-serif;padding:7px 12px\">"
    "Luonnosversio House of Olafin uusista kotisivuista – ei virallinen sivu. "
    'Viralliset tiedot: <a href="https://www.houseofolaf.com" target="_blank" rel="noopener" '
    'style="color:inherit">houseofolaf.com</a></div>'
)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def local_image(url: str, img_dir: Path) -> str:
    """Lataa kuvan (ellei jo ladattu) ja palauttaa suhteellisen polun."""
    name = hashlib.sha1(url.encode()).hexdigest()[:12]
    for ext in ("jpg", "png"):
        if (img_dir / f"{name}.{ext}").exists():
            return f"img/{name}.{ext}"
    from PIL import Image  # tarvitaan vain uusia kuvia ladattaessa
    im = Image.open(io.BytesIO(fetch(url)))
    alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    im.thumbnail((2000, 2000) if "format=2500w" in url else (1200, 1200))
    if alpha:
        path = img_dir / f"{name}.png"
        im.save(path, optimize=True)
    else:
        path = img_dir / f"{name}.jpg"
        im.convert("RGB").save(path, quality=80, optimize=True, progressive=True)
    return f"img/{path.name}"


STUB = """<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8">
<title>House of Olaf</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{url}">
<meta http-equiv="refresh" content="0; url={target}">
<script>location.replace("{target}")</script>
</head><body><p>Sivu on siirtynyt: <a href="{target}">{url}</a></p></body></html>
"""

NOT_FOUND = """<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sivua ei löytynyt – House of Olaf</title>
<meta name="robots" content="noindex">
<script>
// Vanhat osoitteet ja menneiden keikkojen sivut -> uusille paikoille (GitHub Pages ei tue
// palvelinohjauksia). Polku normalisoidaan; kyselyosa (?format=ical tms.) jätetään pois.
(function(){var p=location.pathname.toLowerCase().replace(/\\/+$/,"")||"/";
var exact=__EXACT__;
if(exact[p]){location.replace(exact[p]);return;}
var rules=[["/liput","/#keikat"],["/etusivu","/"],["/tapahtumat","/#keikat"],["/live-at-olavinlinna","/#olavinlinna"],
["/live-at-olavinlinna-2027","/#olavinlinna"],["/keikat","/#keikat"],["/house-of-olaf-pikkujoulut-2026","/#pikkujoulut"],
["/historia","/#tarina"],["/historia-1","/#tarina"],["/ravintola","/#ravintola"],["/tilavuokraus","/#tila"],
["/info","/#info"],["/yhteys","/#yhteys"],["/store","/"]];
for(var i=0;i<rules.length;i++){var r=rules[i][0];if(p===r||p.indexOf(r+"/")===0){location.replace(rules[i][1]);return;}}})();
</script>
<style>body{background:#0d0b0a;color:#f4ece1;font:17px/1.6 system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;text-align:center;padding:24px}
a{color:#ffb066}</style>
</head><body><main><h1>Sivua ei löytynyt</h1><p><a href="/">Siirry etusivulle</a> tai katso <a href="/#keikat">tulevat keikat</a>.</p></main></body></html>
"""


COOKIES = """<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evästeet ja tietosuoja – House of Olaf</title><meta name="robots" content="noindex">
__ANALYTICS__
<style>body{background:#0d0b0a;color:#f4ece1;font:17px/1.6 system-ui,sans-serif;margin:0;padding:32px 20px}main{max-width:680px;margin:0 auto}
a{color:#ffb066}h1{font-size:1.8rem;line-height:1.2}h2{font-size:1.15rem;margin-top:1.8rem}</style></head>
<body><main>
<p><a href="/">← House of Olaf</a></p>
<h1>Evästeet ja tietosuoja</h1>
<h2>Kävijätilastot (Umami)</h2>
<p>Seuraamme sivuston käyttöä Umami-palvelulla. Se ei käytä evästeitä eikä tallenna tietoja, joilla yksittäinen kävijä voitaisiin tunnistaa. Tilastoista näemme esimerkiksi, mitä sivuja katsotaan ja mitä lippulinkkejä klikataan.</p>
<h2>Meta-pikseli (Facebook ja Instagram)</h2>
<p>Jos hyväksyt evästeet, sivulle ladataan Meta Platforms Ireland Ltd:n pikseli. Sen avulla mittaamme ja kohdennamme mainontaamme Facebookissa ja Instagramissa. Pikseli välittää Metalle tiedon sivun katselusta ja siitä, kun siirryt Tikettiin tai Lippu.fi:hin ostamaan lippuja tai lahjakortteja. Meta voi yhdistää tiedon Facebook- tai Instagram-tiliisi Metan omien ehtojen mukaisesti. Jos et hyväksy evästeitä, pikseliä ei ladata.</p>
<p><a href="#" data-cookie-settings>Muuta evästeasetuksia</a></p>
<h2>Lipunmyynti</h2>
<p>Liput ostetaan Tiketistä tai Lippu.fi:stä ja lahjakortit Tiketistä. Ostoihin sovelletaan niiden omia tietosuojaehtoja.</p>
<h2>Yhteystiedot</h2>
<p>Olaf Castle Oy, Asemantie 19, 57100 Savonlinna · <a href="mailto:tuotanto@houseofolaf.com">tuotanto@houseofolaf.com</a></p>
</main></body></html>
"""


def history_page(head_extra: str) -> str:
    """Keikkahistoria: data/history.json vuosittain, uusin vuosi ja keikka ensin."""
    import json, html as H, datetime as dt
    hist = json.loads((ROOT / "data" / "history.json").read_text("utf-8")).get("events", [])
    days = ["Ma", "Ti", "Ke", "To", "Pe", "La", "Su"]
    years = {}
    for h in sorted(hist, key=lambda h: h["date"], reverse=True):
        years.setdefault(h["date"][:4], []).append(h)
    blocks = []
    for y, items in years.items():
        rows = "".join(
            f'<li><time datetime="{h["date"]}">{days[dt.date.fromisoformat(h["date"]).weekday()]} '
            f'{int(h["date"][8:])}.{int(h["date"][5:7])}.</time><span><b>{H.escape(h["artist"])}</b>'
            f'{f"<small>{H.escape(h["sub"])}</small>" if h.get("sub") else ""}</span></li>' for h in items)
        blocks.append(f'<section><h2>{y} <span>{len(items)} keikkaa</span></h2><ul>{rows}</ul></section>')
    total = len(hist)
    return f"""<!DOCTYPE html>
<html lang="fi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Keikkahistoria – House of Olaf, Savonlinna</title>
<meta name="description" content="House of Olafissa Savonlinnan veturitalleilla esiintyneet artistit vuosittain.">
<link rel="canonical" href="{SITE_URL}keikkahistoria/">
<link rel="preload" href="/static/fonts/anton-latin-1Ptgg87LROyAm3Kz-C8.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="/static/fonts/archivo-latin-k3kPo8UDI-1M0wlSV9XAw6lQkqWY8Q82sLydOxI.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/static/fonts/fonts.css">
{head_extra}
<style>
:root{{--ink:#0d0b0a;--paper:#f4ece1;--muted:#b5a898;--line:rgba(244,236,225,.14);--copper:#e8873a;--copper-hi:#ffb066}}
*{{box-sizing:border-box;margin:0;padding:0}}body{{background:var(--ink);color:var(--paper);font:17px/1.55 Archivo,system-ui,sans-serif}}
.wrap{{width:min(860px,92vw);margin:0 auto}}header{{display:flex;justify-content:space-between;align-items:center;padding:18px 0;border-bottom:1px solid var(--line)}}
header img{{height:60px}}header a.back{{color:var(--paper);text-decoration:none;font-weight:800;font-size:.85rem;letter-spacing:.12em;text-transform:uppercase}}
h1{{font:400 clamp(3rem,10vw,6rem)/1 Anton,Impact,sans-serif;text-transform:uppercase;margin:48px 0 12px}}
.lead{{color:var(--muted);max-width:60ch;margin-bottom:36px}}
section{{margin:0 0 40px}}h2{{font:400 2.6rem/1 Anton,Impact,sans-serif;color:var(--copper-hi);border-bottom:1px solid var(--line);padding-bottom:10px;margin-bottom:6px;display:flex;align-items:baseline;gap:14px}}
h2 span{{font:700 .8rem Archivo,sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}}
ul{{list-style:none}}li{{display:grid;grid-template-columns:96px 1fr;gap:14px;padding:11px 0;border-bottom:1px solid var(--line)}}
time{{color:var(--copper);font-weight:800;font-variant-numeric:tabular-nums}}li b{{font-weight:800}}li small{{display:block;color:var(--muted);font-size:.85rem}}
.cta{{display:inline-block;margin:10px 0 60px;background:var(--copper);color:var(--ink);font-weight:800;text-decoration:none;padding:14px 26px;border-radius:999px}}
footer{{color:var(--muted);font-size:.85rem;padding:30px 0 50px;border-top:1px solid var(--line)}}
</style></head><body><div class="wrap">
<header><a href="/"><img src="{SITE_URL}img/85e6a3976c06.png" alt="House of Olaf"></a><a class="back" href="/#keikat">Tulevat keikat →</a></header>
<h1>Keikkahistoria</h1>
<p class="lead">House of Olafin lavalla Savonlinnan vanhoissa veturitalleissa esiintyneet artistit. Lista täydentyy aina keikan jälkeen. Yhteensä {total} keikkaa listalla.</p>
{"".join(blocks)}
<a class="cta" href="/#keikat">Katso tulevat keikat</a>
<footer>House of Olaf · Asemantie 19, 57100 Savonlinna · <a href="/" style="color:var(--copper-hi)">houseofolaf.com</a></footer>
</div></body></html>
"""


def legacy_targets() -> dict:
    """Vanhat keikkaosoitteet (data/legacy_urls.json) -> nykyinen keikkasivu tai keikkalista."""
    import json
    path = ROOT / "data" / "legacy_urls.json"
    if not path.exists():
        return {}
    legacy = json.loads(path.read_text("utf-8"))
    events = json.loads((ROOT / "data" / "events.json").read_text("utf-8")).get("events", [])
    out = {}
    for old, rule in legacy.items():
        if old.startswith("_"):
            continue
        match = [e for e in events if e.get("date") == rule.get("date") and e.get("slug")
                 and (not rule.get("venue") or e.get("venue") == rule["venue"])
                 and (rule.get("venue") or e.get("venue", "House of Olaf") == "House of Olaf")]
        out[old] = f"/keikat/{match[0]['slug']}/" if match else ("/#olavinlinna" if rule.get("venue") == "Olavinlinna" else "/#keikat")
    return out


def write_redirect_pages(out: Path) -> None:
    """GitHub Pages ei tue _redirects-tiedostoa: vanhoille osoitteille tehdään
    ohjaussivut ja 404.html ohjaa loput (esim. menneiden keikkojen sivut)."""
    for line in REDIRECTS.splitlines():
        parts = line.split()
        if len(parts) != 3 or parts[0].startswith("#") or "*" in parts[0]:
            continue
        src, target = parts[0].strip("/"), parts[1]
        d = out / src
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(STUB.format(url=SITE_URL + target.lstrip("/"), target=target), "utf-8")
    legacy = legacy_targets()
    for old, target in legacy.items():
        d = out / old.strip("/")
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(STUB.format(url=SITE_URL + target.lstrip("/"), target=target), "utf-8")
    import json
    (out / "404.html").write_text(NOT_FOUND.replace("__EXACT__", json.dumps(legacy)), "utf-8")
    (out / ".nojekyll").write_text("", "utf-8")
    (out / "CNAME").write_text(SITE_URL.split("//")[1].strip("/") + "\n", "utf-8")


def localize(page: str, pattern: str, img_dir: Path, used: set, absolute: bool) -> str:
    """Vaihtaa sivun kuvaosoitteet paikallisiksi (tuotannossa täysi osoite, jotta
    kuvat toimivat myös alasivuilla, hakukoneissa ja somejaoissa)."""
    for u in sorted(set(re.findall(pattern, page)), key=len, reverse=True):
        try:
            rel = local_image(u, img_dir)
        except Exception as e:  # kuva puuttuu -> jätetään alkuperäinen osoite
            print("ohitettu:", u, e)
            continue
        used.add(rel.split("/")[-1])
        page = page.replace(u, f"{SITE_URL}{rel}" if absolute else rel)
    return page


def main() -> int:
    import shutil
    artifact = "--artifact" in sys.argv
    out = ROOT / ("artifact" if artifact else "site")
    img_dir = out / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    pattern = f"{SQS}|{TIK}|{LAO}" if artifact else f"{SQS}|{LAO}"
    used = set()

    page = localize((ROOT / "build" / "index.html").read_text("utf-8"), pattern, img_dir, used, not artifact)
    pages = [SITE_URL]
    if artifact:
        page = page.replace("<body>", "<body>\n" + BANNER, 1)
        page = page.replace("header.top{position:fixed;inset:0 0 auto 0;",
                            "header.top{position:sticky;top:0;margin-bottom:-76px;", 1)
    else:
        # keikkasivut rakennetaan joka kerta alusta, jolloin menneet poistuvat
        kout = out / "keikat"
        shutil.rmtree(kout, ignore_errors=True)
        for src in sorted((ROOT / "build" / "keikat").glob("*/index.html")):
            slug = src.parent.name
            (kout / slug).mkdir(parents=True, exist_ok=True)
            html_ = localize(src.read_text("utf-8"), pattern, img_dir, used, True)
            (kout / slug / "index.html").write_text(html_, "utf-8")
            pages.append(f"{SITE_URL}keikat/{slug}/")
        for old_dir in ("tapahtumat", "live-at-olavinlinna-2027"):  # ohjaussivut alusta
            shutil.rmtree(out / old_dir, ignore_errors=True)
        (out / "_redirects").write_text(REDIRECTS, "utf-8")  # Netlify (siirtymäajan varalle)
        write_redirect_pages(out)
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}sitemap.xml\n", "utf-8")
        pages.insert(1, f"{SITE_URL}en/")
        pages.insert(2, f"{SITE_URL}keikkahistoria/")
        import json
        stamp = json.loads((ROOT / "data" / "events.json").read_text("utf-8")).get("updated", "")[:10]
        lastmod = f"<lastmod>{stamp}</lastmod>" if stamp else ""  # muuttuu vain, kun keikat muuttuvat
        urls = "".join(f"<url><loc>{u}</loc>{lastmod}<changefreq>daily</changefreq></url>" for u in pages)
        (out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', "utf-8")
    (out / "index.html").write_text(page, "utf-8")
    if not artifact:  # evästeet ja tietosuoja -sivu, samalla seurannalla kuin muut sivut
        import re as _re
        head = _re.search(r'<script defer src="https://cloud\.umami\.is.*?</style>', page, _re.S)
        (out / "evasteet").mkdir(exist_ok=True)
        (out / "evasteet" / "index.html").write_text(COOKIES.replace("__ANALYTICS__", head.group(0) if head else ""), "utf-8")
        (out / "keikkahistoria").mkdir(exist_ok=True)
        (out / "keikkahistoria" / "index.html").write_text(history_page(head.group(0) if head else ""), "utf-8")
    if not artifact:  # englanninkielinen etusivu /en/
        from translate_en import to_english
        en, missing = to_english(page)
        for m in missing:
            print("EN: käännös puuttuu (päivitä scripts/translate_en.py):", m[:80])
        (out / "en").mkdir(exist_ok=True)
        (out / "en" / "index.html").write_text(en, "utf-8")
    # kiinteät tiedostot (esim. Live at Olavinlinna -logo) kansiosta static/
    shutil.rmtree(out / "static", ignore_errors=True)
    if (ROOT / "static").exists():
        shutil.copytree(ROOT / "static", out / "static")
    for old in img_dir.iterdir():  # poista kuvat, joita mikään sivu ei enää käytä
        if old.name not in used:
            old.unlink()
    size = sum(p.stat().st_size for p in img_dir.iterdir())
    print(f"{out.name}/: {len(pages)} sivua, {len(used)} kuvaa ({size/1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

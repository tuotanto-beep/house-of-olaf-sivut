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
        (out / "_redirects").write_text(REDIRECTS, "utf-8")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}sitemap.xml\n", "utf-8")
        urls = "".join(f"<url><loc>{u}</loc><changefreq>daily</changefreq></url>" for u in pages)
        (out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', "utf-8")
    (out / "index.html").write_text(page, "utf-8")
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

#!/usr/bin/env python3
"""Linkkivahti: tarkistaa, että sivun linkit ja kuvat toimivat.

Ajo:  python3 scripts/check_links.py
Käy läpi kansion site/ sivut: ulkoiset linkit (Tiketti, kuvat, PDF ym.), sivuston
omat osoitteet (keikkasivut, kuvat, logo) ja vanhan sivun ohjaukset. Lopuksi
tarkistaa elävästä sivusta muutaman tärkeän osoitteen. Jos jokin on rikki,
skripti päättyy virheeseen, jolloin GitHub lähettää ilmoituksen.

Lippu.fi estää automaattiset tarkistukset, joten sen linkkejä ei tarkisteta.
"""
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SITE_URL = "https://houseofolaf.com"
UA = "Mozilla/5.0 (compatible; HouseOfOlafLinkCheck/1.0)"
SKIP = re.compile(r"lippu\.fi|fonts\.(googleapis|gstatic)\.com|maps\.google\.com|instagram\.com|facebook\.com|"
                  r"cloud\.umami\.is|schema\.org|sitemaps\.org|w3\.org")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Uudelleenohjaus (esim. Tiketin jonotussivulle) = linkki on olemassa; ei seurata."""
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def status(url: str) -> int:
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
        try:
            with OPENER.open(req, timeout=30) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if 300 <= e.code < 400:
                return e.code
            if method == "HEAD" and e.code in (403, 405, 501):
                continue  # osa palvelimista ei vastaa HEAD-pyyntöön
            return e.code
        except Exception:
            if method == "GET":
                return 0
    return 0


def main() -> int:
    pages = sorted(SITE.rglob("*.html"))
    external, internal = {}, {}
    for page in pages:
        html = page.read_text("utf-8", errors="replace")
        rel = "/" + str(page.relative_to(SITE)).replace("index.html", "")
        markup = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)  # JS-koodin linkkipohjat eivät ole linkkejä
        for url in re.findall(r'(?:href|src|content)="([^"#]+)', markup):
            url = url.replace("&amp;", "&")
            if url.startswith(("mailto:", "tel:", "data:", "javascript:")):
                continue
            if url.startswith(SITE_URL):
                url = url[len(SITE_URL):] or "/"
            if url.startswith("/"):
                internal.setdefault(url.split("?")[0], rel)
            elif url.startswith("http") and not SKIP.search(url):
                external.setdefault(re.sub(r"[?&]utm_[^#]*$", "", url), rel)
        # keikkadata (JS) sisältää kuva- ja lippuosoitteita
        for url in re.findall(r'"(?:url|image)":\s*"(https?://[^"]+)"', html):
            if not SKIP.search(url):
                external.setdefault(re.sub(r"[?&]utm_[^#]*$", "", url), rel)

    broken = []
    for path, where in sorted(internal.items()):
        target = SITE / path.lstrip("/")
        if not (target.is_file() or (target / "index.html").is_file()):
            broken.append(f"sisäinen  {path}  (sivulla {where})")
    for url, where in sorted(external.items()):
        code = status(url)
        if not 200 <= code < 400:
            broken.append(f"{code or 'ei vastausta'}  {url}  (sivulla {where})")
    for path in ("/", "/liput", "/tapahtumat", "/sitemap.xml", "/static/live-at-olavinlinna.png"):
        code = status(SITE_URL + path)
        if not 200 <= code < 400:
            broken.append(f"{code or 'ei vastausta'}  {SITE_URL}{path}  (elävä sivu)")

    print(f"Tarkistettu: {len(pages)} sivua, {len(internal)} sisäistä ja {len(external)} ulkoista osoitetta.")
    if broken:
        print("\nRIKKI:")
        print("\n".join("  " + b for b in broken))
        return 1
    print("Kaikki linkit toimivat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

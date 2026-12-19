#!/usr/bin/env python3
"""Hakee House of Olafin tulevat keikat Tiketistä ja rakentaa sivun.

Ajo:  python3 scripts/update_events.py
Tuottaa:  data/events.json  ja  build/index.html  (template.html + keikkadata,
hakukonemerkinnät ja jakokuvat). Julkaistava sivu tehdään sen jälkeen
komennolla  python3 scripts/build_site.py  (kansio site/).

Tiketin paikkasivu lataa kaiken tapahtumadatan yhdestä JSON-tiedostosta,
jonka osoite (md5-tunniste) vaihtuu datan päivittyessä. Skripti lukee
ensin paikkasivulta tämänhetkisen tunnisteen ja hakee sitten datan.

Käsin ylläpidettävät tiedostot:
- data/manual_events.json  Live at Olavinlinna -konsertit (Lippu.fi)
- data/overrides.json      korjaukset Tiketin tietoihin tapahtuma-id:n mukaan
                           (esim. showtime, artistin nimi, alaotsikko)
"""
import datetime as dt
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

import event_pages

VENUE_ID = "2864"
VENUE_URL = "https://www.tiketti.fi/house-of-olaf-savonlinna-paikka/2864"
BASE = "https://www.tiketti.fi"
TIKETTI_VENUE = "https://www.tiketti.fi/house-of-olaf-savonlinna-paikka/2864"
SITE_URL = "https://houseofolaf.com/"
TZ = ZoneInfo("Europe/Helsinki")
ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (compatible; HouseOfOlafSiteBot/1.0)"

INDICATOR = {"g": "available", "y": "few", "r": "last", "b": "soldout"}
AVAILABILITY = {
    "available": "https://schema.org/InStock",
    "few": "https://schema.org/LimitedAvailability",
    "last": "https://schema.org/LimitedAvailability",
    "soldout": "https://schema.org/SoldOut",
}
VENUES = {
    "House of Olaf": {"streetAddress": "Asemantie 19", "postalCode": "57100"},
    "Olavinlinna": {"streetAddress": "Olavinlinna", "postalCode": "57130"},
}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


BOILER = re.compile(
    r"^(Aikataulu|Ovet|Show|Liput|Lippu|Peruslippu|Tickets|Saavutettavuus|Esteettömyys|"
    r"Accessibility|Tapahtuma on siirtynyt|Alkuperäiselle|Olaf Burger|\*\*\*|Ikäraja|Valitse|House of Olafissa on|Lipun ostaneiden)",
    re.I,
)


def shorten(text: str, n: int, sentence: bool = False) -> str:
    """Lyhentää sanan rajalta. Lauseen loppuun osuessa ei lisätä "…" pisteen perään ("radioissa.…").
    sentence=True: katkaistaan viimeisen kokonaisen lauseen jälkeen, ettei pitkä esittely lopu kesken
    lauseen ("vuoden 2025 Indie…"). Päivämäärän piste ("26. helmikuuta") ei ole lauseen loppu."""
    if sentence:
        ends = [m.end() for m in re.finditer(r"(?<!\d)[.!?][”\"’)]?(?=\s+[A-ZÄÖÅ”\"–-])", text[:n])]
        if ends and ends[-1] > n * 0.6:
            return text[:ends[-1]].strip()
    cut = text[:n].rsplit(" ", 1)[0].rstrip(",;:–- ")
    return cut if cut.endswith((".", "!", "?")) else cut + "…"


def clean_text(raw: str) -> dict:
    """Poimii Tiketin vapaatekstistä esittelyn, showtimen ja ovihinnan."""
    t = raw.replace("\xa0", " ")
    out = {"food": "Olaf Burger" in t}
    m = re.search(r"(?:Peruslippu\s+)?ovel(?:la|ta)\s*:?\s*([\d]+(?:[.,]\d{1,2})?)\s*€", t, re.I)
    if m:
        out["door_price"] = re.sub(r",00$", "", m.group(1).replace(".", ",")) + " €"
    m = re.search(r"Show(?:time)?\s*(?:klo)?\s*:?\s*(\d{1,2}[:.]\d{2})", t, re.I)
    if not m:  # "Aikataulu: Ovet 19:00 Lähiöbotox 20.00 ..." -> ensimmäinen aika ovien jälkeen
        m = re.search(r"Ovet[^\d]{0,12}\d{1,2}[:.]\d{2}\D{1,60}?(\d{1,2}[:.]\d{2})", t)
    if m:
        out["showtime"] = m.group(1).replace(".", ":")
    # Esittely: tavalliset kappaleet ilman vakiolauseita
    paras = []
    for line in t.split("\n"):
        line = re.split(r"Saavutettavuus|Accessibility|Esteettömyys", line)[0].strip()
        line = re.sub(r"Peruslippu ovel\w*:?\s*[\d.,]+\s*€\s*(,?\s*jos jäljellä\.?)?", "", line).strip()
        if len(line) > 60 and not BOILER.match(line) and "€" not in line[:40]:
            paras.append(line)
    if paras and re.search(r"(HOUSE OF OLAF|House of Olafissa)\s.*\d{1,2}\.\d{1,2}\.\d{4}!?$", paras[0]):
        paras = paras[1:]  # otsikkorivi "ARTISTI House of Olafissa pe 1.1.2027!"
    # Tiketin teksteistä puuttuu usein välilyönti lauseiden välistä ("klo 9.Vuonna")
    paras = [re.sub(r"(?<=[a-zäöå0-9)][.!?])(?=[A-ZÄÖÅ])", " ", p) for p in paras]
    # vanhentuneet myyntiinlähtölauseet pois ("Liput tulevat myyntiin torstaina 21.5. klo 9.")
    onsale_klo = r"(?:[^.!?]|\d\.)*\b\w*[Ll]iput\b(?:[^.!?]|\d\.)*\bmyyntiin\b[^!?]{0,90}?klo\s*\d{1,2}(?:[.:]\d{2})?\.(?=\s|$)"
    onsale = r"(?:[^.!?]|\d\.)*\b\w*[Ll]iput\b(?:[^.!?]|\d\.)*\bmyyntiin\b(?:[^.!?]|\d\.)*?[.!?](?=\s|$)"
    paras = [re.sub(onsale, "", re.sub(onsale_klo, "", p)).strip() for p in paras]
    # jäänteet kuten "lokakuuta klo 9." tai "klo 9." lauseen alussa
    paras = [re.sub(r"(^|(?<=[.!?]))\s*(?:[a-zäö]+kuuta\s+)?klo\s*\d{1,2}(?:[.:]\d{2})?\.(?=\s|$)", "", p).strip() for p in paras]
    # englanninkieliset vakiotekstit ja aikataulurivit (ajat näkyvät sivulla erikseen)
    paras = [re.sub(r"\s*(?:Age restriction details|Basic ticket price|Tickets at the door|There is step-free|Event has accessible|The customer's assistant)[^.€]*(?:[.€]|$)", "", p).strip() for p in paras]
    paras = [re.sub(r"\s*Aikataulu:.*$", "", p).strip() for p in paras]
    paras = [re.sub(r"\s{2,}", " ", p) for p in paras]
    paras = [p.replace(" - ", " – ") for p in paras]  # tavuviiva ajatusviivan paikalla
    paras = [re.sub(r"([’”])-(?=[a-zäöå])", r"\1 -", p) for p in paras]  # ’Nimi’-kiertue -> ’Nimi’ -kiertue
    # isoilla kirjaimilla kirjoitettu mainosotsikko kappaleen alussa, usein ilman välilyöntiä:
    # "BRYMIR SAAPUU ... KEVÄÄLLÄ 2027Melodisen death metalin..." -> "Melodisen death metalin..."
    caps_head = r"^(?=[^a-zäöå]*\s[^a-zäöå]*\s)[A-ZÄÖÅ0-9][A-ZÄÖÅ0-9 &+.,:!?–'’-]{14,}?(?=[A-ZÄÖÅ][a-zäöå])"
    paras = [re.sub(caps_head, "", p).strip() for p in paras]
    paras = [p for p in paras if len(p) > 40]
    long = " ".join(paras[:8])
    long = re.sub(r"^[^!]{0,160}House of Olaf[^!]{0,60}!\s*", "", long, count=1, flags=re.I)
    if len(long) > 1600:
        long = shorten(long, 1600, sentence=True)
    out["description_long"] = long
    desc = " ".join(paras[:2])
    # ensimmäinen lause on usein mainosotsikko "ARTISTI House of Olafissa pe 1.1.2027!"
    desc = re.sub(r"^[^!]{0,160}House of Olaf[^!]{0,60}!\s*", "", desc, count=1, flags=re.I)
    if len(desc) > 320:
        desc = shorten(desc, 320)
    out["description"] = desc
    return out


def tidy_sub(s: str) -> str:
    """'P O L A R I S LIVE 2026' -> 'POLARIS LIVE 2026' (harvennettu kirjoitusasu luettavaksi)"""
    return re.sub(r"\b(?:\w ){2,}\w\b", lambda m: m.group(0).replace(" ", ""), s).strip()


def split_name(name: str, short: str) -> tuple:
    """'Room Full of Hendrix - 60 Years Of ...' -> ('Room Full of Hendrix', '60 Years Of ...')"""
    if " - " in name:
        a, b = name.split(" - ", 1)
        return a.strip(), tidy_sub(b)
    if short and short != name and name.startswith(short):
        return short, tidy_sub(name[len(short):].strip(" -–:"))
    return short or name, ""


def fetch_tiketti() -> list:
    page = get(VENUE_URL)
    m = re.search(r'data_md5\s*=\s*"([0-9a-f]{32})"', page)
    if not m:
        raise RuntimeError("Tiketin datatunnistetta ei löytynyt paikkasivulta")
    data = json.loads(get(f"{BASE}/tapahtumat/d/{m.group(1)}"))
    keys = data["keys"]
    genres = {}
    for cat in data.get("tags", {}).get("1", {}).values():
        for sid, s in (cat.get("styles") or {}).items():
            genres[sid] = s["name"]

    today = dt.datetime.now(TZ).date().isoformat()
    events = []
    for row in data["events"]:
        e = dict(zip(keys, row))
        if str(e["locationID"]) != VENUE_ID:
            continue
        if e["parentchild_typeID"] != "normal" or e["start_date"] < today:
            continue
        if "lahjakortti" in e["name"].lower():
            continue
        name = html.unescape(e["name"])
        artist, subtitle = split_name(name, html.unescape(e.get("short_name") or ""))
        doors = re.search(r"(\d{1,2}[:.]\d{2})", e.get("timeinfo") or "")
        img = e.get("img_url") or ""
        ev = {
            "id": e["eventID"],
            "source": "tiketti",
            "date": e["start_date"],
            "name": name,
            "artist": artist,
            "subtitle": subtitle,
            "price": html.unescape(e.get("priceinfo") or ""),
            "doors": doors.group(1).replace(".", ":") if doors else "",
            "age": e.get("ageinfo") or "",
            "status": INDICATOR.get(e.get("indicator"), "available"),
            "on_sale_since": (e.get("activation_date_net") or "")[:10],
            "sale_starts": e.get("activation_date_net") or "",
            "genres": sorted({genres[t] for t in e.get("tags", []) if t in genres}),
            "url": BASE + e["url"],
            "image": img.replace("_300x184", "_768x470"),  # isompi versio samasta kuvasta
            "venue": "House of Olaf",
        }
        ev.update(clean_text(e.get("texts") or ""))
        for k in ("description", "description_long"):
            if ev.get(k):
                ev[k] = tidy_sub(ev[k])
        events.append(ev)
    return events


LAO_URL = "https://www.liveatolavinlinna.fi/"  # ohjautuu fullsteam.fi/live-at-olavinlinna
LAO_DEFAULT_TICKETS = "https://www.lippu.fi/artist/live-at-olavinlinna/"


def fetch_olavinlinna() -> list:
    """Live at Olavinlinna -konsertit järjestäjän sivulta (Lippu.fi estää automaattiset haut).

    Jokainen esiintyjä on sivulla omana korttinaan: nimi + päivä, esittely, kuva, lippulinkki.
    Saman päivän esiintyjät yhdistetään yhdeksi konsertiksi.
    """
    req = urllib.request.Request(LAO_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        page = r.read().decode("utf-8", errors="replace")
        base = re.match(r"https?://[^/]+", r.geturl()).group(0)
    items = re.findall(
        r'<a href="([^"]+)">\s*<div class="m-eventsTeaser__item"(.*?)</a>', page, re.S)
    by_date = {}
    for href, body in items:
        h3 = re.search(r'm-eventsTeaser__artist">(.*?)</h3>', body, re.S)
        if not h3:
            continue
        title = html.unescape(re.sub(r"\s+", " ", h3.group(1))).strip()
        m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})\.?\s*$", title)
        if not m:
            continue
        date = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        name = " ".join(w if w in ("&", "-") else w.capitalize() for w in title[:m.start()].split())
        desc = re.search(r'm-eventsTeaser__dateVenue">(.*?)</div>', body, re.S)
        desc = html.unescape(re.sub(r"<[^>]+>|\s+", " ", desc.group(1))).strip() if desc else ""
        img = re.search(r'<img[^>]+src="([^"]+)"', body)
        img = (img.group(1) if img.group(1).startswith("http") else base + img.group(1)) if img else ""
        d = by_date.setdefault(date, {"names": [], "descs": [], "images": [], "urls": []})
        d["names"].append(name)
        if desc and desc not in d["descs"]:
            d["descs"].append(desc)
        d["images"].append(img)
        d["urls"].append(html.unescape(href))
    events = []
    for date, d in sorted(by_date.items()):
        specific = [u for u in d["urls"] if "/event/" in u]
        artist = " & ".join(d["names"])
        events.append({
            "id": f"olavinlinna-{date}", "source": "lippu.fi", "series": "Live at Olavinlinna",
            "date": date, "name": f"Live at Olavinlinna: {artist}", "artist": artist, "subtitle": "",
            "price": "", "doors": "", "age": "Ikärajaton", "status": "available", "genres": [],
            "url": specific[0] if specific else LAO_DEFAULT_TICKETS,
            "image": next((i for i in d["images"] if i), ""), "venue": "Olavinlinna",
            "description": " ".join(d["descs"]), "description_long": " ".join(d["descs"]),
        })
    return events


def merge_olavinlinna(scraped: list, manual: list, previous: list) -> list:
    """Haettu lista + käsin tehdyt korjaukset (data/manual_events.json, sama päivä = sama konsertti).
    Jos haku epäonnistui, käytetään edellisellä kerralla haettuja konsertteja."""
    base = scraped if scraped else [e for e in previous if e.get("series") == "Live at Olavinlinna"]
    by_date = {e["date"]: dict(e) for e in base}
    for m in manual:
        cur = by_date.setdefault(m["date"], {})
        cur.update({k: v for k, v in m.items() if v not in ("", None, [])})
    return list(by_date.values())


# Tietoturva: vain tunnettujen palveluiden https-osoitteet kelpaavat lippu- ja kuvalinkeiksi
# (estää esim. javascript:-linkit tai vieraat domainit, jos lähdesivu muuttuu tai murretaan).
URL_HOSTS = ("tiketti.fi", "lippu.fi", "fullsteam.fi", "liveatolavinlinna.fi", "houseofolaf.com")
IMG_HOSTS = ("tiketti.fi", "fullsteam.fi", "houseofolaf.com", "squarespace-cdn.com", "lippu.fi")


def ok_url(u: str, hosts: tuple) -> bool:
    try:
        p = urllib.parse.urlparse(u or "")
    except ValueError:
        return False
    h = (p.hostname or "").lower()
    return p.scheme == "https" and any(h == d or h.endswith("." + d) for d in hosts)


def sanitize_links(events: list) -> None:
    for e in events:
        if not ok_url(e.get("url", ""), URL_HOSTS):
            print("Hylätty lippulinkki:", e.get("artist"), repr(e.get("url", ""))[:120])
            e["url"] = LAO_DEFAULT_TICKETS if e.get("series") == "Live at Olavinlinna" else TIKETTI_VENUE
        if e.get("image") and not ok_url(e["image"], IMG_HOSTS):
            print("Hylätty kuva:", e.get("artist"), repr(e["image"])[:120])
            e["image"] = ""


def iso_start(e: dict) -> str:
    t = e.get("showtime") or e.get("doors")
    d = dt.date.fromisoformat(e["date"])
    if not t:
        return d.isoformat()
    h, mi = map(int, t.split(":"))
    return dt.datetime(d.year, d.month, d.day, h, mi, tzinfo=TZ).isoformat()


def json_ld(events: list) -> list:
    out = []
    for e in events:
        venue = e.get("venue") or "House of Olaf"
        addr = VENUES.get(venue, VENUES["House of Olaf"])
        ld = {
            "@context": "https://schema.org",
            "@type": "MusicEvent",
            "name": f"{e['artist']} – {venue}, Savonlinna",
            "startDate": iso_start(e),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {
                "@type": "Place",
                "name": venue,
                "address": {"@type": "PostalAddress", "addressLocality": "Savonlinna",
                            "addressCountry": "FI", **addr},
            },
            "performer": {"@type": "PerformingGroup", "name": e["artist"]},
            "organizer": {"@type": "Organization", "name": "House of Olaf", "url": SITE_URL},
            "url": f"{SITE_URL}keikat/{e['slug']}/" if e.get("slug") else e["url"],
        }
        if e.get("image"):
            ld["image"] = [e["image"]]
        if e.get("description"):
            ld["description"] = e["description"]
        if e.get("doors"):
            d = dt.date.fromisoformat(e["date"])
            h, mi = map(int, e["doors"].split(":"))
            ld["doorTime"] = dt.datetime(d.year, d.month, d.day, h, mi, tzinfo=TZ).isoformat()
        offer = {"@type": "Offer", "url": e["url"], "priceCurrency": "EUR",
                 "availability": AVAILABILITY.get(e.get("status"), AVAILABILITY["available"])}
        p = re.search(r"\d+(?:[.,]\d+)?", e.get("price") or "")
        if p:
            offer["price"] = p.group(0).replace(",", ".")
        if e.get("on_sale_since"):
            offer["validFrom"] = e["on_sale_since"]
        ld["offers"] = offer
        out.append(ld)
    return out


def static_blocks(events: list) -> dict:
    """Keikat valmiiksi HTML:ksi, jotta hakukoneet ja robotit näkevät ne ilman JavaScriptiä.
    Selaimessa JavaScript korvaa nämä heti ajantasaisilla korteilla."""
    a = html.escape
    club = [e for e in events if e.get("venue", "House of Olaf") == "House of Olaf"]
    olav = [e for e in events if e.get("venue") == "Olavinlinna"]
    link = lambda e: f'<a href="/keikat/{a(e["slug"])}/">{a(e["artist"])}</a>'
    def item(e):
        sub = f" – {a(e['subtitle'])}" if e.get("subtitle") and e.get("venue", "House of Olaf") == "House of Olaf" else ""
        return f'<li>{a(event_pages.fi_date(e["date"]))}: {link(e)}{sub}</li>'
    nxt = next((e for e in club if e.get("status") != "soldout"), club[0] if club else None)
    return {
        "<!--__STATIC_HERO__-->": link(nxt) if nxt else "House of Olaf",
        "<!--__STATIC_GIGS__-->": '<ul class="static-list">' + "".join(item(e) for e in club) + "</ul>" if club else "",
        "<!--__STATIC_OLAV__-->": '<ul class="static-list">' + "".join(item(e) for e in olav) + "</ul>" if olav else "",
    }


def meta_tags(events: list) -> str:
    club = [e for e in events if e.get("venue", "House of Olaf") == "House of Olaf"]
    nxt = ", ".join(f"{e['artist']} {int(e['date'][8:])}.{int(e['date'][5:7])}." for e in club[:4])
    desc = ("Keikat Savonlinnan vuonna 1908 rakennetuissa veturitalleissa. "
            + (f"Tulossa: {nxt} " if nxt else "") + "Osta liput Tiketistä.")  # päivä päättyy jo pisteeseen
    img = next((e["image"] for e in club if e.get("image")), "")
    title = "House of Olaf – keikat ja liput, Savonlinna"
    a = html.escape
    tags = [
        f'<meta name="description" content="{a(desc)}">',
        f'<link rel="canonical" href="{SITE_URL}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:locale" content="fi_FI">',
        '<meta property="og:site_name" content="House of Olaf">',
        f'<meta property="og:title" content="{a(title)}">',
        f'<meta property="og:description" content="{a(desc)}">',
        f'<meta property="og:url" content="{SITE_URL}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    if img:
        tags.append(f'<meta property="og:image" content="{a(img)}">')
    return "\n".join(tags)


# Meta-pikseli vain suostumuksella: kävijä valitsee bannerista; valinta muistetaan (localStorage).
# Klikkaukset Tikettiin/Lippu.fi:hin kirjataan Metalle InitiateCheckout-tapahtumina (mainosten optimointi).
PIXEL_JS = r"""<script>
(function(){var ID="__PIXEL__",K="hoo-consent",EN=document.documentElement.lang==="en";
function load(){if(window.fbq)return;!function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version="2.0";n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}(window,document,"script","https://connect.facebook.net/en_US/fbevents.js");fbq("init",ID);fbq("track","PageView");}
function banner(){if(document.getElementById("hoo-cb"))return;var d=document.createElement("div");d.id="hoo-cb";d.setAttribute("role","dialog");d.setAttribute("aria-label",EN?"Cookies":"Evästeet");
d.innerHTML='<p>'+(EN?'May we use the Meta (Facebook/Instagram) pixel to measure and target our ads? Our visitor statistics work without cookies either way.':'Saammeko käyttää Metan (Facebookin ja Instagramin) pikseliä mainontamme mittaamiseen ja kohdentamiseen? Kävijätilastomme toimivat joka tapauksessa ilman evästeitä.')+' <a href="/evasteet/">'+(EN?'More':'Lisätietoa')+'</a></p><div><button type="button" data-v="no">'+(EN?'No thanks':'Ei kiitos')+'</button><button type="button" data-v="yes" class="y">'+(EN?'Accept':'Hyväksy')+'</button></div>';
d.addEventListener("click",function(e){var b=e.target.closest("button");if(!b)return;try{localStorage.setItem(K,b.dataset.v)}catch(x){}d.remove();if(b.dataset.v==="yes")load();});
document.body.appendChild(d);}
var c=null;try{c=localStorage.getItem(K)}catch(x){}
if(c==="yes")load();
document.addEventListener("DOMContentLoaded",function(){if(c!=="yes"&&c!=="no")banner();
  document.querySelectorAll("[data-cookie-settings]").forEach(function(a){a.addEventListener("click",function(e){e.preventDefault();try{localStorage.removeItem(K)}catch(x){}c=null;banner();});});});
document.addEventListener("click",function(ev){var a=ev.target.closest("a[href]");if(!a||!window.fbq)return;var h=a.href;
  if(/tiketti\.fi|lippu\.fi/.test(h)){var gift=/lahjakortti/.test(h),food=/ruokailu|burger/.test(h);
    fbq("track","InitiateCheckout",{content_name:gift?"Lahjakortti":(a.getAttribute("data-keikka")||""),content_category:gift?"lahjakortti":food?"ruokailu":"lippu"});}});
})();
</script>
<style>#hoo-cb{position:fixed;left:12px;right:12px;bottom:12px;z-index:200;max-width:560px;margin:0 auto;background:#17130f;color:#f4ece1;border:1px solid rgba(244,236,225,.2);border-radius:14px;padding:14px 16px;box-shadow:0 12px 40px rgba(0,0,0,.5);font:15px/1.45 Archivo,system-ui,sans-serif}
#hoo-cb p{margin:0 0 10px}#hoo-cb a{color:#ffb066}#hoo-cb div{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
#hoo-cb button{min-height:44px;padding:0 16px;border-radius:999px;border:1px solid rgba(244,236,225,.35);background:transparent;color:inherit;font:700 14px Archivo,system-ui,sans-serif;cursor:pointer}
#hoo-cb button.y{background:#e8873a;border-color:#e8873a;color:#0d0b0a}</style>"""


def pixel_snippet() -> str:
    path = ROOT / "data" / "site_config.json"
    pid = (json.loads(path.read_text("utf-8")).get("meta_pixel", {}) if path.exists() else {}).get("id", "")
    return PIXEL_JS.replace("__PIXEL__", html.escape(pid)) if pid.isdigit() else ""


def analytics_snippet() -> str:
    """Tilastotyökalun skripti data/site_config.json:n mukaan (tyhjä = ei seurantaa)."""
    path = ROOT / "data" / "site_config.json"
    if not path.exists():
        return ""
    cfg = json.loads(path.read_text("utf-8")).get("analytics", {})
    prov = (cfg.get("provider") or "").lower()
    if prov == "umami" and cfg.get("website_id"):
        return (f'<script defer src="https://cloud.umami.is/script.js" '
                f'data-website-id="{html.escape(cfg["website_id"])}"></script>')
    if prov == "plausible":
        return (f'<script defer data-domain="{html.escape(cfg.get("domain") or "houseofolaf.com")}" '
                'src="https://plausible.io/js/script.js"></script>\n'
                '<script>window.plausible=window.plausible||function(){(window.plausible.q=window.plausible.q||[]).push(arguments)}</script>')
    return ""


def apply_artist_images(events: list) -> None:
    """Omat kuvat artistin nimen mukaan (data/artist_images.json), myös keikoille, joita ei
    ole vielä Tiketissä: kuva liitetään automaattisesti, kun keikka ilmestyy myyntiin."""
    path = ROOT / "data" / "artist_images.json"
    if not path.exists():
        return
    for rule in json.loads(path.read_text("utf-8")):
        pat = re.compile(r"^" + re.escape(rule["artist"]) + r"\b", re.I)
        for e in events:
            if (pat.match(e.get("artist") or "") and e.get("venue", "House of Olaf") == "House of Olaf"
                    and rule.get("from", "") <= e["date"] <= rule.get("until", "9999")):
                e["image"] = rule["image"]


def apply_overrides(events: list) -> None:
    path = ROOT / "data" / "overrides.json"
    if not path.exists():
        return
    ov = json.loads(path.read_text("utf-8"))
    for e in events:
        for k, v in ov.get(str(e["id"]), {}).items():
            if not k.startswith("_"):
                e[k] = v


def main() -> int:
    events = fetch_tiketti()
    # Tiketti vastasi, mutta lista on tyhjä -> todennäköisesti häiriö: ei tyhjennetä sivua keikoista
    try:
        old = json.loads((ROOT / "data" / "events.json").read_text("utf-8")).get("events", [])
    except (OSError, ValueError):
        old = []
    today0 = dt.datetime.now(TZ).date().isoformat()
    if not events and sum(1 for e in old if e.get("source") == "tiketti" and e.get("date", "") > today0) >= 3:
        print("Tiketti palautti tyhjän keikkalistan – ei päivitetä (edelliset tiedot pysyvät).")
        return 1
    # käsin lisätyt klubikeikat (data/club_manual.json), kunnes Tiketti julkaisee saman päivän keikan
    cm_path = ROOT / "data" / "club_manual.json"
    for m in (json.loads(cm_path.read_text("utf-8")) if cm_path.exists() else []):
        m = {k: v for k, v in m.items() if not k.startswith("_")}
        # ajastettu julkaisu: keikka tulee sivuille vasta "publish_from"-hetkellä (Suomen aikaa, "YYYY-MM-DD HH:MM")
        if m.pop("publish_from", "") > dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M"):
            continue
        twin = [e for e in events if e["date"] == m["date"] and e.get("venue", "House of Olaf") == "House of Olaf"]
        if twin:
            twin[0].setdefault("slug_pysyva", event_pages.slugify(m))  # sama keikkasivun osoite säilyy
        elif m["date"] >= dt.datetime.now(TZ).date().isoformat():
            events.append(m)
    events.sort(key=lambda e: e["date"])
    today = dt.datetime.now(TZ).date().isoformat()
    manual_path = ROOT / "data" / "manual_events.json"
    manual = json.loads(manual_path.read_text("utf-8")) if manual_path.exists() else []
    previous = []
    if (ROOT / "data" / "events.json").exists():
        try:
            previous = json.loads((ROOT / "data" / "events.json").read_text("utf-8")).get("events", [])
        except ValueError:
            pass
    try:
        lao = fetch_olavinlinna()
        print(f"Live at Olavinlinna: {len(lao)} konserttia järjestäjän sivulta")
    except Exception as err:  # sivu ei vastannut -> pidetään edelliset tiedot
        print("Live at Olavinlinna -haku epäonnistui, käytetään edellisiä tietoja:", err)
        lao = []
    events += [e for e in merge_olavinlinna(lao, manual, previous) if e.get("date", "") >= today]
    # keikkahistoria: pidetyt House of Olafin keikat talteen (data/history.json)
    hist_path = ROOT / "data" / "history.json"
    hist = json.loads(hist_path.read_text("utf-8")) if hist_path.exists() else {"events": []}
    have = {(h["date"], h["artist"].lower()) for h in hist["events"]}
    added = 0
    for p in previous:
        if (p.get("date", "9999") < today and p.get("venue", "House of Olaf") == "House of Olaf"
                and (p["date"], p["artist"].lower()) not in have):
            sub = p.get("subtitle") or ""
            hist["events"].append({"date": p["date"], "artist": p["artist"], "sub": "" if " klo " in f" {sub}" else sub,
                                   "source": "tiketti"})
            have.add((p["date"], p["artist"].lower())); added += 1
    if added:
        hist["events"].sort(key=lambda h: h["date"])
        hist_path.write_text(json.dumps(hist, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(f"Keikkahistoriaan lisätty {added} keikkaa")
    apply_overrides(events)
    apply_artist_images(events)
    sanitize_links(events)
    # Tiketti merkitsee keikan "loppuunmyydyksi", kun verkkomyynti päättyy ovien auetessa.
    # Keikkapäivänä ovien jälkeen pidetään siksi edellinen tila (ovelta myydään, jos lippuja on jäljellä).
    prev_status = {str(p.get("id")): p.get("status") for p in previous}
    now_hm = dt.datetime.now(TZ).strftime("%H:%M")
    for e in events:
        if (e.get("status") == "soldout" and e["date"] == today and prev_status.get(str(e.get("id"))) not in (None, "soldout")
                and now_hm >= (e.get("doors") or "00:00")):
            e["status"] = prev_status[str(e["id"])]
    # lipunmyynti ei ole vielä alkanut -> ilmoitus kortille ja keikkasivulle (poistuu itsestään)
    now_s = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")
    for e in events:
        st = e.pop("sale_starts", "")
        if st and st > now_s and not e.get("notice"):
            d = dt.datetime.strptime(st[:16], "%Y-%m-%d %H:%M")
            day = event_pages.fi_date(d.date().isoformat())
            e["notice"] = f"Lipunmyynti alkaa {day[:1].lower() + day[1:]} klo {d.hour}.{d:%M}"  # lauseen keskellä pienellä: "to 10.12.2026"
            e["notice_en"] = f"Tickets on sale from {d:%d.%m.%Y} at {d:%H:%M}"
    events.sort(key=lambda e: e["date"])
    for e in events:
        e["slug"] = e.get("slug_pysyva") or event_pages.slugify(e)  # pysyvä osoite, jos nimeä muutetaan

    # "updated" = milloin keikkatiedot viimeksi muuttuivat. Jos mikään ei muuttunut,
    # vanha aika säilyy, jolloin repoon ei tule turhaa muutosta eikä Netlify julkaise turhaan.
    stamp = dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    prev_path = ROOT / "data" / "events.json"
    if prev_path.exists():
        try:
            prev = json.loads(prev_path.read_text("utf-8"))
            if prev.get("events") == events and prev.get("updated"):
                stamp = prev["updated"]
        except ValueError:
            pass
    payload = {"updated": stamp, "events": events}
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "events.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")

    def safe(obj):
        return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")  # ei </script>- eikä <!---katkaisua

    analytics = analytics_snippet() + "\n" + pixel_snippet()
    lean = {"updated": stamp, "events": [{k: v for k, v in e.items() if k != "description_long"} for e in events]}
    page = (ROOT / "template.html").read_text("utf-8")
    page = page.replace("<!--__ANALYTICS__-->", analytics)
    page = page.replace("/*__EVENTS__*/null", safe(lean))
    page = page.replace("/*__JSONLD__*/[]", safe(json_ld(events)))
    page = page.replace("<!--__META__-->", meta_tags(events))
    for k, v in static_blocks(events).items():
        page = page.replace(k, v)
    # kausittaiset valikkolinkit valmiiksi HTML:ään (ei sivun hyppimistä latauksessa); sama ehto kuin sivun JS:ssä
    today_md = int(dt.datetime.now(TZ).strftime("%m%d"))
    nav = ""
    if 820 <= today_md <= 1207:  # pikkujoulujen nosto päättyy 7.12. (sama kuin PJ.promoTo)
        nav += '<li><a href="#pikkujoulut">Pikkujoulut</a></li>'
    if 1115 <= today_md <= 1224:
        nav += '<li><a href="#lahja">Lahjakortit</a></li>'
        # lahjakorttiosio näkyy jo HTML:ssä (hakukoneet ja hidas JS); sivun JS piilottaa sen kauden päätyttyä
        page = page.replace('id="lahja" aria-label="Lahjakortti" hidden>', 'id="lahja" aria-label="Lahjakortti">')
    if 1212 <= today_md <= 1224:  # joulukampanja: lahjakortti myös sivun otsikkoon
        page = page.replace("<title>House of Olaf – Keikat Savonlinnan veturitalleilla</title>",
                            "<title>Lahjakortti keikoille jouluksi | House of Olaf – Keikat Savonlinnassa</title>")
    page = page.replace("<!--__NAV_SEASON__-->", nav)
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build" / "index.html").write_text(page, "utf-8")

    # keikkasivut: build/keikat/<slug>/index.html
    import shutil
    kdir = ROOT / "build" / "keikat"
    shutil.rmtree(kdir, ignore_errors=True)
    lds = json_ld(events)
    for e, ld in zip(events, lds):
        out = kdir / e["slug"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(event_pages.render(e, events, SITE_URL, analytics, ld), "utf-8")
    print(f"{len(events)} tulevaa tapahtumaa, päivitetty {payload['updated']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

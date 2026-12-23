"""Keikkakohtaiset sivut: houseofolaf.com/keikat/<artisti>-<pvm>/

Kutsutaan update_events.py:stä. Jokainen tuleva keikka saa oman sivun, jolla on
oma otsikko, jakokuva, Googlen tapahtumamerkintä, koko esittely, lippunappi,
ruokailu, kalenterilinkki ja muut tulevat keikat. Menneiden keikkojen sivut
poistuvat seuraavassa ajossa (build_site.py rakentaa kansion alusta).
"""
import datetime as dt
import html
import json
import re
import unicodedata
from urllib.parse import quote

DAYS = ["Ma", "Ti", "Ke", "To", "Pe", "La", "Su"]  # päivämäärä muodossa "Pe 11.12.2026"
DAYS_LONG = ["Maanantai", "Tiistai", "Keskiviikko", "Torstai", "Perjantai", "Lauantai", "Sunnuntai"]
STATUS = {"few": "Vähän lippuja jäljellä", "last": "Viimeiset liput", "soldout": "Loppuunmyyty"}
LOGO = ("https://images.squarespace-cdn.com/content/v1/61dd6f715e2a5c5db0a3b169/"
        "b2a0dbce-c937-461b-8488-a9dde7f5d073/HofO_rough.png?format=300w")
FOOD_URL = "https://www.tiketti.fi/house-of-olaf-ruokailut"
a = html.escape


def slugify(e: dict) -> str:
    s = unicodedata.normalize("NFKD", e["artist"].lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:50].strip("-")
    return f"{s or 'keikka'}-{e['date']}"


def tix(url: str, place: str) -> str:
    if not re.search(r"tiketti\.fi|lippu\.fi", url or ""):
        return url
    return url + ("&" if "?" in url else "?") + f"utm_source=houseofolaf&utm_medium=referral&utm_campaign={place}"


def fi_date(d: str, long=False) -> str:
    x = dt.date.fromisoformat(d)
    day = DAYS[x.weekday()]
    return f"{day} {x.day}.{x.month}.{x.year}"


def ics_link(e: dict, url: str) -> str:
    """Kalenteritiedosto data-linkkinä (ei vaadi palvelinta)."""
    d = dt.date.fromisoformat(e["date"])
    t = e.get("showtime") or e.get("doors") or "20:00"
    h, m = map(int, t.split(":"))
    start = f"{d:%Y%m%d}T{h:02d}{m:02d}00"
    end_dt = dt.datetime(d.year, d.month, d.day, h, m) + dt.timedelta(hours=3)
    end = f"{end_dt:%Y%m%dT%H%M%S}"
    loc = "Olavinlinna, Savonlinna" if e.get("venue") == "Olavinlinna" else "House of Olaf, Asemantie 19, 57100 Savonlinna"
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//House of Olaf//keikat//FI",
        "BEGIN:VEVENT", f"UID:{slugify(e)}@houseofolaf.com",
        f"DTSTAMP:{(e.get('on_sale_since') or e['date']).replace('-', '')}T000000Z",  # pysyvä: ei turhia muutoksia
        f"DTSTART;TZID=Europe/Helsinki:{start}", f"DTEND;TZID=Europe/Helsinki:{end}",
        f"SUMMARY:{e['artist']} – {e.get('venue') or 'House of Olaf'}",
        f"LOCATION:{loc}", f"DESCRIPTION:Liput: {e['url']}\\nLisätietoja: {url}", f"URL:{url}",
        "END:VEVENT", "END:VCALENDAR", ""])
    return "data:text/calendar;charset=utf-8," + quote(ics)


CSS = """
:root{--ink:#0d0b0a;--ink-2:#17130f;--paper:#f4ece1;--muted:#b5a898;--line:rgba(244,236,225,.14);--copper:#e8873a;--copper-hi:#ffb066;--warn:#f2c14e;--hot:#ff5b3a;--display:"Anton",Impact,sans-serif;--body:"Archivo",system-ui,sans-serif}
*{box-sizing:border-box;margin:0;padding:0;min-width:0}
html,body{overflow-x:clip}
body{background:var(--ink);color:var(--paper);font:17px/1.6 var(--body);-webkit-font-smoothing:antialiased}
a{color:inherit}img{display:block;max-width:100%}
:focus-visible{outline:2px solid var(--copper-hi);outline-offset:3px;border-radius:6px}
.wrap{width:min(1180px,92vw);margin:0 auto}
header{border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20;background:rgba(13,11,10,.9);backdrop-filter:blur(12px)}
.nav{display:flex;align-items:center;justify-content:space-between;height:72px;gap:1rem}
.nav img{height:54px;width:auto}
.nav a.back{font-weight:700;font-size:.85rem;letter-spacing:.1em;text-transform:uppercase;text-decoration:none;opacity:.85}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:.5em;font:800 .95rem/1 var(--body);letter-spacing:.08em;text-decoration:none;padding:1.05em 1.6em;border-radius:999px;border:1.5px solid transparent;cursor:pointer;background:none;color:var(--paper)}
.btn-primary{background:var(--copper);color:var(--ink)}
.btn-primary:hover{background:var(--copper-hi)}
.btn-ghost{border-color:var(--line)}.btn-ghost:hover{border-color:var(--paper)}
.btn[aria-disabled=true]{background:#2a241f;color:#b9ad9f;border:1px dashed #5a4f45;box-shadow:none;pointer-events:none}
.hero{padding:clamp(32px,6vw,72px) 0;display:grid;grid-template-columns:1.05fr 1fr;gap:clamp(24px,4vw,56px);align-items:start}
.poster{border-radius:14px;overflow:hidden;box-shadow:0 40px 80px -30px #000;border:1px solid var(--line)}
.poster img{width:100%;height:auto}
.lao{width:min(300px,80%);height:auto;margin-bottom:1rem}
.eyebrow{font-weight:800;font-size:.8rem;letter-spacing:.2em;text-transform:uppercase;color:var(--copper)}
h1{font-family:var(--display);font-weight:400;text-transform:uppercase;line-height:1.02;font-size:clamp(2.8rem,7vw,5.2rem);margin:.35rem 0 .3rem;text-wrap:balance}
.sub{color:var(--muted);font-size:1.15rem;margin-bottom:1.2rem}
.facts{margin:1rem 0 1.6rem}
.when{font-size:1.15rem;font-weight:700}
.price{color:var(--muted);margin-top:.2rem}
.info-line p{max-width:70ch;color:#d9cfc3}
.info-line a{color:var(--copper-hi)}
.fact{background:var(--ink-2);border:1px solid var(--line);border-radius:12px;padding:.8rem 1rem}
.fact small{display:block;font-size:.72rem;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.fact b{font-size:1.1rem}
.status{display:inline-block;margin-bottom:1rem;font-weight:800;font-size:.8rem;letter-spacing:.12em;text-transform:uppercase;padding:.45em .9em;border-radius:999px;background:var(--warn);color:var(--ink)}
.status.soldout{background:transparent;color:var(--hot);border:2px solid var(--hot)}
.cta{display:flex;flex-wrap:wrap;gap:.8rem;align-items:center}
.live-tag{display:inline-flex;align-items:center;gap:.6em;background:rgba(255,91,58,.12);border:1px solid rgba(255,91,58,.5);color:var(--paper);padding:.45em .9em;border-radius:999px;font-weight:800;font-size:.78rem;letter-spacing:.14em;text-transform:uppercase;margin-bottom:.8rem}
[hidden]{display:none!important}
.pulse{width:9px;height:9px;border-radius:50%;background:var(--hot);box-shadow:0 0 0 0 rgba(255,91,58,.7);animation:pulse 1.6s infinite;flex:none}
.pulse.fast{animation-duration:1.1s}
@keyframes pulse{70%{box-shadow:0 0 0 12px rgba(255,91,58,0)}100%{box-shadow:0 0 0 0 rgba(255,91,58,0)}}
.saving{margin-top:.8rem;font-size:.95rem}.saving b{color:var(--copper-hi)}
.saving.big{font-family:var(--display);font-size:clamp(1.5rem,6vw,2.2rem);line-height:1.1;text-transform:uppercase;margin:.2rem 0 1rem}.saving.big b{font-weight:400}
.over{background:var(--ink-2);border:1px solid var(--line);border-radius:12px;padding:1rem 1.2rem;margin-bottom:1rem}
.over a{color:var(--copper-hi);font-weight:800}
.btn:active{transform:scale(.97)}
@media(prefers-reduced-motion:reduce){.pulse{animation:none}}
.cta .btn-primary{font-size:1.05rem;padding:1.15em 2em}
.small-links{display:flex;flex-wrap:wrap;gap:.4rem 1.4rem;margin-top:1.2rem}
.notice{color:var(--warn);font-weight:700;margin:-.6rem 0 1rem}
.small-links a,.small-links button{min-height:44px;display:inline-flex;align-items:center;font:700 .9rem var(--body);color:var(--copper-hi);text-decoration:none;background:none;border:0;cursor:pointer;padding:.4rem 0}
.small-links a:hover,.small-links button:hover{text-decoration:underline}
.trust{font-size:.85rem;color:var(--muted);margin-top:1rem}
section{padding:clamp(40px,6vw,72px) 0;border-top:1px solid var(--line)}
h2{font-family:var(--display);font-weight:400;text-transform:uppercase;font-size:clamp(2rem,4vw,3rem);line-height:1.05;margin-bottom:1.2rem}
.desc p{max-width:68ch;color:#e6ddd2}
.desc p+p{margin-top:.9rem}
.info{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem}
.info div{background:var(--ink-2);border:1px solid var(--line);border-radius:12px;padding:1.1rem 1.2rem}
.info h3{font-size:.78rem;letter-spacing:.18em;text-transform:uppercase;color:var(--copper);margin-bottom:.4rem}
.info p{font-size:.95rem;color:#d9cfc3}
.info a{color:var(--copper-hi)}
.more{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:1rem}
.more a{display:block;background:var(--ink-2);border:1px solid var(--line);border-radius:12px;overflow:hidden;text-decoration:none;transition:border-color .2s,transform .2s}
.more a:hover{border-color:var(--copper);transform:translateY(-3px)}
.more img{aspect-ratio:768/470;object-fit:cover;width:100%}
.more div{padding:.8rem 1rem}
.more small{color:var(--copper-hi);font-weight:800;letter-spacing:.1em;text-transform:uppercase;font-size:.75rem}
.more strong{display:block;font-family:var(--display);font-weight:400;text-transform:uppercase;font-size:1.4rem;line-height:1.1}
footer{border-top:1px solid var(--line);padding:40px 0 110px;color:#9b8f81;font-size:.9rem}
footer a{color:#cfc4b6}
.mbar{position:fixed;left:0;right:0;bottom:0;z-index:30;display:none;align-items:center;justify-content:space-between;gap:1rem;padding:.75rem 4vw calc(.75rem + env(safe-area-inset-bottom));background:rgba(13,11,10,.94);backdrop-filter:blur(12px);border-top:1px solid var(--line)}
.mbar strong{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:55vw}
.mbar small{color:var(--copper);font-weight:800;letter-spacing:.12em;font-size:.7rem;text-transform:uppercase;display:flex;align-items:center;gap:.5em}
.mbar small .pulse{width:7px;height:7px}
.mbar .btn{padding:.9em 1.2em;font-size:.85rem;min-height:48px;white-space:nowrap;flex:none}
@media(max-width:860px){.hero{grid-template-columns:1fr;gap:20px;padding-top:20px}.poster{order:2}.info{grid-template-columns:1fr}.mbar{display:flex}.cta .btn-primary{width:100%;min-height:56px}h1{font-size:clamp(2.4rem,11vw,4rem)}}
@media(max-width:420px){.facts{grid-template-columns:1fr}}
"""

STATE_JS = r"""
/* keikkapäivän tila (sivu on staattinen, joten tila lasketaan selaimessa) */
const ev=document.getElementById("ev"),D=ev.dataset,live=document.getElementById("live"),lab=live.querySelector("span"),
  pulse=live.querySelector(".pulse"),mlab=document.getElementById("mlab"),saving=document.getElementById("saving");
const at=t=>{const [y,m,d]=D.date.split("-").map(Number),x=new Date(y,m-1,d);const p=(t||"20:00").split(":");x.setHours(+p[0],+p[1]||0);return x};
const tt=t=>(t||"").replace(":",".");
const esc=v=>String(v==null?"":v).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const mmss=ms=>{const t=Math.max(0,Math.ceil(ms/1000));const h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=t%60;return (h?h+":"+String(m).padStart(2,"0"):m)+":"+String(s).padStart(2,"0")};
const hms=ms=>{const t=Math.max(0,Math.ceil(ms/1000));const h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=t%60;return (h?h+"h ":"")+(h||m?m+"min ":"")+s+"sek"};
const rel=m=>m>=60?Math.floor(m/60)+" h "+(m%60)+" min":m+" min";
function state(){const n=new Date(),today=new Date(n.getFullYear(),n.getMonth(),n.getDate()),[y,m,d]=D.date.split("-").map(Number);
  const days=Math.round((new Date(y,m-1,d)-today)/864e5),show=at(D.show||D.doors),doors=D.doors?at(D.doors):new Date(show.getTime()-36e5),end=new Date(show.getTime()+(+D.set||60)*6e4);
  const $=id=>document.getElementById(id),dl=$("doorline"),mbar=document.querySelector(".mbar"),food=$("food");
  const hide=(...els)=>els.forEach(e=>{if(e)e.hidden=true}),show_=(...els)=>els.forEach(e=>{if(e)e.hidden=false});
  let txt="",on=false;
  const over=()=>{show_($("over"));hide($("cta"),saving,dl,food,$("nextgig"));if(mbar)mbar.style.display="none";};
  if(days<0||(days===0&&n>=end)){over();}            /* keikka on mennyt */
  else if(days===0){on=true;hide(food);              /* burger-ennakko päättyy edellisenä iltana klo 24 */
    if(D.sold){txt="Loppuunmyyty";hide(saving);show_(dl);dl.className="saving big";dl.textContent="Keikka on loppuunmyyty – ovelta ei myydä lippuja";
      if(n>=doors){hide($("cta"));show_($("nextgig"));if(mbar)mbar.style.display="none";}}
    else if(n<doors){txt="Aikaa ostaa ennakkolippu: "+hms(doors-n);show_(saving,dl);
      dl.innerHTML=(D.doorPrice?"<b style='color:var(--paper)'>Ovelta "+esc(D.doorPrice)+(D.price?" · ennakkoon "+esc(D.price):"")+"</b><br>":"")+"Ennakkomyynti päättyy, kun ovet aukeavat"+(D.doors?" klo "+tt(D.doors):"")+".";}
    else{txt=n<show?"Ovet ovat auki · SHOWTIME "+mmss(show-n)+" päästä":"Keikka käynnissä";
      hide($("cta"),saving);show_(dl,$("nextgig"));if(mbar)mbar.style.display="none";
      dl.className="saving big";dl.innerHTML="Liput ovelta <b>"+esc(D.doorPrice)+"</b><br><small style='font-family:var(--body);text-transform:none;font-size:.9rem'>jos lippuja on jäljellä · ennakkomyynti päättyi ovien auetessa</small>";}
  }else if(D.sold){txt="Loppuunmyyty";hide(saving);}
  else if(days===1){txt="Huomenna";const fl=document.querySelector("#food a");if(fl)fl.textContent="Burger-ateria 19,90 € – ennakkomyynti päättyy tänään klo 24";}
  else{const ws=x=>{const q=new Date(x);q.setDate(q.getDate()-((q.getDay()+6)%7));return q};
    const w=Math.round((ws(new Date(y,m-1,d))-ws(today))/(7*864e5));if(w===0)txt="Tällä viikolla";else if(w===1)txt="Ensi viikolla";}
  live.hidden=!txt;lab.textContent=txt;pulse.hidden=!on;pulse.classList.toggle("fast",on&&n>=doors);
  if(on&&!D.sold){mlab.innerHTML='<i class="pulse"></i>';mlab.append(txt.replace("Aikaa ostaa ennakkolippu: ","Ennakko "));}
}
state();setInterval(state,1000);
"""

TRACK_JS = """
document.addEventListener("click",function(ev){var a=ev.target.closest("a[href]");if(!a)return;var h=a.href,n=null;
if(/tiketti\\.fi\\/.*(ruokailu|burger)/.test(h))n="Ruokailuklikki";else if(/lahjakortti/.test(h))n="Lahjakorttiklikki";
else if(/tiketti\\.fi|lippu\\.fi/.test(h))n="Lippuklikki";else if(h.indexOf("mailto:")===0)n="Sahkopostiklikki";else if(h.indexOf("tel:")===0)n="Puhelinklikki";
if(!n)return;var m=h.match(/utm_campaign=([^&]+)/),p={paikka:m?m[1]:"muu",keikka:a.getAttribute("data-keikka")||""};
try{if(window.umami)umami.track(n,p);else if(window.plausible)plausible(n,{props:p});}catch(e){}});
"""


def render(e: dict, events: list, site_url: str, analytics: str, json_ld_one: dict) -> str:
    url = f"{site_url}keikat/{e['slug']}/"
    venue = e.get("venue") or "House of Olaf"
    when = fi_date(e["date"], long=True)
    sold = e.get("status") == "soldout"
    st = STATUS.get(e.get("status"))
    price = (e.get("price") or "").replace("alk. ", "alk. ")
    title = f"{e['artist']} – {venue}, Savonlinna {fi_date(e['date'])}"
    vendor = "Lippu.fi" if "lippu.fi" in e["url"] else "Tiketti"
    meta_desc = f"{e['artist']}, {venue}, Savonlinna {fi_date(e['date'])}. Liput {('Lippu.fi:stä' if vendor == 'Lippu.fi' else 'Tiketistä')}."
    d = e.get("description") or ""
    if d:  # ensimmäinen kokonainen lause, jos se mahtuu järkevästi jakoon
        first = re.match(r"(.{40,170}?[.!?])(\s|$)", d)
        if first:
            meta_desc = first.group(1)
    img = e.get("image") or ""
    kk = a(e["artist"])

    tt = lambda t: (t or "").replace(":", ".")
    when_bits = [when]
    if e.get("doors"):
        acts = " · ".join(f"{n} {tt(h)}" for n, h in (e.get("acts") or []))
        when_bits.append(f"Ovet {tt(e['doors'])}" + (f" · {acts}" if acts else (f" · SHOWTIME {tt(e['showtime'])}" if e.get("showtime") else "")))
    elif e.get("showtime"):
        when_bits.append(f"klo {tt(e['showtime'])}")
    if e.get("age"):
        when_bits.append(e["age"])
    if venue != "House of Olaf":
        when_bits.append(venue)
    price_line = ""
    if price:
        price_line = f"Liput {price}" + (f", ovelta {e['door_price']}, jos lippuja on jäljellä" if e.get("door_price") and not sold else "")
    adv = re.search(r"\d+(?:,\d+)?", price or "")
    door = re.search(r"\d+(?:,\d+)?", e.get("door_price") or "")
    save = (float(door.group(0).replace(",", ".")) - float(adv.group(0).replace(",", "."))) if adv and door else 0
    save_txt = (f"{save:.2f}".replace(".", ",").replace(",00", "") + " €") if save > 0 else ""
    facts_html = f'<p class="when">{a(" · ".join(when_bits))}</p>' + (f'<p class="price">{a(price_line)}</p>' if price_line else "")

    desc = e.get("description_long") or e.get("description") or ""
    paras = [p.strip() for p in re.split(r"(?<=[.!?])\s{1,}(?=[A-ZÄÖÅ0-9])", desc) if p.strip()]
    chunks, cur = [], ""
    def quote_open(t):  # lainaus kesken -> ei vaihdeta kappaletta keskellä lainausta
        return t.count('"') % 2 or (t.count("”") + t.count("“")) % 2 or t.count("«") > t.count("»")
    for p in paras:  # kootaan 2–3 lauseen kappaleiksi
        cur = (cur + " " + p).strip()
        if len(cur) > 260 and not quote_open(cur):
            chunks.append(cur)
            cur = ""
    if cur:
        chunks.append(cur)
    desc_html = "".join(f"<p>{a(c)}</p>" for c in chunks)

    others = [x for x in events if x is not e and x.get("status") != "soldout"][:4]
    nxt = next((x for x in events if x["date"] > e["date"] and x.get("status") != "soldout"
                and x.get("venue", "House of Olaf") == "House of Olaf"), None)
    more_html = "".join(
        f'<a href="/keikat/{a(x["slug"])}/"><img src="{a(x.get("image") or "")}" alt="{a(x["artist"])}" loading="lazy">'
        f'<div><small>{a(fi_date(x["date"]))}</small><strong>{a(x["artist"])}</strong></div></a>'
        for x in others)

    buy_label = "Loppuunmyyty" if sold else ("Osta liput Lippu.fi:stä" if "lippu.fi" in e["url"] else "Osta liput Tiketistä")
    buy_attr = ' aria-disabled="true"' if sold else ""
    food = (f'<a href="{a(tix(FOOD_URL, "keikkasivu-ruoka"))}" target="_blank" rel="noopener" data-keikka="{kk}">'
            f'Varaa burger-ateria 19,90 € ennakkoon</a>') if e.get("food") else ""
    ld = json.dumps(json_ld_one, ensure_ascii=False).replace("<", "\\u003c")
    sub = f'<p class="sub">{a(e["subtitle"])}</p>' if e.get("subtitle") else ""
    status = f'<span class="status{" soldout" if sold else ""}">{a(st)}</span>' if st else ""
    if venue == "Olavinlinna":
        info_html = ('Olavinlinna, Savonlinna. Kaikki konsertit ovat ikärajattomia. Liput ja lisätiedot Lippu.fi:stä. '
                     f'<a href="https://maps.google.com/?q={quote("Olavinlinna, Savonlinna")}" target="_blank" rel="noopener">Avaa kartalla →</a>')
    else:
        info_html = ('Liput Tiketti.fi:stä ja R-kioskeilta, ovelta ennen keikkaa, jos lippuja on jäljellä. '
                     'House of Olaf, Asemantie 19, Savonlinna. Pihassa on parkkitilaa ja talo on esteetön. '
                     'Isommat ryhmät: <a href="mailto:ryhmat@houseofolaf.com">ryhmat@houseofolaf.com</a>. '
                     f'<a href="https://maps.google.com/?q={quote("House of Olaf, Asemantie 19, 57100 Savonlinna")}" target="_blank" rel="noopener">Avaa kartalla →</a>')

    return f"""<!DOCTYPE html>
<html lang="fi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{a(title)}</title>
<meta name="description" content="{a(meta_desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="fi_FI">
<meta property="og:site_name" content="House of Olaf">
<meta property="og:title" content="{a(title)}">
<meta property="og:description" content="{a(meta_desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{a(img)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="/static/fonts/anton-latin-1Ptgg87LROyAm3Kz-C8.woff2" as="font" type="font/woff2" crossorigin><link rel="preload" href="/static/fonts/archivo-latin-k3kPo8UDI-1M0wlSV9XAw6lQkqWY8Q82sLydOxI.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/static/fonts/fonts.css">
<script type="application/ld+json">{ld}</script>
{analytics}
<style>{CSS}</style>
</head>
<body>
<header><div class="wrap nav">
  <a href="/" aria-label="House of Olaf etusivu"><img src="{LOGO}" alt="House of Olaf"></a>
  <a class="back" href="/#keikat">← Kaikki keikat</a>
</div></header>
<main class="wrap" id="ev" data-date="{e["date"]}" data-doors="{e.get("doors") or ""}" data-show="{e.get("showtime") or ""}" data-artist="{kk}" data-door-price="{a(e.get("door_price") or "")}" data-sold="{"1" if sold else ""}" data-set="{e.get("set_min") or ""}" data-price="{a(price)}">
  <div class="hero">
    <div class="poster"><img src="{a(img)}" alt="{kk}" width="768" height="470"></div>
    <div>
      {'<img class="lao" src="/static/live-at-olavinlinna.png" alt="Live at Olavinlinna" width="1000" height="336">' if e.get("series") == "Live at Olavinlinna" else ""}
      <span class="live-tag" id="live" hidden><i class="pulse"></i><span></span></span>
      <h1>{kk}</h1>
      {sub}
      {f'<p class="notice">{a(e["notice"])}</p>' if e.get("notice") else ""}
      {status}
      <div class="facts">{facts_html}</div>
      <p class="over" id="nextgig" hidden>{f'Seuraava keikka: <a href="/keikat/{a(nxt["slug"])}/">{a(nxt["artist"])} {a(fi_date(nxt["date"]))} →</a>' if nxt else '<a href="/#keikat">Katso tulevat keikat →</a>'}</p>
      <p class="over" id="over" hidden>Keikka on päättynyt.{f' Seuraava keikka: <a href="/keikat/{a(nxt["slug"])}/">{a(nxt["artist"])} {a(fi_date(nxt["date"]))} →</a>' if nxt else ' <a href="/#keikat">Katso tulevat keikat →</a>'}</p>
      {f'<p class="saving big" id="saving" hidden>Ennakkolippu <b>{save_txt} halvemmalla</b> kuin ovelta</p>' if save_txt else ""}
      <p class="saving" id="doorline" hidden></p>
      <div class="cta" id="cta">
        {f'<span class="btn btn-primary" aria-disabled="true">Liput myynnissä pian</span>' if e.get("sale_open") is False else f'''<a class="btn btn-primary" href="{a(tix(e['url'], 'keikkasivu'))}" target="_blank" rel="noopener" data-keikka="{kk}"{buy_attr}>{buy_label} →</a>'''}
      </div>
      <div class="small-links">
        <span id="food">{food}</span>
        <a href="{ics_link(e, url)}" download="{a(e['slug'])}.ics">Lisää kalenteriin</a>
        <button type="button" id="share">Jaa keikka</button>
      </div>
    </div>
  </div>
  {f'<section class="desc">{desc_html}</section>' if desc_html else ""}
  <section class="info-line">
    <p>{info_html}</p>
  </section>
  {f'<section><h2>Muut tulevat keikat</h2><div class="more">{more_html}</div></section>' if more_html else ""}
</main>
<footer><div class="wrap">House of Olaf · Asemantie 19, 57100 Savonlinna · <a href="/">houseofolaf.com</a> · <a href="https://www.instagram.com/house_of_olaf/" target="_blank" rel="noopener">Instagram</a> · <a href="https://www.facebook.com/houseofolaf" target="_blank" rel="noopener">Facebook</a></div></footer>
<div class="mbar"{' hidden' if e.get("sale_open") is False else ''}><div><small id="mlab">{a(fi_date(e["date"]))}</small><strong>{kk}</strong></div>
  <a class="btn btn-primary" href="{a(tix(e['url'], 'keikkasivu-mbar'))}" target="_blank" rel="noopener" data-keikka="{kk}"{buy_attr}>{"Loppuunmyyty" if sold else ("Osta liput · " + price.replace("alk. ", "") if price else "Osta liput")}</a></div>
<script>
{{
{STATE_JS}
const b=document.getElementById("share");
b.addEventListener("click",async()=>{{const d={{title:document.title,url:"{url}"}};
  try{{if(navigator.share){{await navigator.share(d);return}}await navigator.clipboard.writeText(d.url);b.textContent="Linkki kopioitu ✓"}}catch(e){{}}}});
}}
{TRACK_JS}
</script>
</body>
</html>
"""

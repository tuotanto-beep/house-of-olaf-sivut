# Siirto Squarespacesta Netlifyyn – tilanne

**Sivu siirtyi osoitteeseen https://houseofolaf.com la 5.12.2026.**

## Nykyinen kokoonpano

| Osa | Missä | Huom. |
|---|---|---|
| Sivun koodi | GitHub `tuotanto-beep/house-of-olaf-sivut` | `template.html` + skriptit |
| Hostaus | Netlify (siirtymässä GitHub Pagesiin, ks. alla) | julkaisee kansion `site/` |
| Keikkapäivitys | GitHub Actions, n. klo 6, 12, 16 | tallentaa vain, jos keikat muuttuvat |
| Domainin rekisteröijä | Squarespace Domains (ent. Google Domains) | **älä lopeta domainia** |
| DNS | Squarespacen nimipalvelimet (vaihdettu 5.12.2026 vanhoilta NS1-palvelimilta) | Squarespace → Domains → DNS Settings |
| HTTPS | Netlify / Let's Encrypt | uusiutuu automaattisesti |
| Sähköposti | Google Workspace | SPF + DKIM + DMARC kunnossa |

Pääosoite on `https://houseofolaf.com` (ilman www:tä). `www` ja `http://` ohjautuvat siihen.

## DNS-tietueet (Squarespace)

| Tyyppi | Nimi | Arvo | Tarkoitus |
|---|---|---|---|
| A | @ | 75.2.60.5 | Netlify |
| CNAME | www | magnificent-custard-0549c3.netlify.app | Netlify |
| MX ×5 | @ | aspmx.l.google.com + alt1–4 | Google Workspace -posti |
| TXT | @ | `v=spf1 include:_spf.google.com include:squarespace-mail.com ~all` | SPF |
| TXT | google._domainkey | `v=DKIM1; k=rsa; p=…` (2048-bit, Workspacesta) | DKIM |
| TXT | _dmarc | `v=DMARC1; p=none` | DMARC |

**Älä koske MX-, SPF-, DKIM- tai DMARC-riveihin**, ellei sähköpostia vaihdeta.
Älä luo DKIM-avainta Workspacessa uudelleen ("Generate new record"), ellei samalla päivitä DNS-riviä.

## Vanhojen osoitteiden ohjaukset

`site/_redirects` (tuotetaan `scripts/build_site.py`:ssä): /tapahtumat, /yhteys, /info,
/ravintola, /tilavuokraus, /historia, /live-at-olavinlinna-2027, /house-of-olaf-pikkujoulut-2026
→ etusivun vastaaviin osioihin.


## KESKEN: siirto Netlifystä GitHub Pagesiin (DNS-vaihto 6.12.2026)

Syy: Netlifyn ilmaistaso pysäyttää sivun, kun 300 krediittiä/kk loppuu (15 per julkaisu).
GitHub Pages on ilmainen eikä julkaisuja rajoiteta. Valmista: `.github/workflows/pages.yml`,
404.html + ohjaussivut, CNAME; GitHub → Settings → Pages: Source = GitHub Actions, custom domain
houseofolaf.com (tehty 5.12.).

1. Squarespace → Domains → houseofolaf.com → DNS Settings → Custom records:
   - poista `A @ 75.2.60.5` ja `CNAME www magnificent-custard-0549c3.netlify.app`
   - lisää `A @ 185.199.108.153`, `A @ 185.199.109.153`, `A @ 185.199.110.153`, `A @ 185.199.111.153`
     ja `CNAME www tuotanto-beep.github.io`
   - ÄLÄ koske Google Workspace -lohkoon (MX), SPF:ään, DKIMiin (google._domainkey) tai DMARCiin.
2. Tarkista, että DNS osoittaa GitHubiin (esim. https://dns.google/resolve?name=houseofolaf.com&type=A).
3. GitHub → Settings → Pages: kun varmenne on valmis (15–60 min), ruksaa **Enforce HTTPS**.
4. Tarkista https://houseofolaf.com, www-ohjaus, /liput ja vanhat /tapahtumat/…-osoitteet.
5. Netlify: pysäytä julkaisut (Build settings → Stop builds) ja muuta `netlify.toml` → `ignore = "exit 0"`.
   Projektin voi poistaa Netlifystä noin viikon päästä.
6. Päivitä tämä tiedosto: hostaus = GitHub Pages.

## Jäljellä

- [ ] Squarespacen **verkkosivupaketti** lopetetaan, kun uusi sivu on ollut käytössä 1–2 viikkoa
      (n. 19.12.2026). **Vain verkkosivupaketti – domain ja DNS jäävät Squarespace Domainsiin.**
      Kuvat on jo kopioitu repoon (`site/img/`), joten paketin lopetus ei vaikuta sivuun.
- [ ] (Vapaaehtoinen) Google Search Console: lisää sivusto ja `https://houseofolaf.com/sitemap.xml`.
- [ ] (Myöhemmin) DMARC tiukemmaksi (`p=quarantine`), kun posti on toiminut kuukauden ongelmitta.
- [ ] (Ideat) kävijätilastot (esim. Plausible), uutiskirje, omat sivut jokaiselle keikalle.

# Siirto Squarespacesta Netlifyyn – tilanne

**Sivu siirtyi osoitteeseen https://houseofolaf.com la 5.12.2026.**

## Nykyinen kokoonpano

| Osa | Missä | Huom. |
|---|---|---|
| Sivun koodi | GitHub `tuotanto-beep/house-of-olaf-sivut` | `template.html` + skriptit |
| Hostaus | Netlify, projekti `magnificent-custard-0549c3` | julkaisee kansion `site/`, näkyvyys Public |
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

## Jäljellä

- [ ] Squarespacen **verkkosivupaketti** lopetetaan, kun uusi sivu on ollut käytössä 1–2 viikkoa
      (n. 19.12.2026). **Vain verkkosivupaketti – domain ja DNS jäävät Squarespace Domainsiin.**
      Kuvat on jo kopioitu repoon (`site/img/`), joten paketin lopetus ei vaikuta sivuun.
- [ ] (Vapaaehtoinen) Google Search Console: lisää sivusto ja `https://houseofolaf.com/sitemap.xml`.
- [ ] (Myöhemmin) DMARC tiukemmaksi (`p=quarantine`), kun posti on toiminut kuukauden ongelmitta.
- [ ] (Ideat) kävijätilastot (esim. Plausible), uutiskirje, omat sivut jokaiselle keikalle.

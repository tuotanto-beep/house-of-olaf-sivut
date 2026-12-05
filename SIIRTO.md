# Siirto Squarespacesta omaan hostaukseen

## Lähtötilanne
- Sivusto: Squarespacen verkkosivupaketti.
- Domain houseofolaf.com: ostettu Google Domainsin kautta. Google myi Domains-liiketoimintansa
  Squarespacelle vuonna 2023, joten domain on todennäköisesti nyt Squarespace Domainsissa.
  **Verkkosivupaketti ja domain ovat eri tilauksia.** Verkkosivupaketin voi lopettaa ja pitää domainin.
- Sähköpostit (tuotanto@, tekniikka@, ryhmat@ ...) kulkevat domainin kautta. Ne on suojattava koko siirron ajan.

## Suositus: GitHub + Netlify, domain ja DNS pysyvät Squarespacessa
- Netlify ottaa juuridomainin (houseofolaf.com) käyttöön pelkällä A-tietueella, joten
  nimipalvelimia ei tarvitse siirtää. Squarespace Domains -tilillä muutetaan vain kaksi tietuetta.
- Toimii yksityisen GitHub-repon kanssa, julkaisee automaattisesti jokaisen muutoksen,
  HTTPS-varmenne tulee automaattisesti. Ilmaistaso riittää tämän kokoiselle sivulle.
- Keikkojen haku: GitHub Action ajaa `scripts/update_events.py` kolmesti päivässä ja
  tallentaa muutokset repoon, jolloin Netlify julkaisee ne.
- Vaihtoehto: Cloudflare Pages. Se vaatii, että koko DNS siirretään Cloudflareen. Siitä on hyötyä vasta, jos
  DNS halutaan muutenkin pois Squarespacesta.

## Vaiheet

### 1. Kartoitus (ennen mitään muutoksia)
- [ ] Kirjaudu Squarespaceen → Domains → houseofolaf.com → **DNS**. Ota kuvakaappaus
      kaikista tietueista ennen muutoksia. Tärkeimmät: **MX** (sähköposti), **TXT** (SPF, DKIM,
      Googlen ja muiden palvelujen vahvistukset), mahdolliset muut alidomainit.
- [ ] Tarkista, kuka palvelee sähköpostia (Google Workspace, Microsoft 365, Squarespace/Zoho?).
- [ ] Tarkista verkkosivupaketin ja domainin uusiutumispäivät.
- [ ] Ota Squarespacesta varmuuskopio: Settings → Import & Export → Export.

### 2. Uusi sivu valmiiksi (vanha pysyy pystyssä)
- [ ] Sisältö: päätetään, mitkä vanhat sivut tulevat mukaan omina sivuinaan
      (pikkujoulut, tilavuokrauksen kuvagalleria, historia).
- [ ] **Kuvat repoon.** Squarespacen kuvapalvelin lakkaa toimimasta, kun paketti lopetetaan.
      `scripts/build_artifact.py` lataa jo kuvat paikallisiksi, ja sama tehdään tuotantoversioon.
- [ ] Uudelleenohjaukset vanhoista osoitteista, ettei Google-näkyvyys ja jaetut linkit katkea
      (`_redirects`-tiedosto):
      `/tapahtumat → /#keikat`, `/live-at-olavinlinna-2027 → /#olavinlinna`, `/ravintola → /#ravintola`,
      `/tilavuokraus → /#tila`, `/info → /#info`, `/yhteys → /#yhteys`, `/historia → /#tarina`,
      `/house-of-olaf-pikkujoulut-2026 → (oma sivu tai /#tila)`.
- [ ] Uutiskirje: Squarespacen uutiskirjelomaketta ei ole kytketty mihinkään (lomakkeella lukee
      "määritä tallennustiedot"). Päätetään palvelu (esim. Mailchimp tai MailerLite) tai jätetään pois.
- [ ] Netlify: yhdistä repo, julkaisukansio `/`, testataan osoitteessa `*.netlify.app`.

### 3. Domainin vaihto (noin 15 min, tehdään arkipäivänä)
- [ ] Vuorokautta ennen: laske Squarespacen DNS:ssä web-tietueiden TTL pienimpään mahdolliseen.
- [ ] Netlifyssä: Domain management → lisää `houseofolaf.com` ja `www.houseofolaf.com`.
- [ ] Squarespace DNS:ssä:
  - poista Squarespacen sivuston A-tietueet (198.185.159.144/145, 198.49.23.144/145)
    ja `www` → `ext-cust.squarespace.com`
  - lisää `A  @  75.2.60.5` ja `CNAME  www  <sivu>.netlify.app`
  - **ÄLÄ koske MX- tai TXT-tietueisiin.**
- [ ] Netlify hakee HTTPS-varmenteen itse. Tarkista https://houseofolaf.com ja www-versio.
- [ ] Lähetä testisähköposti tuotanto@houseofolaf.com-osoitteeseen ja vastaa siitä.

### 4. Jälkityöt
- [ ] Google Search Console: lisää sivusto ja sivukartta (sitemap.xml).
- [ ] Päivitä linkit: Tiketin paikkasivu, Instagram/Facebook-bio, Google Business -profiili.
- [ ] Pidä Squarespacen verkkosivupaketti voimassa 1–2 viikkoa varalla ja lopeta se sitten.
      **Lopeta vain verkkosivupaketti, ei domainia.**

## Riskit
| Riski | Torjunta |
|---|---|
| Sähköposti katkeaa | MX/TXT-tietueisiin ei kosketa; kuvakaappaus ennen muutoksia |
| Kuvat katoavat paketin loputtua | Kaikki kuvat repossa ennen lopettamista |
| Google-sijoitukset putoavat | Uudelleenohjaukset vanhoista osoitteista |
| Domain vanhenee vahingossa | Uusiutumispäivä ja automaattinen uusinta tarkistettu |
| Katko vaihdon aikana | Tavallisesti minuutteja; vanha sivu palautettavissa DNS-tietueet palauttamalla |

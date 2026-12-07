# Urheilumarkkinoiden skanneri

Etsii tulevista urheilutapahtumista Polymarketista ja Kalshista alihinnoiteltuja kohteita ja muita
hinta-anomalioita. Hintoja verrataan ammattilaisvedonlyöjien (Pinnacle, Betfair Exchange) kertoimiin.

**Työkalu vain lukee julkista dataa.** Se ei tee kauppoja, ei kirjaudu tileille eikä käsittele lompakoita.
Tulokset ovat tietoa, eivät sijoitussuosituksia.

## Asennus

```bash
cd sports_scanner
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # lisää ODDS_API_KEY
```

The Odds API -avaimen saa osoitteesta https://the-odds-api.com. Ilmainen taso antaa 500 krediittiä kuukaudessa.
Ilman avainta työkalu toimii, mutta silloin se etsii vain arbitraaseja (B) ja sisäisiä ristiriitoja (C).

## Käyttö

```bash
python scan.py --sport nhl,nba,epl --hours 48 --min-edge 0.03   # skannaus
python track.py                                                  # sulkeutumishinnat ja lopputulokset
python report.py                                                 # onko edgeä vai kohinaa?
python -m pytest                                                 # testit
```

`scan.py` tulostaa terminaaliin selkokielisen yhteenvedon ja taulukon. Se tallentaa kansioon `reports/`
CSV-, HTML- ja JSON-raportin ja kirjaa jokaisen löydöksen SQLiteen (`data/scanner.db`).

Valinnat: `--stake 100` (panoskoko syvyystarkistukseen), `--devig power|multiplicative|shin`,
`--no-ref` (ei Odds API -kutsuja), `--json-stdout` (työpöytäsovellusta varten).
Lajit: `nhl, nba, nfl, mlb, epl, ucl, lal, bun, sea, fl1`.

### Työpöytäsovellus

Claude-artifaktina julkaistun "Urheilumarkkinoiden tutka" -sovelluksen voi asentaa Claude-työpöytäsovelluksesta
(artifaktin valikko → *Install as app*). Asetuksissa kerrotaan tämän kansion polku. Tämän jälkeen
**Etsi nyt** -nappi ajaa `scan.py`:n koneellasi ja näyttää tulokset selkokielellä.

### Seuranta (cron)

```
*/15 * * * * cd /polku/sports_scanner && .venv/bin/python track.py
```

`track.py` tallentaa sulkeutumishinnan niille löydöksille, joiden ottelu alkaa 30 minuutin sisällä.
Tämä maksaa 1 krediitin per laji ja tehdään vain tarvittaessa. Lisäksi se hakee päättyneiden otteluiden
lopputulokset alustoilta, mikä ei maksa krediittejä.

## Säännöt (sovittu)

| Asetus | Arvo |
|---|---|
| Markkinat | voittaja (moneyline); Polymarketin spread/totals vain sisäisiin ristiriitoihin (C) |
| Reilu hinta | Pinnacle: marginaali poistettu power-menetelmällä; Betfair: back/lay-keskikohta; konsensus = keskiarvo |
| A-kynnys | 3 %-yksikköä maksujen jälkeen |
| Panos | 100 USD, hinta lasketaan orderbookin syvyydestä (ei midpointista) |
| Kelly | 1/4-Kelly, enintään 2 % kassasta (informatiivinen) |
| D | sharp-linja liikkunut ≥ 2 %-yks. 15 min sisällä, markkinahinta liikkunut ≤ 25 % siitä |
| Kiintiö | 1 krediitti / laji / skannaus, vastaukset välimuistissa 5 min |

## Anomaliat

| Tyyppi | Selkokielellä |
|---|---|
| **A** Alihinnoiteltu | Alusta myy vedon halvemmalla kuin ammattilaisten kertoimista laskettu todennäköisyys, maksut mukaan lukien. |
| **B** Varma voitto (2 alustaa) | Kaikki lopputulokset voi ostaa eri alustoilta yhteensä alle 1 $:lla per 1 $:n voitto. |
| **C** Hintaristiriita | Saman alustan omat hinnat eivät täsmää keskenään (summat tai sisäkkäiset markkinat). |
| **D** Hinta jäänyt jälkeen | Ammattilaisten arvio on liikkunut, mutta alustan hinta ei ole seurannut perässä. |
| **E** Laatuvaroitus | Ohut likviditeetti, leveä hintaero, pieni volyymi tai epävarma yhdistäminen. Ei suositus. |

## Rakenne

```
sources/    polymarket.py (Gamma + CLOB), kalshi.py, odds_api.py
matching/   normalize.py (nimet, rapidfuzz), matcher.py (aikaikkuna, varmuus, mappings.yaml)
pricing/    devig.py, fees.py, execution.py (syvyys, Kelly), fair.py (konsensus + järkevyystarkistukset)
anomalies/  detectors.py (A–E), explain.py (selkokieliset selitykset)
storage/    db.py (SQLite), analytics.py (CLV, osumatarkkuus, kalibrointi)
output/     render.py (terminaali, CSV, HTML, JSON)
engine.py   skannausputki · tracking.py · scan.py · track.py · report.py
docs/API_RESEARCH.md   rajapintojen tarkistetut endpointit, kentät ja maksukaavat
```

## Tunnetut rajoitukset

- **Kalshin maksukaava** (0,07 × C × P × (1−P), pyöristys ylös senttiin) on tarkistettu CFTC-asiakirjasta ja
  useasta lähteestä, mutta Kalshin virallista PDF:ää ei saatu ladattua. Tarkista se itse.
- **Pinnacle voi olla viiveellä.** The Odds API:n mukaan Pinnaclen kertoimet tulevat julkiselta sivustolta ja
  voivat olla viiveellä. Siksi D-löydökset merkitään aina "tarkista"-tasolle.
- **Kaukaisille otteluille ei ole referenssiä.** Pinnacle ja Betfair julkaisevat kertoimet usein vasta lähellä
  ottelua, ja tyhjät pörssimarkkinat hylätään järkevyystarkistuksessa.
- **CLV ja kalibrointi tarvitsevat aikaa.** Johtopäätös tehdään vasta, kun dataa on vähintään 50 löydöksestä.
  Ilmaisella Odds API -tasolla sulkeutumishinta on viimeisin skannaus ennen ottelua.
- **Ristiinarbitraasi edellyttää samoja sääntöjä.** Polymarketin ja Kalshin säännöt voivat erota esimerkiksi
  siirretyn ottelun kohdalla. Lue säännöt aina.

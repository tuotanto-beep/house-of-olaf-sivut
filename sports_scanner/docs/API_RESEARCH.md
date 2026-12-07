# API-tutkimus (vaihe 1)

Tarkistettu virallisesta dokumentaatiosta ja oikeilla kutsuilla 2026-12-07.
Kaikki alla oleva on luettu dokumentaatiosta tai havaittu oikeasta vastauksesta, ei muistista.

## 1. Polymarket

Lähteet: https://docs.polymarket.com/llms.txt, `api-spec/gamma-openapi.yaml`,
`api-spec/clob-openapi.yaml`, `trading/fees.md`, `api-reference/rate-limits.md`.

### Endpointit (julkisia, ei autentikointia)
| Tarkoitus | Endpoint |
|---|---|
| Lajit → series-id | `GET https://gamma-api.polymarket.com/sports` (`sport`, `series`, `tags`, `ordering`) |
| Ottelut | `GET https://gamma-api.polymarket.com/events/keyset?series_id=<id>&closed=false&start_time_min=<ISO>&start_time_max=<ISO>&limit=<n>` → `{"events":[...], "next_cursor"}` |
| Orderbook | `GET https://clob.polymarket.com/book?token_id=<id>`; batch `POST /books` (max 500) |
| Hintahistoria | `GET https://data-api.polymarket.com/v2/prices-history?token_id=..&start=..&end=..&bucket_seconds=..` |

Sarjojen id:t (`/sports`): nhl=10346, nba=10345, epl=10188, nfl=12185, mlb=3, ucl=10204, lal=10193, bun=10194, sea=10203, fl1=10195.

### Kentät (havaittu)
- Event: `title` ("Devils vs. Rangers"), `startTime` (ISO, UTC), `teams[]` (`name`, `abbreviation`, `ordering` home/away), `negRisk`, `gameId`, `slug`.
- Market: `sportsMarketType` (`moneyline` | `spreads` | `totals` | …), `line`, `question`,
  `outcomes`, `outcomePrices` ja `clobTokenIds` ovat **JSON-merkkijonoja** (pitää `json.loads`-purkaa),
  `bestBid`/`bestAsk` (ensimmäisen outcomen tokenille), `feesEnabled`, `feeSchedule{rate, exponent, takerOnly}`,
  `gameStartTime` (muoto `"2026-12-08 00:00:00+00"`, ei ISO), `liquidityNum`, `volumeNum`, `orderMinSize`, `description` (ratkaisusäännöt).
- NHL/NBA-moneyline = yksi binäärimarkkina (outcomes = kaksi joukkuetta).
- EPL-moneyline = kolme erillistä Yes/No-markkinaa (koti, tasapeli, vieras), `negRisk=true` → sopii anomaliaan C.
- Book: `bids` nousevassa ja `asks` **laskevassa** järjestyksessä → paras taso on listan **lopussa**. Tasot ovat `{"price": "0.58", "size": "88869.96"}`.

### Maksut (docs/trading/fees)
`fee = C × feeRate × p × (1 − p)`, vain taker. Sports `feeRate = 0.05`. Pyöristys 5 desimaaliin.
Markkinakohtainen arvo luetaan kentästä `feeSchedule.rate` (havaittu 0.05). Esim. p=0.58 → 0.0122 USD/osake.

### Rate limitit (Cloudflare, IP-kohtainen, throttlaus eikä hylkäys)
Gamma `/events` 500 / 10 s, `/markets` 300 / 10 s. CLOB `/book` 1500 / 10 s, `/books` 500 / 10 s. Data API `/v2/prices-history` 200 / 10 s.

### Sudenkuoppa
`/events` ja `/events/keyset`, kun `limit > 50`: vastaus annetaan vain gzip-pakattuna (`Accept-Encoding: gzip` pakollinen, muuten `gzip_required`).

## 2. Kalshi

Lähteet: https://docs.kalshi.com/llms.txt, `openapi.yaml`, `getting_started/orderbook_responses.md`,
`getting_started/rate_limits.md`, `getting_started/fee_rounding.md`.

### Endpointit (market data julkista, ei autentikointia)
Base: `https://api.elections.kalshi.com/trade-api/v2` (OpenAPI-spesifikaatio listaa myös `external-api.kalshi.com`).
| Tarkoitus | Endpoint |
|---|---|
| Urheilusarjat | `GET /series?category=Sports` → `ticker`, `title`, `fee_type`, `fee_multiplier` |
| Ottelut + markkinat | `GET /events?series_ticker=KXNHLGAME&status=open&with_nested_markets=true&with_milestones=true` |
| Orderbook | `GET /markets/{ticker}/orderbook`, batch `GET /markets/orderbooks?tickers=..` |
| Kynttilät (historia) | `GET /series/{s}/markets/{t}/candlesticks`, `GET /markets/candlesticks` |
| Ratkaistut | `GET /markets?event_ticker=..` → `result`, `status=settled` |

Sarjat: `KXNHLGAME`, `KXNBAGAME`, `KXEPLGAME`, `KXNFLGAME`; spread/total: `KXNHLSPREAD`, `KXNHLTOTAL`, `KXNBASPREAD`, `KXNBATOTAL`, `KXEPLSPREAD`, `KXEPLTOTAL`, `KXEPLBTTS`.

### Kentät (havaittu)
- Event: `event_ticker` (`KXNHLGAME-26DEC07NJNYR`), `title` ("New Jersey vs New York R"), `sub_title` ("NJ vs NYR (Dec 7)"), `mutually_exclusive`.
- Market: `ticker` (`…-NJ`), `yes_sub_title` ("New Jersey"), `yes_ask_dollars`, `yes_bid_dollars`, `no_ask_dollars`, `yes_ask_size_fp`, `volume_fp`, `open_interest_fp`, `rules_primary`, `status`, `result`.
- Markkinoissa **ei ole ottelun alkamisaikaa**. `occurrence_datetime` ja `expected_expiration_time` osoittavat ottelun arvioituun loppuun.
  Alkamisaika saadaan milestonesta: `milestones[].start_date` (täsmää Polymarketin `startTime`:n kanssa). Milestone liittyy eventtiin kentällä `primary_event_tickers`.
- EPL: yksi event, jossa kolme markkinaa (koti, vieras, "Tie").
- Joukkuenimet ovat kaupunkimuotoisia ("New York R", "Tampa Bay"), Polymarketissa lempinimiä ("Rangers"). Normalisointi tarvitsee alias-taulun.

### Orderbook
`{"orderbook_fp": {"yes_dollars": [[price, count], ...], "no_dollars": [...]}}`. Mukana on **vain bidit**, nousevassa järjestyksessä, paras viimeisenä.
YES-ask = 1 − paras NO-bid, ja YES-askin syvyys = NO-bidien koko.

### Maksut
Series-kentät: `fee_type` (`quadratic` / `quadratic_with_maker_fees` / …) ja `fee_multiplier` (havaittu 1 kaikissa päälajien otteluissa).
Kaava on Kalshin fee schedule -PDF:ssä (https://kalshi.com/docs/kalshi-fee-schedule.pdf), jota en saanut ladattua (429-esto).
Kaava varmistettiin CFTC:lle toimitetusta sääntöasiakirjasta ja useasta toisistaan riippumattomasta lähteestä:
`taker fee = round_up_to_cent(M × 0.07 × C × P × (1 − P))`, jossa M = `fee_multiplier`.
Maker-maksu (0.0175) ei koske meitä, koska ostamme askista. **Varmista PDF:stä itse.**

### Rate limitit
Token bucket. Useimmat pyynnöt maksavat 10 tokenia. Autentikoimattomilla julkisilla pyynnöillä on omat, dokumentoimattomat rajansa. Ylitys palauttaa 429 ilman `Retry-After`-otsaketta → eksponentiaalinen backoff.

## 3. The Odds API (referenssi)

Lähteet: https://the-odds-api.com/liveapi/guides/v4/, `sports-odds-data/bookmaker-apis.html`.

- Auth: `apiKey`-query **tai** `x-api-key`-otsake (käytämme otsaketta).
- `GET /v4/sports/{sport}/odds/?markets=h2h&bookmakers=pinnacle,betfair_ex_uk&oddsFormat=decimal&commenceTimeFrom=..&commenceTimeTo=..`
- `GET /v4/sports/{sport}/scores/?daysFrom=1..3` → lopputulokset.
- Lajiavaimet: `icehockey_nhl`, `basketball_nba`, `soccer_epl`, `americanfootball_nfl`, `soccer_uefa_champs_league`.
- Bookkerit: `pinnacle` (eu-alue; dokumentaatio: *"Odds are from public website which may incur a delay"*), `betfair_ex_uk|eu|au` (palauttaa myös `h2h_lay`), `matchbook`, `smarkets`.
- **Kiintiö:** kustannus = markkinoiden määrä × alueiden määrä (≤10 bookkeria = 1 alue). `/sports` on ilmainen. Tyhjä vastaus ei kuluta kiintiötä.
  Historiadata (`/v4/historical/...`, 10 krediittiä per markkina per alue) on vain maksullisissa tasoissa.
  Nykyinen avain: 500 krediittiä (ilmainen taso).
- Vastausotsakkeet: `x-requests-remaining`, `x-requests-used`, `x-requests-last`.

### Havainnot oikeasta datasta
- NHL: Pinnacle-kertoimet tulivat vain saman illan otteluille (13:sta 3:lle). Betfair Exchange EU:lla ei ollut NHL-kertoimia.
- `commence_time` (00:10Z) poikkeaa Polymarketin/Kalshin ajasta (00:00Z) → aikatoleranssi tarvitaan.
- EPL: Pinnaclen overround on noin 1,03 ja Betfairin back-kertoimien noin 1,005–1,017.

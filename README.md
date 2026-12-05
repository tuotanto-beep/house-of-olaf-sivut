# House of Olaf – kotisivut

Sivu julkaistaan Netlifyssä kansiosta `site/`. Keikat haetaan Tiketistä
automaattisesti kolmesti päivässä (GitHub Actions), ja Netlify julkaisee
muutoksen itsestään.

| Tiedosto | Mitä se tekee |
|---|---|
| `template.html` | Sivun ulkoasu ja toiminnallisuus. **Muokkaa tätä**, ei `site/index.html`:ää. |
| `scripts/update_events.py` | Hakee keikat Tiketin House of Olaf -sivulta → `data/events.json` ja `build/index.html` |
| `scripts/event_pages.py` | Keikkasivut `houseofolaf.com/keikat/<artisti>-<pvm>/` (oma otsikko, jakokuva, Google-tapahtumamerkintä, kalenterilinkki) |
| `data/site_config.json` | Tilastotyökalun asetus (Umami tai Plausible). Tyhjä = ei seurantaa. |
| `scripts/build_site.py` | Tekee julkaistavan sivun kansioon `site/` (kuvat, uudelleenohjaukset, sivukartta). `--artifact` tekee luonnoslinkin version. |
| `data/manual_events.json` | Korjaukset Live at Olavinlinna -konsertteihin päivämäärän mukaan (esim. tarkka Lippu.fi-linkki, alkamisaika, nimen kirjoitusasu). Konsertit itse haetaan automaattisesti. |
| `static/` | Kiinteät tiedostot, esim. Live at Olavinlinna -logo |
| `data/overrides.json` | Korjaukset Tiketin tietoihin tapahtuma-id:n mukaan (esim. showtime, artistin nimi) |
| `.github/workflows/update-events.yml` | Ajastettu keikkahaku (n. klo 6, 12 ja 16) |
| `scripts/check_links.py` + `.github/workflows/linkkivahti.yml` | Linkkivahti: tarkistaa joka aamu linkit, kuvat ja ohjaukset; rikkinäisestä tulee GitHubin sähköposti-ilmoitus |
| `netlify.toml` | Netlifyn asetukset: julkaisukansio `site/` |
| `SIIRTO.md` | Suunnitelma siirrosta Squarespacesta ja domainin vaihdosta |

## Miten keikat päivittyvät

1. Uusi keikka laitetaan myyntiin Tikettiin, kuten nytkin.
2. Seuraavalla ajokerralla se ilmestyy sivulle "Uutuus"-merkillä (14 päivää).
3. Myyntitilanne (vähän lippuja / viimeiset / loppuunmyyty), hinnat ja ajat päivittyvät
   samalla. Menneet keikat poistuvat itsestään.

Haun voi ajaa heti: GitHub → **Actions** → *Päivitä keikat Tiketistä* → **Run workflow**.

## Live at Olavinlinna

Konsertit haetaan automaattisesti järjestäjän sivulta liveatolavinlinna.fi (ohjautuu
fullsteam.fi:hin) samalla ajastetulla haulla: esiintyjä, päivä, esittely ja kuva. Saman päivän
esiintyjät yhdistetään yhdeksi konsertiksi. Lippu.fi estää automaattiset haut, joten
jos järjestäjän sivulla ei ole konserttikohtaista lippulinkkiä, linkki vie Lippu.fi:n
Live at Olavinlinna -sivulle. Tarkan linkin voi lisätä `data/manual_events.json`:iin.
Jos järjestäjän sivu ei vastaa, sivulla pysyvät edellisellä kerralla haetut konsertit.

Logo `static/live-at-olavinlinna.png` (vuosiluku 2027) vaihdetaan käsin, kun uusi logo julkaistaan.

## Keikkasivut

Jokainen tuleva keikka saa automaattisesti oman sivun. Keikkakortin otsikko ja "Lue lisää"
vievät sinne, Osta liput -nappi suoraan Tikettiin. Menneet keikat poistuvat ja niiden osoite
ohjautuu keikkalistaan.

## Tilastot

Seuranta on evästeetön (ei evästebanneria). Sivun katselujen lisäksi kirjataan tapahtumat
`Lippuklikki`, `Ruokailuklikki`, `Lahjakorttiklikki`, `Sahkopostiklikki` ja `Puhelinklikki`
tiedoilla `paikka` (missä kohtaa sivua) ja `keikka` (artisti). Käyttöönotto: täytä
`data/site_config.json` ja aja keikkahaku (tai odota seuraavaa ajastettua ajoa).

## Kausittaiset nostot (automaattiset)

- **Pikkujoulut**: myynti näkyy 20.8.–15.12., kauden keikat 1.11.–15.12.
  (`PJ`-arvot `template.html`:ssä)
- **Joululahjat**: lahjakorttiosio 15.11.–24.12.

## Paikallinen ajo

```
pip install pillow
python3 scripts/update_events.py
python3 scripts/build_site.py
```

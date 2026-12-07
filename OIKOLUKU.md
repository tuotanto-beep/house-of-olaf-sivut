# Oikolukuloki

Ajastettu oikolukija kirjaa tänne joka aamu tehdyt korjaukset (uusin ylimpänä).

- **7.12.2026**: Välilyönti lainausmerkin ja yhdysmerkin väliin (Room Full of Hendrix: "’60 Years Of Jimi Hendrix’ -juhlakiertuetta"), ja sääntö lisätty Tiketin tekstien siivoukseen. Etusivu, keikkasivu ja viikonpäivät tarkistettu, ei muuta korjattavaa. Actions: keikkahaut onnistuneet. Pages-julkaisu onnistui keikkahaun jälkeen, mutta oikoluvun pushin julkaisu kaatui taas ("Fetching artifact metadata failed"). Netlify julkaisi korjauksen, houseofolaf.com vastaa 200.
- **6.12.2026**: Ajatusviiva tavuviivan tilalle Tiketin teksteissä (Olga, Miljoonasade), ja siivous korjattu skriptiin pysyvästi; pilkku keikkasivujen lippuinfoon ("ennen keikkaa, jos lippuja…"). Actions: keikkahaku onnistui. Pages-julkaisu epäonnistui klo 01.15 ja 05.20 ("Fetching artifact metadata failed", GitHubin hetkellinen häiriö), joten Pe 11.12.2026 -päivämäärämuoto ei ollut vielä julkaistuna. Uudelleenajo kaatui kaksoisartefaktiin, mutta oikoluvun push julkaistiin onnistuneesti. houseofolaf.com vastaa 200.
- **5.12.2026** (käsin, Claude): Tiketin tekstien siivous korjattu skriptissä – englanninkieliset vakiotekstit (Cledos, Turmion Kätilöt), aikataulurivit ilman välilyöntejä (Room Full of Hendrix), myyntiinlähtölauseiden jäänteet (Huora & Lähiöbotox, Pariisin Kevät), tuplavälilyönnit (Pariisin Kevät, Noora Louhimo). Mariskan soittajaluettelo korjattu overrides.json:iin. Actions: onnistunut.

## Tarkistettavaa
- GitHub Pages -julkaisu (pages.yml) on kaatunut 6.–7.12. kolmesti virheeseen "Fetching artifact metadata failed / No artifacts named github-pages", usein pian edellisen julkaisun jälkeen. Muut ajot ovat onnistuneet. Ennen kuin DNS siirretään Pagesiin, kannattaa harkita päivitystä (esim. upload-pages-artifact@v4 / deploy-pages@v5, ajatus: Node 20 -varoitus) tai uudelleenyritystä työnkulkuun. Oikolukija ei muuta työnkulkua itse.
- Petri Nygård: siirtoilmoitus (data/overrides.json, kenttä notice) mainitsee palautuksen 15.12.2026 mennessä – poista "Palautus…"-lause 16.12.2026 alkaen.
- Petri Nygård 19.2.2027: Tiketin esittelyteksti puhuu lokakuusta/syksystä (keikka siirtyi). Päivitetty teksti kannattaa pyytää Tikettiin tai lisätä data/overrides.json:iin.
- Sara 20.2.2027: Tiketissä ei ole esittelytekstiä.

#!/usr/bin/env python3
"""Englanninkielinen etusivu (houseofolaf.com/en/) suomenkielisestä sivusta.

build_site.py kutsuu funktiota to_english() jokaisella julkaisulla, joten keikat,
keikkapäivän laskuri ja kausinostot toimivat englanniksi samalla tavalla kuin
suomeksi. Käännökset ovat alla pareina (suomi -> englanti). Jos template.html:n
tekstiä muutetaan, vastaava pari pitää päivittää: build tulostaa varoituksen
"EN: käännös puuttuu", kun suomenkielistä tekstiä ei enää löydy.

Keikkojen omat tekstit (alaotsikot, kuvaukset) tulevat Tiketistä suomeksi.
Keikkasivut (/keikat/...) ovat vain suomeksi, joten englanninkielisen sivun
keikkalinkit vievät suoraan Tikettiin (Tiketissä on englanninkielinen näkymä).
"""
import re

SITE_URL = "https://houseofolaf.com/"

# Keikkadatan käännös selaimessa (ikärajat, hinnat, ilmoitukset)
DATA_JS = (
    'DATA.events.forEach(e=>{'
    'e.age=String(e.age||"").replace(/Ikärajaton/g,"All ages").replace(/K-(\\d+)/g,"$1+");'
    'e.price=String(e.price||"").replace(/^alk\\.\\s*/i,"from ");'
    'e.price=e.price.replace(/ €/g,"\\u00a0€");e.door_price=e.door_price&&String(e.door_price).replace(/ €/g,"\\u00a0€");'
    'e.subtitle=String(e.subtitle||"").replace(/\\bklo\\s+/g,"");'
    'e.notice=e.notice_en||"";e.description=e.description_en||"";});'
)

PAIRS = [
    ('<a href="/keikkahistoria/">Keikkahistoria</a>', '<a href="/keikkahistoria/">Past gigs (in Finnish)</a>'),
    ('Keikkahistoria – kaikki keikat →', 'Past gigs →'),
    ('${ph==="live"?"Liput vielä ovelta":"Liput ovelta"} <b>', '${ph==="live"?"Tickets still at the door":"Tickets at the door"} <b>'),
    ('<span class="btn btn-primary" aria-disabled="true">Myynnissä pian</span>', '<span class="btn btn-primary" aria-disabled="true">On sale soon</span>'),
    # --- kahden keikan viikko, pysyvä H1, keikkasivulinkit ---
    ('const pageOf=e=>e.slug?"/keikat/"+e.slug+"/":tix(e.url,"nimi");', 'const pageOf=e=>tix(e.url,"nimi");'),
    ('"Tällä viikolla 2 keikkaa"', '"2 gigs this week"'),
    ('"Tällä viikolla · "+fmt(next.date)', '"This week · "+fmt(next.date)'),
    ('?"Tänä iltana":"Tänään";', '?"Tonight":"Today";'),
    ('"Ensi viikolla 2 keikkaa"', '"2 gigs next week"'),
    ('"Myös tällä viikolla"', '"Also this week"'),
    ('"Samalla viikolla"', '"Same week"'),
    ('rel="noopener">Liput</a>`;', 'rel="noopener">Tickets</a>`;'),
    ("House of Olaf – keikat Savonlinnan veturitalleilla</h1>", "House of Olaf – live music in Savonlinna’s old railway sheds</h1>"),
    # --- head ---
    ('<html lang="fi">', '<html lang="en">'),
    ("<title>House of Olaf – Keikat Savonlinnan veturitalleilla</title>",
     "<title>House of Olaf – Live music in Savonlinna, Finland</title>"),
    ('<meta property="og:locale" content="fi_FI">', '<meta property="og:locale" content="en_GB">'),
    ("House of Olaf – keikat ja liput, Savonlinna", "House of Olaf – gigs and tickets, Savonlinna, Finland"),
    ("Keikat Savonlinnan vuonna 1908 rakennetuissa veturitalleissa. ",
     "Live music in 1908 railway engine sheds in Savonlinna, Finland. "),
    ("Tulossa: ", "Coming up: "),
    ("Osta liput Tiketistä.", "Tickets at Tiketti."),
    # --- header ---
    ('aria-label="House of Olaf etusivu"', 'aria-label="House of Olaf home"'),
    ('<a class="lang" href="/en/" hreflang="en" lang="en" aria-label="In English">EN</a>',
     '<a class="lang" href="/" hreflang="fi" lang="fi" aria-label="Suomeksi">FI</a>'),
    ('<li><a href="#keikat">Keikat</a></li>', '<li><a href="#keikat">Gigs</a></li>'),
    ('<li><a href="#ravintola">Ravintola</a></li>', '<li><a href="#ravintola">Food</a></li>'),
    ('<li><a href="#tila">Tilavuokraus</a></li>', '<li><a href="#tila">Venue hire</a></li>'),
    ('Yhteystiedot</a>', 'Contact</a>'),
    ('<h2>Yhteystiedot</h2>', '<h2>Contact</h2>'),
    ('<a href="#pikkujoulut">Pikkujoulut</a>', '<a href="#pikkujoulut">Christmas parties</a>'),
    ('>Lahjakortit</a>', '>Gift cards</a>'),
    ('href="#keikat">Liput</a>', 'href="#keikat">Tickets</a>'),
    # --- hero ---
    ("Seuraava keikka", "Next gig"),
    ("Osta liput Tiketistä", "Buy tickets"),
    ("Kaikki keikat", "All gigs"),
    ('aria-label="Tulossa"', 'aria-label="Coming up"'),
    ("<h3>Tulossa</h3>", "<h3>Coming up</h3>"),
    # --- pikkujoulut ---
    ("<h2>Pikkujoulut keikalla</h2>", "<h2>Christmas party at a gig</h2>"),
    ("Tuo porukka pikkujouluihin House of Olafiin: keikka ja burger-ateria samana iltana. Pienet porukat ostavat lippu + ruokailu -paketin suoraan Tiketistä, isommille ryhmille teemme tarjouksen.",
     "Bring your group to House of Olaf for a Finnish Christmas party (pikkujoulut): a gig and a burger meal on the same night. Small groups can buy a ticket + meal package from Tiketti; for larger groups we make an offer."),
    ("Pyydä ryhmätarjous", "Request a group quote"),
    ("Oma tilaisuus koko saliin", "Book the whole hall"),
    ("Ryhmämyynti: ryhmat@houseofolaf.com tai Tiketin ryhmämyynti 010 843 1611 (arkisin 10–18).",
     "Group sales: ryhmat@houseofolaf.com or Tiketti group sales +358 10 843 1611 (weekdays 10–18)."),
    ("Pikkujoulukausi 1.11.–15.12.", "Christmas party season 1 Nov – 15 Dec"),
    ("<h3>Pikkujoulukauden keikat</h3>", "<h3>Gigs in the Christmas party season</h3>"),
    ("ruokailu 19,90 € erikseen", "meal €19.90 extra"),
    ('" · liput "+', '" · tickets "+'),
    ("Kauden keikat julkaistaan pian. Ryhmätarjousta voi kysyä jo nyt.",
     "This season’s gigs will be announced soon. You can already ask for a group quote."),
    # --- lahjakortti ---
    ("Anna lahjaksi keikkailta", "Give a night of live music"),
    ("<b>Voimassa 12 kuukautta</b>, voi käyttää myös osissa", "<b>Valid for 12 months</b> and can be used in parts"),
    ("tai valitse keikka lahjaksi ↓", "or pick a gig as a gift ↓"),
    ('aria-label="Osta House of Olafin lahjakortti Tiketistä"', 'aria-label="Buy a House of Olaf gift card from Tiketti"'),
    ("<span>Lahjakortti</span>", "<span>Gift card</span>"),
    ("Keikkailta<br>House of Olafissa", "A night of live music<br>at House of Olaf"),
    ("<title>Lahjakortti keikoille jouluksi | House of Olaf – Keikat Savonlinnassa</title>",
     "<title>Gig gift cards for Christmas | House of Olaf – Live music in Savonlinna</title>"),
    ('aria-label="Lahjakortti"', 'aria-label="Gift card"'),
    ("Lahjakortti käy kaikkiin House of Olafin keikkoihin, joita Tiketti myy – saaja valitsee itse keikan.",
     "The gift card is valid for every House of Olaf gig sold by Tiketti – they choose the gig."),
    ("Ostat Tiketistä · maksu verkkopankilla, kortilla tai MobilePaylla", "Sold by Tiketti · pay by online bank, card or MobilePay"),
    ("<b>Sähköpostiin PDF:nä</b> – ehtii vielä jouluaattona", "<b>Delivered by email as a PDF</b> – still in time on Christmas Eve"),
    ("<b>Myös postitse lahjakuoressa</b> tai noudettuna R-kioskilta", "<b>Also by post in a gift envelope</b> or picked up at an R-kioski"),
    ("<h3>Tai lippu tiettyyn keikkaan</h3>", "<h3>Or a ticket to a specific gig</h3>"),
    ("<h3>Joululahjaksi: Live at Olavinlinna</h3>", "<h3>A Christmas gift: Live at Olavinlinna</h3>"),
    ("Liput Lippu.fi:stä – House of Olafin lahjakortti ei käy Olavinlinnan konsertteihin.", "Tickets from Lippu.fi – the House of Olaf gift card is not valid for the Olavinlinna concerts."),
    ('`Näytä kaikki ${list.length} keikkaa`', '`Show all ${list.length} gigs`'),
    ('`Jouluaattoon ${dx} päivää`:dx===1?"Huomenna on jouluaatto":"Tänään on jouluaatto"', '`${dx} days to Christmas Eve`:dx===1?"Christmas Eve is tomorrow":"It’s Christmas Eve"'),
    ('eve?"Lahja vielä tänään":"Lahja, joka ehtii vielä"', 'eve?"A gift for today":"A gift that still arrives in time"'),
    ('"Osta lahjakortti sähköpostiin"', '"Buy a gift card by email"'),
    ('nb.textContent="Lahjakortti"', 'nb.textContent="Gift card"'),
    ('eve?"Joululahja · ehtii vielä tänään":"Joululahja · ehtii vielä aattona"', 'eve?"Christmas gift · still in time today":"Christmas gift · in time for Christmas Eve"'),
    ('"Lahjakortti keikkoihin"', '"Gig gift card"'),
    ('`<i class="pulse"></i>Tänä iltana <b>', '`<i class="pulse"></i>Tonight <b>'),
    ('" – loppuunmyyty":` · ovet auki · liput ovelta', '" – sold out":` · doors open · tickets at the door'),
    ("Osta lahjaksi →", "Buy as a gift →"),
    ('aria-label="Valikko"', 'aria-label="Menu"'),
    ("Osta lahjakortti", "Buy a gift card"),
    # --- keikat ---
    ("<h2>Tulevat keikat</h2>", "<h2>Upcoming gigs</h2>"),
    ('aria-label="Suodata keikkoja"', 'aria-label="Filter gigs"'),
    ('[["all","Kaikki"]', '[["all","All"]'),
    ('[["pj","Pikkujoulut"]]', '[["pj","Christmas parties"]]'),
    ('[["new","Uutuudet"]]', '[["new","New"]]'),
    ("Tällä valinnalla ei löytynyt keikkoja. Uusista keikoista kerromme ",
     "No gigs match this filter. New gigs are announced on "),
    (">Instagramissa</a>.", ">Instagram</a>."),
    ("Keikkatiedot päivittyvät Tiketistä.", "Gig info is updated automatically from Tiketti."),
    # --- olavinlinna ---
    ('<p class="lead">Elokuussa konsertit siirtyvät Olavinlinnaan. Kaikki konsertit ovat ikärajattomia, ja liput myy ',
     '<p class="lead">Every August the concerts move to Olavinlinna, the 15th-century castle in Savonlinna. All concerts are all ages, and tickets are sold by '),
    ("Live at Olavinlinna -konserttien vastuullinen järjestäjä on Fullsteam Agency Oy. House of Olaf toimii paikallisena tuotantokumppanina Savonlinnassa.",
     "The Live at Olavinlinna concerts are organised by Fullsteam Agency Oy. House of Olaf is the local production partner in Savonlinna."),
    ('" · klo "+tt(e.showtime):e.doors?" · ovet "+tt(e.doors)', '" · "+tt(e.showtime):e.doors?" · doors "+tt(e.doors)'),
    ('rel="noopener">Liput</a></div>', 'rel="noopener">Tickets</a></div>'),
    ("Vuoden 2027 ohjelma julkistetaan pian.", "The 2027 programme will be announced soon."),
    # --- tarina ---
    ('alt="Höyryveturit Savonlinnan veturitallien edustalla"', 'alt="Steam locomotives outside the Savonlinna engine sheds"'),
    ('alt="Höyryveturi ja veturitallien vesitorni"', 'alt="Steam locomotive and the water tower of the engine sheds"'),
    ('alt="Veturitallien alkuperäiset piirustukset"', 'alt="Original drawings of the engine sheds"'),
    ("<h2>Veturitalleista keikkapaikaksi</h2>", "<h2>From engine sheds to music venue</h2>"),
    ("Savonlinnan veturitallit rakennettiin vuonna 1908, kun Savonlinnan–Elisenvaaran rata valmistui. Vuodesta 2022 talleissa on järjestetty keikkoja.",
     "The Savonlinna railway engine sheds were built in 1908, when the Savonlinna–Elisenvaara railway line was completed. Since 2022 they have been a live music venue."),
    ("<b>1908</b>Veturitallit valmistuvat radan myötä", "<b>1908</b>The engine sheds are completed with the railway"),
    ("<b>1954</b>Talleja laajennetaan", "<b>1954</b>The sheds are extended"),
    ("<b>2014</b>VR luopuu talleista, tiloissa toimivat koneliike ja autopesula",
     "<b>2014</b>The railways give up the sheds; a machinery shop and a car wash move in"),
    ("<b>2022</b>Keväällä ovet aukeavat House of Olafina", "<b>2022</b>In spring the doors open as House of Olaf"),
    # --- ravintola, tilavuokraus ---
    ('alt="Olaf Burger ja ranskalaiset"', 'alt="Olaf Burger and fries"'),
    ("<h3>Burger ennen keikkaa</h3>", "<h3>Burger before the show</h3>"),
    ("Olaf Burger ja ranskalaiset useimpina keikkailtoina 19,90 €, liha tai vege, myös laktoositon ja gluteeniton. Paikkoja on rajoitetusti, joten varaa ateria ennakkoon. Keikkalistasta näet, millä keikoilla ruokailu on tarjolla.",
     "Olaf Burger and fries for €19.90 on most gig nights – meat or veggie, also lactose-free and gluten-free. Places are limited, so book your meal in advance. The gig list shows which nights have food."),
    ("Osta ruokailu", "Book a meal"),
    ('alt="House of Olafin sali juhlakatettuna"', 'alt="The House of Olaf hall set for a party"'),
    ("Vuokraa sali omaan tilaisuuteen", "Hire the hall for your event"),
    ("Pikkujoulut, häät, yritystilaisuudet ja muut juhlat. Lavalla 7 × 5 m, oma keittiö ja keikkakuntoinen äänentoisto. Istumapaikat katsomotuoleilla tai ravintolapöydissä, ja saliin voi ajaa sisään isojakin ajoneuvoja.",
     "Christmas parties, weddings, corporate events and other celebrations. A 7 × 5 m stage, our own kitchen and concert-grade sound. Seating in tiered chairs or at restaurant tables, and even large vehicles can drive into the hall."),
    ("Kysy tilaa", "Ask about the venue"),
    ('alt="House of Olafin terassi illalla"', 'alt="The House of Olaf terrace in the evening"'),
    ('alt="Yleisö keikalla House of Olafissa"', 'alt="Audience at a gig at House of Olaf"'),
    ("<h3>Seuraa meitä Instagramissa</h3>", "<h3>Follow us on Instagram</h3>"),
    # --- info ---
    ("House of Olaf on Savonlinnan vanhoissa veturitalleissa, Asemantie 19:ssä. Pihassa on runsaasti parkkitilaa, ja koko talo on esteetön. Sisälle mahtuu 410 ja kesäterassille sata lisää.",
     "House of Olaf is in the old railway engine sheds of Savonlinna at Asemantie 19, a short walk from the railway station. There is plenty of free parking and the whole building is accessible. The hall holds 410 people and the summer terrace another hundred."),
    ("Reittiohjeet karttaan →", "Directions →"),
    ("<summary>Liput ja ikärajat</summary>", "<summary>Tickets and age limits</summary>"),
    ('Liput ostat ennakkoon <a href="https://www.tiketti.fi/house-of-olaf-savonlinna-paikka/2864" target="_blank" rel="noopener">Tiketti.fi</a>:stä tai R-kioskeilta kautta maan. Ovelta myydään lippuja, jos niitä on jäljellä.',
     'Buy advance tickets from <a href="https://www.tiketti.fi/house-of-olaf-savonlinna-paikka/2864" target="_blank" rel="noopener">Tiketti.fi</a> (available in English) or at R-kioski shops across Finland. Tickets are sold at the door if any are left. Advance tickets are cheaper than door tickets, and advance sales end when the doors open.'),
    ("Ikäraja on merkitty jokaisen keikan tietoihin. Osa keikoista on ikärajattomia niin, että sali on jaettu ikärajattomaan ja K-18-alueeseen.",
     "The age limit is shown for each gig. At some gigs the hall is split into an all-ages area and an 18+ area."),
    ("<summary>Ruokailu keikkailtoina</summary>", "<summary>Food on gig nights</summary>"),
    ("Useimpina keikkailtoina ennen keikkaa tarjolla on Olaf Burger ja ranskalaiset 19,90 €. Tarkista ruokailu keikan tiedoista. Vaihtoehdot: liha, vege, laktoositon ja gluteeniton.",
     "On most gig nights we serve Olaf Burger and fries for €19.90 before the show – check the gig details. Options: meat, veggie, lactose-free and gluten-free."),
    ('Paikkoja on rajoitetusti, joten osta ateria ennakkoon <a href="https://www.tiketti.fi/house-of-olaf-ruokailut?utm_source=houseofolaf&utm_medium=referral&utm_campaign=info" target="_blank" rel="noopener">Tiketistä</a>. Sen voi ostaa myös erikseen, vaikka keikkaliput olisi jo ostettu.',
     'Places are limited, so buy your meal in advance from <a href="https://www.tiketti.fi/house-of-olaf-ruokailut?utm_source=houseofolaf&utm_medium=referral&utm_campaign=info" target="_blank" rel="noopener">Tiketti</a>. You can buy it separately even if you already have a ticket. Meal pre-orders close at midnight the night before the gig.'),
    ("<summary>Esteettömyys</summary>", "<summary>Accessibility</summary>"),
    ("Talo on esteetön, ja pyörätuolilla on helppo tulla. Keikkojen ajaksi pyörätuolissa oleville asiakkaille ja heidän avustajilleen varataan tilaa lavan eteen. Sisätiloissa on esteetön ja sukupuolineutraali WC.",
     "The building is step-free and easy to reach by wheelchair. During gigs, space in front of the stage is reserved for wheelchair users and their assistants. There is an accessible, gender-neutral toilet indoors."),
    ("Henkilökohtaiset avustajat pääsevät pääsääntöisesti maksutta sisään, samoin näkövammaisten ja muuten liikuntarajoitteisten avustajat. Tapahtumakohtaiset poikkeukset ovat mahdollisia, joten ota yhteyttä ennen keikkaa: ",
     "Personal assistants usually get in free of charge, as do assistants of visually impaired and other mobility-impaired visitors. Exceptions are possible for some events, so please contact us before the gig: "),
    ("<summary>Pikkujoulut keikalla</summary>", "<summary>Christmas parties</summary>"),
    ('Pienet porukat ostavat lippu + ruokailu -paketin suoraan Tiketistä. Isommat ryhmät: <a href="mailto:ryhmat@houseofolaf.com">ryhmat@houseofolaf.com</a> tai Tiketin ryhmämyynti <a href="tel:+358108431611">010 843 1611</a> (arkisin 10–18).',
     'Small groups can buy a ticket + meal package from Tiketti. Larger groups: <a href="mailto:ryhmat@houseofolaf.com">ryhmat@houseofolaf.com</a> or Tiketti group sales <a href="tel:+358108431611">+358 10 843 1611</a> (weekdays 10–18).'),
    ('Omat pikkujoulut tai yritystilaisuus koko saliin: <a href="#yhteys">ota yhteyttä tuottajaan</a>.',
     'Your own party or corporate event in the whole hall: <a href="#yhteys">contact our producer</a>.'),
    ("<summary>Narikka</summary>", "<summary>Cloakroom</summary>"),
    ("House of Olafissa on maksullinen narikka.", "House of Olaf has a cloakroom (fee charged)."),
    ("<summary>Turvallisuus ja häirintä</summary>", "<summary>Safety and harassment</summary>"),
    ("House of Olafissa on nollatoleranssi kaikenlaiselle syrjinnälle, niin henkilökunnan kuin asiakkaidenkin keskuudessa. Jos kohtaat huonoa käytöstä, ota heti yhteyttä henkilökuntaan. Häirinnästä voit ilmoittaa myös osoitteeseen ",
     "House of Olaf has zero tolerance for any kind of discrimination, among staff and visitors alike. If you experience bad behaviour, tell our staff straight away. You can also report harassment to "),
    ("<summary>Löytötavarat</summary>", "<summary>Lost property</summary>"),
    ('Kysy kadonneita tavaroita sähköpostitse <a href="mailto:tuotanto@houseofolaf.com">tuotanto@houseofolaf.com</a>, puhelimitse <a href="tel:+358413124874">041 312 4874</a> tai paikan päällä aukioloaikoina. Löytötavarat toimitetaan tapahtumien jälkeen löytötavaratoimistoon.',
     'Ask about lost items by email at <a href="mailto:tuotanto@houseofolaf.com">tuotanto@houseofolaf.com</a>, by phone on <a href="tel:+358413124874">+358 41 312 4874</a> or on site during opening hours. Lost property is handed over to the lost property office after events.'),
    # --- yhteystiedot ---
    ("Tilavaraukset ja tapahtumat", "Venue hire and events"),
    ("Tuottaja. Tarjouspyynnöt yksityistilaisuuksista, buukkaukset ja sopimukset, aikataulut ja tilavaraukset.",
     "Producer. Quotes for private events, bookings and contracts, schedules and venue hire."),
    ('subject=Tarjouspyynt%C3%B6%20House%20of%20Olaf"', 'subject=Enquiry%20House%20of%20Olaf"'),
    (">050 563 8764</a>", ">+358 50 563 8764</a>"),
    ("Artisteille ja tekniikka", "Artists and technical"),
    ("Teknikko. Kysymykset talon tekniikasta.", "Technician. Questions about the venue’s technical setup."),
    (">044 352 2164</a>", ">+358 44 352 2164</a>"),
    ("Ryhmät ja liput", "Groups and tickets"),
    ("<h3>Ryhmämyynti</h3>", "<h3>Group sales</h3>"),
    ("Isommat ryhmät sekä lippu + ruokailu -paketit Tiketin asiakaspalvelun kautta.",
     "Larger groups and ticket + meal packages via Tiketti customer service."),
    (">010 843 1611</a>", ">+358 10 843 1611</a>"),
    ("Tiketin puhelinpalvelu arkisin klo 10–18", "Tiketti phone service on weekdays 10–18"),
    # --- footer ---
    ('<a href="/evasteet/">Evästeet ja tietosuoja</a> · <a href="#" data-cookie-settings>Evästeasetukset</a>', '<a href="/evasteet/">Cookies and privacy (in Finnish)</a> · <a href="#" data-cookie-settings>Cookie settings</a>'),
    ("<h4>Osoite</h4>", "<h4>Address</h4>"),
    ("Avaa kartalla →", "Open map →"),
    ("<h4>Liput</h4>", "<h4>Tickets</h4>"),
    ("R-kioskit kautta maan", "R-kioski shops across Finland"),
    ("<h4>Seuraa</h4>", "<h4>Follow</h4>"),
    ("Yhteistyökumppanit ja tukijat", "Partners and supporters"),
    # --- JS: päivät, kuukaudet, ajat ---
    ('const DAYS=["su","ma","ti","ke","to","pe","la"];', 'const DAYS=["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];'),
    ('const DAYS_LONG=["Sunnuntai","Maanantai","Tiistai","Keskiviikko","Torstai","Perjantai","Lauantai"];',
     'const DAYS_LONG=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"];'),
    ('const MONTHS=["tammi","helmi","maalis","huhti","touko","kesä","heinä","elo","syys","loka","marras","joulu"];',
     'const MONTHS=["January","February","March","April","May","June","July","August","September","October","November","December"];'),
    ('return MONTHS[mo-1][0].toUpperCase()+MONTHS[mo-1].slice(1)+"kuu"+', 'return MONTHS[mo-1]+'),
    ('const tt=t=>String(t||"").replace(":",".");', 'const tt=t=>String(t||"");'),
    ('(h||m?m+"min ":"")+s+"sek"', '(h||m?m+"min ":"")+s+"s"'),
    ("/^alk\\.\\s*/i", "/^(alk\\.|from)\\s*/i"),
    # --- JS: myyntitilanne ---
    ('"Vähän lippuja"', '"Few tickets left"'),
    ('"Viimeiset liput"', '"Last tickets"'),
    ("Loppuunmyyty", "Sold out"),
    (">Tänään · ", ">Tonight · "),
    # --- JS: keikkapäivä ---
    ('"Tänä iltana"', '"Tonight"'),
    ("Ovet ovat auki", "Doors open"),
    ('"Keikka käynnissä"', '"On stage now"'),
    ('"Huomenna · ":"Seuraava · "', '"Tomorrow · ":"Next · "'),
    ("Huomenna", "Tomorrow"),
    ('"huomenna"', '"tomorrow"'),
    ("`${daysTo(next)} päivän päästä`", "`in ${daysTo(next)} days`"),
    ('"Ovet "+tt(', '"Doors "+tt('),
    ("`Aikaa ostaa ennakkolippu: ${hms(d-n)}`", "`Advance tickets on sale for ${hms(d-n)}`"),
    ("Ovet auki · SHOWTIME ${mmss(startOf(next)-n)} päästä", "Doors open · SHOWTIME in ${mmss(startOf(next)-n)}"),
    ("`SHOWTIME ${mmss(startOf(next)-n)} päästä`", "`SHOWTIME in ${mmss(startOf(next)-n)}`"),
    ("`${next.artist} on lavalla nyt`", "`${next.artist} on stage now`"),
    ("` klo ${tt(next.doors)}`", "` at ${tt(next.doors)}`"),
    ('<span class="save-big">Keikka on loppuunmyyty</span>', '<span class="save-big">This gig is sold out</span>'),
    ("jos lippuja on jäljellä · ennakkomyynti päättyi ovien auetessa", "if any are left · advance sales ended when the doors opened"),
    ("Ennakkolippu <b>${fmtEur(save)} halvemmalla</b> kuin ovelta", "Advance ticket <b>${fmtEur(save)} cheaper</b> than at the door"),
    ("Ovelta ${esc(next.door_price)} · ennakkoon ${esc(next.price)}", "At the door ${esc(next.door_price)} · advance ${esc(next.price)}"),
    ("Ennakkomyynti päättyy, kun ovet aukeavat${doorsTxt}", "Advance sales end when the doors open${doorsTxt}"),
    ("`Ennakkoon ${esc(next.price)}", "`Advance ${esc(next.price)}"),
    ("` · ovelta ${esc(next.door_price)}, jos lippuja on jäljellä`", "` · at the door ${esc(next.door_price)} if any are left`"),
    ('if(isToday&&next.slug){alt.href="/keikat/"+next.slug+"/";alt.textContent="Keikan tiedot";}else', ""),
    ('"Burger-ateria 19,90 € – ennakkomyynti päättyy tänään klo 24":"Burger-ateria 19,90 € ennakkoon"',
     '"Burger meal €19.90 – pre-order by midnight tonight":"Burger meal €19.90 – pre-order"'),
    ("Tänä iltana ${esc(so.artist)} – loppuunmyyty", "Tonight ${esc(so.artist)} – sold out"),
    ("`Ennakko ${hms(d-n)}`", "`Advance sales ${hms(d-n)}`"),
    ("`Osta liput · ${pnum}`", "`Tickets · ${pnum}`"),
    # --- JS: keikkakortit ---
    ('"Käynnissä"', '"On now"'),
    ('"Tänään"', '"Tonight"'),
    ("Tällä viikolla", "This week"),
    ("Ensi viikolla", "Next week"),
    (">Uutuus</span>", ">New</span>"),
    ('href="${e.slug?"/keikat/"+esc(e.slug)+"/":esc(tix(e.url,"card"))}"${e.slug?"":\' target="_blank" rel="noopener"\'}',
     'href="${esc(tix(e.url,"card"))}" target="_blank" rel="noopener"'),
    ('"Ruokailu 19,90 € – tänään klo 24 asti":"Ruokailu 19,90 €"', '"Meal €19.90 – order by midnight":"Meal €19.90"'),
    ("<small>ovelta</small>", "<small>door</small>"),
    ("jos lippuja on jäljellä", "if any are left"),
    ("<small>alk. </small>", "<small>from </small>"),
    ("Ovelta ${esc(e.door_price)}, jos jäljellä", "At the door ${esc(e.door_price)} if any left"),
    ('"Liput ovelta"', '"Door sales only"'),
    ('"Osta liput tälle illalle"', '"Buy tickets for tonight"'),
    ('"Osta liput"', '"Buy tickets"'),
    ('const page=e.slug?"/keikat/"+esc(e.slug)+"/":esc(tix(e.url,"olav-kuva"));', 'const page=esc(tix(e.url,"olav-kuva"));'),
]


def to_english(page: str) -> tuple[str, list]:
    missing = []
    for fi, en in PAIRS:
        if fi not in page:
            missing.append(fi)
        page = page.replace(fi, en)
    # tiedot ja kanoninen osoite
    page = page.replace(f'<link rel="canonical" href="{SITE_URL}">', f'<link rel="canonical" href="{SITE_URL}en/">')
    page = page.replace(f'<meta property="og:url" content="{SITE_URL}">', f'<meta property="og:url" content="{SITE_URL}en/">')
    # Googlen tapahtumamerkinnät vain suomenkieliselle sivulle (ei tuplia)
    page = re.sub(r'(<script type="application/ld\+json">).*?(</script>)', r"\1[]\2", page, count=1, flags=re.S)
    # keikkadatan käännös heti datan jälkeen
    page = re.sub(r'(const DATA = .*?\|\| \{updated:"",events:\[\]\};)', lambda m: m.group(1) + "\n" + DATA_JS,
                  page, count=1, flags=re.S)
    if DATA_JS not in page:
        missing.append("DATA_JS")
    return page, missing


if __name__ == "__main__":
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    out, miss = to_english((root / "build" / "index.html").read_text("utf-8"))
    for m in miss:
        print("EN: käännös puuttuu:", m[:90])
    leftovers = sorted(set(re.findall(r"[^<>\"'`]*[äöÄÖ][^<>\"'`]*", re.sub(r"<script[^>]*>\s*\{?\s*const DATA.*?;\n", "", out, flags=re.S))))
    for l in leftovers[:80]:
        print("  ä/ö:", l.strip()[:100])
    sys.exit(1 if miss else 0)

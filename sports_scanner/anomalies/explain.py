"""Selkokieliset selitykset löydöksille. Ei slangia: jokainen luku kerrotaan euroina/dollareina ja prosentteina."""
from __future__ import annotations

from models import DRAW

FLAG_TEXT = {
    "ohut_likviditeetti": "Myyjiä on vähän: koko 100 $ ei mene läpi ilmoitettuun hintaan.",
    "leveä_spread": "Osto- ja myyntihinnan ero on suuri, mikä kertoo epävarmasta tai hiljaisesta markkinasta.",
    "pieni_volyymi": "Tällä markkinalla on käyty vähän kauppaa.",
    "säännöt_puuttuvat": "Ratkaisusääntöjä ei löytynyt. Lue ne alustalta ennen mitään päätöstä.",
    "epäselvät_säännöt": "Ratkaisusäännöissä on poikkeusehtoja (esim. siirretty ottelu). Lue ne.",
    "säännöt_voivat_erota": "Kahden alustan säännöt voivat erota (esim. jatkoaika tai siirretty ottelu). Tarkista molemmat.",
    "referenssi_vanha": "Vertailukerroin on yli 15 minuuttia vanha.",
    "lähteet_eri_mieltä": "Vertailulähteet (Pinnacle ja Betfair) ovat keskenään eri mieltä yli 3 %-yksikköä.",
    "yksi_referenssi": "Reilu hinta perustuu vain yhteen vertailulähteeseen.",
    "alkaa_pian": "Ottelu alkaa alle 15 minuutin päästä.",
    "yhdistäminen_päätelty": "Ottelu yhdistettiin toisen joukkueen ja alkamisajan perusteella.",
    "epävarma_yhdistäminen": "Ottelua ei voitu varmasti yhdistää muihin lähteisiin, joten sitä ei käytetty laskennassa.",
    "syvyys_rajoitti": "Kaikkia osia ei saatu ostettua täydellä summalla. Laskettu pienemmällä summalla.",
}

SERIOUS = {"ohut_likviditeetti", "leveä_spread", "referenssi_vanha", "lähteet_eri_mieltä",
           "yhdistäminen_päätelty", "epäselvät_säännöt", "säännöt_puuttuvat", "epävarma_yhdistäminen"}

PLATFORM = {"polymarket": "Polymarket", "kalshi": "Kalshi"}
IN = {"polymarket": "Polymarketissa", "kalshi": "Kalshissa"}
FROM = {"polymarket": "Polymarketista", "kalshi": "Kalshista"}
GEN = {"polymarket": "Polymarketin", "kalshi": "Kalshin"}


def outcome_text(outcome: str) -> str:
    return "Tasapeli" if outcome == DRAW else f"{outcome} voittaa"


def money(x: float) -> str:
    return f"{x:,.2f} $".replace(",", " ").replace(".", ",")


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f} %".replace(".", ",")


def explain_edge(outcome: str, platform: str, ask: float, eff: float, fair: float, stake: float) -> tuple[str, str]:
    profit = stake * (fair / eff - 1)
    head = f"{outcome_text(outcome)}: {PLATFORM[platform]} myy liian halvalla"
    text = (f"{IN[platform]} vedon \"{outcome_text(outcome)}\" saa hintaan {money(ask)} per osake "
            f"(maksujen kanssa {money(eff)}). Osake maksaa 1 $, jos lopputulos toteutuu. "
            f"Ammattilaisvedonlyöjien kertoimista laskettu todennäköisyys on {pct(fair)}, mutta hinta vastaa vain "
            f"{pct(eff)} todennäköisyyttä. Jos arvio pitää paikkansa, {money(stake)} panos tuottaa pitkällä aikavälillä "
            f"keskimäärin noin {money(profit)} voittoa. Yksittäinen veto voi silti hävitä.")
    return head, text


def explain_arb(kind: str, legs: list[dict], total: float, payout: float) -> tuple[str, str]:
    profit = payout - total
    parts = ", ".join(f"\"{outcome_text(l['outcome'])}\" {FROM[l['platform']]} {money(l['cost'])}" for l in legs)
    if kind == "B":
        head = "Varma voitto ostamalla kaikki lopputulokset eri alustoilta"
        text = (f"Kun ostat {parts}, maksat yhteensä {money(total)} ja saat ottelun lopputuloksesta riippumatta "
                f"takaisin {money(payout)}. Voittoa jää {money(profit)}. Ehto on, että molemmat alustat "
                f"ratkaisevat ottelun samoin, joten tarkista säännöt (jatkoaika, siirretty ottelu).")
    else:
        head = "Hinnat ristiriidassa saman alustan sisällä"
        text = (f"Kun ostat {parts}, maksat yhteensä {money(total)} ja saat vähintään {money(payout)} takaisin "
                f"lopputuloksesta riippumatta. Voittoa jää {money(profit)}. Alustan omat hinnat eivät ole johdonmukaisia.")
    return head, text


def explain_bid_sum(platform: str, total: float) -> tuple[str, str]:
    return ("Myyntihinnat yhteensä yli 1 $",
            f"{IN[platform]} kaikkien lopputulosten ostotarjoukset ovat yhteensä {money(total)}, vaikka vain "
            f"yksi lopputulos voi toteutua (arvo 1 $). Tästä hyötyy vain, jos omistat jo osakkeita. Tieto on informatiivinen.")


def explain_nested(desc: str, legs: list[dict], total: float, payout: float) -> tuple[str, str]:
    parts = " ja ".join(f"\"{l['outcome']}\" {money(l['cost'])}" for l in legs)
    head = "Sisäkkäiset markkinat ristiriidassa (Polymarket)"
    text = (f"{desc} Kun ostat Polymarketista {parts}, maksat yhteensä {money(total)} ja saat vähintään "
            f"{money(payout)} takaisin lopputuloksesta riippumatta. Voittoa jää {money(payout - total)}.")
    return head, text


def explain_stale(outcome: str, platform: str, fair_move: float, mid_move: float, minutes: int,
                  fair: float, eff: float | None) -> tuple[str, str]:
    head = f"{outcome_text(outcome)}: {PLATFORM[platform]} ei ole reagoinut uutiseen"
    eff_txt = f" Ostohinta maksuineen on nyt {money(eff)}." if eff is not None else ""
    text = (f"Ammattilaisvedonlyöjien arvio on noussut {pct(fair_move)}-yksikköä viimeisen {minutes} minuutin aikana "
            f"(nyt {pct(fair)}), mutta {GEN[platform]} hinta on liikkunut vain {pct(mid_move)}-yksikköä.{eff_txt} "
            f"Hinta voi olla jäänyt jälkeen. Vertailukerroinkin voi olla viiveellä, joten tarkista tilanne itse.")
    return head, text


def explain_quality(platform: str, flags: list[str]) -> tuple[str, str]:
    return (f"Laatuvaroitus ({PLATFORM.get(platform, platform)})",
            " ".join(FLAG_TEXT.get(f, f) for f in flags))

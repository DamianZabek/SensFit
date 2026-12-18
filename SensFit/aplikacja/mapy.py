"""Recommended training maps from the Steam workshop, matched to the advice in the report.

The list is maintained by hand. Every map has advice keys (raport.porady_z_kluczami and
rozdzielczosc.porady) that it fits. The "Training maps" tab shows next to each map which
findings from the report it practises.
"""
from jezyk import t

ADRES = "https://steamcommunity.com/sharedfiles/filedetails/?id={}"


def lista():
    """List of dicts: id, nazwa, opis, klucze (the advice the map fits)."""
    return [
        {"id": "3070244462", "nazwa": "Aim Botz",
         "opis": t("Boty stoją dookoła Ciebie, opcjonalnie ruchome i z nieskończoną amunicją. Dobra na pojedyncze, "
                   "spokojne flicki, duże obroty i ograniczanie mikrokorekt.",
                   "Bots stand all around you, optionally moving and with unlimited ammo. Good for single, calm "
                   "flicks, large turns and cutting down micro-corrections."),
         "klucze": {"mikrokorekty", "duze_za_daleko", "duze_za_krotko", "przestrzal", "niedociagniecie",
                    "male_za_daleko", "boczny", "drzenie"}},
        {"id": "3070715607", "nazwa": "Yprac Hub",
         "opis": t("Zbiór treningów: celowanie, prefire na mapach turniejowych, granaty i skróty. Pomaga utrzymać celownik "
                   "na wysokości głowy i ustawiać go tam, gdzie pojawi się przeciwnik.",
                   "A set of drills: aim, prefire on competitive maps, utility and shortcuts. Helps keep your crosshair "
                   "at head height and place it where the enemy will appear."),
         "klucze": {"pion", "rozmiar"}},
        {"id": "3100869952", "nazwa": "Recoil Master",
         "opis": t("Nauka wzorów odrzutu broni, także strzelanie w ruchu. Ćwicz pełny counter-strafe przed strzałem.",
                   "Learn weapon spray patterns, including shooting on the move. Practise a full counter-strafe "
                   "before you shoot."),
         "klucze": {"w_ruchu"}},
        {"id": "3198285208", "nazwa": "Aim_Headshot",
         "opis": t("Mapa do strzałów w głowę, także przeciwko botom. Uczy szybkiego pierwszego strzału bez poprawek.",
                   "A headshot map, also against bots. Trains a quick first shot without corrections."),
         "klucze": {"czas_korekty"}},
    ]


def adres(mapa):
    return ADRES.format(mapa["id"])


def dopasuj(klucze_porad):
    """Maps with the list of advice titles they fit: a list of (map, [titles]).

    klucze_porad is a list of (key, title) from the current report.
    """
    wynik = []
    for mapa in lista():
        tytuly = [tytul for klucz, tytul in klucze_porad if klucz in mapa["klucze"]]
        wynik.append((mapa, tytuly))
    return wynik


def czy_jest_mapa(klucz):
    return any(klucz in m["klucze"] for m in lista())

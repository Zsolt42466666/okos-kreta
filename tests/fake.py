"""Valósághű, kitalált Kréta válaszok. „Ma” = 2026-12-01 kedd."""

from __future__ import annotations

from copy import deepcopy

MA = "2026-12-01"


def _nap_utc(nap: str) -> str:
    """Magyar éjfél UTC-ben (télen): előző nap 23:00Z – így adja a Kréta."""
    from datetime import date, timedelta

    d = date.fromisoformat(nap) - timedelta(days=1)
    return f"{d.isoformat()}T23:00:00Z"


def ora(uid, nap, kezd_utc, veg_utc, nev, oraszam, *, allapot="Naplozott", helyettes=None, terem="12"):
    return {
        "Uid": uid,
        "Datum": _nap_utc(nap),
        "KezdetIdopont": f"{nap}T{kezd_utc}:00Z",
        "VegIdopont": f"{nap}T{veg_utc}:00Z",
        "Nev": nev,
        "Oraszam": oraszam,
        "TeremNeve": terem,
        "TanarNeve": "Kiss Anna",
        "HelyettesTanarNeve": helyettes,
        "Tema": "Törtek",
        "Tipus": {"Uid": "1", "Nev": "TanitasiOra", "Leiras": "Tanítási óra"},
        "Allapot": {"Uid": "1", "Nev": allapot, "Leiras": allapot},
        "Tantargy": {"Uid": "9", "Nev": nev},
    }


ORAREND = [
    ora("o1", "2026-12-01", "07:00", "07:45", "Matematika", 1),
    ora("o2", "2026-12-01", "07:55", "08:40", "Irodalom", 2),
    ora("o3", "2026-12-01", "08:50", "09:35", "Testnevelés", 3, allapot="Elmaradt"),
    ora("o4", "2026-12-01", "09:45", "10:30", "Történelem", 4),
    # holnap: második órával kezd, helyettesítés
    ora("o5", "2026-12-02", "07:55", "08:40", "Matematika", 2, helyettes="Nagy Béla"),
    ora("o6", "2026-12-02", "08:50", "09:35", "Fizika", 3),
    # nem tanóra – ki kell szűrni
    {**ora("o7", "2026-12-02", "11:00", "12:00", "Ebéd", 0), "Tipus": {"Nev": "UresOra"}},
]

SZAMONKERESEK = [
    {
        "Uid": "d1",
        "Datum": _nap_utc("2026-12-02"),
        "BejelentesDatuma": _nap_utc("2026-11-25"),
        "TantargyNeve": "Fizika",
        "RogzitoTanarNeve": "Kovács Péter",
        "OrarendiOraOraszama": 3,
        "Temaja": "Newton törvényei",
        "Modja": {"Nev": "irasbeli_ropdolgozat", "Leiras": "Írásbeli röpdolgozat"},
    }
]

HAZIK = [
    {
        "Uid": "h1",
        "TantargyNeve": "Matematika",
        "Szoveg": "<p>Tk. 45/3&nbsp;és 4</p><br/>Füzetbe!",
        "HataridoDatuma": _nap_utc("2026-12-03"),
        "RogzitesIdopontja": "2026-11-30T12:00:00Z",
        "RogzitoTanarNeve": "Kiss Anna",
        "IsMegoldva": False,
    },
    {
        "Uid": "h0",
        "TantargyNeve": "Irodalom",
        "Szoveg": "Vers",
        "HataridoDatuma": _nap_utc("2026-11-28"),
        "IsMegoldva": False,
    },
]


def jegy(uid, nap, tantargy, szam, suly=100, tipus="evkozi_jegy_ertekeles"):
    return {
        "Uid": uid,
        "RogzitesDatuma": _nap_utc(nap),
        "KeszitesDatuma": f"{nap}T10:00:00Z",
        "Tantargy": {"Uid": "1", "Nev": tantargy},
        "SzamErtek": szam,
        "SzovegesErtek": {5: "Jeles(5)", 4: "Jó(4)", 3: "Közepes(3)", 2: "Elégséges(2)", 1: "Elégtelen(1)"}.get(szam, "Szöveges"),
        "SulySzazalekErteke": suly,
        "Tipus": {"Nev": tipus, "Leiras": "Évközi jegy"},
        "Tema": "Témazáró" if suly == 200 else None,
        "ErtekeloTanarNeve": "Kiss Anna",
        "Mod": {"Nev": "irasbeli", "Leiras": "Írásbeli"},
    }


JEGYEK = [
    jegy("j1", "2026-11-10", "Matematika", 4),
    jegy("j2", "2026-11-20", "Matematika", 3, 200),
    jegy("j3", "2026-11-21", "Irodalom", 5),
    jegy("j4", "2026-11-22", "Irodalom", 0),  # szöveges, nem számít
    jegy("j5", "2026-11-23", "Irodalom", 4, tipus="felevi_jegy_ertekeles"),  # nem évközi
]

MULASZTASOK = [
    {
        "Uid": "m1",
        "Datum": _nap_utc("2026-11-27"),
        "Tantargy": {"Nev": "Kémia"},
        "Tipus": {"Nev": "hianyzas", "Leiras": "Hiányzás"},
        "IgazolasAllapota": "Igazolatlan",
        "KesesPercben": None,
        "Ora": {"Oraszam": 5},
    },
    {
        "Uid": "m2",
        "Datum": _nap_utc("2026-11-28"),
        "Tantargy": {"Nev": "Ének"},
        "Tipus": {"Nev": "keses", "Leiras": "Késés"},
        "IgazolasAllapota": "Igazolando",
        "KesesPercben": 7,
        "Ora": {"Oraszam": 1},
    },
]

FELJEGYZESEK = [
    {
        "Uid": "f1",
        "Cim": "Dicséret",
        "Tartalom": "Kiváló versmondás",
        "KeszitoTanarNeve": "Szabó Éva",
        "Datum": _nap_utc("2026-11-26"),
        "Tipus": {"Nev": "dicseret", "Leiras": "Dicséret"},
    }
]

TANEV = [
    {"Datum": _nap_utc("2026-12-21"), "Naptipus": {"Nev": "teli_szunet", "Leiras": "Téli szünet első napja"}},
    {"Datum": _nap_utc("2026-12-05"), "Naptipus": {"Nev": "tanitasi_nap", "Leiras": "Szombati tanítási nap"}},
]

UZENETEK = [
    {
        "azonosito": 111,
        "uzenetAzonosito": 999,
        "uzenetTargy": "Szülői értekezlet",
        "uzenetFeladoNev": "Osztályfőnök",
        "uzenetKuldesDatum": "2026-11-30T15:00:00Z",
        "isElolvasva": False,
    }
]

ADATLAP = {
    "Nev": "Teszt Bence",
    "AnyjaNeve": "TITKOS",
    "SzuletesiDatum": "2014-01-01T00:00:00Z",
    "Intezmeny": {"TeljesNev": "Teszt Általános Iskola"},
}
TOVABBI = {"Jogviszonyok": [{"Kezdete": "2020-09-01", "OsztalyNev": "6.b", "OsztalyfonokNev": "Szabó Éva"}]}


def osszes() -> dict:
    return deepcopy(
        {
            "tanulo_adatlap": ADATLAP,
            "tovabbi_adatok": TOVABBI,
            "orarend": ORAREND,
            "szamonkeresek": SZAMONKERESEK,
            "hazi_feladatok": HAZIK,
            "ertekelesek": JEGYEK,
            "mulasztasok": MULASZTASOK,
            "feljegyzesek": FELJEGYZESEK,
            "tanev_rendje": TANEV,
            "uzenetek": UZENETEK,
        }
    )

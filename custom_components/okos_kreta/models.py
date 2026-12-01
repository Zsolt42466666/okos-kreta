"""Okos Kréta – Kréta válaszok feldolgozása tiszta adatszerkezetekké."""

from __future__ import annotations

import html
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

BUDAPEST = ZoneInfo("Europe/Budapest")
_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<\s*(br|/p|/div|/li)\s*/?>", re.IGNORECASE)


# ---------------------------------------------------------------- segédek


def _nev(obj: Any) -> str | None:
    return obj.get("Nev") if isinstance(obj, dict) else None


def _leiras(obj: Any) -> str | None:
    return obj.get("Leiras") if isinstance(obj, dict) else None


def ido(value: str | None) -> datetime | None:
    """Kréta időpont → helyi, időzónás datetime."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=BUDAPEST)
    return dt_util.as_local(parsed)


def nap(value: str | None) -> date | None:
    """Kréta dátum (gyakran UTC éjfél előtti óra) → magyar naptári nap."""
    if not value:
        return None
    try:
        if "T" not in value:
            return date.fromisoformat(value[:10])
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.date()
    return parsed.astimezone(BUDAPEST).date()


def tiszta_szoveg(value: str | None) -> str | None:
    """HTML-ből sima szöveg (a házik szövege HTML-ként jön)."""
    if not value:
        return None
    szoveg = _BR_RE.sub("\n", value)
    szoveg = html.unescape(_TAG_RE.sub("", szoveg))
    szoveg = "\n".join(sor.strip() for sor in szoveg.splitlines())
    return re.sub(r"\n{3,}", "\n\n", szoveg).strip() or None


def _dict(obj: Any) -> dict[str, Any]:
    data = asdict(obj)
    for key, value in data.items():
        if isinstance(value, (date, datetime)):
            data[key] = value.isoformat()
    return data


# ---------------------------------------------------------------- modellek


@dataclass(slots=True)
class Dolgozat:
    uid: str
    datum: date
    tantargy: str
    tema: str | None
    mod: str | None
    tanar: str | None
    oraszam: int | None
    bejelentve: date | None

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class Ora:
    uid: str
    kezdet: datetime
    veg: datetime
    tantargy: str
    oraszam: int | None
    terem: str | None
    tanar: str | None
    helyettes: str | None
    tema: str | None
    elmaradt: bool
    dolgozat: Dolgozat | None = None

    @property
    def nap(self) -> date:
        return self.kezdet.date()

    @property
    def valtozas(self) -> bool:
        return self.elmaradt or bool(self.helyettes)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kezdet": self.kezdet.strftime("%H:%M"),
            "veg": self.veg.strftime("%H:%M"),
            "datum": self.nap.isoformat(),
            "oraszam": self.oraszam,
            "tantargy": self.tantargy,
            "terem": self.terem,
            "tanar": self.helyettes or self.tanar,
            "helyettesites": bool(self.helyettes),
            "elmaradt": self.elmaradt,
            "dolgozat": self.dolgozat is not None,
            "dolgozat_tema": self.dolgozat.tema if self.dolgozat else None,
        }


@dataclass(slots=True)
class Hazi:
    uid: str
    tantargy: str
    szoveg: str | None
    hatarido: date
    feladva: date | None
    tanar: str | None
    megoldva: bool

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class Jegy:
    uid: str
    datum: date
    tantargy: str
    ertek: str
    szam: int | None
    suly: int
    tipus: str | None
    tipus_leiras: str | None
    tema: str | None
    tanar: str | None
    mod: str | None

    @property
    def evkozi(self) -> bool:
        return self.tipus is None or "evkozi" in self.tipus.casefold()

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class Mulasztas:
    uid: str
    datum: date
    tantargy: str
    keses: bool
    igazolas: str | None
    keses_perc: int
    oraszam: int | None

    @property
    def igazolatlan(self) -> bool:
        return (self.igazolas or "").casefold() == "igazolatlan"

    @property
    def igazolando(self) -> bool:
        return (self.igazolas or "").casefold() == "igazolando"

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class Feljegyzes:
    uid: str
    datum: date
    cim: str
    tartalom: str | None
    tanar: str | None
    tipus: str | None

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class TanevElem:
    datum: date
    kod: str | None
    leiras: str | None

    @property
    def szunet(self) -> bool:
        return "szunet" in (self.kod or "").casefold()

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class Uzenet:
    uid: str
    targy: str
    kuldo: str | None
    datum: datetime | None
    olvasott: bool

    def as_dict(self) -> dict[str, Any]:
        return _dict(self)


@dataclass(slots=True)
class Profil:
    nev: str | None = None
    iskola: str | None = None
    osztaly: str | None = None
    osztalyfonok: str | None = None


@dataclass(slots=True)
class KretaAdatok:
    """Egy tanuló teljes feldolgozott adatcsomagja."""

    profil: Profil
    orak: list[Ora] = field(default_factory=list)
    dolgozatok: list[Dolgozat] = field(default_factory=list)
    hazik: list[Hazi] = field(default_factory=list)
    jegyek: list[Jegy] = field(default_factory=list)
    mulasztasok: list[Mulasztas] = field(default_factory=list)
    feljegyzesek: list[Feljegyzes] = field(default_factory=list)
    tanev: list[TanevElem] = field(default_factory=list)
    uzenetek: list[Uzenet] = field(default_factory=list)
    uzenetek_elerheto: bool = False
    frissitve: datetime | None = None

    # ---- napi lekérdezések (a valós „most”-hoz igazodnak, nem a letöltés idejéhez)

    def napi_orak(self, nap_: date, elmaradtakkal: bool = False) -> list[Ora]:
        return [o for o in self.orak if o.nap == nap_ and (elmaradtakkal or not o.elmaradt)]

    def napi_dolgozatok(self, nap_: date) -> list[Dolgozat]:
        return [d for d in self.dolgozatok if d.datum == nap_]

    def napi_valtozasok(self, nap_: date) -> list[Ora]:
        return [o for o in self.orak if o.nap == nap_ and o.valtozas]

    def kovetkezo_ora(self, most: datetime) -> Ora | None:
        for ora in self.orak:
            if ora.elmaradt:
                continue
            if ora.veg > most:
                return ora
        return None

    def kozelgo_dolgozatok(self, ma: date) -> list[Dolgozat]:
        return [d for d in self.dolgozatok if d.datum >= ma]

    def kozelgo_hazik(self, ma: date) -> list[Hazi]:
        return [h for h in self.hazik if h.hatarido >= ma and not h.megoldva]

    def kovetkezo_szunet(self, ma: date) -> TanevElem | None:
        return next((e for e in self.tanev if e.szunet and e.datum >= ma), None)

    def kovetkezo_tanev_esemeny(self, ma: date) -> TanevElem | None:
        return next((e for e in self.tanev if e.datum >= ma), None)


# ---------------------------------------------------------------- átlag


def _sulyozott(jegyek: list[Jegy]) -> float | None:
    osszeg = sum(j.szam * j.suly for j in jegyek if j.szam)
    suly = sum(j.suly for j in jegyek if j.szam)
    return round(osszeg / suly, 2) if suly else None


def atlagok(jegyek: list[Jegy]) -> tuple[float | None, dict[str, float]]:
    """Súlyozott átlag (évközi jegyekből): összesített = tantárgyi átlagok átlaga."""
    tantargyankent: dict[str, list[Jegy]] = defaultdict(list)
    for jegy in jegyek:
        if jegy.evkozi and jegy.szam:
            tantargyankent[jegy.tantargy].append(jegy)
    tantargyi = {t: a for t, js in sorted(tantargyankent.items()) if (a := _sulyozott(js)) is not None}
    osszes = round(sum(tantargyi.values()) / len(tantargyi), 2) if tantargyi else None
    return osszes, tantargyi


def kell_az_otoshoz(jegyek: list[Jegy], tantargy: str, cel: float = 4.5, suly: int = 100) -> int | None:
    """Hány darab (adott súlyú) ötös kell, hogy a tantárgyi átlag elérje a célt. 0 = már megvan."""
    js = [j for j in jegyek if j.tantargy == tantargy and j.evkozi and j.szam]
    osszeg = sum(j.szam * j.suly for j in js)
    sulyok = sum(j.suly for j in js)
    if sulyok and osszeg / sulyok >= cel:
        return 0
    if cel >= 5:
        return None
    # (osszeg + 5*suly*n) / (sulyok + suly*n) >= cel
    n = (cel * sulyok - osszeg) / (suly * (5 - cel))
    return max(0, int(n) + (0 if float(n).is_integer() else 1))


# ---------------------------------------------------------------- parserek


def dolgozatok(items: list[dict[str, Any]]) -> list[Dolgozat]:
    out = []
    for i in items:
        datum = nap(i.get("Datum"))
        if datum is None:
            continue
        out.append(
            Dolgozat(
                uid=str(i.get("Uid") or f"{datum}-{i.get('TantargyNeve')}-{i.get('OrarendiOraOraszama')}"),
                datum=datum,
                tantargy=i.get("TantargyNeve") or _nev(i.get("Tantargy")) or "Ismeretlen tantárgy",
                tema=i.get("Temaja"),
                mod=_leiras(i.get("Modja")),
                tanar=i.get("RogzitoTanarNeve"),
                oraszam=i.get("OrarendiOraOraszama"),
                bejelentve=nap(i.get("BejelentesDatuma")),
            )
        )
    out.sort(key=lambda d: (d.datum, d.oraszam or 0, d.tantargy))
    return out


def orak(items: list[dict[str, Any]], dolgozat_lista: list[Dolgozat]) -> list[Ora]:
    out: list[Ora] = []
    for i in items:
        tipus = (_nev(i.get("Tipus")) or "").casefold()
        if tipus not in ("tanitasiora", "orarendiora"):
            continue
        kezdet, veg = ido(i.get("KezdetIdopont")), ido(i.get("VegIdopont"))
        if kezdet is None or veg is None:
            continue
        allapot = (_nev(i.get("Allapot")) or "").casefold()
        tantargy = i.get("Nev") or _nev(i.get("Tantargy")) or "Óra"
        tema = i.get("Tema")
        if isinstance(tema, dict):
            tema = _leiras(tema) or _nev(tema)
        out.append(
            Ora(
                uid=str(i.get("Uid") or f"{kezdet.isoformat()}-{tantargy}"),
                kezdet=kezdet,
                veg=veg,
                tantargy=tantargy,
                oraszam=i.get("Oraszam") or None,
                terem=i.get("TeremNeve"),
                tanar=i.get("TanarNeve"),
                helyettes=i.get("HelyettesTanarNeve") or None,
                tema=tema,
                elmaradt="elmarad" in allapot,
            )
        )
    out.sort(key=lambda o: (o.kezdet, o.oraszam or 0))
    _dolgozatok_hozzarendelese(out, dolgozat_lista)
    return out


def _dolgozatok_hozzarendelese(ora_lista: list[Ora], dolgozat_lista: list[Dolgozat]) -> None:
    """Dolgozat → óra: elsőként óraszám+tantárgy, aztán csak tantárgy egyezés azon a napon."""
    szabad = list(dolgozat_lista)
    for szigoru in (True, False):
        for ora in ora_lista:
            if ora.dolgozat or ora.elmaradt:
                continue
            for d in szabad:
                if d.datum != ora.nap or d.tantargy.casefold() != ora.tantargy.casefold():
                    continue
                if szigoru and d.oraszam is not None and d.oraszam != ora.oraszam:
                    continue
                ora.dolgozat = d
                szabad.remove(d)
                break


def hazik(items: list[dict[str, Any]]) -> list[Hazi]:
    out = []
    for i in items:
        hatarido = nap(i.get("HataridoDatuma"))
        if hatarido is None:
            continue
        out.append(
            Hazi(
                uid=str(i.get("Uid") or f"{hatarido}-{i.get('TantargyNeve')}"),
                tantargy=i.get("TantargyNeve") or _nev(i.get("Tantargy")) or "Ismeretlen tantárgy",
                szoveg=tiszta_szoveg(i.get("Szoveg")),
                hatarido=hatarido,
                feladva=nap(i.get("RogzitesIdopontja") or i.get("KeszitesDatuma")),
                tanar=i.get("RogzitoTanarNeve"),
                megoldva=bool(i.get("IsMegoldva")),
            )
        )
    out.sort(key=lambda h: (h.hatarido, h.tantargy))
    return out


def jegyek(items: list[dict[str, Any]]) -> list[Jegy]:
    out = []
    for i in items:
        datum = nap(i.get("RogzitesDatuma") or i.get("KeszitesDatuma"))
        if datum is None:
            continue
        szam = i.get("SzamErtek")
        szam = szam if isinstance(szam, int) and 1 <= szam <= 5 else None
        suly = i.get("SulySzazalekErteke")
        out.append(
            Jegy(
                uid=str(i.get("Uid") or f"{datum}-{_nev(i.get('Tantargy'))}-{szam}"),
                datum=datum,
                tantargy=_nev(i.get("Tantargy")) or "Ismeretlen tantárgy",
                ertek=i.get("SzovegesErtek") or (str(szam) if szam else "?"),
                szam=szam,
                suly=suly if isinstance(suly, int) and suly > 0 else 100,
                tipus=_nev(i.get("Tipus")),
                tipus_leiras=_leiras(i.get("Tipus")),
                tema=i.get("Tema"),
                tanar=i.get("ErtekeloTanarNeve"),
                mod=_leiras(i.get("Mod")),
            )
        )
    out.sort(key=lambda j: (j.datum, j.tantargy))
    return out


def mulasztasok(items: list[dict[str, Any]]) -> list[Mulasztas]:
    out = []
    for i in items:
        datum = nap(i.get("Datum"))
        if datum is None:
            continue
        ora = i.get("Ora") if isinstance(i.get("Ora"), dict) else {}
        out.append(
            Mulasztas(
                uid=str(i.get("Uid") or f"{datum}-{ora.get('Oraszam')}"),
                datum=datum,
                tantargy=_nev(i.get("Tantargy")) or "Ismeretlen tantárgy",
                keses="kes" in (_nev(i.get("Tipus")) or "").casefold(),
                igazolas=i.get("IgazolasAllapota"),
                keses_perc=int(i.get("KesesPercben") or 0),
                oraszam=ora.get("Oraszam"),
            )
        )
    out.sort(key=lambda m: (m.datum, m.oraszam or 0))
    return out


def feljegyzesek(items: list[dict[str, Any]]) -> list[Feljegyzes]:
    out = []
    for i in items:
        datum = nap(i.get("Datum") or i.get("KeszitesDatuma"))
        if datum is None:
            continue
        out.append(
            Feljegyzes(
                uid=str(i.get("Uid") or f"{datum}-{i.get('Cim')}"),
                datum=datum,
                cim=i.get("Cim") or _leiras(i.get("Tipus")) or "Feljegyzés",
                tartalom=tiszta_szoveg(i.get("Tartalom")),
                tanar=i.get("KeszitoTanarNeve"),
                tipus=_leiras(i.get("Tipus")),
            )
        )
    out.sort(key=lambda f: f.datum)
    return out


def tanev(items: list[dict[str, Any]]) -> list[TanevElem]:
    out = []
    for i in items:
        datum = nap(i.get("Datum"))
        if datum is None:
            continue
        tipus = i.get("Naptipus") if isinstance(i.get("Naptipus"), dict) else {}
        out.append(TanevElem(datum=datum, kod=tipus.get("Nev"), leiras=tipus.get("Leiras")))
    out.sort(key=lambda e: e.datum)
    return out


def uzenetek(items: list[dict[str, Any]]) -> list[Uzenet]:
    out = []
    for i in items:
        uid = i.get("azonosito") or i.get("uzenetAzonosito")
        targy = i.get("uzenetTargy")
        if not uid or not targy:
            continue
        out.append(
            Uzenet(
                uid=str(uid),
                targy=targy,
                kuldo=i.get("uzenetFeladoNev"),
                datum=ido(i.get("uzenetKuldesDatum")),
                olvasott=bool(i.get("isElolvasva")),
            )
        )
    out.sort(key=lambda u: u.datum or datetime.min.replace(tzinfo=BUDAPEST), reverse=True)
    return out


def profil(adatlap: dict[str, Any], tovabbi: dict[str, Any] | None) -> Profil:
    """Csak a működéshez kellő, nem érzékeny adatokat tartjuk meg."""
    intezmeny = adatlap.get("Intezmeny") if isinstance(adatlap.get("Intezmeny"), dict) else {}
    p = Profil(
        nev=adatlap.get("Nev"),
        iskola=intezmeny.get("TeljesNev") or adatlap.get("IntezmenyNev"),
    )
    jogviszonyok = (tovabbi or {}).get("Jogviszonyok") or []
    if jogviszonyok:
        aktualis = max(jogviszonyok, key=lambda j: j.get("Kezdete") or "")
        p.osztaly = aktualis.get("OsztalyNev")
        p.osztalyfonok = aktualis.get("OsztalyfonokNev")
    return p

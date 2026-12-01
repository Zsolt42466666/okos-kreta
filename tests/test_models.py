"""Feldolgozás tesztjei."""

from __future__ import annotations

from datetime import date

from custom_components.okos_kreta import models

from . import fake


async def test_orarend_elmaradt_helyettes_dolgozat(hass, budapest):
    dolgozatok = models.dolgozatok(fake.SZAMONKERESEK)
    orak = models.orak(fake.ORAREND, dolgozatok)
    assert len(orak) == 6  # az „UresOra” kiesett
    elso = orak[0]
    assert elso.kezdet.strftime("%H:%M") == "08:00"  # 07:00Z → 08:00 Budapest
    assert elso.nap == date(2026, 12, 1)
    tesi = next(o for o in orak if o.tantargy == "Testnevelés")
    assert tesi.elmaradt and tesi.valtozas
    matek_holnap = next(o for o in orak if o.uid == "o5")
    assert matek_holnap.helyettes == "Nagy Béla" and not matek_holnap.elmaradt
    fizika = next(o for o in orak if o.uid == "o6")
    assert fizika.dolgozat is not None and fizika.dolgozat.tema == "Newton törvényei"


async def test_napi_lekerdezesek(hass, budapest):
    a = models.KretaAdatok(profil=models.Profil(), orak=models.orak(fake.ORAREND, []))
    ma, holnap = date(2026, 12, 1), date(2026, 12, 2)
    assert len(a.napi_orak(ma)) == 3  # elmaradt nélkül
    assert len(a.napi_orak(ma, elmaradtakkal=True)) == 4
    assert a.napi_orak(holnap)[0].kezdet.strftime("%H:%M") == "08:55"
    assert len(a.napi_valtozasok(holnap)) == 1


async def test_datum_ejfel_utc(hass, budapest):
    # 23:00Z előző nap = magyar éjfél → helyes nap
    assert models.nap("2026-11-30T23:00:00Z") == date(2026, 12, 1)
    assert models.nap("2026-12-01") == date(2026, 12, 1)
    assert models.nap(None) is None
    assert models.nap("szemét") is None


def test_html_tisztitas():
    assert models.tiszta_szoveg("<p>Tk. 45/3&nbsp;és 4</p><br/>Füzetbe!") == "Tk. 45/3\xa0és 4\n\nFüzetbe!"
    assert models.tiszta_szoveg("") is None


async def test_atlag_sulyozott(hass, budapest):
    jegyek = models.jegyek(fake.JEGYEK)
    osszes, tantargyi = models.atlagok(jegyek)
    # Matek: (4*100 + 3*200) / 300 = 3.33 ; Irodalom: csak az évközi 5-ös → 5.0
    assert tantargyi == {"Irodalom": 5.0, "Matematika": 3.33}
    assert osszes == 4.17
    szoveges = next(j for j in jegyek if j.uid == "j4")
    assert szoveges.szam is None and szoveges.ertek == "Szöveges"


async def test_kell_az_otoshoz(hass, budapest):
    jegyek = models.jegyek(fake.JEGYEK)
    # Matek 3.33 → (1000 + 500n)/(300 + 100n) >= 4.5 → n >= 7
    assert models.kell_az_otoshoz(jegyek, "Matematika") == 7
    assert models.kell_az_otoshoz(jegyek, "Irodalom") == 0


async def test_profil_nem_tart_meg_erzekeny_adatot(hass):
    p = models.profil(fake.ADATLAP, fake.TOVABBI)
    assert p.nev == "Teszt Bence" and p.osztaly == "6.b" and p.iskola == "Teszt Általános Iskola"
    assert "TITKOS" not in repr(p)


async def test_mulasztas_uzenet_feljegyzes(hass, budapest):
    m = models.mulasztasok(fake.MULASZTASOK)
    assert m[0].igazolatlan and not m[0].keses
    assert m[1].keses and m[1].keses_perc == 7 and m[1].igazolando
    u = models.uzenetek(fake.UZENETEK)
    assert u[0].targy == "Szülői értekezlet" and u[0].uid == "111"
    f = models.feljegyzesek(fake.FELJEGYZESEK)
    assert f[0].cim == "Dicséret"


async def test_tanev_szunet(hass, budapest):
    t = models.tanev(fake.TANEV)
    a = models.KretaAdatok(profil=models.Profil(), tanev=t)
    assert t[0].datum == date(2026, 12, 5)  # rendezve
    assert a.kovetkezo_szunet(date(2026, 12, 1)).datum == date(2026, 12, 21)

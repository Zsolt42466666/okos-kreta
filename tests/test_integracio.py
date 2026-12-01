"""Integráció tesztjei: entitások, események, éjszakai szünet, actionök."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events, async_fire_time_changed

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.okos_kreta.api import KretaAuthError, KretaConnectionError
from custom_components.okos_kreta.const import DOMAIN, EVENT_OKOS_KRETA

from . import fake
from .conftest import entry_data


async def _beallit(hass: HomeAssistant, user: str = "71234567890", title: str = "Teszt Bence") -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(user), title=title, unique_id=f"klik012345001_{user}")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _id(hass: HomeAssistant, entry, platform: str, kulcs: str) -> str:
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{kulcs}")


def _s(hass, entry, platform, kulcs):
    return hass.states.get(_id(hass, entry, platform, kulcs))


async def test_entitasok(hass, budapest, fake_client):
    entry = await _beallit(hass)
    assert entry.state is ConfigEntryState.LOADED

    assert _s(hass, entry, "sensor", "kovetkezo_ora").state == "Matematika"
    assert _s(hass, entry, "sensor", "mai_elso_ora").state == "2026-12-01T07:00:00+00:00"
    assert _s(hass, entry, "sensor", "mai_utolso_ora_vege").state == "2026-12-01T10:30:00+00:00"
    assert _s(hass, entry, "sensor", "holnapi_elso_ora").state == "2026-12-02T07:55:00+00:00"
    assert _s(hass, entry, "sensor", "mai_orak").state == "3"  # elmaradt tesi nélkül
    assert _s(hass, entry, "sensor", "atlag").state == "4.17"
    assert _s(hass, entry, "sensor", "atlag").attributes["otoshoz_kell"]["Matematika"] == 7
    assert _s(hass, entry, "sensor", "utolso_jegy").state == "Irodalom: Jó(4)"
    assert _s(hass, entry, "sensor", "kozelgo_dolgozatok").state == "1"
    assert _s(hass, entry, "sensor", "kozelgo_hazik").state == "1"  # a lejárt nem számít
    assert _s(hass, entry, "sensor", "igazolatlan_orak").state == "1"
    assert _s(hass, entry, "sensor", "kovetkezo_szunet").state == "2026-12-21"
    assert _s(hass, entry, "sensor", "utolso_uzenet").state == "Szülői értekezlet"
    assert _s(hass, entry, "sensor", "uj_jegyek").state == "0"  # első letöltés: csendes feltöltés

    assert _s(hass, entry, "binary_sensor", "ma_tanitasi_nap").state == "on"
    assert _s(hass, entry, "binary_sensor", "ma_orarend_valtozas").state == "on"
    assert _s(hass, entry, "binary_sensor", "holnap_dolgozat").state == "on"
    assert _s(hass, entry, "binary_sensor", "ma_dolgozat").state == "off"

    naptar = _s(hass, entry, "calendar", "orarend")
    assert naptar.attributes["message"] == "Matematika"

    # Érzékeny adat sehol
    for state in hass.states.async_all():
        assert "TITKOS" not in str(state.attributes)

    # Eszköz: név, osztály, iskola
    allapot = _s(hass, entry, "sensor", "atlag")
    assert allapot.attributes["friendly_name"].startswith("Teszt Bence")


async def test_naptar_esemenyek(hass, budapest, fake_client):
    entry = await _beallit(hass)
    from homeassistant.util import dt as dt_util

    kezd = dt_util.parse_datetime("2026-11-30T00:00:00+01:00")
    veg = dt_util.parse_datetime("2026-12-07T00:00:00+01:00")
    for kulcs, vart in (("orarend", 6), ("dolgozatok", 1), ("hazik", 1), ("tanev_rendje", 1)):
        valasz = await hass.services.async_call(
            "calendar", "get_events",
            {"entity_id": _id(hass, entry, "calendar", kulcs), "start_date_time": kezd, "end_date_time": veg},
            blocking=True, return_response=True,
        )
        esemenyek = next(iter(valasz.values()))["events"]
        assert len(esemenyek) == vart, kulcs
    orak = (await hass.services.async_call(
        "calendar", "get_events",
        {"entity_id": _id(hass, entry, "calendar", "orarend"), "start_date_time": kezd, "end_date_time": veg},
        blocking=True, return_response=True,
    ))
    cimek = [e["summary"] for e in next(iter(orak.values()))["events"]]
    assert "❌ Elmarad: Testnevelés" in cimek
    assert "⚠️ Fizika – dolgozat" in cimek
    assert "🔄 Matematika" in cimek


async def test_uj_elemek_esemenyt_dobnak(hass, budapest, fake_client):
    entry = await _beallit(hass)
    esemenyek = async_capture_events(hass, EVENT_OKOS_KRETA)

    fake_client.adatok["ertekelesek"].append(fake.jegy("j9", "2026-12-01", "Fizika", 5))
    fake_client.adatok["orarend"].append(fake.ora("o9", "2026-12-02", "09:45", "10:30", "Kémia", 4, allapot="Elmaradt"))
    fake_client.adatok["feljegyzesek"].append({**fake.FELJEGYZESEK[0], "Uid": "f2", "Cim": "Szaktanári figyelmeztetés"})

    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    tipusok = sorted(e.data["tipus"] for e in esemenyek)
    assert tipusok == ["elmaradt_ora", "feljegyzes", "jegy"]
    jegy = next(e for e in esemenyek if e.data["tipus"] == "jegy")
    assert jegy.data["diak"] == "Teszt Bence"
    assert jegy.data["uzenet"] == "Teszt Bence: Jeles(5) – Fizika"
    elmaradt = next(e for e in esemenyek if e.data["tipus"] == "elmaradt_ora")
    assert "holnap 4. óra" in elmaradt.data["uzenet"]

    assert _s(hass, entry, "sensor", "uj_jegyek").state == "1"
    assert _s(hass, entry, "sensor", "utolso_jegy").state == "Fizika: Jeles(5)"

    # Ugyanaz még egyszer: nincs új esemény (nem spamel)
    esemenyek.clear()
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert esemenyek == []

    # Nyugtázás gomb nullázza
    await hass.services.async_call("button", "press", {"entity_id": _id(hass, entry, "button", "jegyek_nyugtazasa")}, blocking=True)
    assert _s(hass, entry, "sensor", "uj_jegyek").state == "0"


async def test_ujrainditas_utan_sem_spamel(hass, budapest, fake_client):
    entry = await _beallit(hass)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    esemenyek = async_capture_events(hass, EVENT_OKOS_KRETA)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert esemenyek == []


async def test_ejszaka_nem_kerdez(hass, budapest, fake_client):
    entry = await _beallit(hass)
    budapest.move_to("2026-12-01T22:30:00+00:00")  # 23:30 Budapest
    fake_client.hivasok.clear()
    await entry.runtime_data.async_refresh()
    assert fake_client.hivasok == []
    # éjfél után a „ma” már szerda – letöltés nélkül is átfordul
    budapest.move_to("2026-12-01T23:30:00+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _s(hass, entry, "sensor", "mai_elso_ora").state == "2026-12-02T07:55:00+00:00"
    assert _s(hass, entry, "binary_sensor", "ma_dolgozat").state == "on"


async def test_kovetkezo_ora_percre_valt(hass, budapest, fake_client):
    entry = await _beallit(hass)
    budapest.move_to("2026-12-01T07:50:00+00:00")  # 08:50 Budapest – matek vége után
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _s(hass, entry, "sensor", "kovetkezo_ora").state == "Irodalom"


async def test_nap_lekerdezese_action(hass, budapest, fake_client):
    await _beallit(hass)
    valasz = await hass.services.async_call(
        DOMAIN, "nap_lekerdezese", {"diak": "bence", "datum": "2026-12-02"}, blocking=True, return_response=True
    )
    diak = valasz["diakok"][0]
    assert diak["diak"] == "Teszt Bence"
    assert diak["elso_ora"] == "08:55" and diak["utolso_ora_vege"] == "10:35"
    assert diak["dolgozatok"][0]["tantargy"] == "Fizika"
    assert diak["valtozasok"][0]["tanar"] == "Nagy Béla"

    from homeassistant.exceptions import ServiceValidationError

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "nap_lekerdezese", {"diak": "nincsilyen"}, blocking=True, return_response=True)


async def test_tobb_gyerek(hass, budapest, fake_client):
    a = await _beallit(hass, "111", "Teszt Bence")
    b = await _beallit(hass, "222", "Teszt Ádám")
    assert a.state is b.state is ConfigEntryState.LOADED
    valasz = await hass.services.async_call(DOMAIN, "nap_lekerdezese", {}, blocking=True, return_response=True)
    assert len(valasz["diakok"]) == 2


async def test_rossz_jelszo_reauth(hass, budapest, fake_client):
    fake_client.hiba = KretaAuthError("rossz")
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(), title="Teszt Bence")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_kreta_leall_megmaradnak_az_adatok(hass, budapest, fake_client):
    entry = await _beallit(hass)
    fake_client.hiba = KretaConnectionError("503")
    budapest.tick(timedelta(hours=2))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert _s(hass, entry, "sensor", "utolso_frissites").attributes["hiba"] == "503"


async def test_uzenetek_nelkul_is_megy(hass, budapest, fake_client):
    fake_client.uzenet_hiba = KretaAuthError("nincs jog")
    entry = await _beallit(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert _s(hass, entry, "sensor", "utolso_uzenet").state == "unknown"


async def test_diagnosztika_kitakar(hass, budapest, fake_client):
    from custom_components.okos_kreta.diagnostics import async_get_config_entry_diagnostics

    entry = await _beallit(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["password"] == "**REDACTED**"
    assert diag["entry"]["felhasznalo"] == "**REDACTED**"
    assert diag["darabszamok"]["elmaradt_orak"] == 1


async def test_minden_esemenytipus_szovege(hass, budapest, fake_client):
    entry = await _beallit(hass)
    esemenyek = async_capture_events(hass, EVENT_OKOS_KRETA)
    a = fake_client.adatok
    a["szamonkeresek"].append({**fake.SZAMONKERESEK[0], "Uid": "d2", "Datum": "2026-12-03T23:00:00Z", "TantargyNeve": "Kémia"})
    a["hazi_feladatok"].append({**fake.HAZIK[0], "Uid": "h2", "TantargyNeve": "Ének"})
    a["mulasztasok"].append({**fake.MULASZTASOK[1], "Uid": "m3"})
    a["orarend"].append(fake.ora("o10", "2026-12-02", "09:45", "10:30", "Rajz", 4, helyettes="Tóth Ida"))
    a["uzenetek"].append({**fake.UZENETEK[0], "azonosito": 112, "uzenetTargy": "Kirándulás"})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    szovegek = {e.data["tipus"]: e.data["uzenet"] for e in esemenyek}
    assert szovegek == {
        "dolgozat": "Teszt Bence: Kémia írásbeli röpdolgozat dec. 4. (péntek): Newton törvényei",
        "hazi": "Teszt Bence: Ének házi, határidő dec. 3. (csütörtök) – Tk. 45/3 és 4 Füzetbe!",
        "hianyzas": "Teszt Bence: késés (7 perc) – nov. 28. (szombat) 1. óra, Ének",
        "helyettesites": "Teszt Bence: holnap 4. óra Rajz – helyettesít: Tóth Ida",
        "uzenet": "Teszt Bence: Kirándulás (Osztályfőnök)",
    }

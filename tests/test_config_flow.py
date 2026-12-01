"""Beállító varázsló tesztjei."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.okos_kreta.api import KretaAuthError, KretaConnectionError
from custom_components.okos_kreta.config_flow import iskola_kereses
from custom_components.okos_kreta.const import DOMAIN

from .conftest import entry_data

ISKOLAK = [
    {"klik": "klik011111001", "nev": "Arany János Általános Iskola", "varos": "Szeged"},
    {"klik": "klik022222001", "nev": "Arany János Gimnázium", "varos": "Budapest"},
    {"klik": "klik033333001", "nev": "Petőfi Sándor Iskola", "varos": "Szeged"},
]
LISTA = "custom_components.okos_kreta.config_flow.iskolak_listaja"


def test_kereses_ekezet_nelkul():
    assert [i["klik"] for i in iskola_kereses(ISKOLAK, "szeged arany")] == ["klik011111001"]
    assert len(iskola_kereses(ISKOLAK, "ARANY")) == 2
    assert len(iskola_kereses(ISKOLAK, "petofi")) == 1


async def _indit(hass):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_kereses_valasztas_belepes(hass, fake_client):
    r = await _indit(hass)
    with patch(LISTA, AsyncMock(return_value=ISKOLAK)):
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"kereses": "arany"})
    assert r["step_id"] == "iskola"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"iskola": "klik011111001"})
    assert r["step_id"] == "belepes"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"felhasznalo": " 71234567890 ", "password": "titok"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["title"] == "Teszt Bence"
    assert r["data"]["klik"] == "klik011111001"
    assert r["data"]["iskola_nev"] == "Arany János Általános Iskola"
    assert r["data"]["felhasznalo"] == "71234567890"


async def test_egy_talalat_rogton_belepes(hass, fake_client):
    r = await _indit(hass)
    with patch(LISTA, AsyncMock(return_value=ISKOLAK)):
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"kereses": "petőfi"})
    assert r["step_id"] == "belepes"


async def test_nincs_talalat(hass, fake_client):
    r = await _indit(hass)
    with patch(LISTA, AsyncMock(return_value=ISKOLAK)):
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"kereses": "debrecen"})
    assert r["errors"] == {"base": "nincs_talalat"}


async def test_lista_nem_elerheto_kezi_klik(hass, fake_client):
    r = await _indit(hass)
    with patch(LISTA, AsyncMock(return_value=[])):
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"kereses": "arany"})
    assert r["step_id"] == "kezi"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"klik": "rossz kód!"})
    assert r["errors"] == {"klik": "rossz_klik"}
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"klik": " KLIK012345001 "})
    assert r["step_id"] == "belepes"


async def test_kezi_szc_kod(hass, fake_client):
    """A szakképzési centrumok iskolái nem klik..., hanem pl. szeszc-iskola kódot kapnak."""
    r = await _indit(hass)
    with patch(LISTA, AsyncMock(return_value=[])):
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {"kereses": "arany"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"klik": "szeszc-pelda"})
    assert r["step_id"] == "belepes"


async def test_rossz_jelszo_es_nem_elerheto(hass, fake_client):
    r = await _indit(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"klik": "klik012345001"})
    fake_client.hiba = KretaAuthError("x")
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"felhasznalo": "u", "password": "p"})
    assert r["errors"] == {"base": "rossz_belepes"}
    fake_client.hiba = KretaConnectionError("x")
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"felhasznalo": "u", "password": "p"})
    assert r["errors"] == {"base": "nem_elerheto"}


async def test_dupla_tanulo(hass, fake_client):
    MockConfigEntry(domain=DOMAIN, data=entry_data("u"), unique_id="klik012345001_u").add_to_hass(hass)
    r = await _indit(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"klik": "klik012345001"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"felhasznalo": "U", "password": "p"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"


async def test_reauth(hass, budapest, fake_client):
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(), title="Teszt Bence", unique_id="klik012345001_71234567890")
    entry.add_to_hass(hass)
    r = await entry.start_reauth_flow(hass)
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"password": "uj"})
    assert r["reason"] == "reauth_successful"
    assert entry.data["password"] == "uj"


async def test_opciok(hass, budapest, fake_client):
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(), title="Teszt Bence")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(
        r["flow_id"], {"frissites_perc": 30, "elore_hetek": 3, "ejszakai_szunet": False}
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 1800

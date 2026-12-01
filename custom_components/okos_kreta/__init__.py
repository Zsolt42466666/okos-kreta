"""Okos Kréta – e-Kréta integráció Home Assistanthoz (nem hivatalos)."""

from __future__ import annotations

from datetime import date

import voluptuous as vol
from aiohttp import CookieJar

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .api import KretaClient
from .const import (
    CONF_FELHASZNALO,
    CONF_KLIK,
    DOMAIN,
    PLATFORMS,
    SERVICE_FRISSITES,
    SERVICE_NAP_LEKERDEZESE,
)
from .coordinator import KretaCoordinator, KretaStore

type KretaConfigEntry = ConfigEntry[KretaCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ATTR_DIAK = "diak"
ATTR_DATUM = "datum"

NAP_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DIAK): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_DATUM): cv.date,
    }
)
FRISSITES_SCHEMA = vol.Schema({vol.Optional(ATTR_DIAK): vol.All(cv.ensure_list, [cv.string])})


def kreta_session(hass: HomeAssistant):
    """Saját süti-tárral rendelkező munkamenet (nem a HA közös munkamenete!)."""
    return async_create_clientsession(hass, cookie_jar=CookieJar())


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Actionök regisztrálása."""

    def _koordinatorok(call: ServiceCall) -> list[KretaCoordinator]:
        # Diák megadható config entry ID-val vagy névvel (névrészlet is jó: „Bence”).
        kert = [k.strip().casefold() for k in call.data.get(ATTR_DIAK) or [] if k.strip()]
        out = []
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            coordinator: KretaCoordinator = entry.runtime_data
            if kert and not any(
                k == entry.entry_id.casefold() or k in coordinator.diak.casefold() for k in kert
            ):
                continue
            out.append(coordinator)
        if kert and not out:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="nincs_diak"
            )
        return out

    async def nap_lekerdezese(call: ServiceCall) -> ServiceResponse:
        nap_: date = call.data.get(ATTR_DATUM) or dt_util.now().date()
        return {
            "datum": nap_.isoformat(),
            "diakok": [c.nap_osszefoglalo(nap_) for c in _koordinatorok(call)],
        }

    async def frissites(call: ServiceCall) -> None:
        for coordinator in _koordinatorok(call):
            await coordinator.async_refresh()

    hass.services.async_register(
        DOMAIN, SERVICE_NAP_LEKERDEZESE, nap_lekerdezese, NAP_SCHEMA, SupportsResponse.ONLY
    )
    hass.services.async_register(DOMAIN, SERVICE_FRISSITES, frissites, FRISSITES_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KretaConfigEntry) -> bool:
    """Egy tanuló beállítása."""
    store = KretaStore(hass, entry.entry_id)
    await store.async_load()
    client = KretaClient(
        kreta_session(hass),
        entry.data[CONF_KLIK],
        entry.data[CONF_FELHASZNALO],
        entry.data[CONF_PASSWORD],
        tokens=store.data.get("tokens"),
        token_saver=store.async_token_mentes,
    )
    coordinator = KretaCoordinator(hass, entry, client, store)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _percenkent(_now) -> None:
        # Következő óra, ma/holnap állapotok: letöltés nélkül, percre pontosan.
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_time_change(hass, _percenkent, second=5))
    entry.async_on_unload(entry.add_update_listener(_ujratoltes))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _ujratoltes(hass: HomeAssistant, entry: KretaConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: KretaConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: KretaConfigEntry) -> None:
    """Törléskor a token és a látott-lista is menjen."""
    await KretaStore(hass, entry.entry_id).async_remove()

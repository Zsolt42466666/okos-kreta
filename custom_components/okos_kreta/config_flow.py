"""Okos Kréta – beállító varázsló."""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from aiohttp import CookieJar

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import models
from .api import KretaAuthError, KretaClient, KretaError, iskolak_listaja
from .const import (
    CONF_FELHASZNALO,
    CONF_ISKOLA,
    CONF_ISKOLA_NEV,
    CONF_KERESES,
    CONF_KLIK,
    DEFAULT_EJSZAKAI_SZUNET,
    DEFAULT_ELORE_HETEK,
    DEFAULT_FRISSITES_PERC,
    DOMAIN,
    MAX_ELORE_HETEK,
    MAX_FRISSITES_PERC,
    MIN_ELORE_HETEK,
    MIN_FRISSITES_PERC,
    OPT_EJSZAKAI_SZUNET,
    OPT_ELORE_HETEK,
    OPT_FRISSITES_PERC,
)

_LOGGER = logging.getLogger(__name__)
MAX_TALALAT = 100
JELSZO = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _norm(szoveg: str) -> str:
    """Ékezet- és kisbetű-független összehasonlításhoz."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", szoveg.casefold()) if not unicodedata.combining(c)
    )


def iskola_kereses(iskolak: list[dict[str, str]], kereses: str) -> list[dict[str, str]]:
    """Minden szónak szerepelnie kell a névben, városban vagy KLIK-ben (pl. „szeged arany”)."""
    szavak = _norm(kereses).split()
    talalat = [
        i for i in iskolak
        if all(sz in _norm(f"{i['nev']} {i['varos']} {i['klik']}") for sz in szavak)
    ]
    return sorted(talalat, key=lambda i: (i["varos"], i["nev"]))


async def ellenorzes(hass: HomeAssistant, klik: str, felhasznalo: str, jelszo: str) -> models.Profil:
    """Teljes belépés + adatlap, saját, eldobható süti-tárral."""
    session = async_create_clientsession(hass, auto_cleanup=False, cookie_jar=CookieJar())
    try:
        client = KretaClient(session, klik, felhasznalo, jelszo)
        await client.async_bejelentkezes(teljes=True)
        return models.profil(await client.tanulo_adatlap(), None)
    finally:
        session.detach()


class OkosKretaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Beállítás: iskola keresése → belépés."""

    VERSION = 1

    def __init__(self) -> None:
        self._iskolak: list[dict[str, str]] | None = None
        self._talalatok: list[dict[str, str]] = []
        self._klik: str | None = None
        self._iskola_nev: str | None = None

    # ------------------------------------------------------------ 1. iskola keresés

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            kereses = (user_input.get(CONF_KERESES) or "").strip()
            if not kereses:
                return await self.async_step_kezi()
            if self._iskolak is None:
                session = async_create_clientsession(self.hass, auto_cleanup=False)
                try:
                    self._iskolak = await iskolak_listaja(session)
                finally:
                    session.detach()
            if not self._iskolak:
                return await self.async_step_kezi()
            self._talalatok = iskola_kereses(self._iskolak, kereses)
            if len(self._talalatok) == 1:
                self._klik = self._talalatok[0]["klik"]
                self._iskola_nev = self._talalatok[0]["nev"]
                return await self.async_step_belepes()
            if self._talalatok:
                return await self.async_step_iskola()
            errors["base"] = "nincs_talalat"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Optional(CONF_KERESES): str}),
            errors=errors,
        )

    async def async_step_iskola(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._klik = user_input[CONF_ISKOLA]
            self._iskola_nev = next(
                (i["nev"] for i in self._talalatok if i["klik"] == self._klik), None
            )
            return await self.async_step_belepes()
        opciok = [
            {"value": i["klik"], "label": f"{i['nev']} – {i['varos']} ({i['klik']})"}
            for i in self._talalatok[:MAX_TALALAT]
        ]
        return self.async_show_form(
            step_id="iskola",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ISKOLA): SelectSelector(
                        SelectSelectorConfig(options=opciok, mode=SelectSelectorMode.LIST)
                    )
                }
            ),
            description_placeholders={"darab": str(len(self._talalatok))},
        )

    async def async_step_kezi(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ha az iskolalista nem elérhető: KLIK kézzel (pl. klik012345001)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            klik = user_input[CONF_KLIK].strip().lower()
            if klik and klik.isascii() and klik.replace("-", "").isalnum():
                self._klik = klik
                return await self.async_step_belepes()
            errors[CONF_KLIK] = "rossz_klik"
        return self.async_show_form(
            step_id="kezi",
            data_schema=vol.Schema({vol.Required(CONF_KLIK): str}),
            errors=errors,
        )

    # ------------------------------------------------------------ 2. belépés

    async def async_step_belepes(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            felhasznalo = user_input[CONF_FELHASZNALO].strip()
            await self.async_set_unique_id(f"{self._klik}_{felhasznalo.casefold()}")
            self._abort_if_unique_id_configured()
            try:
                profil = await ellenorzes(self.hass, self._klik, felhasznalo, user_input[CONF_PASSWORD])
            except KretaAuthError:
                errors["base"] = "rossz_belepes"
            except KretaError:
                errors["base"] = "nem_elerheto"
            except Exception:
                _LOGGER.exception("Váratlan hiba a Kréta belépésnél")
                errors["base"] = "ismeretlen"
            else:
                return self.async_create_entry(
                    title=profil.nev or felhasznalo,
                    data={
                        CONF_KLIK: self._klik,
                        CONF_ISKOLA_NEV: self._iskola_nev or profil.iskola,
                        CONF_FELHASZNALO: felhasznalo,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )
        return self.async_show_form(
            step_id="belepes",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_FELHASZNALO, default=(user_input or {}).get(CONF_FELHASZNALO, "")): str,
                    vol.Required(CONF_PASSWORD): JELSZO,
                }
            ),
            errors=errors,
            description_placeholders={"iskola": self._iskola_nev or self._klik or ""},
        )

    # ------------------------------------------------------------ újrabelépés / átállítás

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._probalkozas(entry.data[CONF_KLIK], entry.data[CONF_FELHASZNALO], user_input[CONF_PASSWORD])
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): JELSZO}),
            errors=errors,
            description_placeholders={"diak": entry.title},
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            felhasznalo = user_input[CONF_FELHASZNALO].strip()
            errors = await self._probalkozas(entry.data[CONF_KLIK], felhasznalo, user_input[CONF_PASSWORD])
            if not errors:
                await self.async_set_unique_id(f"{entry.data[CONF_KLIK]}_{felhasznalo.casefold()}")
                self._abort_if_unique_id_mismatch(reason="mas_diak")
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_FELHASZNALO: felhasznalo, CONF_PASSWORD: user_input[CONF_PASSWORD]},
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_FELHASZNALO, default=entry.data[CONF_FELHASZNALO]): str,
                    vol.Required(CONF_PASSWORD): JELSZO,
                }
            ),
            errors=errors,
        )

    async def _probalkozas(self, klik: str, felhasznalo: str, jelszo: str) -> dict[str, str]:
        try:
            await ellenorzes(self.hass, klik, felhasznalo, jelszo)
        except KretaAuthError:
            return {"base": "rossz_belepes"}
        except KretaError:
            return {"base": "nem_elerheto"}
        except Exception:
            _LOGGER.exception("Váratlan hiba a Kréta belépésnél")
            return {"base": "ismeretlen"}
        return {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return OkosKretaOptionsFlow()


class OkosKretaOptionsFlow(OptionsFlow):
    """Frissítési beállítások."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    OPT_FRISSITES_PERC: int(user_input[OPT_FRISSITES_PERC]),
                    OPT_ELORE_HETEK: int(user_input[OPT_ELORE_HETEK]),
                    OPT_EJSZAKAI_SZUNET: user_input[OPT_EJSZAKAI_SZUNET],
                }
            )
        o = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(OPT_FRISSITES_PERC, default=o.get(OPT_FRISSITES_PERC, DEFAULT_FRISSITES_PERC)): NumberSelector(
                        NumberSelectorConfig(min=MIN_FRISSITES_PERC, max=MAX_FRISSITES_PERC, step=5, unit_of_measurement="perc", mode=NumberSelectorMode.BOX)
                    ),
                    vol.Required(OPT_ELORE_HETEK, default=o.get(OPT_ELORE_HETEK, DEFAULT_ELORE_HETEK)): NumberSelector(
                        NumberSelectorConfig(min=MIN_ELORE_HETEK, max=MAX_ELORE_HETEK, step=1, unit_of_measurement="hét", mode=NumberSelectorMode.SLIDER)
                    ),
                    vol.Required(OPT_EJSZAKAI_SZUNET, default=o.get(OPT_EJSZAKAI_SZUNET, DEFAULT_EJSZAKAI_SZUNET)): BooleanSelector(),
                }
            ),
        )

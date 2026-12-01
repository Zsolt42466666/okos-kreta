"""Közös tesztkörnyezet."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant

from custom_components.okos_kreta.const import CONF_FELHASZNALO, CONF_ISKOLA_NEV, CONF_KLIK, DOMAIN

from . import fake

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def budapest(hass: HomeAssistant, freezer):
    await hass.config.async_set_time_zone("Europe/Budapest")
    freezer.move_to("2026-12-01T06:30:00+00:00")  # 07:30 Budapest, kedd
    return freezer


class FakeClient:
    """A KretaClient helyettese: a fake.py adatait adja vissza."""

    adatok: dict[str, Any] = {}
    hiba: Exception | None = None
    uzenet_hiba: Exception | None = None
    hivasok: list[str] = []

    def __init__(self, *args, **kwargs) -> None:
        pass

    async def async_bejelentkezes(self, teljes: bool = False) -> None:
        if FakeClient.hiba:
            raise FakeClient.hiba

    def __getattr__(self, nev: str):
        if nev not in FakeClient.adatok:
            raise AttributeError(nev)

        async def _hivas(*args, **kwargs):
            FakeClient.hivasok.append(nev)
            if FakeClient.hiba:
                raise FakeClient.hiba
            if nev == "uzenetek" and FakeClient.uzenet_hiba:
                raise FakeClient.uzenet_hiba
            return FakeClient.adatok[nev]

        return _hivas


@pytest.fixture
def fake_client():
    FakeClient.adatok = fake.osszes()
    FakeClient.hiba = None
    FakeClient.uzenet_hiba = None
    FakeClient.hivasok = []
    with patch("custom_components.okos_kreta.KretaClient", FakeClient), patch(
        "custom_components.okos_kreta.config_flow.KretaClient", FakeClient
    ):
        yield FakeClient


def entry_data(user: str = "71234567890") -> dict[str, Any]:
    return {
        CONF_KLIK: "klik012345001",
        CONF_ISKOLA_NEV: "Teszt Általános Iskola",
        CONF_FELHASZNALO: user,
        CONF_PASSWORD: "titok",
    }


@pytest.fixture
def domain() -> str:
    return DOMAIN

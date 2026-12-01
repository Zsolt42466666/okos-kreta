"""A blueprint tényleg betölt és értesít."""

from __future__ import annotations

import shutil
from pathlib import Path

from pytest_homeassistant_custom_component.common import async_mock_service

from homeassistant.setup import async_setup_component

FORRAS = Path(__file__).parents[1] / "blueprints/automation/okos_kreta/kreta_ertesites.yaml"


async def test_blueprint_ertesit_es_szur(hass):
    cel = Path(hass.config.path("blueprints/automation/okos_kreta"))
    cel.mkdir(parents=True, exist_ok=True)
    shutil.copy(FORRAS, cel / "kreta_ertesites.yaml")
    hivasok = async_mock_service(hass, "notify", "teszt")
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": "okos_kreta/kreta_ertesites.yaml",
                    "input": {"ertesito": "notify.teszt", "tipusok": ["jegy", "dolgozat"], "diakok": ["Bence"]},
                }
            }
        },
    )
    await hass.async_block_till_done()
    alap = {"entry_id": "x", "cim": "Új jegy: Matek", "uzenet": "Teszt Bence: 5 – Matek", "adat": {}}
    hass.bus.async_fire("okos_kreta_esemeny", {**alap, "tipus": "jegy", "diak": "Teszt Bence"})
    hass.bus.async_fire("okos_kreta_esemeny", {**alap, "tipus": "hianyzas", "diak": "Teszt Bence"})  # kiszűrve
    hass.bus.async_fire("okos_kreta_esemeny", {**alap, "tipus": "jegy", "diak": "Teszt Ádám"})  # kiszűrve
    await hass.async_block_till_done()
    assert len(hivasok) == 1
    assert hivasok[0].data["message"] == "Teszt Bence: 5 – Matek"
    assert hivasok[0].data["title"] == "🎒 Új jegy: Matek"

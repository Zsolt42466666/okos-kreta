"""A példa dashboard sablon magyar HA-n tényleg renderel."""

from __future__ import annotations

from pathlib import Path

import yaml
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.helpers.template import Template

from custom_components.okos_kreta.const import DOMAIN

from .conftest import entry_data

PELDA = Path(__file__).parents[1] / "examples/dashboard_kartya.yaml"


async def test_magyar_entitas_idk_es_sablon(hass, budapest, fake_client):
    hass.config.language = "hu"
    entry = MockConfigEntry(domain=DOMAIN, data=entry_data(), title="Teszt Bence")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.teszt_bence_kovetkezo_ora").state == "Matematika"
    # Az entitás ID-k = a kulcsok (kiszámítható, sablonból hivatkozható)
    entry_id = entry.entry_id
    from homeassistant.helpers import entity_registry as er

    for e in er.async_entries_for_config_entry(er.async_get(hass), entry_id):
        kulcs = e.unique_id.removeprefix(f"{entry_id}_")
        assert e.entity_id == f"{e.domain}.teszt_bence_{kulcs}", e.entity_id

    kartya = yaml.safe_load(PELDA.read_text())
    sablon = kartya["cards"][0]["content"].replace("kovacs_bence", "teszt_bence")
    kimenet = Template(sablon, hass).async_render(parse_result=False)
    print(kimenet)
    assert "Teszt Bence" in kimenet
    assert "**Matematika**" in kimenet
    assert "🔄 2. Matematika – Nagy Béla" in kimenet
    assert "⚠️ 3. Fizika – **dolgozat**" in kimenet
    assert "**4.17**" in kimenet
    for c in kartya["cards"][1]["entities"]:
        assert hass.states.get(c.replace("kovacs_bence", "teszt_bence")) is not None

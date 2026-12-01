"""Okos Kréta – gombok."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import KretaConfigEntry
from .coordinator import KretaCoordinator
from .entity import KretaEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: KretaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([FrissitesGomb(c), NyugtazasGomb(c)])


class FrissitesGomb(KretaEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: KretaCoordinator) -> None:
        super().__init__(coordinator, "frissites")

    async def async_press(self) -> None:
        await self.coordinator.async_refresh()


class NyugtazasGomb(KretaEntity, ButtonEntity):
    """Az „Új jegyek” számláló nullázása (láttam őket)."""

    _attr_icon = "mdi:check-all"

    def __init__(self, coordinator: KretaCoordinator) -> None:
        super().__init__(coordinator, "jegyek_nyugtazasa")

    async def async_press(self) -> None:
        self.coordinator.jegyek_nyugtazasa()

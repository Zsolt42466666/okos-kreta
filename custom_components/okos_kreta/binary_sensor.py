"""Okos Kréta – bináris szenzorok (ma/holnap)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import KretaConfigEntry
from .coordinator import KretaCoordinator
from .entity import KretaEntity
from .models import KretaAdatok


@dataclass(frozen=True, kw_only=True)
class KretaBinaryDescription(BinarySensorEntityDescription):
    eltolas: int
    is_on_fn: Callable[[KretaAdatok, date], bool]
    attr_fn: Callable[[KretaAdatok, date], dict[str, Any]] | None = None


def _valtozas_attr(a: KretaAdatok, nap: date) -> dict[str, Any]:
    return {"valtozasok": [o.as_dict() for o in a.napi_valtozasok(nap)]}


def _dolgozat_attr(a: KretaAdatok, nap: date) -> dict[str, Any]:
    return {"dolgozatok": [d.as_dict() for d in a.napi_dolgozatok(nap)]}


LEIRASOK = (
    KretaBinaryDescription(key="ma_tanitasi_nap", icon="mdi:school", eltolas=0, is_on_fn=lambda a, n: bool(a.napi_orak(n))),
    KretaBinaryDescription(key="holnap_tanitasi_nap", icon="mdi:school", eltolas=1, is_on_fn=lambda a, n: bool(a.napi_orak(n))),
    KretaBinaryDescription(key="ma_dolgozat", icon="mdi:clipboard-alert", eltolas=0, is_on_fn=lambda a, n: bool(a.napi_dolgozatok(n)), attr_fn=_dolgozat_attr),
    KretaBinaryDescription(key="holnap_dolgozat", icon="mdi:clipboard-alert", eltolas=1, is_on_fn=lambda a, n: bool(a.napi_dolgozatok(n)), attr_fn=_dolgozat_attr),
    KretaBinaryDescription(key="ma_orarend_valtozas", icon="mdi:swap-horizontal", eltolas=0, is_on_fn=lambda a, n: bool(a.napi_valtozasok(n)), attr_fn=_valtozas_attr),
    KretaBinaryDescription(key="holnap_orarend_valtozas", icon="mdi:swap-horizontal", eltolas=1, is_on_fn=lambda a, n: bool(a.napi_valtozasok(n)), attr_fn=_valtozas_attr),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: KretaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(KretaBinarySensor(entry.runtime_data, d) for d in LEIRASOK)


class KretaBinarySensor(KretaEntity, BinarySensorEntity):
    entity_description: KretaBinaryDescription
    _unrecorded_attributes = frozenset({"valtozasok", "dolgozatok"})

    def __init__(self, coordinator: KretaCoordinator, description: KretaBinaryDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    def _nap(self) -> date:
        return dt_util.now().date() + timedelta(days=self.entity_description.eltolas)

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.data is None:
            return None
        return self.entity_description.is_on_fn(self.coordinator.data, self._nap())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.coordinator.data is None or self.entity_description.attr_fn is None:
            return None
        return self.entity_description.attr_fn(self.coordinator.data, self._nap())

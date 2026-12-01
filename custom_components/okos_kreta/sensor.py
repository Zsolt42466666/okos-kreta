"""Okos Kréta – szenzorok."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import KretaConfigEntry
from .coordinator import KretaCoordinator
from .entity import KretaEntity
from .models import KretaAdatok, atlagok, kell_az_otoshoz

Ertek = Callable[[KretaCoordinator, KretaAdatok, datetime], Any]


@dataclass(frozen=True, kw_only=True)
class KretaSensorDescription(SensorEntityDescription):
    value_fn: Ertek
    attr_fn: Ertek | None = None
    nem_rogzitett: frozenset[str] = field(default_factory=frozenset)


def _elso(a: KretaAdatok, most: datetime, eltolas: int) -> datetime | None:
    orak = a.napi_orak(most.date() + timedelta(days=eltolas))
    return orak[0].kezdet if orak else None


def _utolso(a: KretaAdatok, most: datetime, eltolas: int) -> datetime | None:
    orak = a.napi_orak(most.date() + timedelta(days=eltolas))
    return orak[-1].veg if orak else None


def _napi_attr(a: KretaAdatok, most: datetime, eltolas: int) -> dict[str, Any]:
    nap = most.date() + timedelta(days=eltolas)
    return {
        "datum": nap.isoformat(),
        "orak": [o.as_dict() for o in a.napi_orak(nap, elmaradtakkal=True)],
        "dolgozatok": [d.as_dict() for d in a.napi_dolgozatok(nap)],
        "valtozasok": len(a.napi_valtozasok(nap)),
    }


def _kovetkezo_ora_attr(c: KretaCoordinator, a: KretaAdatok, most: datetime) -> dict[str, Any]:
    ora = a.kovetkezo_ora(most)
    if ora is None:
        return {}
    return {
        **ora.as_dict(),
        "most_tart": ora.kezdet <= most,
        "tema": ora.tema,
    }


def _atlag_attr(c: KretaCoordinator, a: KretaAdatok, most: datetime) -> dict[str, Any]:
    _, tantargyi = atlagok(a.jegyek)
    return {
        "tantargyak": tantargyi,
        "otoshoz_kell": {t: kell_az_otoshoz(a.jegyek, t) for t in tantargyi},
        "jegyek_szama": sum(1 for j in a.jegyek if j.szam),
    }


def _utolso_jegy(a: KretaAdatok):
    return max(a.jegyek, key=lambda j: (j.datum, j.uid)) if a.jegyek else None


def _hianyzas_attr(c: KretaCoordinator, a: KretaAdatok, most: datetime) -> dict[str, Any]:
    hianyzasok = [m for m in a.mulasztasok if not m.keses]
    kesesek = [m for m in a.mulasztasok if m.keses]
    return {
        "osszes_hianyzott_ora": len(hianyzasok),
        "igazolando": sum(1 for m in hianyzasok if m.igazolando),
        "kesesek": len(kesesek),
        "keses_percek": sum(m.keses_perc for m in kesesek),
        "utolsok": [m.as_dict() for m in a.mulasztasok[-10:]],
    }


SZENZOROK: tuple[KretaSensorDescription, ...] = (
    KretaSensorDescription(
        key="kovetkezo_ora",
        icon="mdi:school-outline",
        value_fn=lambda c, a, m: (o.tantargy if (o := a.kovetkezo_ora(m)) else None),
        attr_fn=_kovetkezo_ora_attr,
    ),
    KretaSensorDescription(
        key="mai_elso_ora",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:alarm",
        value_fn=lambda c, a, m: _elso(a, m, 0),
    ),
    KretaSensorDescription(
        key="mai_utolso_ora_vege",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:bus-school",
        value_fn=lambda c, a, m: _utolso(a, m, 0),
    ),
    KretaSensorDescription(
        key="holnapi_elso_ora",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:alarm",
        value_fn=lambda c, a, m: _elso(a, m, 1),
    ),
    KretaSensorDescription(
        key="holnapi_utolso_ora_vege",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:bus-school",
        value_fn=lambda c, a, m: _utolso(a, m, 1),
    ),
    KretaSensorDescription(
        key="mai_orak",
        icon="mdi:timetable",
        native_unit_of_measurement="óra",
        value_fn=lambda c, a, m: len(a.napi_orak(m.date())),
        attr_fn=lambda c, a, m: _napi_attr(a, m, 0),
        nem_rogzitett=frozenset({"orak", "dolgozatok"}),
    ),
    KretaSensorDescription(
        key="holnapi_orak",
        icon="mdi:timetable",
        native_unit_of_measurement="óra",
        value_fn=lambda c, a, m: len(a.napi_orak(m.date() + timedelta(days=1))),
        attr_fn=lambda c, a, m: _napi_attr(a, m, 1),
        nem_rogzitett=frozenset({"orak", "dolgozatok"}),
    ),
    KretaSensorDescription(
        key="uj_jegyek",
        icon="mdi:numeric",
        native_unit_of_measurement="db",
        value_fn=lambda c, a, m: len(c.uj_jegyek),
        attr_fn=lambda c, a, m: {"jegyek": [j.as_dict() for j in c.uj_jegyek]},
        nem_rogzitett=frozenset({"jegyek"}),
    ),
    KretaSensorDescription(
        key="utolso_jegy",
        icon="mdi:star-circle-outline",
        value_fn=lambda c, a, m: (f"{j.tantargy}: {j.ertek}"[:250] if (j := _utolso_jegy(a)) else None),
        attr_fn=lambda c, a, m: (j.as_dict() if (j := _utolso_jegy(a)) else {}),
    ),
    KretaSensorDescription(
        key="atlag",
        icon="mdi:chart-line",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c, a, m: atlagok(a.jegyek)[0],
        attr_fn=_atlag_attr,
        nem_rogzitett=frozenset({"tantargyak", "otoshoz_kell"}),
    ),
    KretaSensorDescription(
        key="kozelgo_dolgozatok",
        icon="mdi:clipboard-alert-outline",
        native_unit_of_measurement="db",
        value_fn=lambda c, a, m: len(a.kozelgo_dolgozatok(m.date())),
        attr_fn=lambda c, a, m: {"dolgozatok": [d.as_dict() for d in a.kozelgo_dolgozatok(m.date())]},
        nem_rogzitett=frozenset({"dolgozatok"}),
    ),
    KretaSensorDescription(
        key="kozelgo_hazik",
        icon="mdi:notebook-edit-outline",
        native_unit_of_measurement="db",
        value_fn=lambda c, a, m: len(a.kozelgo_hazik(m.date())),
        attr_fn=lambda c, a, m: {"hazik": [h.as_dict() for h in a.kozelgo_hazik(m.date())]},
        nem_rogzitett=frozenset({"hazik"}),
    ),
    KretaSensorDescription(
        key="igazolatlan_orak",
        icon="mdi:account-alert-outline",
        native_unit_of_measurement="óra",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c, a, m: sum(1 for x in a.mulasztasok if x.igazolatlan and not x.keses),
        attr_fn=_hianyzas_attr,
        nem_rogzitett=frozenset({"utolsok"}),
    ),
    KretaSensorDescription(
        key="utolso_feljegyzes",
        icon="mdi:message-alert-outline",
        value_fn=lambda c, a, m: (f"{a.feljegyzesek[-1].cim}: {a.feljegyzesek[-1].tartalom}"[:250] if a.feljegyzesek else None),
        attr_fn=lambda c, a, m: (a.feljegyzesek[-1].as_dict() if a.feljegyzesek else {}),
    ),
    KretaSensorDescription(
        key="kovetkezo_szunet",
        device_class=SensorDeviceClass.DATE,
        icon="mdi:beach",
        value_fn=lambda c, a, m: (e.datum if (e := a.kovetkezo_szunet(m.date())) else None),
        attr_fn=lambda c, a, m: (
            {"leiras": e.leiras, "napok_hatra": (e.datum - m.date()).days}
            if (e := a.kovetkezo_szunet(m.date()))
            else {}
        ),
    ),
    KretaSensorDescription(
        key="utolso_uzenet",
        icon="mdi:email-outline",
        value_fn=lambda c, a, m: (a.uzenetek[0].targy[:250] if a.uzenetek else None),
        attr_fn=lambda c, a, m: (
            {**a.uzenetek[0].as_dict(), "olvasatlan": sum(1 for u in a.uzenetek if not u.olvasott)}
            if a.uzenetek
            else {}
        ),
    ),
    KretaSensorDescription(
        key="utolso_frissites",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c, a, m: a.frissitve,
        attr_fn=lambda c, a, m: {"hiba": c.utolso_hiba} if c.utolso_hiba else {},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: KretaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(KretaSensor(entry.runtime_data, d) for d in SZENZOROK)


class KretaSensor(KretaEntity, SensorEntity):
    entity_description: KretaSensorDescription
    # A HA ezt osztályszinten olvassa: a listás attribútumok ne kerüljenek az előzményekbe.
    _unrecorded_attributes = frozenset().union(*(d.nem_rogzitett for d in SZENZOROK))

    def __init__(self, coordinator: KretaCoordinator, description: KretaSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator, self.coordinator.data, dt_util.now())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.coordinator.data is None or self.entity_description.attr_fn is None:
            return None
        return self.entity_description.attr_fn(self.coordinator, self.coordinator.data, dt_util.now())

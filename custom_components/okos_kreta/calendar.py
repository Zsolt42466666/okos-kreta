"""Okos Kréta – naptárak: órarend, dolgozatok, házik, tanév rendje."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.components.calendar import CalendarEntityDescription as EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import KretaConfigEntry
from .coordinator import KretaCoordinator
from .entity import KretaEntity
from .models import KretaAdatok, Ora


def _ora_esemeny(o: Ora) -> CalendarEvent:
    if o.elmaradt:
        cim = f"❌ Elmarad: {o.tantargy}"
    elif o.dolgozat:
        cim = f"⚠️ {o.tantargy} – dolgozat"
    elif o.helyettes:
        cim = f"🔄 {o.tantargy}"
    else:
        cim = o.tantargy
    leiras = [
        f"{o.oraszam}. óra" if o.oraszam else None,
        f"Tanár: {o.tanar}" if o.tanar else None,
        f"Helyettesít: {o.helyettes}" if o.helyettes else None,
        f"Téma: {o.tema}" if o.tema else None,
        f"Dolgozat: {o.dolgozat.tema or o.dolgozat.mod or 'igen'}" if o.dolgozat else None,
    ]
    return CalendarEvent(
        start=o.kezdet,
        end=o.veg,
        summary=cim,
        description="\n".join(x for x in leiras if x) or None,
        location=o.terem,
        uid=o.uid,
    )


def _egesz_nap(nap: date, cim: str, leiras: str | None, uid: str) -> CalendarEvent:
    return CalendarEvent(start=nap, end=nap + timedelta(days=1), summary=cim, description=leiras, uid=uid)


def orarend(a: KretaAdatok) -> list[CalendarEvent]:
    return [_ora_esemeny(o) for o in a.orak]


def dolgozatok(a: KretaAdatok) -> list[CalendarEvent]:
    return [
        _egesz_nap(
            d.datum,
            f"{d.tantargy} – {d.mod or 'számonkérés'}",
            "\n".join(x for x in (d.tema, f"{d.oraszam}. óra" if d.oraszam else None, d.tanar) if x) or None,
            d.uid,
        )
        for d in a.dolgozatok
    ]


def hazik(a: KretaAdatok) -> list[CalendarEvent]:
    return [
        _egesz_nap(h.hatarido, f"{'✅ ' if h.megoldva else ''}Házi: {h.tantargy}", h.szoveg, h.uid)
        for h in a.hazik
    ]


def tanev(a: KretaAdatok) -> list[CalendarEvent]:
    return [
        _egesz_nap(e.datum, e.leiras or e.kod or "Tanév rendje", None, f"tanev-{e.datum}-{e.kod}")
        for e in a.tanev
    ]


@dataclass(frozen=True, kw_only=True)
class KretaCalendarDescription(EntityDescription):
    esemenyek_fn: Callable[[KretaAdatok], list[CalendarEvent]]


NAPTARAK = (
    KretaCalendarDescription(key="orarend", icon="mdi:timetable", esemenyek_fn=orarend),
    KretaCalendarDescription(key="dolgozatok", icon="mdi:clipboard-alert-outline", esemenyek_fn=dolgozatok),
    KretaCalendarDescription(key="hazik", icon="mdi:notebook-edit-outline", esemenyek_fn=hazik),
    KretaCalendarDescription(key="tanev_rendje", icon="mdi:calendar-star", esemenyek_fn=tanev),
)


def _kezdet(e: CalendarEvent) -> datetime:
    return e.start_datetime_local


def _veg(e: CalendarEvent) -> datetime:
    return e.end_datetime_local


async def async_setup_entry(
    hass: HomeAssistant, entry: KretaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(KretaCalendar(entry.runtime_data, d) for d in NAPTARAK)


class KretaCalendar(KretaEntity, CalendarEntity):
    entity_description: KretaCalendarDescription

    def __init__(self, coordinator: KretaCoordinator, description: KretaCalendarDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    def _osszes(self) -> list[CalendarEvent]:
        if self.coordinator.data is None:
            return []
        return sorted(self.entity_description.esemenyek_fn(self.coordinator.data), key=_kezdet)

    @property
    def event(self) -> CalendarEvent | None:
        most = dt_util.now()
        return next((e for e in self._osszes() if _veg(e) > most), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [e for e in self._osszes() if _veg(e) > start_date and _kezdet(e) < end_date]

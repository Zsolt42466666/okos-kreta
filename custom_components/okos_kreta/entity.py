"""Okos Kréta – közös entitás alap."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ISKOLA_NEV, DOMAIN
from .coordinator import KretaCoordinator


class KretaEntity(CoordinatorEntity[KretaCoordinator]):
    """Tanulónként egy eszköz, alatta az entitások."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KretaCoordinator, kulcs: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{kulcs}"
        self._attr_translation_key = kulcs
        profil = coordinator.data.profil if coordinator.data else None
        model = " – ".join(
            x for x in ((profil.osztaly if profil else None), entry.data.get(CONF_ISKOLA_NEV) or (profil.iskola if profil else None)) if x
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.diak,
            manufacturer="e-Kréta (nem hivatalos)",
            model=model or None,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        # Ha a Kréta épp nem elérhető, az utolsó ismert adat marad kint (nem „unavailable”).
        return self.coordinator.data is not None

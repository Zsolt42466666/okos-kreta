"""Okos Kréta – diagnosztika (jelszó, azonosító, token kitakarva)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant

from . import KretaConfigEntry
from .const import CONF_FELHASZNALO

REDACT = {CONF_PASSWORD, CONF_FELHASZNALO, "refresh_token", "tokens"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: KretaConfigEntry) -> dict[str, Any]:
    c = entry.runtime_data
    a = c.data
    return {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "options": dict(entry.options),
        "utolso_hiba": c.utolso_hiba,
        "utolso_frissites_sikeres": c.last_update_success,
        "darabszamok": None
        if a is None
        else {
            "orak": len(a.orak),
            "elmaradt_orak": sum(1 for o in a.orak if o.elmaradt),
            "helyettesitesek": sum(1 for o in a.orak if o.helyettes),
            "dolgozatok": len(a.dolgozatok),
            "hazik": len(a.hazik),
            "jegyek": len(a.jegyek),
            "mulasztasok": len(a.mulasztasok),
            "feljegyzesek": len(a.feljegyzesek),
            "tanev_elemek": len(a.tanev),
            "uzenetek": len(a.uzenetek),
            "uzenetek_elerheto": a.uzenetek_elerheto,
        },
        "latott_kategoriak": {k: len(v) for k, v in c.store.data.get("latott", {}).items()},
    }

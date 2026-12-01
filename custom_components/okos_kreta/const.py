"""Okos Kréta – konstansok."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "okos_kreta"

CONF_KLIK = "klik"
CONF_ISKOLA_NEV = "iskola_nev"
CONF_FELHASZNALO = "felhasznalo"
CONF_KERESES = "kereses"
CONF_ISKOLA = "iskola"

OPT_FRISSITES_PERC = "frissites_perc"
OPT_ELORE_HETEK = "elore_hetek"
OPT_EJSZAKAI_SZUNET = "ejszakai_szunet"

DEFAULT_FRISSITES_PERC = 60
MIN_FRISSITES_PERC = 15
MAX_FRISSITES_PERC = 360
DEFAULT_ELORE_HETEK = 2
MIN_ELORE_HETEK = 1
MAX_ELORE_HETEK = 4
DEFAULT_EJSZAKAI_SZUNET = True

# Éjszaka (22:00–05:00) nem kérdezzük a Krétát, csak a dátumfüggő állapotok frissülnek.
EJSZAKA_KEZDETE = 22
EJSZAKA_VEGE = 5

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.SENSOR,
]

EVENT_OKOS_KRETA = f"{DOMAIN}_esemeny"

# Esemény típusok (event data "tipus" mezője)
TIPUS_JEGY = "jegy"
TIPUS_FELJEGYZES = "feljegyzes"
TIPUS_HIANYZAS = "hianyzas"
TIPUS_DOLGOZAT = "dolgozat"
TIPUS_HAZI = "hazi"
TIPUS_ELMARADT = "elmaradt_ora"
TIPUS_HELYETTESITES = "helyettesites"
TIPUS_UZENET = "uzenet"

ESEMENY_TIPUSOK = [
    TIPUS_JEGY,
    TIPUS_FELJEGYZES,
    TIPUS_HIANYZAS,
    TIPUS_DOLGOZAT,
    TIPUS_HAZI,
    TIPUS_ELMARADT,
    TIPUS_HELYETTESITES,
    TIPUS_UZENET,
]

SERVICE_NAP_LEKERDEZESE = "nap_lekerdezese"
SERVICE_FRISSITES = "frissites"

STORE_VERSION = 1

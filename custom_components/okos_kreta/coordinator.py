"""Okos Kréta – adatfrissítés, változásfigyelés, események."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import models
from .api import KretaAuthError, KretaClient, KretaConnectionError, KretaError
from .const import (
    DEFAULT_EJSZAKAI_SZUNET,
    DEFAULT_ELORE_HETEK,
    DEFAULT_FRISSITES_PERC,
    DOMAIN,
    EJSZAKA_KEZDETE,
    EJSZAKA_VEGE,
    EVENT_OKOS_KRETA,
    OPT_EJSZAKAI_SZUNET,
    OPT_ELORE_HETEK,
    OPT_FRISSITES_PERC,
    STORE_VERSION,
    TIPUS_DOLGOZAT,
    TIPUS_ELMARADT,
    TIPUS_FELJEGYZES,
    TIPUS_HAZI,
    TIPUS_HELYETTESITES,
    TIPUS_HIANYZAS,
    TIPUS_JEGY,
    TIPUS_UZENET,
)
from .models import KretaAdatok

_LOGGER = logging.getLogger(__name__)
MAX_LATOTT = 3000
NAPOK = ["hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap"]
HONAPOK = ["jan.", "febr.", "márc.", "ápr.", "máj.", "jún.", "júl.", "aug.", "szept.", "okt.", "nov.", "dec."]


def szep_datum(nap_: date, ma: date) -> str:
    """'ma', 'holnap', vagy pl. 'dec. 3. (szerda)'."""
    if nap_ == ma:
        return "ma"
    if nap_ == ma + timedelta(days=1):
        return "holnap"
    return f"{HONAPOK[nap_.month - 1]} {nap_.day}. ({NAPOK[nap_.weekday()]})"


def tanev_eleje(ma: date) -> date:
    return date(ma.year if ma.month >= 9 else ma.year - 1, 9, 1)


class KretaStore:
    """Tartós tár tanulónként: frissítő token, már látott elemek, nyugtázatlan jegyek."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry_id}")
        self.data: dict[str, Any] = {}

    async def async_load(self) -> None:
        self.data = await self._store.async_load() or {}
        self.data.setdefault("latott", {})
        self.data.setdefault("uj_jegyek", [])

    def mentes(self) -> None:
        self._store.async_delay_save(lambda: self.data, 5)

    async def async_token_mentes(self, tokens: dict[str, Any]) -> None:
        self.data["tokens"] = tokens
        await self._store.async_save(self.data)

    async def async_remove(self) -> None:
        await self._store.async_remove()


class KretaCoordinator(DataUpdateCoordinator[KretaAdatok]):
    """Egy tanuló adatai."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: KretaClient, store: KretaStore
    ) -> None:
        perc = entry.options.get(OPT_FRISSITES_PERC, DEFAULT_FRISSITES_PERC)
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(minutes=perc),
            config_entry=entry,
        )
        self.client = client
        self.store = store
        self._napi: dict[str, Any] = {}
        self.utolso_hiba: str | None = None

    # ------------------------------------------------------------------ beállítások

    @property
    def diak(self) -> str:
        if self.data and self.data.profil.nev:
            return self.data.profil.nev
        return self.config_entry.title

    @property
    def uj_jegyek(self) -> list[models.Jegy]:
        if not self.data:
            return []
        uidok = set(self.store.data["uj_jegyek"])
        return [j for j in self.data.jegyek if j.uid in uidok]

    def jegyek_nyugtazasa(self) -> None:
        self.store.data["uj_jegyek"] = []
        self.store.mentes()
        self.async_update_listeners()

    def _ejszaka(self) -> bool:
        if not self.config_entry.options.get(OPT_EJSZAKAI_SZUNET, DEFAULT_EJSZAKAI_SZUNET):
            return False
        ora = dt_util.now().hour
        return ora >= EJSZAKA_KEZDETE or ora < EJSZAKA_VEGE

    # ------------------------------------------------------------------ letöltés

    async def _async_update_data(self) -> KretaAdatok:
        if self.data is not None and self._ejszaka():
            # Éjjel nem zaklatjuk a Krétát; a dátumfüggő állapotok így is frissülnek.
            return self.data
        try:
            adatok = await self._letoltes()
        except KretaAuthError as err:
            self.utolso_hiba = str(err)
            raise ConfigEntryAuthFailed(str(err)) from err
        except KretaError as err:
            self.utolso_hiba = str(err)
            raise UpdateFailed(str(err)) from err
        self.utolso_hiba = None
        self._valtozasok(adatok)
        return adatok

    async def _letoltes(self) -> KretaAdatok:
        c = self.client
        ma = dt_util.now().date()
        hetek = self.config_entry.options.get(OPT_ELORE_HETEK, DEFAULT_ELORE_HETEK)
        het_eleje = ma - timedelta(days=ma.weekday())
        vege = het_eleje + timedelta(weeks=hetek, days=-1)
        ev_eleje = tanev_eleje(ma)

        # Napi egyszer: profil + tanév rendje (ritkán változik, kíméljük a Krétát).
        if self._napi.get("nap") != ma:
            adatlap = await c.tanulo_adatlap()
            try:
                tovabbi = {}
            except KretaConnectionError:
                tovabbi = None
            self._napi = {
                "nap": ma,
                "profil": models.profil(adatlap, tovabbi),
                "tanev": models.tanev(await c.tanev_rendje()),
            }

        dolgozatok = models.dolgozatok(await c.szamonkeresek(het_eleje - timedelta(days=7), ma + timedelta(days=42)))
        orak = models.orak(await c.orarend(het_eleje, vege), dolgozatok)
        hazik = models.hazik(await c.hazi_feladatok(ma - timedelta(days=7), ma + timedelta(days=14)))
        jegyek = models.jegyek(await c.ertekelesek(ev_eleje, ma + timedelta(days=1)))
        mulasztasok = models.mulasztasok(await c.mulasztasok(ev_eleje, ma + timedelta(days=1)))
        feljegyzesek = models.feljegyzesek(await c.feljegyzesek())

        uzenetek: list[models.Uzenet] = []
        uzenetek_elerheto = True
        try:
            uzenetek = models.uzenetek(await c.uzenetek())
        except KretaError as err:
            # Az üzenetek külön szerveren vannak; ha nem megy, a többi attól még működik.
            _LOGGER.debug("Üzenetek nem elérhetők: %s", err)
            uzenetek_elerheto = False

        return KretaAdatok(
            profil=self._napi["profil"],
            orak=orak,
            dolgozatok=dolgozatok,
            hazik=hazik,
            jegyek=jegyek,
            mulasztasok=mulasztasok,
            feljegyzesek=feljegyzesek,
            tanev=self._napi["tanev"],
            uzenetek=uzenetek,
            uzenetek_elerheto=uzenetek_elerheto,
            frissitve=dt_util.now(),
        )

    # ------------------------------------------------------------------ változások

    def _ujak(self, kategoria: str, elemek: Iterable[tuple[str, Any]]) -> list[Any]:
        """Visszaadja a még nem látott elemeket. Első alkalommal csendben feltölti a listát."""
        elemek = list(elemek)
        latott_lista: list[str] | None = self.store.data["latott"].get(kategoria)
        if latott_lista is None:
            self.store.data["latott"][kategoria] = [k for k, _ in elemek][-MAX_LATOTT:]
            return []
        latott = set(latott_lista)
        ujak = [(k, e) for k, e in elemek if k not in latott]
        if ujak:
            latott_lista.extend(k for k, _ in ujak)
            del latott_lista[:-MAX_LATOTT]
        return [e for _, e in ujak]

    def _valtozasok(self, a: KretaAdatok) -> None:
        ma = dt_util.now().date()
        diak = a.profil.nev or self.config_entry.title
        esemenyek: list[tuple[str, str, str, dict[str, Any]]] = []

        def ora_szoveg(o: models.Ora) -> str:
            return f"{szep_datum(o.nap, ma)} {o.oraszam}. óra" if o.oraszam else szep_datum(o.nap, ma)

        for j in self._ujak(TIPUS_JEGY, ((j.uid, j) for j in a.jegyek)):
            self.store.data["uj_jegyek"].append(j.uid)
            tema = f" ({j.tema})" if j.tema else ""
            esemenyek.append((TIPUS_JEGY, f"Új jegy: {j.tantargy}", f"{diak}: {j.ertek} – {j.tantargy}{tema}", j.as_dict()))

        for f in self._ujak(TIPUS_FELJEGYZES, ((f.uid, f) for f in a.feljegyzesek)):
            esemenyek.append((TIPUS_FELJEGYZES, f"Új feljegyzés: {f.cim}", f"{diak}: {f.cim}" + (f" – {f.tartalom}" if f.tartalom else ""), f.as_dict()))

        for m in self._ujak(TIPUS_HIANYZAS, ((m.uid, m) for m in a.mulasztasok)):
            mi = f"késés ({m.keses_perc} perc)" if m.keses else "hiányzás"
            ora = f" {m.oraszam}. óra" if m.oraszam else ""
            esemenyek.append((TIPUS_HIANYZAS, f"Új {mi.split(' ')[0]}", f"{diak}: {mi} – {szep_datum(m.datum, ma)}{ora}, {m.tantargy}", m.as_dict()))

        for d in self._ujak(TIPUS_DOLGOZAT, ((d.uid, d) for d in a.dolgozatok if d.datum >= ma)):
            tema = f": {d.tema}" if d.tema else ""
            esemenyek.append((TIPUS_DOLGOZAT, f"Dolgozat: {d.tantargy}", f"{diak}: {d.tantargy} {(d.mod or 'számonkérés').lower()} {szep_datum(d.datum, ma)}{tema}", d.as_dict()))

        for h in self._ujak(TIPUS_HAZI, ((h.uid, h) for h in a.hazik if h.hatarido >= ma)):
            esemenyek.append((TIPUS_HAZI, f"Új házi: {h.tantargy}", f"{diak}: {h.tantargy} házi, határidő {szep_datum(h.hatarido, ma)}" + (f" – {' '.join(h.szoveg.split())[:120]}" if h.szoveg else ""), h.as_dict()))

        for o in self._ujak(TIPUS_ELMARADT, ((o.uid, o) for o in a.orak if o.elmaradt and o.nap >= ma)):
            esemenyek.append((TIPUS_ELMARADT, f"Elmarad: {o.tantargy}", f"{diak}: elmarad {ora_szoveg(o)} – {o.tantargy}", o.as_dict()))

        for o in self._ujak(TIPUS_HELYETTESITES, ((f"{o.uid}|{o.helyettes}", o) for o in a.orak if o.helyettes and not o.elmaradt and o.nap >= ma)):
            esemenyek.append((TIPUS_HELYETTESITES, f"Helyettesítés: {o.tantargy}", f"{diak}: {ora_szoveg(o)} {o.tantargy} – helyettesít: {o.helyettes}", o.as_dict()))

        if a.uzenetek_elerheto:
            for u in self._ujak(TIPUS_UZENET, ((u.uid, u) for u in a.uzenetek)):
                esemenyek.append((TIPUS_UZENET, "Új Kréta üzenet", f"{diak}: {u.targy}" + (f" ({u.kuldo})" if u.kuldo else ""), u.as_dict()))

        self.store.mentes()
        for tipus, cim, uzenet, adat in esemenyek:
            self.hass.bus.async_fire(
                EVENT_OKOS_KRETA,
                {
                    "entry_id": self.config_entry.entry_id,
                    "diak": diak,
                    "tipus": tipus,
                    "cim": cim,
                    "uzenet": uzenet,
                    "adat": adat,
                },
            )

    # ------------------------------------------------------------------ lekérdezés (action)

    def nap_osszefoglalo(self, nap_: date) -> dict[str, Any]:
        a = self.data
        if a is None:
            return {"diak": self.diak, "elerheto": False}
        orak = a.napi_orak(nap_)
        return {
            "diak": self.diak,
            "datum": nap_.isoformat(),
            "tanitasi_nap": bool(orak),
            "elso_ora": orak[0].kezdet.strftime("%H:%M") if orak else None,
            "utolso_ora_vege": orak[-1].veg.strftime("%H:%M") if orak else None,
            "orak": [o.as_dict() for o in a.napi_orak(nap_, elmaradtakkal=True)],
            "dolgozatok": [d.as_dict() for d in a.napi_dolgozatok(nap_)],
            "hazik_hatarido": [h.as_dict() for h in a.hazik if h.hatarido == nap_ and not h.megoldva],
            "valtozasok": [o.as_dict() for o in a.napi_valtozasok(nap_)],
        }


"""Okos Kréta – e-Kréta kliens.

Saját, független implementáció. Lényeg:
- minden belépésnél friss, véletlen PKCE kulcspár, nonce és state,
- minden tanulónak saját süti-tár (nem a HA közös munkamenete),
- a teljes belépések sorba vannak állítva, így több gyerek nem akad össze,
- a hozzáférési token lejárata előtt magától frissít.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlparse

from aiohttp import ClientError, ClientResponse, ClientSession, ClientTimeout

_LOGGER = logging.getLogger(__name__)

IDP = "https://idp.e-kreta.hu"
TOKEN_URL = f"{IDP}/connect/token"
LOGIN_URL = f"{IDP}/account/login"
CLIENT_ID = "kreta-ellenorzo-student-mobile-ios"
REDIRECT_URI = "https://mobil.e-kreta.hu/ellenorzo-student/prod/oauthredirect"
SCOPE = " ".join(
    (
        "openid",
        "email",
        "offline_access",
        "kreta-ellenorzo-webapi.public",
        "kreta-eugyintezes-webapi.public",
        "kreta-fileservice-webapi.public",
        "kreta-mobile-global-webapi.public",
        "kreta-dkt-webapi.public",
        "kreta-ier-webapi.public",
    )
)
UZENETEK_URL = "https://eugyintezes.e-kreta.hu/api/v1/kommunikacio/postaladaelemek/sajat"
INTEZMENY_LISTA_URL = "https://kretaglobalmobileapi2.ekreta.hu/api/v3/Institute"
INTEZMENY_API_KEY = "7856d350-1fda-45f5-822d-e1a2f3f1acf0"

BROWSER_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
TIMEOUT = ClientTimeout(total=30)

# A Kréta maximum ennyi napot ad ki egy kérésben (biztonsági ráhagyással):
# HaziFeladatok, Mulasztasok: max. 3 hét  -> 14 nap
# OrarendElemek, Ertekelesek, BejelentettSzamonkeresek: max. 1 hónap -> 28 nap
HAROM_HET_NAP = 14
HONAP_NAP = 28
MAX_REDIRECT = 6

_TOKEN_INPUT_RE = re.compile(r"<input[^>]*__RequestVerificationToken[^>]*>", re.IGNORECASE)
_VALUE_RE = re.compile(r'value="([^"]+)"', re.IGNORECASE)

# Teljes (jelszavas) belépésből egyszerre csak egy fusson, akárhány gyerek van.
_LOGIN_LOCKS: dict[int, asyncio.Lock] = {}


def _login_lock() -> asyncio.Lock:
    loop_id = id(asyncio.get_running_loop())
    if loop_id not in _LOGIN_LOCKS:
        _LOGIN_LOCKS.clear()
        _LOGIN_LOCKS[loop_id] = asyncio.Lock()
    return _LOGIN_LOCKS[loop_id]


class KretaError(Exception):
    """Általános Kréta hiba."""


class KretaConnectionError(KretaError):
    """Nem érhető el a Kréta."""


class KretaAuthError(KretaError):
    """Hibás belépési adatok vagy elutasított token."""


class KretaTiltottError(KretaConnectionError):
    """Az iskola ehhez az adathoz nem ad hozzáférést (403) – nem jelszóhiba."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def uj_pkce() -> tuple[str, str]:
    """Új PKCE kulcspár: (verifier, S256 challenge)."""
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def verification_token(html: str) -> str:
    """Kiszedi az ASP.NET CSRF tokent a belépő oldalból (attribútum-sorrendtől függetlenül)."""
    tag = _TOKEN_INPUT_RE.search(html)
    if tag:
        value = _VALUE_RE.search(tag.group(0))
        if value:
            return value.group(1)
    raise KretaAuthError("Nem található a belépő oldal ellenőrző tokenje")


TokenSaver = Callable[[dict[str, Any]], Awaitable[None]]


class KretaClient:
    """Egy tanulói fiók kliense."""

    def __init__(
        self,
        session: ClientSession,
        klik: str,
        felhasznalo: str,
        jelszo: str,
        tokens: dict[str, Any] | None = None,
        token_saver: TokenSaver | None = None,
    ) -> None:
        self._session = session
        self.klik = klik.strip().lower()
        self._felhasznalo = felhasznalo.strip()
        self._jelszo = jelszo
        self._refresh_token: str | None = (tokens or {}).get("refresh_token")
        self._access_token: str | None = None
        self._lejarat = 0.0
        self._token_saver = token_saver
        self._auth_lock = asyncio.Lock()

    # ------------------------------------------------------------------ auth

    @property
    def _api(self) -> str:
        return f"https://{self.klik}.e-kreta.hu/ellenorzo/v3"

    async def async_bejelentkezes(self, teljes: bool = False) -> None:
        """Gondoskodik az érvényes hozzáférési tokenről."""
        async with self._auth_lock:
            if not teljes and self._access_token and time.monotonic() < self._lejarat - 60:
                return
            if not teljes and self._refresh_token:
                try:
                    await self._token_frissites()
                    return
                except KretaAuthError:
                    _LOGGER.info("%s: a frissítő token lejárt, teljes belépés jön", self.klik)
                    self._refresh_token = None
            async with _login_lock():
                await self._teljes_belepes()

    async def _token_tarolasa(self, payload: dict[str, Any]) -> None:
        if "access_token" not in payload:
            raise KretaAuthError("A Kréta nem adott hozzáférési tokent")
        self._access_token = payload["access_token"]
        self._lejarat = time.monotonic() + float(payload.get("expires_in") or 1800)
        if payload.get("refresh_token"):
            self._refresh_token = payload["refresh_token"]
            if self._token_saver:
                await self._token_saver({"refresh_token": self._refresh_token})

    async def _token_frissites(self) -> None:
        data = {
            "refresh_token": self._refresh_token,
            "institute_code": self.klik,
            "client_id": CLIENT_ID,
            "grant_type": "refresh_token",
        }
        try:
            async with self._session.post(TOKEN_URL, data=data, timeout=TIMEOUT) as resp:
                if resp.status in (400, 401, 403):
                    raise KretaAuthError(f"Token frissítés elutasítva ({resp.status})")
                if resp.status >= 400:
                    raise KretaConnectionError(f"Token frissítés hiba ({resp.status})")
                payload = await resp.json(content_type=None)
        except ClientError as err:
            raise KretaConnectionError("A Kréta belépési szerver nem érhető el") from err
        await self._token_tarolasa(payload)

    async def _teljes_belepes(self) -> None:
        """Jelszavas belépés a Kréta webes belépőjén át, saját PKCE-vel."""
        verifier, challenge = uj_pkce()
        state = secrets.token_urlsafe(16)
        query = urlencode(
            {
                "prompt": "login",
                "nonce": secrets.token_urlsafe(32),
                "response_type": "code",
                "code_challenge_method": "S256",
                "scope": SCOPE,
                "code_challenge": challenge,
                "redirect_uri": REDIRECT_URI,
                "client_id": CLIENT_ID,
                "state": state,
                "suppressed_prompt": "login",
            },
            quote_via=quote,
        )
        return_url = f"/connect/authorize/callback?{query}"
        login_page = f"{IDP}/Account/Login?{urlencode({'ReturnUrl': return_url}, quote_via=quote)}"
        headers = {"User-Agent": BROWSER_UA}

        # Saját süti-tár: minden belépés tiszta lappal indul.
        self._session.cookie_jar.clear()
        try:
            async with self._session.get(login_page, headers=headers, timeout=TIMEOUT) as resp:
                if resp.status >= 400:
                    raise KretaConnectionError(f"A belépő oldal hibát adott ({resp.status})")
                csrf = verification_token(await resp.text())

            form = {
                "ReturnUrl": return_url,
                "IsTemporaryLogin": "False",
                "UserName": self._felhasznalo,
                "Password": self._jelszo,
                "InstituteCode": self.klik,
                "loginType": "InstituteLogin",
                "__RequestVerificationToken": csrf,
            }
            async with self._session.post(
                LOGIN_URL, data=form, headers=headers, allow_redirects=False, timeout=TIMEOUT
            ) as resp:
                if resp.status >= 500:
                    raise KretaConnectionError(f"A belépés szerverhibát adott ({resp.status})")
                if resp.status >= 400:
                    raise KretaAuthError(f"A belépést elutasította a Kréta ({resp.status})")
                next_url = resp.headers.get("Location") if resp.status in (301, 302, 303) else None

            # A szerver vagy a callback-re irányít, vagy (régi viselkedés) nekünk kell odamenni.
            url = urljoin(IDP, next_url) if next_url else f"{IDP}{return_url}"
            code = None
            for _ in range(MAX_REDIRECT):
                if url.startswith(REDIRECT_URI):
                    params = parse_qs(urlparse(url).query)
                    if params.get("state", [state])[0] != state:
                        raise KretaAuthError("A belépés state értéke nem egyezik")
                    code = (params.get("code") or [None])[0]
                    break
                async with self._session.get(
                    url, headers=headers, allow_redirects=False, timeout=TIMEOUT
                ) as resp:
                    location = resp.headers.get("Location")
                    if resp.status not in (301, 302, 303) or not location:
                        # Visszadobott a belépő oldalra = rossz azonosító/jelszó.
                        raise KretaAuthError("Hibás felhasználónév vagy jelszó")
                    url = urljoin(str(resp.url), location)
            if not code:
                raise KretaAuthError("Nem jött belépési kód a Krétától")

            token_form = {
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": REDIRECT_URI,
                "client_id": CLIENT_ID,
                "grant_type": "authorization_code",
            }
            async with self._session.post(TOKEN_URL, data=token_form, timeout=TIMEOUT) as resp:
                if resp.status >= 400:
                    raise KretaAuthError(f"A tokencsere elbukott ({resp.status})")
                payload = await resp.json(content_type=None)
        except ClientError as err:
            raise KretaConnectionError("A Kréta belépési szerver nem érhető el") from err
        finally:
            # A jelszavas munkamenet sütijei nem kellenek tovább.
            self._session.cookie_jar.clear()
        await self._token_tarolasa(payload)
        _LOGGER.debug("%s: teljes belépés sikeres", self.klik)

    # ------------------------------------------------------------------ http

    async def _get(self, url: str, params: dict[str, Any] | None = None, *, ujra: bool = True) -> Any:
        await self.async_bejelentkezes()
        headers = {"Authorization": f"Bearer {self._access_token}"}
        try:
            async with self._session.get(url, params=params, headers=headers, timeout=TIMEOUT) as resp:
                if resp.status in (401, 403):
                    if ujra:
                        self._access_token = None
                        return await self._get(url, params, ujra=False)
                    if resp.status == 401:
                        raise KretaAuthError("A Kréta elutasította a belépést (401)")
                    raise KretaTiltottError(f"A Kréta ehhez nem ad hozzáférést (403): {url.rsplit('/', 1)[-1]}")
                if resp.status >= 400:
                    szoveg = (await resp.text())[:300]
                    raise KretaConnectionError(
                        f"Kréta hiba {resp.status}: {url.rsplit('/', 1)[-1]} {params or ''} {szoveg}"
                    )
                return await self._json(resp)
        except ClientError as err:
            raise KretaConnectionError(f"A Kréta nem érhető el ({url.rsplit('/', 1)[-1]})") from err
        except asyncio.TimeoutError as err:
            raise KretaConnectionError("A Kréta nem válaszolt időben") from err

    @staticmethod
    async def _json(resp: ClientResponse) -> Any:
        try:
            return await resp.json(content_type=None)
        except ValueError as err:
            raise KretaConnectionError("A Kréta nem JSON választ adott (karbantartás?)") from err

    async def _sajat(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return await self._get(f"{self._api}/Sajat/{path}", params)

    @staticmethod
    def _tartomany(tol: date, ig: date) -> dict[str, str]:
        return {"datumTol": tol.isoformat(), "datumIg": ig.isoformat()}

    async def _darabokban(self, path: str, tol: date, ig: date, napok: int) -> list[dict[str, Any]]:
        """A Kréta végpontonként max. intervallumot enged (3 hét / 1 hónap).

        Ezért legfeljebb `napok` napos darabokban kérjük, és Uid alapján
        összefésüljük, hogy egy elem se legyen kétszer.
        """
        osszes: list[dict[str, Any]] = []
        latott: set[str] = set()
        eleje = tol
        while eleje <= ig:
            vege = min(eleje + timedelta(days=napok - 1), ig)
            for elem in await self._sajat(path, self._tartomany(eleje, vege)) or []:
                uid = elem.get("Uid") if isinstance(elem, dict) else None
                if uid is not None:
                    if uid in latott:
                        continue
                    latott.add(uid)
                osszes.append(elem)
            eleje = vege + timedelta(days=1)
        return osszes

    # ------------------------------------------------------------------ végpontok

    async def tanulo_adatlap(self) -> dict[str, Any]:
        return await self._sajat("TanuloAdatlap") or {}

    async def tovabbi_adatok(self) -> dict[str, Any]:
        """Nem minden iskola engedi (egyes iskolák 403-at adnak) – ilyenkor üres."""
        try:
            return await self._sajat("TanuloAdatlap/TovabbiAdatok") or {}
        except KretaError as err:
            _LOGGER.debug("%s: további adatok nem elérhetők: %s", self.klik, err)
            return {}

    async def orarend(self, tol: date, ig: date) -> list[dict[str, Any]]:
        return await self._darabokban("OrarendElemek", tol, ig, HONAP_NAP)

    async def szamonkeresek(self, tol: date, ig: date) -> list[dict[str, Any]]:
        return await self._darabokban("BejelentettSzamonkeresek", tol, ig, HONAP_NAP)

    async def hazi_feladatok(self, tol: date, ig: date) -> list[dict[str, Any]]:
        return await self._darabokban("HaziFeladatok", tol, ig, HAROM_HET_NAP)

    async def ertekelesek(self, tol: date, ig: date) -> list[dict[str, Any]]:
        return await self._darabokban("Ertekelesek", tol, ig, HONAP_NAP)

    async def mulasztasok(self, tol: date, ig: date) -> list[dict[str, Any]]:
        return await self._darabokban("Mulasztasok", tol, ig, HAROM_HET_NAP)

    async def feljegyzesek(self) -> list[dict[str, Any]]:
        return await self._sajat("Feljegyzesek") or []

    async def tanev_rendje(self) -> list[dict[str, Any]]:
        return await self._sajat("Intezmenyek/TanevRendjeElemek") or []

    async def uzenetek(self) -> list[dict[str, Any]]:
        return await self._get(UZENETEK_URL) or []


async def iskolak_listaja(session: ClientSession) -> list[dict[str, str]]:
    """Nyilvános iskolalista. Hiba esetén üres lista (akkor kézzel kell KLIK-et megadni)."""
    try:
        async with session.get(
            INTEZMENY_LISTA_URL, headers={"apiKey": INTEZMENY_API_KEY}, timeout=TIMEOUT
        ) as resp:
            if resp.status != 200:
                _LOGGER.debug("Iskolalista nem elérhető (%s)", resp.status)
                return []
            data = await resp.json(content_type=None)
    except (ClientError, asyncio.TimeoutError, ValueError) as err:
        _LOGGER.debug("Iskolalista hiba: %s", err)
        return []
    iskolak = []
    for item in data or []:
        kod = item.get("instituteCode")
        nev = item.get("name")
        if kod and nev:
            iskolak.append({"klik": str(kod).lower(), "nev": str(nev).strip(), "varos": str(item.get("city") or "").strip()})
    return iskolak
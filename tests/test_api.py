"""Belépés és HTTP réteg tesztjei (mockolt Kréta szerverrel)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import re
from urllib.parse import parse_qs, urlparse

import pytest
from aiohttp import ClientSession, CookieJar
from aioresponses import CallbackResult, aioresponses

from custom_components.okos_kreta import api

LOGIN_PAGE = re.compile(r"^https://idp\.e-kreta\.hu/Account/Login\?ReturnUrl=.*")
CALLBACK = re.compile(r"^https://idp\.e-kreta\.hu/connect/authorize/callback\?.*")
API = "https://klik012345001.e-kreta.hu/ellenorzo/v3/Sajat"
HTML = '<form><input type="hidden" value="CSRF123" name="__RequestVerificationToken" /></form>'


class IdpSzimulator:
    """Egy valósághű IDP: ellenőrzi a jelszót, a state-et és a PKCE-t."""

    def __init__(self, jo_jelszo: str = "titok") -> None:
        self.jo_jelszo = jo_jelszo
        self.challenge: str | None = None
        self.belepve = False
        self.aktiv = 0
        self.max_aktiv = 0
        self.form: dict | None = None
        self.ervenyes_rt = {"JO_RT"}
        self.szamlalo = 0

    async def login_oldal(self, url, **kwargs):
        self.aktiv += 1
        self.max_aktiv = max(self.max_aktiv, self.aktiv)
        await asyncio.sleep(0.01)
        return_url = parse_qs(urlparse(str(url)).query)["ReturnUrl"][0]
        self.challenge = parse_qs(urlparse(return_url).query)["code_challenge"][0]
        return CallbackResult(status=200, body=HTML)

    def login_post(self, url, **kwargs):
        self.form = kwargs["data"]
        assert self.form["__RequestVerificationToken"] == "CSRF123"
        if self.form["Password"] != self.jo_jelszo:
            return CallbackResult(status=200, body=HTML)  # vissza a belépőre
        self.belepve = True
        return CallbackResult(status=302, headers={"Location": self.form["ReturnUrl"]})

    def callback(self, url, **kwargs):
        if not self.belepve:
            return CallbackResult(status=302, headers={"Location": "/Account/Login?x=1"})
        state = parse_qs(urlparse(str(url)).query)["state"][0]
        return CallbackResult(
            status=302, headers={"Location": f"{api.REDIRECT_URI}?code=KOD&state={state}"}
        )

    def token(self, url, **kwargs):
        data = kwargs["data"]
        self.aktiv -= 1
        if data["grant_type"] == "authorization_code":
            assert data["code"] == "KOD"
            ellenorzo = base64.urlsafe_b64encode(hashlib.sha256(data["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            assert ellenorzo == self.challenge, "PKCE nem egyezik"
            return CallbackResult(payload={"access_token": "AT", "refresh_token": "RT", "expires_in": 1800})
        if data["refresh_token"] in self.ervenyes_rt:
            self.ervenyes_rt.discard(data["refresh_token"])  # rotáció: a régi token elhasználódik
            self.szamlalo += 1
            uj = f"RT{self.szamlalo + 1}"
            self.ervenyes_rt.add(uj)
            return CallbackResult(payload={"access_token": f"AT{self.szamlalo + 1}", "refresh_token": uj, "expires_in": 1800})
        return CallbackResult(status=400, payload={"error": "invalid_grant"})

    def regisztral(self, m: aioresponses, ismetles: bool = True) -> None:
        m.get(LOGIN_PAGE, callback=self.login_oldal, repeat=ismetles)
        m.post(api.LOGIN_URL, callback=self.login_post, repeat=ismetles)
        m.get(CALLBACK, callback=self.callback, repeat=ismetles)
        m.get(re.compile(r"^https://idp\.e-kreta\.hu/Account/Login\?x=1"), status=200, body=HTML, repeat=ismetles)
        m.post(api.TOKEN_URL, callback=self.token, repeat=ismetles)


@pytest.fixture
async def session():
    s = ClientSession(cookie_jar=CookieJar())
    yield s
    await s.close()


async def test_teljes_belepes_pkce_es_state(session):
    idp = IdpSzimulator()
    mentett = {}

    async def saver(t):
        mentett.update(t)

    with aioresponses() as m:
        idp.regisztral(m)
        c = api.KretaClient(session, "KLIK012345001", " 71234567890 ", "titok", token_saver=saver)
        await c.async_bejelentkezes()
    assert c._access_token == "AT"
    assert mentett == {"refresh_token": "RT"}
    assert idp.form["UserName"] == "71234567890" and idp.form["InstituteCode"] == "klik012345001"


async def test_minden_belepes_uj_pkce():
    a, b = api.uj_pkce(), api.uj_pkce()
    assert a != b and len(a[0]) >= 43


async def test_rossz_jelszo(session):
    idp = IdpSzimulator()
    with aioresponses() as m:
        idp.regisztral(m)
        c = api.KretaClient(session, "klik012345001", "u", "ROSSZ")
        with pytest.raises(api.KretaAuthError):
            await c.async_bejelentkezes()


async def test_frissito_token_es_401_ujraprobalas(session):
    idp = IdpSzimulator()
    with aioresponses() as m:
        idp.regisztral(m)
        c = api.KretaClient(session, "klik012345001", "u", "titok", tokens={"refresh_token": "JO_RT"})
        m.get(f"{API}/TanuloAdatlap", status=401)
        m.get(f"{API}/TanuloAdatlap", payload={"Nev": "X"})
        adat = await c.tanulo_adatlap()
    assert adat == {"Nev": "X"}
    assert idp.form is None  # jelszavas belépés nem kellett
    assert idp.szamlalo == 2  # 401 után újra frissített


async def test_lejart_frissito_tokennel_jelszavas_belepes(session):
    idp = IdpSzimulator()
    with aioresponses() as m:
        idp.regisztral(m)
        c = api.KretaClient(session, "klik012345001", "u", "titok", tokens={"refresh_token": "REGI"})
        await c.async_bejelentkezes()
    assert c._access_token == "AT" and idp.form is not None


async def test_tobb_gyerek_belepese_sorban_fut():
    """Három gyerek egyszerre lép be: az IDP felé soha nem fut két belépés párhuzamosan."""
    idp = IdpSzimulator()
    sessionok = [ClientSession(cookie_jar=CookieJar()) for _ in range(3)]
    try:
        with aioresponses() as m:
            idp.regisztral(m)
            kliensek = [api.KretaClient(s, "klik012345001", f"u{i}", "titok") for i, s in enumerate(sessionok)]
            await asyncio.gather(*(k.async_bejelentkezes() for k in kliensek))
        assert idp.max_aktiv == 1
        assert all(k._access_token == "AT" for k in kliensek)
    finally:
        for s in sessionok:
            await s.close()


async def test_karbantartas_html(session):
    with aioresponses() as m:
        c = api.KretaClient(session, "klik012345001", "u", "p")
        c._access_token, c._lejarat = "AT", 10**12
        m.get(f"{API}/Feljegyzesek", status=200, body="<html>Karbantartás</html>")
        with pytest.raises(api.KretaConnectionError):
            await c.feljegyzesek()
        m.get(f"{API}/Feljegyzesek", status=503)
        with pytest.raises(api.KretaConnectionError):
            await c.feljegyzesek()


async def test_szamonkeresek_honaponkent(session):
    from datetime import date

    with aioresponses() as m:
        c = api.KretaClient(session, "klik012345001", "u", "p")
        c._access_token, c._lejarat = "AT", 10**12
        url = re.compile(rf"^{re.escape(API)}/BejelentettSzamonkeresek\?.*")
        kert: list[tuple[date, date]] = []

        def cb(u, **kwargs):
            q = u.query
            tol, ig = date.fromisoformat(q["datumTol"]), date.fromisoformat(q["datumIg"])
            kert.append((tol, ig))
            # minden darab ugyanazt a közös elemet is visszaadja -> Uid szerint egyszer kell szerepelnie
            return CallbackResult(payload=[{"Uid": f"d-{tol}"}, {"Uid": "kozos"}])

        m.get(url, callback=cb, repeat=True)
        out = await c.szamonkeresek(date(2026, 11, 20), date(2027, 1, 10))
    # 52 nap -> két, legfeljebb 28 napos kérés, hézag és átfedés nélkül
    assert kert == [(date(2026, 11, 20), date(2026, 12, 17)), (date(2026, 12, 18), date(2027, 1, 10))]
    assert all((ig - tol).days < 28 for tol, ig in kert)
    assert sorted(e["Uid"] for e in out) == ["d-2026-11-20", "d-2026-12-18", "kozos"]


async def test_iskolalista(session):
    with aioresponses() as m:
        m.get(api.INTEZMENY_LISTA_URL, payload=[{"instituteCode": "KLIK1", "name": " Arany ", "city": "Szeged"}, {"name": "hiányos"}])
        out = await api.iskolak_listaja(session)
        assert out == [{"klik": "klik1", "nev": "Arany", "varos": "Szeged"}]
        m.get(api.INTEZMENY_LISTA_URL, status=404)
        assert await api.iskolak_listaja(session) == []


def test_csrf_token_attributum_sorrend():
    assert api.verification_token('<input name="__RequestVerificationToken" type="hidden" value="A1" />') == "A1"
    assert api.verification_token(HTML) == "CSRF123"
    with pytest.raises(api.KretaAuthError):
        api.verification_token("<html></html>")

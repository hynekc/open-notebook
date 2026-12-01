"""Služba přístup – hlídání práv mezi nginx a API Open Notebooku.

Každý požadavek na /api/* projde:
  1. ověřením, že přišel přes nginx (PRISTUP_TOKEN) a kdo je přihlášený,
  2. vyhledáním pravidla pro adresu (pravidla.py; co není v tabulce, je zakázané),
  3. kontrolou práv k sešitu / zdroji / poznámce / chatu / epizodě,
  4. předáním do API Open Notebooku s heslem, které prohlížeč nezná,
  5. případným vyfiltrováním odpovědi (seznamy, výsledky hledání).

Zásady:
  - Každý uživatel má vlastní prostor. Co vytvoří, patří jemu.
  - Cizí sešit vidí jen ten, komu ho vlastník zpřístupnil (editor / čtenář),
    a jen uživatel, který má účet (aspoň jednou se přihlásil).
  - Vlastnictví se nepřevádí, správce aplikace do cizích sešitů nevidí.
  - Co pro uživatele není vidět, vrací 404 (neprozradí se, že to existuje).
"""

from __future__ import annotations

import json
import logging
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import pravidla
from .nastaveni import Nastaveni
from .uloziste import REZIMY, ROLE_PORADI, SDILECI_ROLE, Uloziste
from .upstream import ChybaApi, Podcasty, Upstream, normalizuj_id

log = logging.getLogger("pristup")

EMAIL_RE = re.compile(r"^[^@\s]{1,128}@[^@\s]{1,255}$")
# Hlavičky, které se do API Open Notebooku nepředávají
NEPREDAVAT = {
    "host",
    "authorization",
    "cookie",
    "connection",
    "keep-alive",
    "transfer-encoding",
    "upgrade",
    "proxy-authorization",
    "te",
    "trailer",
    "content-length",
    "x-pristup-token",
    "x-auth-request-email",
    "x-auth-request-user",
    "x-auth-request-groups",
    "x-auth-request-preferred-username",
}
NEVRACET = {
    "connection",
    "keep-alive",
    "transfer-encoding",
    "content-length",
    "content-encoding",
}
MAX_SESITU_V_HLEDANI = 50  # limit notebook_ids v API Open Notebooku


class Odmitnuto(Exception):
    def __init__(self, stav: int, text: str) -> None:
        super().__init__(text)
        self.stav = stav
        self.text = text


def nenalezeno() -> Odmitnuto:
    return Odmitnuto(404, "Not found")


def nedostatecna_prava(co: str) -> Odmitnuto:
    return Odmitnuto(403, f"Insufficient permissions: {co}")


@dataclass(frozen=True)
class Uzivatel:
    email: str
    spravce: bool


# ---------------------------------------------------------------------------
# Práva
# ---------------------------------------------------------------------------


class Prava:
    """Výpočet rolí pro jednoho uživatele během jednoho požadavku."""

    def __init__(self, sluzba: "Sluzba", uzivatel: Uzivatel) -> None:
        self.s = sluzba
        self.u = uzivatel
        self._role: dict[str, str] | None = None

    # -- sešity --

    async def role_sesitu(self) -> dict[str, str]:
        """Všechny sešity, ke kterým má uživatel přístup -> role."""
        if self._role is not None:
            return self._role
        vsechny = await self.s.api.vsechny_sesity()
        vlastnici = self.s.db.vlastnici("sesit")
        sdilene = self.s.db.sdilene_role(self.u.email, frozenset())
        role: dict[str, str] = {}
        for sesit in vsechny:
            vlastnik = vlastnici.get(sesit, self.s.n.vychozi_vlastnik)
            if vlastnik == self.u.email:
                role[sesit] = "vlastnik"
            elif sesit in sdilene:
                role[sesit] = sdilene[sesit]
        self._role = role
        return role

    async def role(self, sesit: str) -> str | None:
        return (await self.role_sesitu()).get(normalizuj_id(sesit, "notebook"))

    async def vyzaduj_sesit(self, sesit: str, minimalne: str) -> str:
        r = await self.role(sesit)
        if r is None:
            raise nenalezeno()
        if ROLE_PORADI[r] < ROLE_PORADI[minimalne]:
            raise nedostatecna_prava(f"notebook requires {minimalne}")
        return r

    # -- zdroje --

    def je_autor(self, objekt: str, typ: str) -> bool:
        autor = self.s.db.vlastnik(objekt)
        return (autor or self.s.n.vychozi_vlastnik) == self.u.email

    async def sesity_zdroje(self, zdroj: str) -> list[str]:
        """Přístupné sešity, ve kterých zdroj je."""
        vysledek = []
        for sesit in await self.role_sesitu():
            if zdroj in await self.s.api.zdroje_sesitu(sesit):
                vysledek.append(sesit)
        return vysledek

    async def role_zdroje(self, zdroj: str) -> str | None:
        zdroj = normalizuj_id(zdroj, "source")
        nejvyssi: str | None = "vlastnik" if self.je_autor(zdroj, "zdroj") else None
        role = await self.role_sesitu()
        for sesit in await self.sesity_zdroje(zdroj):
            r = role[sesit]
            if nejvyssi is None or ROLE_PORADI[r] > ROLE_PORADI[nejvyssi]:
                nejvyssi = r
        return nejvyssi

    async def vyzaduj_zdroj(self, zdroj: str, minimalne: str) -> str:
        r = await self.role_zdroje(zdroj)
        if r is None:
            raise nenalezeno()
        if ROLE_PORADI[r] < ROLE_PORADI[minimalne]:
            raise nedostatecna_prava(f"source requires {minimalne}")
        return r

    # -- poznámky --

    async def role_poznamky(self, poznamka: str) -> str | None:
        poznamka = normalizuj_id(poznamka, "note")
        nejvyssi: str | None = None
        for sesit, r in (await self.role_sesitu()).items():
            if poznamka in await self.s.api.poznamky_sesitu(sesit):
                if nejvyssi is None or ROLE_PORADI[r] > ROLE_PORADI[nejvyssi]:
                    nejvyssi = r
        if nejvyssi is None and self.je_autor(poznamka, "poznamka"):
            # Autor má ke své poznámce přístup vždy (i když je v sešitu, který
            # mu mezitím přestal být sdílený) – je to jeho obsah
            nejvyssi = "vlastnik"
        return nejvyssi

    async def vyzaduj_poznamku(self, poznamka: str, minimalne: str) -> str:
        r = await self.role_poznamky(poznamka)
        if r is None:
            raise nenalezeno()
        if ROLE_PORADI[r] < ROLE_PORADI[minimalne]:
            raise nedostatecna_prava(f"note requires {minimalne}")
        return r

    # -- soukromé objekty (chaty, epizody, úlohy) --

    def vyzaduj_svuj(self, objekt: str, vychozi_vlastnik: bool = True) -> None:
        autor = self.s.db.vlastnik(objekt)
        if autor is None and vychozi_vlastnik:
            autor = self.s.n.vychozi_vlastnik
        if autor != self.u.email:
            raise nenalezeno()


# ---------------------------------------------------------------------------
# Služba
# ---------------------------------------------------------------------------

Obsluha = Callable[
    ["Sluzba", Request, Uzivatel, Prava, dict[str, str]], Awaitable[Response]
]
OBSLUHY: dict[str, Obsluha] = {}


def obsluha(nazev: str) -> Callable[[Obsluha], Obsluha]:
    def registruj(funkce: Obsluha) -> Obsluha:
        OBSLUHY[nazev] = funkce
        return funkce

    return registruj


def chyba(stav: int, text: str) -> JSONResponse:
    return JSONResponse({"detail": text}, status_code=stav)


def najdi_ulohy(data: Any) -> set[str]:
    """ID úloh (command_id / job_id) v odpovědi API."""
    nalezene: set[str] = set()
    polozky = data if isinstance(data, list) else [data]
    for polozka in polozky:
        if isinstance(polozka, dict):
            for klic in ("command_id", "job_id"):
                hodnota = polozka.get(klic)
                if isinstance(hodnota, str) and hodnota:
                    nalezene.add(normalizuj_id(hodnota, "command"))
    return nalezene


class Sluzba:
    def __init__(
        self,
        nastaveni: Nastaveni,
        klient: httpx.AsyncClient,
        uloziste: Uloziste,
        podcasty: Podcasty | None = None,
    ) -> None:
        self.n = nastaveni
        self.klient = klient
        self.api = Upstream(nastaveni, klient)
        self.db = uloziste
        self.podcasty = podcasty or Podcasty(nastaveni, klient)
        # progress_id generování poznámky -> e-mail toho, kdo ho spustil
        self.prubehy: dict[str, str] = {}

    # -- identita --

    def uzivatel(self, request: Request) -> Uzivatel:
        if not self.n.token or request.headers.get("x-pristup-token") != self.n.token:
            raise Odmitnuto(401, "Request did not come through the access proxy")
        email = (request.headers.get("x-auth-request-email") or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise Odmitnuto(401, "Not signed in")
        return Uzivatel(email=email, spravce=email in self.n.spravci)

    # -- předání do API --

    async def predej(
        self,
        request: Request,
        telo: bytes | None = None,
        params: list[tuple[str, str]] | None = None,
    ) -> httpx.Response:
        hlavicky = {
            k: v for k, v in request.headers.items() if k.lower() not in NEPREDAVAT
        }
        hlavicky.update(self.api.hlavicky())
        if telo is None:
            telo = await request.body()
        dotaz = self.klient.build_request(
            request.method,
            self.n.api_url + request.url.path,
            params=tuple(
                params if params is not None else request.query_params.multi_items()
            ),
            content=telo,
            headers=hlavicky,
            timeout=httpx.Timeout(600.0, connect=10.0),
        )
        odpoved = await self.klient.send(dotaz, stream=True)
        if request.method not in ("GET", "HEAD"):
            self.api.vyprazdni()
        return odpoved

    @staticmethod
    def proud(odpoved: httpx.Response) -> StreamingResponse:
        hlavicky = {
            k: v for k, v in odpoved.headers.items() if k.lower() not in NEVRACET
        }
        return StreamingResponse(
            odpoved.aiter_raw(),
            status_code=odpoved.status_code,
            headers=hlavicky,
            background=BackgroundTask(odpoved.aclose),
        )

    async def predej_json(
        self,
        request: Request,
        telo: bytes | None = None,
        params: list[tuple[str, str]] | None = None,
    ) -> tuple[httpx.Response, Any]:
        odpoved = await self.predej(request, telo, params)
        try:
            obsah = await odpoved.aread()
        finally:
            await odpoved.aclose()
        try:
            data = json.loads(obsah) if obsah else None
        except ValueError:
            data = None
        return odpoved, data

    @staticmethod
    def json_odpoved(odpoved: httpx.Response, data: Any) -> Response:
        return JSONResponse(data, status_code=odpoved.status_code)

    def zapis_ulohy(self, uzivatel: Uzivatel, data: Any) -> None:
        for uloha in najdi_ulohy(data):
            self.db.zapis_vlastnika(uloha, "uloha", uzivatel.email)

    async def predej_a_zapis_ulohy(
        self, request: Request, uzivatel: Uzivatel, telo: bytes | None = None
    ) -> Response:
        odpoved, data = await self.predej_json(request, telo)
        if odpoved.status_code < 300:
            self.zapis_ulohy(uzivatel, data)
        return self.json_odpoved(odpoved, data)

    # -- vstupní bod --

    async def zpracuj(self, request: Request) -> Response:
        try:
            uzivatel = self.uzivatel(request)
            self.db.zapis_znameho(uzivatel.email, "uzivatel")
            if request.url.path.startswith("/api/pristup/"):
                return await self.vlastni_api(request, uzivatel)
            nalez = pravidla.najdi(request.method, request.url.path)
            if nalez is None:
                log.warning(
                    "Bez pravidla (zakázáno): %s %s", request.method, request.url.path
                )
                return chyba(
                    403, "This API endpoint is not enabled by the access rules"
                )
            pravidlo, parametry = nalez
            if pravidlo.druh == pravidla.ZAKAZANO:
                return chyba(403, "This API endpoint is disabled")
            if pravidlo.druh == pravidla.SPRAVCE and not uzivatel.spravce:
                return chyba(403, "Only an administrator can do this")
            if pravidlo.druh in (pravidla.VSICHNI, pravidla.SPRAVCE):
                return self.proud(await self.predej(request))
            return await OBSLUHY[pravidlo.druh](
                self, request, uzivatel, Prava(self, uzivatel), parametry
            )
        except Odmitnuto as e:
            return chyba(e.stav, e.text)
        except ChybaApi as e:
            log.error("API Open Notebooku vrátilo %s: %s", e.stav, e.text)
            return chyba(502, "Open Notebook API error")
        except httpx.HTTPError as e:
            log.error("API Open Notebooku nedostupné: %s", type(e).__name__)
            return chyba(502, "Open Notebook API is not reachable")

    # -- vlastní API služby (role, sdílení) --

    async def vlastni_api(self, request: Request, uzivatel: Uzivatel) -> Response:
        prava = Prava(self, uzivatel)
        cesta = request.url.path
        if cesta == "/api/pristup/ja" and request.method == "GET":
            return JSONResponse({"email": uzivatel.email, "spravce": uzivatel.spravce})
        if cesta == "/api/pristup/sesity" and request.method == "GET":
            # Pro štítky na kartách: role, vlastník; u vlastních komu jsou sdílené
            vysledek = {}
            for sesit, role in (await prava.role_sesitu()).items():
                vlastni = role == "vlastnik"
                vysledek[sesit] = {
                    "role": role,
                    "vlastnik": self.db.vlastnik(sesit) or self.n.vychozi_vlastnik,
                    "rezim": self.db.rezim(sesit)[0] if vlastni else None,
                    "sdileno": len(self.db.sdileni(sesit)) if vlastni else 0,
                }
            return JSONResponse(vysledek)
        if cesta == "/api/pristup/uzivatele" and request.method == "GET":
            hledat = request.query_params.get("hledat", "")[:100]
            nalezeni = [
                z["jmeno"]
                for z in self.db.znami(hledat)
                if z["druh"] == "uzivatel" and z["jmeno"] != uzivatel.email
            ]
            return JSONResponse(nalezeni)
        shoda = re.fullmatch(r"/api/pristup/sesity/([^/]+)/sdileni", cesta)
        if shoda:
            sesit = normalizuj_id(shoda.group(1), "notebook")
            await prava.vyzaduj_sesit(sesit, "vlastnik")
            if request.method == "GET":
                return JSONResponse(self.popis_sdileni(sesit))
            if request.method == "PUT":
                return await self.nastav_sdileni(request, uzivatel, sesit)
        return chyba(404, "Not found")

    def popis_sdileni(self, sesit: str) -> dict[str, Any]:
        rezim, role_vsichni = self.db.rezim(sesit)
        return {
            "vlastnik": self.db.vlastnik(sesit) or self.n.vychozi_vlastnik,
            "rezim": rezim,
            "role_vsichni": role_vsichni,
            "sdileni": [
                {"komu": s["komu"], "role": s["role"]}
                for s in self.db.sdileni(sesit)
                if s["druh"] == "uzivatel"
            ],
        }

    async def nastav_sdileni(
        self, request: Request, uzivatel: Uzivatel, sesit: str
    ) -> Response:
        """PUT {rezim: nikdo|vybrani|vsichni, role_vsichni, sdileni: [{komu, role}]}"""
        try:
            data = await request.json()
        except ValueError:
            return chyba(400, "Invalid JSON")
        if not isinstance(data, dict):
            return chyba(400, "Invalid request")
        rezim = data.get("rezim", "vybrani")
        if rezim not in REZIMY:
            return chyba(400, "rezim must be one of: nikdo, vybrani, vsichni")
        role_vsichni = data.get("role_vsichni", "ctenar")
        if role_vsichni not in SDILECI_ROLE:
            return chyba(400, "role_vsichni must be editor or ctenar")
        polozky = data.get("sdileni", [])
        if not isinstance(polozky, list) or len(polozky) > 200:
            return chyba(
                400, "Expected 'sdileni': [{'komu': email, 'role': 'editor'|'ctenar'}]"
            )
        zname = {
            z["jmeno"]
            for z in self.db.znami("", limit=100000)
            if z["druh"] == "uzivatel"
        }
        cista: dict[str, str] = {}
        for p in polozky:
            if not isinstance(p, dict):
                return chyba(400, "Invalid share entry")
            komu = str(p.get("komu", "")).strip().lower()
            role = p.get("role")
            if role not in SDILECI_ROLE:
                return chyba(400, f"Invalid role for {komu}")
            if not EMAIL_RE.match(komu):
                return chyba(400, f"Invalid e-mail: {komu}")
            if komu == uzivatel.email:
                return chyba(400, "You cannot share a notebook with yourself")
            if komu not in zname:
                return chyba(400, f"No Open Notebook account for {komu}")
            cista[komu] = role
        self.db.nastav_sdileni(
            sesit,
            [
                {"komu": k, "druh": "uzivatel", "role": r}
                for k, r in sorted(cista.items())
            ],
            rezim=rezim,
            role_vsichni=role_vsichni,
        )
        log.info(
            "Sdílení %s nastavil %s: %s %s %s",
            sesit,
            uzivatel.email,
            rezim,
            role_vsichni,
            cista,
        )
        return JSONResponse(self.popis_sdileni(sesit))

    # -- kontrola pokrytí API pravidly --

    async def kontrola_pravidel(self) -> dict[str, list[str]]:
        odpoved = await self.klient.get(
            self.n.api_url + "/openapi.json", headers=self.api.hlavicky(), timeout=30
        )
        odpoved.raise_for_status()
        cesty = odpoved.json().get("paths", {})
        return {
            "nepokryte": pravidla.nepokryte(cesty),
            "zastarale": pravidla.zastarale(cesty),
        }


# ---------------------------------------------------------------------------
# Obsluhy pravidel
# ---------------------------------------------------------------------------


async def _json_telo(request: Request) -> tuple[bytes, Any]:
    telo = await request.body()
    try:
        return telo, json.loads(telo) if telo else {}
    except ValueError:
        raise Odmitnuto(400, "Invalid JSON")


@obsluha("auth_stav")
async def auth_stav(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    # Přihlášení obstarává nginx + oauth2-proxy + Dex; heslo API zná jen služba přístup
    return JSONResponse(
        {
            "auth_enabled": False,
            "message": "Authentication is handled by the sign-in proxy",
        }
    )


# -- sešity --


@obsluha("sesity_seznam")
async def sesity_seznam(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    role = await p.role_sesitu()
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code == 200 and isinstance(data, list):
        data = [nb for nb in data if normalizuj_id(nb.get("id"), "notebook") in role]
    return s.json_odpoved(odpoved, data)


@obsluha("sesit_vytvor")
async def sesit_vytvor(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code < 300 and isinstance(data, dict) and data.get("id"):
        s.db.zapis_vlastnika(normalizuj_id(data["id"], "notebook"), "sesit", u.email)
    return s.json_odpoved(odpoved, data)


@obsluha("sesit_cti")
async def sesit_cti(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(par["notebook_id"], "ctenar")
    return s.proud(await s.predej(request))


@obsluha("sesit_pruvodce_cti")
async def sesit_pruvodce_cti(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(par["notebook_id"], "ctenar")
    return s.proud(await s.predej(request))


@obsluha("sesit_pruvodce_generuj")
async def sesit_pruvodce_generuj(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    # Generování mění název sešitu a zabírá model: jen editor a vlastník
    await p.vyzaduj_sesit(par["notebook_id"], "editor")
    _, data = await _json_telo(request)
    _zapis_prubeh(s, u, data.get("progress_id"))
    odpoved = await s.predej(request)
    s.api.vyprazdni()
    return s.proud(odpoved)


@obsluha("sesit_studio")
async def sesit_studio(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    # Výstup Studia je nová poznámka sešitu: jen editor, autorem je ten, kdo ji vytvořil
    await p.vyzaduj_sesit(par["notebook_id"], "editor")
    telo, data = await _json_telo(request)
    _zapis_prubeh(s, u, data.get("progress_id"))
    odpoved, vysledek = await s.predej_json(request, telo)
    if odpoved.status_code < 300 and isinstance(vysledek, dict) and vysledek.get("id"):
        s.db.zapis_vlastnika(normalizuj_id(vysledek["id"], "note"), "poznamka", u.email)
        s.zapis_ulohy(u, vysledek)
    return s.json_odpoved(odpoved, vysledek)


@obsluha("sesit_uprav")
async def sesit_uprav(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(par["notebook_id"], "editor")
    return s.proud(await s.predej(request))


@obsluha("sesit_vlastnik")
async def sesit_vlastnik(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(par["notebook_id"], "vlastnik")
    return s.proud(await s.predej(request))


@obsluha("sesit_smaz")
async def sesit_smaz(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    sesit = normalizuj_id(par["notebook_id"], "notebook")
    await p.vyzaduj_sesit(sesit, "vlastnik")
    if request.query_params.get("delete_exclusive_sources", "").lower() in (
        "true",
        "1",
    ):
        # Smažou se i zdroje, které jsou jen v tomto sešitu – smí jen jejich autor
        for zdroj in await s.api.zdroje_sesitu(sesit):
            if not p.je_autor(zdroj, "zdroj"):
                raise nedostatecna_prava(
                    "the notebook contains sources added by other users"
                )
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code < 300:
        s.db.smaz_objekt(sesit)
    return s.json_odpoved(odpoved, data)


@obsluha("sesit_pridej_zdroj")
async def sesit_pridej_zdroj(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(par["notebook_id"], "editor")
    zdroj = normalizuj_id(par["source_id"], "source")
    # Zdroj do sešitu přidá jen jeho autor – jinak by si šlo zdroj ze sdíleného
    # sešitu „odnést“ do vlastního a ponechat si ho i po zrušení sdílení
    if not p.je_autor(zdroj, "zdroj"):
        if await p.role_zdroje(zdroj) is None:
            raise nenalezeno()
        raise nedostatecna_prava(
            "only the user who added a source can add it to another notebook"
        )
    return s.proud(await s.predej(request))


@obsluha("sesit_odeber_zdroj")
async def sesit_odeber_zdroj(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(par["notebook_id"], "editor")
    return s.proud(await s.predej(request))


@obsluha("nedavne")
async def nedavne(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    limit = min(max(int(request.query_params.get("limit", "12") or 12), 1), 50)
    role = await p.role_sesitu()
    viditelne_zdroje: set[str] = set()
    for sesit in role:
        viditelne_zdroje |= await s.api.zdroje_sesitu(sesit)
    odpoved, data = await s.predej_json(request, params=[("limit", "50")])
    if odpoved.status_code == 200 and isinstance(data, list):
        vysledek = []
        for polozka in data:
            ident = str(polozka.get("id", ""))
            if ident.startswith("notebook:") and ident in role:
                vysledek.append(polozka)
            elif ident.startswith("source:") and (
                ident in viditelne_zdroje or p.je_autor(ident, "zdroj")
            ):
                vysledek.append(polozka)
        data = vysledek[:limit]
    return s.json_odpoved(odpoved, data)


# -- zdroje --


def _sesity_z_pole(hodnota: Any) -> list[str]:
    """notebooks: seznam, JSON řetězec seznamu nebo čárkami oddělené ID."""
    if hodnota is None or hodnota == "":
        return []
    if isinstance(hodnota, str):
        try:
            hodnota = json.loads(hodnota)
        except ValueError:
            hodnota = [h for h in hodnota.split(",") if h.strip()]
    if isinstance(hodnota, str):
        hodnota = [hodnota]
    if not isinstance(hodnota, list):
        raise Odmitnuto(400, "Invalid notebooks field")
    return [normalizuj_id(str(h), "notebook") for h in hodnota]


@obsluha("zdroj_vytvor")
async def zdroj_vytvor(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    telo = await request.body()
    if request.url.path.endswith("/json"):
        try:
            data = json.loads(telo) if telo else {}
        except ValueError:
            raise Odmitnuto(400, "Invalid JSON")
        sesity = _sesity_z_pole(data.get("notebooks")) + _sesity_z_pole(
            data.get("notebook_id")
        )
    else:
        formular = await request.form()
        sesity = _sesity_z_pole(formular.get("notebooks")) + _sesity_z_pole(
            formular.get("notebook_id")
        )
        await formular.close()
    for sesit in set(sesity):
        await p.vyzaduj_sesit(sesit, "editor")
    odpoved, vysledek = await s.predej_json(request, telo)
    if odpoved.status_code < 300:
        polozky = vysledek if isinstance(vysledek, list) else [vysledek]
        for polozka in polozky:
            if isinstance(polozka, dict) and polozka.get("id"):
                s.db.zapis_vlastnika(
                    normalizuj_id(polozka["id"], "source"), "zdroj", u.email
                )
        s.zapis_ulohy(u, vysledek)
    return s.json_odpoved(odpoved, vysledek)


@obsluha("zdroj_duplicity")
async def zdroj_duplicity(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    # Kontrola duplicit hledá ve všech zdrojích – ukáže jen vlastní zdroje
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code == 200 and isinstance(data, dict):
        data["duplicates"] = [
            d
            for d in data.get("duplicates", [])
            if p.je_autor(normalizuj_id(d.get("id"), "source"), "zdroj")
        ]
    return s.json_odpoved(odpoved, data)


@obsluha("zdroje_seznam")
async def zdroje_seznam(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    sesit = request.query_params.get("notebook_id")
    if sesit:
        await p.vyzaduj_sesit(sesit, "ctenar")
        return s.proud(await s.predej(request))
    # Bez sešitu = knihovna zdrojů: jen vlastní zdroje uživatele
    limit = min(max(int(request.query_params.get("limit", "50") or 50), 1), 100)
    posun = max(int(request.query_params.get("offset", "0") or 0), 0)
    razeni = {
        k: v for k, v in request.query_params.items() if k in ("sort_by", "sort_order")
    }
    vsechny = await s.api.vsechny_zdroje(razeni)
    vlastni = [
        z for z in vsechny if p.je_autor(normalizuj_id(z.get("id"), "source"), "zdroj")
    ]
    return JSONResponse(vlastni[posun : posun + limit])


@obsluha("zdroj_cti")
async def zdroj_cti(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(par["source_id"], "ctenar")
    return s.proud(await s.predej(request))


@obsluha("zdroj_uprav")
async def zdroj_uprav(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(par["source_id"], "editor")
    return await s.predej_a_zapis_ulohy(request, u)


@obsluha("zdroj_smaz")
async def zdroj_smaz(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    zdroj = normalizuj_id(par["source_id"], "source")
    if await p.role_zdroje(zdroj) is None:
        raise nenalezeno()
    # Smazání zdroje ho odstraní ze všech sešitů – smí jen ten, kdo ho přidal
    if not p.je_autor(zdroj, "zdroj"):
        raise nedostatecna_prava("only the user who added a source can delete it")
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code < 300:
        s.db.smaz_objekt(zdroj)
    return s.json_odpoved(odpoved, data)


# -- chat nad zdrojem (soukromý) --


async def _seznam_vlastnich(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, typ: str, tabulka: str
) -> Response:
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code == 200 and isinstance(data, list):
        data = [
            r
            for r in data
            if (
                s.db.vlastnik(normalizuj_id(r.get("id"), tabulka))
                or s.n.vychozi_vlastnik
            )
            == u.email
        ]
    return s.json_odpoved(odpoved, data)


@obsluha("zdroj_chat_vytvor")
async def zdroj_chat_vytvor(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(par["source_id"], "ctenar")
    telo, data = await _json_telo(request)
    if normalizuj_id(data.get("source_id"), "source") not in (
        "",
        normalizuj_id(par["source_id"], "source"),
    ):
        raise Odmitnuto(400, "source_id does not match the URL")
    odpoved, vysledek = await s.predej_json(request, telo)
    if odpoved.status_code < 300 and isinstance(vysledek, dict) and vysledek.get("id"):
        s.db.zapis_vlastnika(
            normalizuj_id(vysledek["id"], "chat_session"), "chat", u.email
        )
    return s.json_odpoved(odpoved, vysledek)


@obsluha("zdroj_chat_seznam")
async def zdroj_chat_seznam(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(par["source_id"], "ctenar")
    return await _seznam_vlastnich(s, request, u, p, "chat", "chat_session")


@obsluha("zdroj_chat_relace")
async def zdroj_chat_relace(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(par["source_id"], "ctenar")
    relace = normalizuj_id(par["session_id"], "chat_session")
    p.vyzaduj_svuj(relace)
    if request.method == "DELETE":
        odpoved, data = await s.predej_json(request)
        if odpoved.status_code < 300:
            s.db.smaz_objekt(relace)
        return s.json_odpoved(odpoved, data)
    return s.proud(await s.predej(request))


# -- poznatky --


async def _zdroj_vhledu(s: Sluzba, vhled: str) -> str:
    try:
        data = await s.api.json(
            "GET", f"/api/insights/{normalizuj_id(vhled, 'source_insight')}"
        )
    except ChybaApi as e:
        if e.stav == 404:
            raise nenalezeno()
        raise
    return normalizuj_id(data.get("source_id"), "source")


@obsluha("vhled_cti")
async def vhled_cti(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(await _zdroj_vhledu(s, par["insight_id"]), "ctenar")
    return s.proud(await s.predej(request))


@obsluha("vhled_uprav")
async def vhled_uprav(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(await _zdroj_vhledu(s, par["insight_id"]), "editor")
    return s.proud(await s.predej(request))


@obsluha("vhled_jako_poznamka")
async def vhled_jako_poznamka(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_zdroj(await _zdroj_vhledu(s, par["insight_id"]), "ctenar")
    telo, data = await _json_telo(request)
    if data.get("notebook_id"):
        await p.vyzaduj_sesit(data["notebook_id"], "editor")
    odpoved, vysledek = await s.predej_json(request, telo)
    if odpoved.status_code < 300 and isinstance(vysledek, dict) and vysledek.get("id"):
        s.db.zapis_vlastnika(normalizuj_id(vysledek["id"], "note"), "poznamka", u.email)
    return s.json_odpoved(odpoved, vysledek)


# -- poznámky --


@obsluha("poznamky_seznam")
async def poznamky_seznam(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    sesit = request.query_params.get("notebook_id")
    if sesit:
        await p.vyzaduj_sesit(sesit, "ctenar")
        return s.proud(await s.predej(request))
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code == 200 and isinstance(data, list):
        data = [
            n
            for n in data
            if p.je_autor(normalizuj_id(n.get("id"), "note"), "poznamka")
        ]
    return s.json_odpoved(odpoved, data)


async def _vytvor_poznamku(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava
) -> Response:
    telo, data = await _json_telo(request)
    if data.get("notebook_id"):
        await p.vyzaduj_sesit(data["notebook_id"], "editor")
    odpoved, vysledek = await s.predej_json(request, telo)
    if odpoved.status_code < 300 and isinstance(vysledek, dict) and vysledek.get("id"):
        s.db.zapis_vlastnika(normalizuj_id(vysledek["id"], "note"), "poznamka", u.email)
        s.zapis_ulohy(u, vysledek)
    return s.json_odpoved(odpoved, vysledek)


@obsluha("poznamka_vytvor")
async def poznamka_vytvor(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    return await _vytvor_poznamku(s, request, u, p)


def _zapis_prubeh(s: Sluzba, u: Uzivatel, prubeh: object) -> None:
    """Zapamatuje si, kdo spustil generování s daným progress_id."""
    if not isinstance(prubeh, str) or not prubeh:
        return
    vlastnik = s.prubehy.get(prubeh)
    if vlastnik is not None and vlastnik != u.email:
        raise Odmitnuto(400, "progress_id is already in use")
    if len(s.prubehy) > 10_000:
        s.prubehy.clear()
    s.prubehy[prubeh] = u.email


@obsluha("poznamka_generuj")
async def poznamka_generuj(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    # API samo ověří, že source_ids patří do sešitu
    _, data = await _json_telo(request)
    if not data.get("notebook_id"):
        raise Odmitnuto(400, "notebook_id is required")
    _zapis_prubeh(s, u, data.get("progress_id"))
    return await _vytvor_poznamku(s, request, u, p)


@obsluha("poznamka_prubeh")
async def poznamka_prubeh(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    # Průběh vidí jen ten, kdo generování spustil
    if s.prubehy.get(par["progress_id"]) != u.email:
        raise Odmitnuto(404, "Unknown progress id")
    return s.proud(await s.predej(request))


@obsluha("poznamka_cti")
async def poznamka_cti(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_poznamku(par["note_id"], "ctenar")
    return s.proud(await s.predej(request))


@obsluha("poznamka_uprav")
async def poznamka_uprav(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_poznamku(par["note_id"], "editor")
    return await s.predej_a_zapis_ulohy(request, u)


@obsluha("poznamka_smaz")
async def poznamka_smaz(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    poznamka = normalizuj_id(par["note_id"], "note")
    await p.vyzaduj_poznamku(poznamka, "editor")
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code < 300:
        s.db.smaz_objekt(poznamka)
    return s.json_odpoved(odpoved, data)


# -- chat sešitu (soukromý) --


@obsluha("chat_seznam")
async def chat_seznam(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    await p.vyzaduj_sesit(request.query_params.get("notebook_id", ""), "ctenar")
    return await _seznam_vlastnich(s, request, u, p, "chat", "chat_session")


@obsluha("chat_vytvor")
async def chat_vytvor(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    telo, data = await _json_telo(request)
    await p.vyzaduj_sesit(data.get("notebook_id", ""), "ctenar")
    odpoved, vysledek = await s.predej_json(request, telo)
    if odpoved.status_code < 300 and isinstance(vysledek, dict) and vysledek.get("id"):
        s.db.zapis_vlastnika(
            normalizuj_id(vysledek["id"], "chat_session"), "chat", u.email
        )
    return s.json_odpoved(odpoved, vysledek)


@obsluha("chat_relace")
async def chat_relace(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    relace = normalizuj_id(par["session_id"], "chat_session")
    p.vyzaduj_svuj(relace)
    if request.method == "DELETE":
        odpoved, data = await s.predej_json(request)
        if odpoved.status_code < 300:
            s.db.smaz_objekt(relace)
        return s.json_odpoved(odpoved, data)
    return s.proud(await s.predej(request))


@obsluha("chat_spust")
async def chat_spust(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    telo, data = await _json_telo(request)
    p.vyzaduj_svuj(normalizuj_id(data.get("session_id"), "chat_session"))
    return s.proud(await s.predej(request, telo))


@obsluha("chat_kontext")
async def chat_kontext(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    telo, data = await _json_telo(request)
    sesit = normalizuj_id(data.get("notebook_id"), "notebook")
    await p.vyzaduj_sesit(sesit, "ctenar")
    # API načte zdroje a poznámky podle ID z context_config bez kontroly sešitu
    konfigurace = data.get("context_config") or {}
    if not isinstance(konfigurace, dict):
        raise Odmitnuto(400, "Invalid context_config")
    zdroje = await s.api.zdroje_sesitu(sesit)
    poznamky = await s.api.poznamky_sesitu(sesit)
    for zdroj in (konfigurace.get("sources") or {}).keys():
        if normalizuj_id(zdroj, "source") not in zdroje:
            raise nenalezeno()
    for poznamka in (konfigurace.get("notes") or {}).keys():
        if normalizuj_id(poznamka, "note") not in poznamky:
            raise nenalezeno()
    return s.proud(await s.predej(request, telo))


# -- hledání a Zeptat se --


@obsluha("hledani")
async def hledani(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    _, data = await _json_telo(request)
    if not isinstance(data, dict):
        raise Odmitnuto(400, "Invalid request")
    role = await p.role_sesitu()
    pozadovane = [
        normalizuj_id(x, "notebook")
        for x in [data.get("notebook_id"), *(data.get("notebook_ids") or [])]
        if x
    ]
    if pozadovane:
        if any(x not in role for x in pozadovane):
            raise nenalezeno()
        rozsah = list(dict.fromkeys(pozadovane))
    else:
        # Prázdný rozsah by v API znamenal „celá znalostní báze“ (i cizí sešity)
        rozsah = sorted(role)
    if not rozsah:
        if request.url.path == "/api/search":
            return JSONResponse(
                {
                    "results": [],
                    "total_count": 0,
                    "search_type": data.get("type", "text"),
                }
            )
        raise Odmitnuto(400, "You have no notebooks to search yet")
    if len(rozsah) > MAX_SESITU_V_HLEDANI:
        raise Odmitnuto(
            400,
            f"Searching more than {MAX_SESITU_V_HLEDANI} notebooks at once is not supported – choose notebooks",
        )
    data.pop("notebook_id", None)
    data["notebook_ids"] = rozsah
    return s.proud(await s.predej(request, json.dumps(data).encode()))


# -- embedding --


@obsluha("embed")
async def embed(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    telo, data = await _json_telo(request)
    typ = data.get("item_type")
    if typ == "source":
        await p.vyzaduj_zdroj(data.get("item_id", ""), "editor")
    elif typ == "note":
        await p.vyzaduj_poznamku(data.get("item_id", ""), "editor")
    elif typ == "insight":
        await p.vyzaduj_zdroj(await _zdroj_vhledu(s, data.get("item_id", "")), "editor")
    else:
        raise Odmitnuto(400, "Unsupported item_type")
    return await s.predej_a_zapis_ulohy(request, u, telo)


# -- úlohy --


@obsluha("uloha")
async def uloha(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    if not u.spravce:
        p.vyzaduj_svuj(normalizuj_id(par["job_id"], "command"), vychozi_vlastnik=False)
    return s.proud(await s.predej(request))


# -- podcasty (soukromé) --


async def _vlastnik_epizody(
    s: Sluzba, epizoda: str, ulohy: dict[str, str] | None = None
) -> str:
    zapsany = s.db.vlastnik(epizoda)
    if zapsany:
        return zapsany
    if ulohy is None:
        ulohy = await s.podcasty.ulohy_epizod()
    uloha_epizody = ulohy.get(epizoda)
    vlastnik = (
        s.db.vlastnik(uloha_epizody) if uloha_epizody else None
    ) or s.n.vychozi_vlastnik
    s.db.zapis_vlastnika(epizoda, "epizoda", vlastnik)
    return vlastnik


@obsluha("podcast_generuj")
async def podcast_generuj(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    telo, data = await _json_telo(request)
    if data.get("notebook_id"):
        await p.vyzaduj_sesit(data["notebook_id"], "ctenar")
    return await s.predej_a_zapis_ulohy(request, u, telo)


@obsluha("podcast_seznam")
async def podcast_seznam(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    odpoved, data = await s.predej_json(request)
    if odpoved.status_code == 200 and isinstance(data, list):
        ulohy = await s.podcasty.ulohy_epizod()
        data = [
            e
            for e in data
            if await _vlastnik_epizody(s, normalizuj_id(e.get("id"), "episode"), ulohy)
            == u.email
        ]
    return s.json_odpoved(odpoved, data)


@obsluha("podcast_epizoda")
async def podcast_epizoda(
    s: Sluzba, request: Request, u: Uzivatel, p: Prava, par: dict[str, str]
) -> Response:
    epizoda = normalizuj_id(par["episode_id"], "episode")
    if await _vlastnik_epizody(s, epizoda) != u.email:
        raise nenalezeno()
    if request.method == "POST":
        return await s.predej_a_zapis_ulohy(request, u)
    return s.proud(await s.predej(request))


# ---------------------------------------------------------------------------
# Aplikace
# ---------------------------------------------------------------------------


def vytvor_aplikaci(
    nastaveni: Nastaveni | None = None,
    klient: httpx.AsyncClient | None = None,
    uloziste: Uloziste | None = None,
    podcasty: Podcasty | None = None,
    kontrolovat_pri_startu: bool = True,
) -> Starlette:
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
        )
    nastaveni = nastaveni or Nastaveni.z_prostredi()
    chyby = nastaveni.chyby()
    if chyby:
        raise SystemExit("Služba přístup nemůže běžet: " + "; ".join(chyby))
    klient = klient or httpx.AsyncClient()
    sluzba = Sluzba(
        nastaveni, klient, uloziste or Uloziste(nastaveni.databaze), podcasty
    )

    @asynccontextmanager
    async def zivot(app: Starlette):
        if kontrolovat_pri_startu:
            try:
                vysledek = await sluzba.kontrola_pravidel()
                for adresa in vysledek["nepokryte"]:
                    log.warning("Nová adresa API bez pravidla (zakázaná): %s", adresa)
                for adresa in vysledek["zastarale"]:
                    log.warning("Pravidlo pro adresu, kterou API už nemá: %s", adresa)
                if not vysledek["nepokryte"] and not vysledek["zastarale"]:
                    log.info("Pravidla pokrývají všechny adresy API Open Notebooku")
            except Exception as e:  # API ještě nemusí běžet
                log.warning(
                    "Kontrolu pravidel se nepodařilo provést: %s", type(e).__name__
                )
        yield
        await klient.aclose()

    async def zdravi(request: Request) -> Response:
        return JSONResponse({"status": "ok"})

    async def kontrola(request: Request) -> Response:
        # Jen pro správce na serveru (přes token, bez přihlášení): nepokryté adresy
        if request.headers.get("x-pristup-token") != nastaveni.token:
            return chyba(401, "Token required")
        return JSONResponse(await sluzba.kontrola_pravidel())

    async def vse(request: Request) -> Response:
        return await sluzba.zpracuj(request)

    metody = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"]
    aplikace = Starlette(
        routes=[
            Route("/pristup/zdravi", zdravi, methods=["GET"]),
            Route("/pristup/kontrola", kontrola, methods=["GET"]),
            Route("/api/{cesta:path}", vse, methods=metody),
        ],
        lifespan=zivot,
    )
    aplikace.state.sluzba = sluzba
    return aplikace

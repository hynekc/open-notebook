"""Volání API Open Notebooku (s heslem, které zná jen služba přístup).

Členství zdrojů, poznámek a chatů v sešitech se zjišťuje přes veřejné API
Open Notebooku, ne přímo z databáze: API se mezi verzemi mění méně než schéma.
Výjimkou je přiřazení epizod podcastů k úlohám, které API nevrací
(viz Podcasty).
"""

from __future__ import annotations

import base64
import time
from typing import Any

import httpx

from .nastaveni import Nastaveni

STRANKA_ZDROJU = 100


def normalizuj_id(hodnota: str | None, tabulka: str) -> str:
    """'abc' -> 'tabulka:abc', 'tabulka:abc' zůstane."""
    hodnota = (hodnota or "").strip()
    if not hodnota:
        return ""
    return hodnota if ":" in hodnota else f"{tabulka}:{hodnota}"


class ChybaApi(Exception):
    def __init__(self, stav: int, text: str = "") -> None:
        super().__init__(f"API vrátilo {stav}")
        self.stav = stav
        self.text = text


class Upstream:
    def __init__(self, nastaveni: Nastaveni, klient: httpx.AsyncClient) -> None:
        self.n = nastaveni
        self.klient = klient
        self._mezipamet: dict[str, tuple[float, Any]] = {}

    def hlavicky(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.n.api_heslo}"}

    def vyprazdni(self) -> None:
        self._mezipamet.clear()

    async def json(
        self,
        metoda: str,
        cesta: str,
        params: dict[str, Any] | None = None,
        telo: Any = None,
    ) -> Any:
        odpoved = await self.klient.request(
            metoda,
            self.n.api_url + cesta,
            params=params,
            json=telo,
            headers=self.hlavicky(),
            timeout=60,
        )
        if odpoved.status_code >= 400:
            raise ChybaApi(odpoved.status_code, odpoved.text[:500])
        return odpoved.json() if odpoved.content else None

    async def _z_mezipameti(self, klic: str, nacti) -> Any:
        zaznam = self._mezipamet.get(klic)
        if zaznam and time.monotonic() - zaznam[0] < self.n.mezipamet_s:
            return zaznam[1]
        hodnota = await nacti()
        self._mezipamet[klic] = (time.monotonic(), hodnota)
        return hodnota

    # --- sešity a jejich obsah ----------------------------------------------

    async def vsechny_sesity(self) -> dict[str, dict]:
        async def nacti() -> dict[str, dict]:
            data = await self.json("GET", "/api/notebooks")
            return {normalizuj_id(nb["id"], "notebook"): nb for nb in data}

        return await self._z_mezipameti("sesity", nacti)

    async def zdroje_sesitu(self, sesit: str) -> set[str]:
        async def nacti() -> set[str]:
            ids: set[str] = set()
            posun = 0
            while True:
                stranka = await self.json(
                    "GET",
                    "/api/sources",
                    params={
                        "notebook_id": sesit,
                        "limit": STRANKA_ZDROJU,
                        "offset": posun,
                    },
                )
                ids.update(normalizuj_id(z["id"], "source") for z in stranka)
                if len(stranka) < STRANKA_ZDROJU:
                    return ids
                posun += STRANKA_ZDROJU

        return await self._z_mezipameti(f"zdroje:{sesit}", nacti)

    async def poznamky_sesitu(self, sesit: str) -> set[str]:
        async def nacti() -> set[str]:
            data = await self.json("GET", "/api/notes", params={"notebook_id": sesit})
            return {normalizuj_id(p["id"], "note") for p in data}

        return await self._z_mezipameti(f"poznamky:{sesit}", nacti)

    async def vsechny_zdroje(self, params: dict[str, Any]) -> list[dict]:
        """Celý seznam zdrojů v pořadí podle parametrů (po stránkách)."""
        vysledek: list[dict] = []
        posun = 0
        while True:
            stranka = await self.json(
                "GET",
                "/api/sources",
                params={**params, "limit": STRANKA_ZDROJU, "offset": posun},
            )
            vysledek.extend(stranka)
            if len(stranka) < STRANKA_ZDROJU:
                return vysledek
            posun += STRANKA_ZDROJU


class Podcasty:
    """Přiřazení epizod podcastů k úlohám (příkazům), které je vytvořily.

    API Open Notebooku u epizody nevrací ID úlohy, které vrátil
    POST /api/podcasts/generate. Služba ho proto čte jedním dotazem
    SELECT z tabulky episode (jen čtení).
    """

    def __init__(self, nastaveni: Nastaveni, klient: httpx.AsyncClient) -> None:
        self.n = nastaveni
        self.klient = klient

    async def ulohy_epizod(self) -> dict[str, str]:
        pristup = f"{self.n.surreal_uzivatel}:{self.n.surreal_heslo}".encode()
        odpoved = await self.klient.post(
            self.n.surreal_url + "/sql",
            content="SELECT id, command FROM episode;",
            headers={
                "Accept": "application/json",
                "Authorization": "Basic " + base64.b64encode(pristup).decode(),
                "surreal-ns": self.n.surreal_namespace,
                "surreal-db": self.n.surreal_databaze,
            },
            timeout=30,
        )
        odpoved.raise_for_status()
        data = odpoved.json()
        vysledek: dict[str, str] = {}
        for radek in (data[0].get("result") or []) if data else []:
            if radek.get("command"):
                vysledek[normalizuj_id(str(radek["id"]), "episode")] = normalizuj_id(
                    str(radek["command"]), "command"
                )
        return vysledek

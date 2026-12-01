"""Služba přístup proti zjednodušenému API Open Notebooku (v paměti).

Ověřuje hlavní zásady: vlastní prostor, sdílení konkrétního sešitu jen
lidem s účtem, role editor / čtenář, soukromé chaty a podcasty, omezení
hledání na přístupné sešity a výchozí zákaz neznámých adres.
"""

import itertools
import json

import httpx
import pytest
from pristup.app import vytvor_aplikaci
from pristup.nastaveni import Nastaveni
from pristup.uloziste import Uloziste
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

TOKEN = "t" * 40
HESLO = "heslo-api"
HYNEK = "hynek@example.lab"  # výchozí vlastník (dosavadní data)
JANA = "jana@example.lab"
PETR = "petr@example.lab"
SPRAVCE = "spravce@example.lab"


class FalesneApi:
    """Minimum API Open Notebooku, které služba přístup používá."""

    def __init__(self) -> None:
        self.cislo = itertools.count(1)
        self.sesity: dict[str, dict] = {
            "notebook:stary": {"id": "notebook:stary", "name": "Starý"}
        }
        self.zdroje: dict[str, dict] = {
            "source:stary": {"id": "source:stary", "title": "Starý zdroj"}
        }
        self.clenstvi: set[tuple[str, str]] = {("source:stary", "notebook:stary")}
        self.poznamky: dict[str, dict] = {
            "note:stara": {"id": "note:stara", "nb": "notebook:stary"}
        }
        self.relace: dict[str, dict] = {}
        self.epizody = [
            {"id": "episode:stara", "name": "Stará"},
            {"id": "episode:nova", "name": "Nová"},
        ]
        self.posledni_hledani: dict | None = None
        self.hlavicky: list[dict] = []
        self.posledni_soubor: bytes | None = None

    def nove(self, tabulka: str) -> str:
        return f"{tabulka}:{next(self.cislo)}"

    def aplikace(self) -> Starlette:
        api = self

        async def zaznam(request: Request) -> None:
            api.hlavicky.append(dict(request.headers))
            assert request.headers.get("authorization") == f"Bearer {HESLO}"

        async def sesity(request: Request):
            await zaznam(request)
            if request.method == "POST":
                data = await request.json()
                ident = api.nove("notebook")
                api.sesity[ident] = {"id": ident, "name": data["name"]}
                return JSONResponse(api.sesity[ident])
            return JSONResponse(list(api.sesity.values()))

        async def sesit(request: Request):
            await zaznam(request)
            ident = request.path_params["id"]
            if ident not in api.sesity:
                return JSONResponse({"detail": "Notebook not found"}, 404)
            if request.method == "DELETE":
                del api.sesity[ident]
                return JSONResponse({"message": "deleted"})
            if request.method == "PUT":
                api.sesity[ident].update(await request.json())
            return JSONResponse(api.sesity[ident])

        async def clen(request: Request):
            await zaznam(request)
            par = request.path_params
            if request.method == "POST":
                api.clenstvi.add((par["src"], par["nb"]))
            else:
                api.clenstvi.discard((par["src"], par["nb"]))
            return JSONResponse({"message": "ok"})

        async def zdroje(request: Request):
            await zaznam(request)
            nb = request.query_params.get("notebook_id")
            polozky = [
                z
                for z in api.zdroje.values()
                if not nb or (z["id"], nb) in api.clenstvi
            ]
            posun = int(request.query_params.get("offset", 0))
            limit = int(request.query_params.get("limit", 50))
            return JSONResponse(polozky[posun : posun + limit])

        async def zdroj_json(request: Request):
            await zaznam(request)
            data = await request.json()
            ident = api.nove("source")
            api.zdroje[ident] = {"id": ident, "title": data.get("title")}
            for nb in data.get("notebooks") or []:
                api.clenstvi.add((ident, nb))
            return JSONResponse(
                {**api.zdroje[ident], "command_id": f"command:z{ident}"}
            )

        async def zdroj_formular(request: Request):
            await zaznam(request)
            formular = await request.form()
            ident = api.nove("source")
            api.zdroje[ident] = {"id": ident, "title": formular.get("title")}
            for nb in json.loads(str(formular.get("notebooks") or "[]")):
                api.clenstvi.add((ident, nb))
            soubor = formular.get("file")
            api.posledni_soubor = (
                await soubor.read() if soubor and not isinstance(soubor, str) else None
            )
            return JSONResponse(api.zdroje[ident])

        async def zdroj(request: Request):
            await zaznam(request)
            ident = request.path_params["id"]
            if ident not in api.zdroje:
                return JSONResponse({"detail": "Source not found"}, 404)
            if request.method == "DELETE":
                del api.zdroje[ident]
                return JSONResponse({"message": "deleted"})
            return JSONResponse(api.zdroje[ident])

        async def duplicity(request: Request):
            await zaznam(request)
            return JSONResponse(
                {"duplicates": [{"id": z, "match_reason": "title"} for z in api.zdroje]}
            )

        async def poznamky(request: Request):
            await zaznam(request)
            if request.method == "POST":
                data = await request.json()
                ident = api.nove("note")
                api.poznamky[ident] = {"id": ident, "nb": data.get("notebook_id")}
                return JSONResponse({"id": ident, "command_id": "command:p"})
            nb = request.query_params.get("notebook_id")
            return JSONResponse(
                [p for p in api.poznamky.values() if not nb or p["nb"] == nb]
            )

        async def poznamka_generuj(request: Request):
            await zaznam(request)
            data = await request.json()
            ident = api.nove("note")
            api.poznamky[ident] = {"id": ident, "nb": data.get("notebook_id")}
            return JSONResponse({"id": ident, "title": "AI"})

        async def prubeh(request: Request):
            await zaznam(request)
            return JSONResponse({"stage": "writing", "elapsed_seconds": 1.0})

        async def pruvodce(request: Request):
            await zaznam(request)
            if request.method == "POST":
                return JSONResponse({"summary": "S", "notebook_name": "N"})
            return JSONResponse({"summary": "S"})

        async def studio(request: Request):
            await zaznam(request)
            ident = api.nove("note")
            api.poznamky[ident] = {"id": ident, "nb": request.path_params["id"]}
            return JSONResponse({"id": ident, "title": "Kartičky"})

        async def poznamka(request: Request):
            await zaznam(request)
            return JSONResponse(api.poznamky[request.path_params["id"]])

        async def relace(request: Request):
            await zaznam(request)
            if request.method == "POST":
                data = await request.json()
                ident = api.nove("chat_session")
                api.relace[ident] = {"id": ident, "notebook_id": data["notebook_id"]}
                return JSONResponse(api.relace[ident])
            nb = request.query_params.get("notebook_id")
            return JSONResponse(
                [r for r in api.relace.values() if r["notebook_id"] == nb]
            )

        async def relace_jedna(request: Request):
            await zaznam(request)
            return JSONResponse(api.relace[request.path_params["id"]])

        async def kontext(request: Request):
            await zaznam(request)
            return JSONResponse({"context": {}, "token_count": 0})

        async def hledani(request: Request):
            await zaznam(request)
            api.posledni_hledani = await request.json()
            return JSONResponse(
                {"results": [], "total_count": 0, "search_type": "text"}
            )

        async def epizody(request: Request):
            await zaznam(request)
            return JSONResponse(api.epizody)

        async def generuj(request: Request):
            await zaznam(request)
            return JSONResponse({"job_id": "command:podcast1", "status": "submitted"})

        async def modely(request: Request):
            await zaznam(request)
            return JSONResponse({"ok": True})

        async def openapi(request: Request):
            return JSONResponse({"paths": {}})

        return Starlette(
            routes=[
                Route("/api/notebooks", sesity, methods=["GET", "POST"]),
                Route("/api/notebooks/{id}", sesit, methods=["GET", "PUT", "DELETE"]),
                Route("/api/notebooks/{id}/guide", pruvodce, methods=["GET", "POST"]),
                Route("/api/notebooks/{id}/studio", studio, methods=["POST"]),
                Route(
                    "/api/notebooks/{id}/studio/report-suggestions",
                    modely,
                    methods=["POST"],
                ),
                Route(
                    "/api/notebooks/{id}/chat-config", modely, methods=["GET", "PUT"]
                ),
                Route("/api/notes/{id}/export", poznamka, methods=["GET"]),
                Route(
                    "/api/notebooks/{nb}/sources/{src}",
                    clen,
                    methods=["POST", "DELETE"],
                ),
                Route("/api/sources", zdroje, methods=["GET"]),
                Route("/api/sources", zdroj_formular, methods=["POST"]),
                Route("/api/sources/json", zdroj_json, methods=["POST"]),
                Route("/api/sources/check-duplicates", duplicity, methods=["POST"]),
                Route("/api/sources/{id}", zdroj, methods=["GET", "DELETE"]),
                Route("/api/notes", poznamky, methods=["GET", "POST"]),
                Route("/api/notes/generate", poznamka_generuj, methods=["POST"]),
                Route("/api/notes/generate/progress/{id}", prubeh, methods=["GET"]),
                Route("/api/notes/{id}", poznamka, methods=["GET"]),
                Route("/api/chat/sessions", relace, methods=["GET", "POST"]),
                Route("/api/chat/sessions/{id}", relace_jedna, methods=["GET"]),
                Route("/api/chat/context", kontext, methods=["POST"]),
                Route("/api/search", hledani, methods=["POST"]),
                Route("/api/search/ask", hledani, methods=["POST"]),
                Route("/api/podcasts/episodes", epizody, methods=["GET"]),
                Route("/api/podcasts/generate", generuj, methods=["POST"]),
                Route("/api/models/defaults", modely, methods=["GET", "PUT"]),
                Route("/openapi.json", openapi, methods=["GET"]),
            ]
        )


class FalesnePodcasty:
    async def ulohy_epizod(self):
        return {"episode:nova": "command:podcast1"}


@pytest.fixture
def prostredi():
    api = FalesneApi()
    klient = httpx.AsyncClient(transport=httpx.ASGITransport(app=api.aplikace()))
    nastaveni = Nastaveni(
        api_url="http://api",
        api_heslo=HESLO,
        token=TOKEN,
        spravci=frozenset({SPRAVCE}),
        vychozi_vlastnik=HYNEK,
        databaze=":memory:",
        mezipamet_s=0,
    )
    aplikace = vytvor_aplikaci(
        nastaveni,
        klient=klient,
        uloziste=Uloziste(":memory:"),
        podcasty=FalesnePodcasty(),  # type: ignore[arg-type]
        kontrolovat_pri_startu=False,
    )
    with TestClient(aplikace) as tc:
        yield api, tc


def jako(email: str, **extra: str) -> dict[str, str]:
    return {"X-Pristup-Token": TOKEN, "X-Auth-Request-Email": email, **extra}


def prihlas_vsechny(tc: TestClient) -> None:
    for email in (HYNEK, JANA, PETR):
        tc.get("/api/pristup/ja", headers=jako(email))


# --- identita -------------------------------------------------------------------


def test_bez_tokenu_nebo_prihlaseni_nic(prostredi):
    _, tc = prostredi
    assert tc.get("/api/notebooks").status_code == 401
    assert (
        tc.get("/api/notebooks", headers={"X-Auth-Request-Email": HYNEK}).status_code
        == 401
    )
    assert (
        tc.get("/api/notebooks", headers={"X-Pristup-Token": TOKEN}).status_code == 401
    )
    assert (
        tc.get(
            "/api/notebooks", headers=jako(HYNEK, **{"X-Pristup-Token": "spatne"})
        ).status_code
        == 401
    )


def test_api_dostane_heslo_a_ne_identitu_z_prohlizece(prostredi):
    api, tc = prostredi
    tc.get("/api/notebooks", headers=jako(HYNEK, Authorization="Bearer od-prohlizece"))
    posledni = api.hlavicky[-1]
    assert posledni["authorization"] == f"Bearer {HESLO}"
    assert "x-auth-request-email" not in posledni and "x-pristup-token" not in posledni


def test_auth_status_nehlasi_heslo(prostredi):
    _, tc = prostredi
    assert (
        tc.get("/api/auth/status", headers=jako(JANA)).json()["auth_enabled"] is False
    )


# --- vlastní prostor --------------------------------------------------------------


def test_dosavadni_data_patri_vychozimu_vlastnikovi(prostredi):
    _, tc = prostredi
    assert [n["id"] for n in tc.get("/api/notebooks", headers=jako(HYNEK)).json()] == [
        "notebook:stary"
    ]
    assert tc.get("/api/notebooks", headers=jako(JANA)).json() == []
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code == 404
    )
    assert tc.get("/api/sources/source:stary", headers=jako(JANA)).status_code == 404
    assert tc.get("/api/notes/note:stara", headers=jako(JANA)).status_code == 404


def test_novy_sesit_vidi_jen_autor(prostredi):
    _, tc = prostredi
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    assert [n["id"] for n in tc.get("/api/notebooks", headers=jako(JANA)).json()] == [
        nb
    ]
    assert nb not in [
        n["id"] for n in tc.get("/api/notebooks", headers=jako(HYNEK)).json()
    ]
    assert tc.get(f"/api/notebooks/{nb}", headers=jako(HYNEK)).status_code == 404


def test_knihovna_zdroju_jen_vlastni(prostredi):
    _, tc = prostredi
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    zdroj = tc.post(
        "/api/sources/json",
        json={"type": "text", "title": "J", "notebooks": [nb]},
        headers=jako(JANA),
    ).json()
    assert [z["id"] for z in tc.get("/api/sources", headers=jako(JANA)).json()] == [
        zdroj["id"]
    ]
    assert [z["id"] for z in tc.get("/api/sources", headers=jako(HYNEK)).json()] == [
        "source:stary"
    ]
    duplicity = tc.post(
        "/api/sources/check-duplicates", json={"type": "text"}, headers=jako(JANA)
    ).json()
    assert [d["id"] for d in duplicity["duplicates"]] == [zdroj["id"]]
    # Úloha zpracování zdroje patří Janě
    assert (
        tc.get(
            f"/api/commands/jobs/{zdroj['command_id']}", headers=jako(HYNEK)
        ).status_code
        == 404
    )


def test_nahrani_souboru_projde_beze_zmeny(prostredi):
    api, tc = prostredi
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    obsah = bytes(range(256)) * 100
    odpoved = tc.post(
        "/api/sources",
        data={"type": "upload", "title": "Soubor", "notebooks": json.dumps([nb])},
        files={"file": ("a.bin", obsah, "application/octet-stream")},
        headers=jako(JANA),
    )
    assert odpoved.status_code == 200, odpoved.text
    assert api.posledni_soubor == obsah
    assert [
        z["id"]
        for z in tc.get(f"/api/sources?notebook_id={nb}", headers=jako(JANA)).json()
    ] == [odpoved.json()["id"]]
    # Do cizího sešitu nahrát nejde
    odpoved = tc.post(
        "/api/sources",
        data={"type": "upload", "notebooks": json.dumps(["notebook:stary"])},
        files={"file": ("a.bin", b"x", "application/octet-stream")},
        headers=jako(JANA),
    )
    assert odpoved.status_code == 404


def test_zdroj_do_ciziho_sesitu_nelze(prostredi):
    _, tc = prostredi
    assert (
        tc.post(
            "/api/sources/json",
            json={"type": "text", "notebooks": ["notebook:stary"]},
            headers=jako(JANA),
        ).status_code
        == 404
    )


# --- sdílení ----------------------------------------------------------------------


def sdilej(tc: TestClient, kdo: str, sesit: str, polozky: list[dict]) -> httpx.Response:
    return tc.put(
        f"/api/pristup/sesity/{sesit}/sdileni",
        json={"sdileni": polozky},
        headers=jako(kdo),
    )


def test_sdileni_jen_lidem_s_uctem_a_jen_vlastnik(prostredi):
    _, tc = prostredi
    tc.get("/api/pristup/ja", headers=jako(JANA))
    assert (
        sdilej(
            tc,
            HYNEK,
            "notebook:stary",
            [{"komu": "neznamy@example.lab", "role": "ctenar"}],
        ).status_code
        == 400
    )
    assert (
        sdilej(
            tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "vlastnik"}]
        ).status_code
        == 400
    )
    assert (
        sdilej(
            tc, HYNEK, "notebook:stary", [{"komu": HYNEK, "role": "editor"}]
        ).status_code
        == 400
    )
    assert (
        sdilej(
            tc, JANA, "notebook:stary", [{"komu": JANA, "role": "editor"}]
        ).status_code
        == 404
    )
    assert (
        sdilej(
            tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "editor"}]
        ).status_code
        == 200
    )
    # Editor dál sdílet nesmí
    assert (
        sdilej(
            tc, JANA, "notebook:stary", [{"komu": PETR, "role": "ctenar"}]
        ).status_code
        == 403
    )


def test_ctenar_cte_a_chatuje_ale_nemeni(prostredi):
    api, tc = prostredi
    prihlas_vsechny(tc)
    assert (
        sdilej(
            tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "ctenar"}]
        ).status_code
        == 200
    )

    stitky = tc.get("/api/pristup/sesity", headers=jako(JANA)).json()
    assert stitky == {
        "notebook:stary": {
            "role": "ctenar",
            "vlastnik": HYNEK,
            "rezim": None,
            "sdileno": 0,
        }
    }
    assert (
        tc.get("/api/pristup/sesity", headers=jako(HYNEK)).json()["notebook:stary"][
            "sdileno"
        ]
        == 1
    )

    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code == 200
    )
    assert tc.get("/api/sources/source:stary", headers=jako(JANA)).status_code == 200
    assert tc.get("/api/notes/note:stara", headers=jako(JANA)).status_code == 200
    assert (
        tc.put(
            "/api/notebooks/notebook:stary", json={"name": "x"}, headers=jako(JANA)
        ).status_code
        == 403
    )
    assert (
        tc.post(
            "/api/notes",
            json={"content": "x", "notebook_id": "notebook:stary"},
            headers=jako(JANA),
        ).status_code
        == 403
    )
    assert (
        tc.delete("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code
        == 403
    )
    assert tc.delete("/api/sources/source:stary", headers=jako(JANA)).status_code == 403
    # Petr nemá nic
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(PETR)).status_code == 404
    )


def test_editor_pridava_ale_nesmaze_sesit(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    sdilej(tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "editor"}])
    assert (
        tc.put(
            "/api/notebooks/notebook:stary", json={"name": "y"}, headers=jako(JANA)
        ).status_code
        == 200
    )
    assert (
        tc.post(
            "/api/notes",
            json={"content": "x", "notebook_id": "notebook:stary"},
            headers=jako(JANA),
        ).status_code
        == 200
    )
    assert (
        tc.delete("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code
        == 403
    )
    assert (
        tc.get(
            "/api/notebooks/notebook:stary/delete-preview", headers=jako(JANA)
        ).status_code
        == 403
    )


def test_zdroj_ze_sdileneho_sesitu_nelze_odnest(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    sdilej(tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "editor"}])
    vlastni = tc.post(
        "/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)
    ).json()["id"]
    assert (
        tc.post(
            f"/api/notebooks/{vlastni}/sources/source:stary", headers=jako(JANA)
        ).status_code
        == 403
    )


def test_zruseni_sdileni_odebere_pristup(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    sdilej(tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "editor"}])
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code == 200
    )
    sdilej(tc, HYNEK, "notebook:stary", [])
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code == 404
    )
    assert tc.get("/api/notebooks", headers=jako(JANA)).json() == []


def test_rezimy_sdileni(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    # Výchozí: nikomu
    popis = tc.get(
        "/api/pristup/sesity/notebook:stary/sdileni", headers=jako(HYNEK)
    ).json()
    assert popis["rezim"] == "nikdo" and popis["sdileni"] == []
    # Všem na platformě jako čtenářům, Janě jako editorce
    odpoved = tc.put(
        "/api/pristup/sesity/notebook:stary/sdileni",
        json={
            "rezim": "vsichni",
            "role_vsichni": "ctenar",
            "sdileni": [{"komu": JANA, "role": "editor"}],
        },
        headers=jako(HYNEK),
    )
    assert odpoved.status_code == 200 and odpoved.json()["rezim"] == "vsichni"
    assert (
        tc.get("/api/pristup/sesity", headers=jako(PETR)).json()["notebook:stary"][
            "role"
        ]
        == "ctenar"
    )
    assert (
        tc.get("/api/pristup/sesity", headers=jako(JANA)).json()["notebook:stary"][
            "role"
        ]
        == "editor"
    )
    # I uživatel, který se přihlásí až teď, sešit vidí
    assert (
        tc.get(
            "/api/notebooks/notebook:stary", headers=jako("novy@example.lab")
        ).status_code
        == 200
    )
    assert (
        tc.get("/api/pristup/sesity", headers=jako(HYNEK)).json()["notebook:stary"][
            "rezim"
        ]
        == "vsichni"
    )
    # Zpět na nikomu: přístup zmizí všem a seznam lidí se vymaže
    tc.put(
        "/api/pristup/sesity/notebook:stary/sdileni",
        json={"rezim": "nikdo"},
        headers=jako(HYNEK),
    )
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(JANA)).status_code == 404
    )
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(PETR)).status_code == 404
    )
    assert (
        tc.get(
            "/api/pristup/sesity/notebook:stary/sdileni", headers=jako(HYNEK)
        ).json()["sdileni"]
        == []
    )
    assert (
        tc.put(
            "/api/pristup/sesity/notebook:stary/sdileni",
            json={"rezim": "verejne"},
            headers=jako(HYNEK),
        ).status_code
        == 400
    )


def test_chat_je_soukromy(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    sdilej(tc, HYNEK, "notebook:stary", [{"komu": JANA, "role": "ctenar"}])
    janina = tc.post(
        "/api/chat/sessions", json={"notebook_id": "notebook:stary"}, headers=jako(JANA)
    ).json()["id"]
    hynkova = tc.post(
        "/api/chat/sessions",
        json={"notebook_id": "notebook:stary"},
        headers=jako(HYNEK),
    ).json()["id"]
    assert [
        r["id"]
        for r in tc.get(
            "/api/chat/sessions?notebook_id=notebook:stary", headers=jako(JANA)
        ).json()
    ] == [janina]
    assert [
        r["id"]
        for r in tc.get(
            "/api/chat/sessions?notebook_id=notebook:stary", headers=jako(HYNEK)
        ).json()
    ] == [hynkova]
    assert (
        tc.get(f"/api/chat/sessions/{hynkova}", headers=jako(JANA)).status_code == 404
    )
    assert (
        tc.post(
            "/api/chat/execute",
            json={"session_id": hynkova, "message": "x", "context": {}},
            headers=jako(JANA),
        ).status_code
        == 404
    )


def test_kontext_chatu_jen_ze_sesitu(prostredi):
    _, tc = prostredi
    vlastni = tc.post(
        "/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)
    ).json()["id"]
    telo = {
        "notebook_id": vlastni,
        "context_config": {"sources": {"source:stary": "full content"}},
    }
    assert (
        tc.post("/api/chat/context", json=telo, headers=jako(JANA)).status_code == 404
    )
    telo["context_config"] = {"sources": {}}
    assert (
        tc.post("/api/chat/context", json=telo, headers=jako(JANA)).status_code == 200
    )


# --- hledání ----------------------------------------------------------------------


def test_hledani_jen_v_pristupnych_sesitech(prostredi):
    api, tc = prostredi
    vlastni = tc.post(
        "/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)
    ).json()["id"]
    assert (
        tc.post("/api/search", json={"query": "x"}, headers=jako(JANA)).status_code
        == 200
    )
    assert api.posledni_hledani["notebook_ids"] == [vlastni]
    assert (
        tc.post(
            "/api/search",
            json={"query": "x", "notebook_ids": ["notebook:stary"]},
            headers=jako(JANA),
        ).status_code
        == 404
    )
    assert (
        tc.post(
            "/api/search/ask",
            json={
                "question": "x",
                "notebook_id": vlastni,
                "strategy_model": "m",
                "answer_model": "m",
                "final_answer_model": "m",
            },
            headers=jako(JANA),
        ).status_code
        == 200
    )
    assert (
        api.posledni_hledani["notebook_ids"] == [vlastni]
        and "notebook_id" not in api.posledni_hledani
    )


def test_hledani_bez_sesitu_nevraci_nic(prostredi):
    api, tc = prostredi
    api.posledni_hledani = None
    odpoved = tc.post("/api/search", json={"query": "x"}, headers=jako(PETR))
    assert odpoved.json()["results"] == [] and api.posledni_hledani is None
    assert (
        tc.post(
            "/api/search/ask", json={"question": "x"}, headers=jako(PETR)
        ).status_code
        == 400
    )


# --- podcasty a úlohy -------------------------------------------------------------


def test_podcasty_jsou_soukrome(prostredi):
    _, tc = prostredi
    assert (
        tc.post(
            "/api/podcasts/generate",
            json={"episode_profile": "a", "speaker_profile": "b", "episode_name": "c"},
            headers=jako(JANA),
        ).status_code
        == 200
    )
    assert [
        e["id"] for e in tc.get("/api/podcasts/episodes", headers=jako(JANA)).json()
    ] == ["episode:nova"]
    assert [
        e["id"] for e in tc.get("/api/podcasts/episodes", headers=jako(HYNEK)).json()
    ] == ["episode:stara"]
    assert (
        tc.get("/api/podcasts/jobs/command:podcast1", headers=jako(HYNEK)).status_code
        == 404
    )


# --- společné nastavení a neznámé adresy ------------------------------------------


def test_nastaveni_meni_jen_spravce(prostredi):
    _, tc = prostredi
    assert tc.get("/api/models/defaults", headers=jako(JANA)).status_code == 200
    assert (
        tc.put("/api/models/defaults", json={}, headers=jako(JANA)).status_code == 403
    )
    assert (
        tc.put("/api/models/defaults", json={}, headers=jako(SPRAVCE)).status_code
        == 200
    )


def test_neznama_adresa_je_zakazana(prostredi):
    _, tc = prostredi
    odpoved = tc.get("/api/neco-noveho", headers=jako(SPRAVCE))
    assert odpoved.status_code == 403
    assert (
        tc.get("/api/commands/registry/debug", headers=jako(SPRAVCE)).status_code == 403
    )


def test_spravce_nevidi_cizi_sesity(prostredi):
    _, tc = prostredi
    assert tc.get("/api/notebooks", headers=jako(SPRAVCE)).json() == []
    assert (
        tc.get("/api/notebooks/notebook:stary", headers=jako(SPRAVCE)).status_code
        == 404
    )


def test_uzivatele_pro_nabidku(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    assert sorted(
        tc.get("/api/pristup/uzivatele?hledat=example", headers=jako(HYNEK)).json()
    ) == [JANA, PETR]


def test_json_bez_chyby_pri_spatnem_tele(prostredi):
    _, tc = prostredi
    odpoved = tc.post(
        "/api/search",
        content=b"{nejson",
        headers={**jako(JANA), "Content-Type": "application/json"},
    )
    assert odpoved.status_code == 400
    assert json.loads(odpoved.content)["detail"] == "Invalid JSON"


def test_prubeh_generovani_vidi_jen_autor(prostredi):
    _, tc = prostredi
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    odpoved = tc.post(
        "/api/notes/generate",
        json={"notebook_id": nb, "prompt": "Shrň", "progress_id": "prubeh-jana-1"},
        headers=jako(JANA),
    )
    assert odpoved.status_code == 200
    cesta = "/api/notes/generate/progress/prubeh-jana-1"
    assert tc.get(cesta, headers=jako(JANA)).json()["stage"] == "writing"
    assert tc.get(cesta, headers=jako(PETR)).status_code == 404
    assert (
        tc.get(
            "/api/notes/generate/progress/neznamy-123", headers=jako(JANA)
        ).status_code
        == 404
    )
    # cizí progress_id si nikdo nepřivlastní
    prihlas_vsechny(tc)
    nb_petr = tc.post(
        "/api/notebooks", json={"name": "Petrův"}, headers=jako(PETR)
    ).json()["id"]
    odpoved = tc.post(
        "/api/notes/generate",
        json={"notebook_id": nb_petr, "prompt": "x", "progress_id": "prubeh-jana-1"},
        headers=jako(PETR),
    )
    assert odpoved.status_code == 400


def test_pruvodce_sesitu_cte_ctenar_generuje_editor(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    cesta = f"/api/notebooks/{nb}/guide"
    # cizí sešit: nic
    assert tc.get(cesta, headers=jako(PETR)).status_code == 404
    assert tc.post(cesta, json={}, headers=jako(PETR)).status_code == 404
    sdilej(tc, JANA, nb, [{"komu": PETR, "role": "ctenar"}])
    assert tc.get(cesta, headers=jako(PETR)).status_code == 200
    assert tc.post(cesta, json={}, headers=jako(PETR)).status_code == 403
    odpoved = tc.post(
        cesta,
        json={"apply_title": True, "progress_id": "pruvodce-jana"},
        headers=jako(JANA),
    )
    assert odpoved.status_code == 200
    prubeh = "/api/notes/generate/progress/pruvodce-jana"
    assert tc.get(prubeh, headers=jako(JANA)).status_code == 200
    assert tc.get(prubeh, headers=jako(PETR)).status_code == 404


def test_studio_generuje_editor_a_vystup_patri_autorovi(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    cesta = f"/api/notebooks/{nb}/studio"
    assert (
        tc.post(cesta, json={"kind": "flashcards"}, headers=jako(PETR)).status_code
        == 404
    )
    sdilej(tc, JANA, nb, [{"komu": PETR, "role": "ctenar"}])
    assert (
        tc.post(cesta, json={"kind": "flashcards"}, headers=jako(PETR)).status_code
        == 403
    )
    sdilej(tc, JANA, nb, [{"komu": PETR, "role": "editor"}])
    odpoved = tc.post(
        cesta,
        json={"kind": "mindmap", "progress_id": "studio-petr-1"},
        headers=jako(PETR),
    )
    assert odpoved.status_code == 200
    poznamka = odpoved.json()["id"]
    assert tc.get(f"/api/notes/{poznamka}", headers=jako(PETR)).status_code == 200
    assert tc.get(f"/api/notes/{poznamka}", headers=jako(JANA)).status_code == 200
    assert (
        tc.get(
            "/api/notes/generate/progress/studio-petr-1", headers=jako(JANA)
        ).status_code
        == 404
    )


def test_pomocne_cesty_studia_a_konfigurace_chatu(prostredi):
    _, tc = prostredi
    prihlas_vsechny(tc)
    nb = tc.post("/api/notebooks", json={"name": "Janin"}, headers=jako(JANA)).json()[
        "id"
    ]
    navrhy = f"/api/notebooks/{nb}/studio/report-suggestions"
    konfigurace = f"/api/notebooks/{nb}/chat-config"
    # cizí sešit: nic
    assert tc.post(navrhy, json={}, headers=jako(PETR)).status_code == 404
    assert tc.get(konfigurace, headers=jako(PETR)).status_code == 404
    sdilej(tc, JANA, nb, [{"komu": PETR, "role": "ctenar"}])
    # čtenář konfiguraci vidí, ale nemění ji a negeneruje návrhy
    assert tc.get(konfigurace, headers=jako(PETR)).status_code == 200
    assert tc.put(konfigurace, json={}, headers=jako(PETR)).status_code == 403
    assert tc.post(navrhy, json={}, headers=jako(PETR)).status_code == 403
    sdilej(tc, JANA, nb, [{"komu": PETR, "role": "editor"}])
    assert tc.put(konfigurace, json={}, headers=jako(PETR)).status_code == 200
    assert tc.post(navrhy, json={}, headers=jako(PETR)).status_code == 200
    # stažení výstupu: jako čtení poznámky
    poznamka = tc.post(
        f"/api/notebooks/{nb}/studio", json={"kind": "quiz"}, headers=jako(JANA)
    ).json()["id"]
    assert (
        tc.get(f"/api/notes/{poznamka}/export", headers=jako(PETR)).status_code == 200
    )
    assert (
        tc.get(f"/api/notes/{poznamka}/export", headers=jako(HYNEK)).status_code == 404
    )

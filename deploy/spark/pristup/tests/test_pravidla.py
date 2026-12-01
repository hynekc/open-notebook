"""Pokrytí API Open Notebooku pravidly služby přístup.

Po převzetí nové verze Open Notebooku tento test selže, pokud přibyla adresa
API bez pravidla nebo pravidlo míří na adresu, která zmizela. Pak se upraví
pravidla.py (postup v PREVZETI-NOVE-VERZE.md).
"""

import pytest
from pristup import pravidla
from pristup.app import OBSLUHY


@pytest.fixture(scope="module")
def cesty_api():
    from api.main import app

    return app.openapi()["paths"]


def test_kazda_adresa_api_ma_pravidlo(cesty_api):
    chybi = pravidla.nepokryte(cesty_api)
    assert chybi == [], (
        "Tyto adresy API nemají pravidlo v pravidla.py (služba je zatím zakazuje): "
        + ", ".join(chybi)
    )


def test_zadne_zastarale_pravidlo(cesty_api):
    assert pravidla.zastarale(cesty_api) == []


def test_kazde_pravidlo_ma_obsluhu():
    obecne = {pravidla.VSICHNI, pravidla.SPRAVCE, pravidla.ZAKAZANO}
    bez_obsluhy = {
        druh
        for druh in pravidla.PRAVIDLA.values()
        if druh not in obecne and druh not in OBSLUHY
    }
    assert bez_obsluhy == set()


@pytest.mark.parametrize(
    "metoda,cesta,ocekavany",
    [
        ("POST", "/api/sources/json", "zdroj_vytvor"),
        ("POST", "/api/sources/check-duplicates", "zdroj_duplicity"),
        ("GET", "/api/sources/source:abc", "zdroj_cti"),
        ("GET", "/api/credentials/status", pravidla.VSICHNI),
        ("GET", "/api/credentials/credential:x", pravidla.VSICHNI),
        ("PUT", "/api/credentials/credential:x", pravidla.SPRAVCE),
        ("GET", "/api/models/defaults", pravidla.VSICHNI),
        ("DELETE", "/api/models/model:1", pravidla.SPRAVCE),
        (
            "POST",
            "/api/sources/source:a/chat/sessions/chat_session:b/messages",
            "zdroj_chat_relace",
        ),
        ("GET", "/api/notebooks/notebook:1/delete-preview", "sesit_vlastnik"),
    ],
)
def test_vyber_pravidla(metoda, cesta, ocekavany):
    nalez = pravidla.najdi(metoda, cesta)
    assert nalez is not None
    assert nalez[0].druh == ocekavany


def test_neznama_adresa_nema_pravidlo():
    assert pravidla.najdi("GET", "/api/neco-noveho") is None
    assert pravidla.najdi("PATCH", "/api/notebooks/notebook:1") is None

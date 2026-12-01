"""Kontrola konfigurace nginx z generovat-vice-uzivatelu.py.

Autor: Hynek Cihlář (Bc. Hynek Cihlář)
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parents[2] / "generovat-vice-uzivatelu.py"
_spec = importlib.util.spec_from_file_location("generator", SKRIPT)
assert _spec and _spec.loader
generator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generator)

TOKEN = "a1" * 24
ENV = {
    "ON_HOSTNAME": "notebook.example.lab",
    "PRISTUP_TOKEN": TOKEN,
    "ON_MAX_UPLOAD_MB": "100",
}
IDENTITA = (
    "X-Auth-Request-User",
    "X-Auth-Request-Groups",
    "X-Auth-Request-Preferred-Username",
    "X-Auth-Request-Access-Token",
    "Authorization",
)


def _location(conf: str, hlavicka: str) -> str:
    """Tělo bloku location (bez vnořených bloků)."""
    m = re.search(re.escape(hlavicka) + r" \{\n(.*?)\n\t\}", conf, re.S)
    assert m, hlavicka
    return m.group(1)


def test_api_jen_pres_sluzbu_pristup_s_tokenem() -> None:
    conf = generator.nginx_conf(ENV)
    api = _location(conf, "location /api/")
    assert "proxy_pass $on_pristup;" in api
    assert f'proxy_set_header X-Pristup-Token "{TOKEN}";' in api
    assert "auth_request /oauth2/auth;" in api
    assert "proxy_set_header X-Auth-Request-Email $on_email;" in api
    assert "proxy_buffering off;" in api


def test_rozhrani_bez_tokenu() -> None:
    conf = generator.nginx_conf(ENV)
    ui = _location(conf, "location /")
    assert "proxy_pass $on_ui;" in ui
    assert 'proxy_set_header X-Pristup-Token "";' in ui
    assert "auth_request /oauth2/auth;" in ui
    assert conf.count(TOKEN) == 1


@pytest.mark.parametrize("blok", ["location /api/", "location /"])
def test_podvrzene_hlavicky_se_zahodi(blok: str) -> None:
    telo = _location(generator.nginx_conf(ENV), blok)
    for hlavicka in IDENTITA:
        assert f'proxy_set_header {hlavicka} "";' in telo


def test_kontrola_prihlaseni_jen_vnitrni() -> None:
    auth = _location(generator.nginx_conf(ENV), "location = /oauth2/auth")
    assert "internal;" in auth
    assert "proxy_pass_request_body off;" in auth


def test_spatne_hodnoty() -> None:
    with pytest.raises(generator.ChybaKonfigurace):
        generator.nginx_conf({**ENV, "PRISTUP_TOKEN": 'abc";x'})
    with pytest.raises(generator.ChybaKonfigurace):
        generator.nginx_conf({**ENV, "ON_MAX_UPLOAD_MB": "100m"})

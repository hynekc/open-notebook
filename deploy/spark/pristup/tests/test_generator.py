"""Kontrola konfigurace nginx z generovat-vice-uzivatelu.py.

Autor: Hynek Cihlář (Bc. Hynek Cihlář)
"""

from __future__ import annotations

import importlib.util
import os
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


def test_barvy_z_globals_css() -> None:
    css = """
    @import "x";
    @theme inline { --font-sans: x; }
    /* komentář { } */
    :root { --bg: #fff; --ink: #000; color: red; }
    .dark { --bg: #111; }
    @layer base { .dark { color-scheme: dark; } }
    body { margin: 0; }
    """
    vystup = generator.barvy_open_notebooku(css)
    assert ":root {\n  --bg: #fff;\n  --ink: #000;\n}" in vystup
    assert ".dark {\n  --bg: #111;\n}" in vystup
    assert "--font-sans" not in vystup and "color: red" not in vystup
    assert "margin" not in vystup


def test_prihlasovaci_stranka(tmp_path) -> None:
    skript_dir = SKRIPT.parent
    generator.priprav_prihlasovaci_stranku(skript_dir, tmp_path, False)
    web = tmp_path / "dex-web"
    for soubor in (
        "templates/login.html",
        "templates/password.html",
        "templates/approval.html",
        "static/main.css",
        "robots.txt",
        "themes/opennotebook/styles.css",
        "themes/opennotebook/texts.js",
    ):
        assert (web / soubor).is_file(), soubor
    tokeny = (web / "themes/opennotebook/tokens.css").read_text(encoding="utf-8")
    assert ":root {" in tokeny and ".dark {" in tokeny and "--primary:" in tokeny
    # opakované spuštění přepíše výsledek beze zbytků
    generator.priprav_prihlasovaci_stranku(skript_dir, tmp_path, False)
    assert not (tmp_path / "dex-web.novy").exists()


def test_dex_pouziva_vzhled_open_notebooku() -> None:
    import json

    env = {
        "ON_HOSTNAME": "notebook.example.lab",
        "OAUTH2_CLIENT_SECRET": "x",
        "LDAP_ZAPNUTO": "false",
    }
    ucty = [{"email": "a@b.c", "heslo": "$2y$12$" + "a" * 53}]
    konfigurace = json.loads(generator.dex_yaml(ucty, env).split("\n", 1)[1])
    assert konfigurace["frontend"]["dir"] == "/srv/dex/web"
    assert konfigurace["frontend"]["theme"] == "opennotebook"


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() != 0, reason="jen pod rootem"
)
def test_pod_rootem_preda_soubory_uzivateli_dexu(tmp_path) -> None:
    # aktualizovat.sh běží přes sudo: dex.yaml (0600) musí patřit ON_UID,
    # jinak ho Dex nepřečte a dokola se restartuje
    soubor = tmp_path / "dex.yaml"
    soubor.write_text("x")
    os.chmod(soubor, 0o600)
    web = tmp_path / "dex-web" / "themes"
    web.mkdir(parents=True)
    (web / "styles.css").write_text("x")
    generator.predej_vlastnikovi(
        [soubor, tmp_path / "dex-web", tmp_path / "chybi"],
        {"ON_UID": "1001", "ON_GID": "1002"},
    )
    for cesta in (soubor, web, web / "styles.css"):
        assert (cesta.stat().st_uid, cesta.stat().st_gid) == (1001, 1002)
    assert soubor.stat().st_mode & 0o777 == 0o600

#!/usr/bin/env python3
"""Vygeneruje konfiguraci přihlašování pro Open Notebook s více uživateli.

Autor: Hynek Cihlář (Bc. Hynek Cihlář)

Všichni uživatelé pracují v jedné instanci Open Notebooku. Vlastní prostor
každého uživatele a sdílení sešitů hlídá služba přístup (složka pristup/).
Tento skript připraví přihlašování před ní:

Čte:
  .env              – ON_HOSTNAME, TLS_REZIM, OAUTH2_*, LDAP_*, PRISTUP_TOKEN, ...
  uzivatele.conf    – místní účty (lidé bez doménového účtu); vzor
                      uzivatele.conf.example. Uživatelé z LDAP se nevypisují.

Zapisuje do složky vice-uzivatelu/ (není v gitu, práva 600):
  Caddyfile   – HTTPS, přihlášení přes oauth2-proxy, /api/* do služby přístup
  dex.yaml    – místní účty a/nebo napojení na LDAP (UCS)

Jen standardní knihovna Pythonu. Spuštění:
  python3 generovat-vice-uzivatelu.py [--nanecisto]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from pathlib import Path

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+$")
BCRYPT_RE = re.compile(r"^\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}$")


class ChybaKonfigurace(Exception):
    pass


def nacti_env(soubor: Path) -> dict[str, str]:
    """Jednoduchý čtenář .env (KLIC=hodnota, # komentáře, volitelné uvozovky)."""
    hodnoty: dict[str, str] = {}
    if not soubor.exists():
        raise ChybaKonfigurace(f"Chybí soubor {soubor}")
    for radek in soubor.read_text(encoding="utf-8").splitlines():
        radek = radek.strip()
        if not radek or radek.startswith("#") or "=" not in radek:
            continue
        klic, hodnota = radek.split("=", 1)
        hodnota = hodnota.strip()
        if len(hodnota) >= 2 and hodnota[0] == hodnota[-1] and hodnota[0] in "'\"":
            hodnota = hodnota[1:-1]
        hodnoty[klic.strip()] = hodnota
    return hodnoty


def ano(hodnota: str | None) -> bool:
    return (hodnota or "").strip().lower() in {"1", "true", "ano", "yes"}


def nacti_mistni_ucty(soubor: Path) -> list[dict]:
    """Řádky „e-mail heslo=<bcrypt>“; soubor může chybět (jen LDAP)."""
    if not soubor.exists():
        return []
    ucty: list[dict] = []
    for cislo, radek in enumerate(soubor.read_text(encoding="utf-8").splitlines(), 1):
        # bcrypt otisk znak # neobsahuje, komentář lze uříznout bezpečně
        radek = radek.split("#", 1)[0].strip()
        if not radek:
            continue
        casti = radek.split()
        email = casti[0].lower()
        volby = dict(c.split("=", 1) for c in casti[1:] if "=" in c)
        if not EMAIL_RE.match(email):
            raise ChybaKonfigurace(
                f"uzivatele.conf řádek {cislo}: „{email}“ není e-mail"
            )
        if not BCRYPT_RE.match(volby.get("heslo", "")):
            raise ChybaKonfigurace(
                f"uzivatele.conf řádek {cislo}: chybí heslo=<bcrypt otisk> "
                "(vytvoříte příkazem z VICE-UZIVATELU.md)"
            )
        ucty.append({"email": email, "heslo": volby["heslo"]})
    emaily = [u["email"] for u in ucty]
    duplicity = sorted({e for e in emaily if emaily.count(e) > 1})
    if duplicity:
        raise ChybaKonfigurace(f"uzivatele.conf: opakuje se {', '.join(duplicity)}")
    return ucty


def caddyfile(env: dict[str, str]) -> str:
    host = env["ON_HOSTNAME"]
    rezim = env.get("TLS_REZIM", "ucs").strip().lower()
    if rezim == "ucs":
        tls = "tls /certs/notebook.crt /certs/notebook.key"
    elif rezim == "interni":
        tls = "tls internal"
    else:
        raise ChybaKonfigurace("TLS_REZIM v .env musí být „ucs“ nebo „interni“")
    max_mb = env.get("ON_MAX_UPLOAD_MB", "100")
    token = env["PRISTUP_TOKEN"]
    return f"""# VYGENEROVÁNO skriptem generovat-vice-uzivatelu.py – neupravujte ručně.
# Obsahuje PRISTUP_TOKEN. Necommitovat.
{{
\tadmin off
}}

http://{host} {{
\tredir https://{host}{{uri}} permanent
}}

{host} {{
\t{tls}

\trequest_body {{
\t\tmax_size {max_mb}MB
\t}}

\t# Přihlašovací server (místní účty a LDAP UCS) – bez kontroly přihlášení
\thandle /dex/* {{
\t\treverse_proxy dex:5556
\t}}

\t# Přihlášení, odhlášení a návrat z Dexu
\thandle /oauth2/* {{
\t\treverse_proxy oauth2-proxy:4180 {{
\t\t\theader_up X-Real-IP {{remote_host}}
\t\t\theader_up X-Forwarded-Uri {{uri}}
\t\t}}
\t}}

\thandle {{
\t\troute {{
\t\t\t# Hlavičky s identitou smí nastavit jen oauth2-proxy a Caddy, nikdy prohlížeč
\t\t\trequest_header -X-Auth-Request-Email
\t\t\trequest_header -X-Auth-Request-User
\t\t\trequest_header -X-Auth-Request-Groups
\t\t\trequest_header -X-Auth-Request-Preferred-Username
\t\t\trequest_header -X-Pristup-Token

\t\t\tforward_auth oauth2-proxy:4180 {{
\t\t\t\turi /oauth2/auth
\t\t\t\theader_up X-Real-IP {{remote_host}}
\t\t\t\tcopy_headers X-Auth-Request-Email
\t\t\t\t@neprihlasen status 401
\t\t\t\thandle_response @neprihlasen {{
\t\t\t\t\tredir * /oauth2/sign_in?rd={{scheme}}://{{host}}{{uri}}
\t\t\t\t}}
\t\t\t}}

\t\t\t# API Open Notebooku jen přes službu přístup (práva k sešitům)
\t\t\t@api path /api/*
\t\t\treverse_proxy @api pristup:8090 {{
\t\t\t\theader_up X-Pristup-Token "{token}"
\t\t\t\tflush_interval -1
\t\t\t\ttransport http {{
\t\t\t\t\tread_timeout 600s
\t\t\t\t\twrite_timeout 600s
\t\t\t\t}}
\t\t\t}}

\t\t\t# Rozhraní Open Notebooku
\t\t\treverse_proxy open_notebook:8502 {{
\t\t\t\tflush_interval -1
\t\t\t}}
\t\t}}
\t}}
}}
"""


def dex_yaml(ucty: list[dict], env: dict[str, str]) -> str:
    host = env["ON_HOSTNAME"]
    konfigurace: dict = {
        "issuer": f"https://{host}/dex",
        "storage": {"type": "memory"},
        "web": {"http": "0.0.0.0:5556"},
        "frontend": {"issuer": "Open Notebook", "theme": "light"},
        "oauth2": {"skipApprovalScreen": True},
        "expiry": {"idTokens": "1h"},
        "logger": {"level": "info"},
        "staticClients": [
            {
                "id": "open-notebook",
                "name": "Open Notebook",
                "secret": env["OAUTH2_CLIENT_SECRET"],
                "redirectURIs": [f"https://{host}/oauth2/callback"],
            }
        ],
        "enablePasswordDB": bool(ucty),
    }
    if ucty:
        konfigurace["staticPasswords"] = [
            {
                "email": u["email"],
                "hash": u["heslo"],
                "username": u["email"].split("@", 1)[0],
                "userID": str(
                    uuid.uuid5(uuid.NAMESPACE_URL, "open-notebook:" + u["email"])
                ),
            }
            for u in ucty
        ]
    if ano(env.get("LDAP_ZAPNUTO")):
        for klic in (
            "LDAP_HOST",
            "LDAP_BIND_DN",
            "LDAP_BIND_PW",
            "LDAP_USERS_DN",
            "LDAP_EMAIL_PRIPONA",
        ):
            if not env.get(klic):
                raise ChybaKonfigurace(f"LDAP_ZAPNUTO=true, ale v .env chybí {klic}")
        konfigurace["connectors"] = [
            {
                "type": "ldap",
                "id": "ucs",
                "name": env.get("LDAP_NAZEV", "Doménový účet (UCS)"),
                "config": {
                    "host": env["LDAP_HOST"],
                    "rootCA": "/etc/dex/ucs-root-ca.crt",
                    "bindDN": env["LDAP_BIND_DN"],
                    "bindPW": env["LDAP_BIND_PW"],
                    "usernamePrompt": "Uživatelské jméno (UCS)",
                    "userSearch": {
                        "baseDN": env["LDAP_USERS_DN"],
                        "filter": env.get("LDAP_FILTR") or "(objectClass=person)",
                        "username": "uid",
                        "idAttr": "uid",
                        # e-mail = <uid>@<LDAP_EMAIL_PRIPONA> (Dex skládá z nameAttr)
                        "nameAttr": "uid",
                        "emailAttr": "mailPrimaryAddress",
                        "emailSuffix": env["LDAP_EMAIL_PRIPONA"],
                        "preferredUsernameAttr": "uid",
                    },
                },
            }
        ]
    if not ucty and not ano(env.get("LDAP_ZAPNUTO")):
        raise ChybaKonfigurace("Není zapnuté LDAP ani zadaný žádný místní účet")
    # JSON je platný YAML a bezpečně ošetří všechny znaky v heslech a otiscích
    return (
        "# VYGENEROVÁNO skriptem generovat-vice-uzivatelu.py – neupravujte ručně.\n"
        + json.dumps(konfigurace, ensure_ascii=False, indent=2)
        + "\n"
    )


def zapis(soubor: Path, obsah: str, nanecisto: bool) -> None:
    if nanecisto:
        print(f"  nanečisto (nezapsáno): {soubor}")
        return
    soubor.parent.mkdir(parents=True, exist_ok=True)
    docasny = soubor.with_suffix(soubor.suffix + ".novy")
    docasny.write_text(obsah, encoding="utf-8")
    os.chmod(docasny, 0o600)
    docasny.replace(soubor)
    print(f"  zapsáno: {soubor}")


def main() -> int:
    skript_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Přihlašování pro Open Notebook s více uživateli."
    )
    parser.add_argument("--env", default=str(skript_dir / ".env"))
    parser.add_argument("--uzivatele", default=str(skript_dir / "uzivatele.conf"))
    parser.add_argument("--vystup", default=str(skript_dir / "vice-uzivatelu"))
    parser.add_argument(
        "--nanecisto", action="store_true", help="jen zkontrolovat, nic nezapisovat"
    )
    args = parser.parse_args()

    try:
        env = nacti_env(Path(args.env))
        for klic in (
            "ON_HOSTNAME",
            "ON_DATA_DIR",
            "OAUTH2_CLIENT_SECRET",
            "OAUTH2_COOKIE_SECRET",
            "PRISTUP_TOKEN",
            "PRISTUP_VYCHOZI_VLASTNIK",
            "OPEN_NOTEBOOK_PASSWORD",
        ):
            if not env.get(klic):
                raise ChybaKonfigurace(f"V .env chybí {klic}")
        if len(env["PRISTUP_TOKEN"]) < 32:
            raise ChybaKonfigurace(
                "PRISTUP_TOKEN musí mít aspoň 32 znaků (openssl rand -hex 24)"
            )
        ucty = nacti_mistni_ucty(Path(args.uzivatele))
        print(
            f"Přihlášení: LDAP {'zapnuté' if ano(env.get('LDAP_ZAPNUTO')) else 'vypnuté'}, "
            f"místních účtů {len(ucty)}"
        )
        for u in ucty:
            print(f"  místní účet: {u['email']}")
        print(f"Výchozí vlastník dosavadních sešitů: {env['PRISTUP_VYCHOZI_VLASTNIK']}")
        print(f"Správci: {env.get('PRISTUP_SPRAVCI') or '(žádní)'}")
        vystup = Path(args.vystup)
        zapis(vystup / "Caddyfile", caddyfile(env), args.nanecisto)
        zapis(vystup / "dex.yaml", dex_yaml(ucty, env), args.nanecisto)
        if not args.nanecisto:
            slozka = Path(env["ON_DATA_DIR"]) / "pristup"
            if not slozka.exists():
                slozka.mkdir(parents=True)
                print(f"  vytvořena složka: {slozka}")
            uid = str(os.getuid())
            if uid != env.get("ON_UID", "1000"):
                print(
                    f"  POZOR: běžíte pod UID {uid}, Dex a služba přístup běží pod UID "
                    f"{env.get('ON_UID', '1000')} – doplňte do .env ON_UID={uid} a ON_GID={os.getgid()}"
                )
    except ChybaKonfigurace as e:
        print(f"CHYBA: {e}", file=sys.stderr)
        return 1
    print("HOTOVO")
    return 0


if __name__ == "__main__":
    sys.exit(main())

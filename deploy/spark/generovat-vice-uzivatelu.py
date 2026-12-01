#!/usr/bin/env python3
"""Vygeneruje konfiguraci přihlašování pro Open Notebook s více uživateli.

Autor: Hynek Cihlář (Bc. Hynek Cihlář)

Všichni uživatelé pracují v jedné instanci Open Notebooku. Vlastní prostor
každého uživatele a sdílení sešitů hlídá služba přístup (složka pristup/).
Tento skript připraví přihlašování před ní:

Čte:
  .env              – ON_HOSTNAME, OAUTH2_*, LDAP_*, PRISTUP_TOKEN, ...
  uzivatele.conf    – místní účty (lidé bez doménového účtu); vzor
                      uzivatele.conf.example. Uživatelé z LDAP se nevypisují.

Zapisuje do složky vice-uzivatelu/ (není v gitu, práva 600):
  nginx.conf  – HTTPS, přihlášení přes oauth2-proxy, /api/* do služby přístup
  dex.yaml    – místní účty a/nebo napojení na LDAP (UCS)
  dex-web/    – přihlašovací stránka ve vzhledu Open Notebooku (ze složky
                dex-web/ a barev z frontend/src/app/globals.css)

Jen standardní knihovna Pythonu. Spuštění:
  python3 generovat-vice-uzivatelu.py [--nanecisto]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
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


def nginx_conf(env: dict[str, str]) -> str:
    host = env["ON_HOSTNAME"]
    max_mb = env.get("ON_MAX_UPLOAD_MB", "100")
    if not max_mb.isdigit():
        raise ChybaKonfigurace("ON_MAX_UPLOAD_MB v .env musí být celé číslo")
    token = env["PRISTUP_TOKEN"]
    if not re.fullmatch(r"[A-Za-z0-9]+", token):
        raise ChybaKonfigurace(
            "PRISTUP_TOKEN smí obsahovat jen písmena a číslice (openssl rand -hex 24)"
        )
    # Hlavičky s identitou smí nastavit jen oauth2-proxy a nginx, nikdy prohlížeč.
    # Prázdná hodnota v proxy_set_header znamená, že se hlavička nepředá vůbec.
    # proxy_set_header v location ruší zděděné, proto je každá location úplná.
    identita = """\
\t\tauth_request /oauth2/auth;
\t\terror_page 401 = @prihlaseni;
\t\tauth_request_set $on_email $upstream_http_x_auth_request_email;
\t\tproxy_set_header Host $host;
\t\tproxy_set_header X-Real-IP $remote_addr;
\t\tproxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
\t\tproxy_set_header X-Forwarded-Proto https;
\t\tproxy_set_header X-Forwarded-Host $host;
\t\tproxy_set_header Upgrade $http_upgrade;
\t\tproxy_set_header Connection $on_connection;
\t\tproxy_set_header X-Auth-Request-Email $on_email;
\t\tproxy_set_header X-Auth-Request-User "";
\t\tproxy_set_header X-Auth-Request-Groups "";
\t\tproxy_set_header X-Auth-Request-Preferred-Username "";
\t\tproxy_set_header X-Auth-Request-Access-Token "";
\t\tproxy_set_header Authorization "";
\t\tproxy_buffering off;
\t\tproxy_request_buffering off;
\t\tproxy_read_timeout 600s;
\t\tproxy_send_timeout 600s;"""
    return f"""# VYGENEROVÁNO skriptem generovat-vice-uzivatelu.py – neupravujte ručně.
# Obsahuje PRISTUP_TOKEN. Necommitovat.

map $http_upgrade $on_connection {{
\tdefault upgrade;
\t"" close;
}}

server {{
\tlisten 80;
\tlisten [::]:80;
\tserver_name {host};
\treturn 301 https://{host}$request_uri;
}}

server {{
\tlisten 443 ssl;
\tlisten [::]:443 ssl;
\thttp2 on;
\tserver_name {host};

\tssl_certificate /certs/notebook.crt;
\tssl_certificate_key /certs/notebook.key;
\tssl_protocols TLSv1.2 TLSv1.3;
\tssl_session_cache shared:on_ssl:10m;
\tadd_header Strict-Transport-Security "max-age=31536000" always;
\tserver_tokens off;

\tclient_max_body_size {max_mb}m;
\tproxy_http_version 1.1;

\t# Adresy kontejnerů se zjišťují za běhu přes DNS Dockeru, takže restart
\t# kontejneru (nová IP adresa) nevyžaduje restart nginx.
\tresolver 127.0.0.11 valid=10s ipv6=off;
\tset $on_dex http://dex:5556;
\tset $on_oauth2 http://oauth2-proxy:4180;
\tset $on_pristup http://pristup:8090;
\tset $on_ui http://open_notebook:8502;

\t# Přihlašovací server (místní účty a LDAP UCS) – bez kontroly přihlášení
\tlocation /dex/ {{
\t\tproxy_set_header Host $host;
\t\tproxy_set_header X-Forwarded-Proto https;
\t\tproxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
\t\tproxy_pass $on_dex;
\t}}

\t# Přihlášení, odhlášení a návrat z Dexu
\tlocation /oauth2/ {{
\t\tproxy_set_header Host $host;
\t\tproxy_set_header X-Real-IP $remote_addr;
\t\tproxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
\t\tproxy_set_header X-Forwarded-Proto https;
\t\tproxy_set_header X-Forwarded-Host $host;
\t\tproxy_set_header X-Forwarded-Uri $request_uri;
\t\tproxy_pass $on_oauth2;
\t}}

\t# Kontrola přihlášení (podřízený požadavek auth_request)
\tlocation = /oauth2/auth {{
\t\tinternal;
\t\tproxy_pass_request_body off;
\t\tproxy_set_header Content-Length "";
\t\tproxy_set_header Host $host;
\t\tproxy_set_header X-Real-IP $remote_addr;
\t\tproxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
\t\tproxy_set_header X-Forwarded-Proto https;
\t\tproxy_set_header X-Forwarded-Host $host;
\t\tproxy_set_header X-Forwarded-Uri $request_uri;
\t\tproxy_pass $on_oauth2;
\t}}

\tlocation @prihlaseni {{
\t\treturn 302 https://{host}/oauth2/sign_in?rd=https://{host}$request_uri;
\t}}

\t# API Open Notebooku jen přes službu přístup (práva k sešitům)
\tlocation /api/ {{
{identita}
\t\tproxy_set_header X-Pristup-Token "{token}";
\t\tproxy_pass $on_pristup;
\t}}

\t# Rozhraní Open Notebooku
\tlocation / {{
{identita}
\t\tproxy_set_header X-Pristup-Token "";
\t\tproxy_pass $on_ui;
\t}}
}}
"""


def dex_yaml(ucty: list[dict], env: dict[str, str]) -> str:
    host = env["ON_HOSTNAME"]
    konfigurace: dict = {
        "issuer": f"https://{host}/dex",
        "storage": {"type": "memory"},
        "web": {"http": "0.0.0.0:5556"},
        "frontend": {
            "dir": "/srv/dex/web",
            "theme": "opennotebook",
            "issuer": "Open Notebook",
        },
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
                    "usernamePrompt": env.get("LDAP_PROMPT", "Uživatelské jméno (UCS)"),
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


def barvy_open_notebooku(css: str) -> str:
    """Bloky s CSS proměnnými nejvyšší úrovně z globals.css (:root, .dark, témata).

    Bere jen pravidla mimo @-bloky a z nich jen deklarace proměnných (--název),
    takže přihlašovací stránka má stejné barvy jako aplikace i po jejich změně.
    """
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    vystup: list[str] = []
    i, hloubka, zacatek = 0, 0, 0
    selektor = ""
    while i < len(css):
        znak = css[i]
        if znak == "{":
            if hloubka == 0:
                selektor = css[zacatek:i].strip()
                zacatek = i + 1
            hloubka += 1
        elif znak == "}":
            hloubka -= 1
            if hloubka == 0:
                telo = css[zacatek:i]
                if not selektor.startswith("@") and "{" not in telo:
                    promenne = [
                        d.strip() for d in telo.split(";") if d.strip().startswith("--")
                    ]
                    if promenne:
                        radky = "".join(f"  {d};\n" for d in promenne)
                        vystup.append(f"{selektor} {{\n{radky}}}\n")
                zacatek = i + 1
        i += 1
    if not vystup:
        raise ChybaKonfigurace(
            "V globals.css Open Notebooku nejsou žádné barvy (:root)"
        )
    return (
        "/* VYGENEROVÁNO z frontend/src/app/globals.css – neupravujte ručně. */\n"
        + "\n".join(vystup)
    )


def priprav_prihlasovaci_stranku(
    skript_dir: Path, vystup: Path, nanecisto: bool
) -> None:
    """Šablony Dexu (dex-web/) a barvy Open Notebooku do vystup/dex-web."""
    zdroj = skript_dir / "dex-web"
    globals_css = skript_dir.parents[1] / "frontend" / "src" / "app" / "globals.css"
    if not zdroj.is_dir():
        raise ChybaKonfigurace(f"Chybí složka {zdroj}")
    if not globals_css.is_file():
        raise ChybaKonfigurace(f"Chybí {globals_css}")
    tokeny = barvy_open_notebooku(globals_css.read_text(encoding="utf-8"))
    jazyky_aplikace = (
        skript_dir.parents[1] / "frontend" / "src" / "lib" / "locales" / "index.ts"
    )
    if jazyky_aplikace.is_file():
        kody = set(
            re.findall(
                r"code: '([a-z]{2}-[A-Z]{2})'",
                jazyky_aplikace.read_text(encoding="utf-8"),
            )
        )
        texty = (zdroj / "themes" / "opennotebook" / "texts.js").read_text(
            encoding="utf-8"
        )
        chybi = sorted(k for k in kody if f"'{k}'" not in texty)
        if chybi:
            print(
                f"  POZOR: přihlašovací stránka nemá texty pro {', '.join(chybi)} (zobrazí se anglicky)"
            )
    cil = vystup / "dex-web"
    if nanecisto:
        print(f"  nanečisto (nezapsáno): {cil}")
        return
    novy = vystup / "dex-web.novy"
    shutil.rmtree(novy, ignore_errors=True)
    shutil.copytree(zdroj, novy)
    (novy / "README.md").unlink(missing_ok=True)
    (novy / "themes" / "opennotebook" / "tokens.css").write_text(
        tokeny, encoding="utf-8"
    )
    shutil.rmtree(cil, ignore_errors=True)
    novy.rename(cil)
    print(f"  zapsáno: {cil}")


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


def predej_vlastnikovi(cesty: list[Path], env: dict[str, str]) -> None:
    """Spuštěno jako root (např. přes sudo v aktualizovat.sh): soubory předá
    uživateli ON_UID/ON_GID, pod kterým běží Dex – jinak by dex.yaml s právy
    0600 nepřečetl a Dex by se dokola restartoval."""
    if os.geteuid() != 0:
        return
    uid = int(env.get("ON_UID") or 1000)
    gid = int(env.get("ON_GID") or 1000)
    for cesta in cesty:
        if not cesta.exists():
            continue
        os.chown(cesta, uid, gid, follow_symlinks=False)
        if cesta.is_dir():
            for koren, slozky, soubory in os.walk(cesta):
                for jmeno in slozky + soubory:
                    os.chown(Path(koren) / jmeno, uid, gid, follow_symlinks=False)
    print(f"  vlastník souborů: {uid}:{gid}")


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
        certs = Path(env["ON_DATA_DIR"]) / "certs"
        potrebne = ["notebook.crt", "notebook.key"]
        if ano(env.get("LDAP_ZAPNUTO")):
            potrebne.append("ucs-root-ca.crt")
        for nazev in potrebne:
            if not (certs / nazev).is_file():
                raise ChybaKonfigurace(
                    f"Chybí soubor {certs / nazev} (je-li to složka, smažte ji "
                    "příkazem sudo rmdir a soubor zkopírujte podle VICE-UZIVATELU.md)"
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
        zapis(vystup / "nginx.conf", nginx_conf(env), args.nanecisto)
        zapis(vystup / "dex.yaml", dex_yaml(ucty, env), args.nanecisto)
        priprav_prihlasovaci_stranku(skript_dir, vystup, args.nanecisto)
        if not args.nanecisto:
            slozka = Path(env["ON_DATA_DIR"]) / "pristup"
            if not slozka.exists():
                slozka.mkdir(parents=True)
                print(f"  vytvořena složka: {slozka}")
            predej_vlastnikovi(
                [
                    vystup / "nginx.conf",
                    vystup / "dex.yaml",
                    vystup / "dex-web",
                    slozka,
                ],
                env,
            )
            uid = str(os.getuid())
            if uid != "0" and uid != env.get("ON_UID", "1000"):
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

"""Vlastníci objektů a sdílení sešitů (SQLite).

Open Notebook sám vlastníky nezná. Služba si je proto zapisuje sama ve chvíli,
kdy objekt vzniká (z odpovědi API na vytvoření). Objekty, které vznikly dřív,
patří výchozímu vlastníkovi (PRISTUP_VYCHOZI_VLASTNIK).

Vlastnictví se nikdy nepřevádí: zapíše se jednou (INSERT OR IGNORE) a smaže
se jen spolu s objektem.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

ROLE_PORADI = {"ctenar": 1, "editor": 2, "vlastnik": 3}
# Komu je sešit sdílený: nikomu (výchozí), vybraným lidem, všem s účtem
REZIMY = ("nikdo", "vybrani", "vsichni")
SDILECI_ROLE = ("editor", "ctenar")
DRUHY = ("uzivatel", "skupina")

SCHEMA = """
CREATE TABLE IF NOT EXISTS vlastnik (
    objekt TEXT PRIMARY KEY,
    typ TEXT NOT NULL,
    email TEXT NOT NULL,
    vytvoreno TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS vlastnik_email ON vlastnik(email, typ);
CREATE TABLE IF NOT EXISTS sdileni (
    sesit TEXT NOT NULL,
    komu TEXT NOT NULL,
    druh TEXT NOT NULL CHECK (druh IN ('uzivatel', 'skupina')),
    role TEXT NOT NULL CHECK (role IN ('editor', 'ctenar')),
    PRIMARY KEY (sesit, komu, druh)
);
CREATE TABLE IF NOT EXISTS rezim (
    sesit TEXT PRIMARY KEY,
    rezim TEXT NOT NULL CHECK (rezim IN ('nikdo', 'vybrani', 'vsichni')),
    role_vsichni TEXT NOT NULL DEFAULT 'ctenar' CHECK (role_vsichni IN ('editor', 'ctenar'))
);
CREATE TABLE IF NOT EXISTS znami (
    jmeno TEXT NOT NULL,
    druh TEXT NOT NULL CHECK (druh IN ('uzivatel', 'skupina')),
    posledni TEXT NOT NULL,
    PRIMARY KEY (jmeno, druh)
);
"""


def _ted() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Uloziste:
    def __init__(self, cesta: str) -> None:
        if cesta != ":memory:":
            Path(cesta).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(cesta, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._zamek = threading.Lock()
        with self._zamek, self._db:
            self._db.executescript(SCHEMA)

    # --- vlastníci -----------------------------------------------------------

    def zapis_vlastnika(self, objekt: str, typ: str, email: str) -> None:
        with self._zamek, self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO vlastnik (objekt, typ, email, vytvoreno) VALUES (?, ?, ?, ?)",
                (objekt, typ, email, _ted()),
            )

    def vlastnik(self, objekt: str) -> str | None:
        with self._zamek:
            radek = self._db.execute(
                "SELECT email FROM vlastnik WHERE objekt = ?", (objekt,)
            ).fetchone()
        return radek[0] if radek else None

    def objekty_vlastnika(self, email: str, typ: str) -> set[str]:
        with self._zamek:
            radky = self._db.execute(
                "SELECT objekt FROM vlastnik WHERE email = ? AND typ = ?", (email, typ)
            ).fetchall()
        return {r[0] for r in radky}

    def vlastnici(self, typ: str) -> dict[str, str]:
        with self._zamek:
            radky = self._db.execute(
                "SELECT objekt, email FROM vlastnik WHERE typ = ?", (typ,)
            ).fetchall()
        return {r[0]: r[1] for r in radky}

    def smaz_objekt(self, objekt: str) -> None:
        with self._zamek, self._db:
            self._db.execute("DELETE FROM vlastnik WHERE objekt = ?", (objekt,))
            self._db.execute("DELETE FROM sdileni WHERE sesit = ?", (objekt,))
            self._db.execute("DELETE FROM rezim WHERE sesit = ?", (objekt,))

    # --- sdílení -------------------------------------------------------------

    def sdileni(self, sesit: str) -> list[dict[str, str]]:
        with self._zamek:
            radky = self._db.execute(
                "SELECT komu, druh, role FROM sdileni WHERE sesit = ? ORDER BY druh, komu",
                (sesit,),
            ).fetchall()
        return [{"komu": r[0], "druh": r[1], "role": r[2]} for r in radky]

    def rezim(self, sesit: str) -> tuple[str, str]:
        """(režim, role pro všechny) – bez záznamu „nikdo“."""
        with self._zamek:
            radek = self._db.execute(
                "SELECT rezim, role_vsichni FROM rezim WHERE sesit = ?", (sesit,)
            ).fetchone()
        return (radek[0], radek[1]) if radek else ("nikdo", "ctenar")

    def nastav_sdileni(
        self,
        sesit: str,
        polozky: list[dict[str, str]],
        rezim: str = "vybrani",
        role_vsichni: str = "ctenar",
    ) -> None:
        if rezim == "nikdo":
            polozky = []
        if rezim == "vybrani" and not polozky:
            rezim = "nikdo"
        with self._zamek, self._db:
            self._db.execute(
                "INSERT INTO rezim (sesit, rezim, role_vsichni) VALUES (?, ?, ?) "
                "ON CONFLICT(sesit) DO UPDATE SET rezim = excluded.rezim, "
                "role_vsichni = excluded.role_vsichni",
                (sesit, rezim, role_vsichni),
            )
            self._db.execute("DELETE FROM sdileni WHERE sesit = ?", (sesit,))
            self._db.executemany(
                "INSERT INTO sdileni (sesit, komu, druh, role) VALUES (?, ?, ?, ?)",
                [(sesit, p["komu"], p["druh"], p["role"]) for p in polozky],
            )

    def sdilene_role(self, email: str, skupiny: frozenset[str]) -> dict[str, str]:
        """Sešity sdílené s uživatelem (osobně nebo všem) -> nejvyšší role."""
        with self._zamek:
            radky = self._db.execute(
                "SELECT s.sesit, s.komu, s.druh, s.role FROM sdileni s "
                "JOIN rezim r ON r.sesit = s.sesit WHERE r.rezim != 'nikdo'"
            ).fetchall()
            vsem = self._db.execute(
                "SELECT sesit, role_vsichni FROM rezim WHERE rezim = 'vsichni'"
            ).fetchall()
        role: dict[str, str] = {sesit: r for sesit, r in vsem}
        for sesit, komu, druh, r in radky:
            if (druh == "uzivatel" and komu == email) or (
                druh == "skupina" and komu in skupiny
            ):
                if ROLE_PORADI[r] > ROLE_PORADI.get(role.get(sesit, ""), 0):
                    role[sesit] = r
        return role

    # --- známí uživatelé a skupiny (nabídka ve sdílecím dialogu) -------------

    def zapis_znameho(self, jmeno: str, druh: str) -> None:
        with self._zamek, self._db:
            self._db.execute(
                "INSERT INTO znami (jmeno, druh, posledni) VALUES (?, ?, ?) "
                "ON CONFLICT(jmeno, druh) DO UPDATE SET posledni = excluded.posledni",
                (jmeno, druh, _ted()),
            )

    def znami(self, hledat: str, limit: int = 20) -> list[dict[str, str]]:
        vzor = f"%{hledat.lower()}%"
        with self._zamek:
            radky = self._db.execute(
                "SELECT jmeno, druh FROM znami WHERE lower(jmeno) LIKE ? "
                "ORDER BY druh DESC, jmeno LIMIT ?",
                (vzor, limit),
            ).fetchall()
        return [{"jmeno": r[0], "druh": r[1]} for r in radky]

"""Nastavení služby přístup z proměnných prostředí (hodnoty jsou v .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _seznam(hodnota: str) -> frozenset[str]:
    return frozenset(
        polozka.strip().lower() for polozka in hodnota.split(",") if polozka.strip()
    )


@dataclass(frozen=True)
class Nastaveni:
    # API Open Notebooku uvnitř sítě docker compose a jeho heslo
    api_url: str = "http://open_notebook:5055"
    api_heslo: str = ""
    # Sdílený tajný klíč: Caddy ho posílá v hlavičce X-Pristup-Token, takže
    # službě nemůže podvrhnout identitu nikdo, kdo obejde Caddy
    token: str = ""
    # E-maily správců (modely, nastavení, transformace, profily podcastů)
    spravci: frozenset[str] = field(default_factory=frozenset)
    # Vlastník sešitů, epizod a chatů, které vznikly před zapnutím sdílení
    vychozi_vlastnik: str = ""
    # Soubor SQLite s vlastníky a sdílením
    databaze: str = "/data/pristup.sqlite3"
    # SurrealDB přes HTTP (jen čtení: přiřazení epizod podcastů k úlohám)
    surreal_url: str = "http://surrealdb:8000"
    surreal_uzivatel: str = "root"
    surreal_heslo: str = ""
    surreal_namespace: str = "open_notebook"
    surreal_databaze: str = "open_notebook"
    # Jak dlouho držet seznamy sešitů, zdrojů a poznámek z API (sekundy)
    mezipamet_s: float = 10.0

    @classmethod
    def z_prostredi(cls) -> "Nastaveni":
        env = os.environ
        return cls(
            api_url=env.get("PRISTUP_API_URL", cls.api_url).rstrip("/"),
            api_heslo=env.get("OPEN_NOTEBOOK_PASSWORD", ""),
            token=env.get("PRISTUP_TOKEN", ""),
            spravci=_seznam(env.get("PRISTUP_SPRAVCI", "")),
            vychozi_vlastnik=env.get("PRISTUP_VYCHOZI_VLASTNIK", "").strip().lower(),
            databaze=env.get("PRISTUP_DB", cls.databaze),
            surreal_url=env.get("PRISTUP_SURREAL_URL", cls.surreal_url).rstrip("/"),
            surreal_uzivatel=env.get("SURREAL_USER", cls.surreal_uzivatel),
            surreal_heslo=env.get("SURREAL_PASSWORD", ""),
            surreal_namespace=env.get("SURREAL_NAMESPACE", cls.surreal_namespace),
            surreal_databaze=env.get("SURREAL_DATABASE", cls.surreal_databaze),
            mezipamet_s=float(env.get("PRISTUP_MEZIPAMET_S", "10")),
        )

    def chyby(self) -> list[str]:
        """Co chybí k bezpečnému spuštění."""
        chyby = []
        if not self.api_heslo:
            chyby.append(
                "OPEN_NOTEBOOK_PASSWORD musí být nastavené – jinak by API šlo volat mimo službu přístup"
            )
        if len(self.token) < 32:
            chyby.append("PRISTUP_TOKEN musí mít aspoň 32 znaků")
        if not self.vychozi_vlastnik:
            chyby.append("PRISTUP_VYCHOZI_VLASTNIK musí být nastavený (e-mail)")
        return chyby

"""Tabulka pravidel: každá adresa API Open Notebooku -> jak ji hlídat.

Co v tabulce není, je zakázané (403). Po převzetí nové verze Open Notebooku
ukáže test tests/test_pravidla.py a kontrola při startu služby, které nové
adresy je potřeba sem doplnit (PREVZETI-NOVE-VERZE.md).

Druhy pravidel:
  vsichni  - smí každý přihlášený (čtení společného nastavení, výpočty bez dat)
  spravce  - jen správci (PRISTUP_SPRAVCI): modely, přístupy, nastavení, ...
  zakazano - nikdo (ladicí a hromadné správcovské akce bez vazby na uživatele)
  ostatní  - vlastní obsluha v app.py (práva k sešitům, zdrojům, poznámkám, ...)
"""

from __future__ import annotations

import re

VSICHNI = "vsichni"
SPRAVCE = "spravce"
ZAKAZANO = "zakazano"

PRAVIDLA: dict[tuple[str, str], str] = {
    # --- přihlášení, konfigurace, číselníky ---------------------------------
    ("GET", "/api/auth/status"): "auth_stav",
    ("GET", "/api/config"): VSICHNI,
    ("GET", "/api/capabilities"): VSICHNI,
    ("GET", "/api/languages"): VSICHNI,
    ("GET", "/api/providers"): VSICHNI,
    ("GET", "/api/web-search"): VSICHNI,
    ("POST", "/api/transformations/execute"): VSICHNI,
    # --- modely a přístupy k nim: číst všichni, měnit správce ----------------
    ("GET", "/api/models"): VSICHNI,
    ("POST", "/api/models"): SPRAVCE,
    ("POST", "/api/models/auto-assign"): SPRAVCE,
    ("GET", "/api/models/by-provider/{provider}"): VSICHNI,
    ("GET", "/api/models/count/{provider}"): VSICHNI,
    ("GET", "/api/models/defaults"): VSICHNI,
    ("PUT", "/api/models/defaults"): SPRAVCE,
    ("GET", "/api/models/discover/{provider}"): SPRAVCE,
    ("GET", "/api/models/providers"): VSICHNI,
    ("POST", "/api/models/sync"): SPRAVCE,
    ("POST", "/api/models/sync/{provider}"): SPRAVCE,
    ("DELETE", "/api/models/{model_id}"): SPRAVCE,
    ("POST", "/api/models/{model_id}/test"): SPRAVCE,
    ("GET", "/api/credentials"): VSICHNI,
    ("POST", "/api/credentials"): SPRAVCE,
    ("GET", "/api/credentials/by-provider/{provider}"): VSICHNI,
    ("GET", "/api/credentials/env-status"): VSICHNI,
    ("POST", "/api/credentials/migrate-encryption"): SPRAVCE,
    ("POST", "/api/credentials/migrate-from-env"): SPRAVCE,
    ("POST", "/api/credentials/migrate-from-provider-config"): SPRAVCE,
    ("GET", "/api/credentials/status"): VSICHNI,
    ("GET", "/api/credentials/{credential_id}"): VSICHNI,
    ("PUT", "/api/credentials/{credential_id}"): SPRAVCE,
    ("DELETE", "/api/credentials/{credential_id}"): SPRAVCE,
    ("POST", "/api/credentials/{credential_id}/discover"): SPRAVCE,
    ("POST", "/api/credentials/{credential_id}/register-models"): SPRAVCE,
    ("POST", "/api/credentials/{credential_id}/test"): SPRAVCE,
    # --- nastavení, transformace, profily podcastů ---------------------------
    ("GET", "/api/settings"): VSICHNI,
    ("PUT", "/api/settings"): SPRAVCE,
    ("GET", "/api/transformations"): VSICHNI,
    ("POST", "/api/transformations"): SPRAVCE,
    ("GET", "/api/transformations/default-prompt"): VSICHNI,
    ("PUT", "/api/transformations/default-prompt"): SPRAVCE,
    ("GET", "/api/transformations/{transformation_id}"): VSICHNI,
    ("PUT", "/api/transformations/{transformation_id}"): SPRAVCE,
    ("DELETE", "/api/transformations/{transformation_id}"): SPRAVCE,
    ("GET", "/api/episode-profiles"): VSICHNI,
    ("POST", "/api/episode-profiles"): SPRAVCE,
    ("PUT", "/api/episode-profiles/{profile_id}"): SPRAVCE,
    ("DELETE", "/api/episode-profiles/{profile_id}"): SPRAVCE,
    ("POST", "/api/episode-profiles/{profile_id}/duplicate"): SPRAVCE,
    ("GET", "/api/episode-profiles/{profile_name}"): VSICHNI,
    ("GET", "/api/speaker-profiles"): VSICHNI,
    ("POST", "/api/speaker-profiles"): SPRAVCE,
    ("PUT", "/api/speaker-profiles/{profile_id}"): SPRAVCE,
    ("DELETE", "/api/speaker-profiles/{profile_id}"): SPRAVCE,
    ("POST", "/api/speaker-profiles/{profile_id}/duplicate"): SPRAVCE,
    ("GET", "/api/speaker-profiles/{profile_name}"): VSICHNI,
    # --- embeddingy a úlohy na pozadí ----------------------------------------
    ("POST", "/api/embed"): "embed",
    ("POST", "/api/embeddings/rebuild"): SPRAVCE,
    ("GET", "/api/embeddings/rebuild/{command_id}/status"): SPRAVCE,
    ("GET", "/api/commands/jobs"): SPRAVCE,
    ("GET", "/api/commands/jobs/{job_id}"): "uloha",
    ("DELETE", "/api/commands/jobs/{job_id}"): "uloha",
    ("GET", "/api/commands/registry/debug"): ZAKAZANO,
    # --- sešity ---------------------------------------------------------------
    ("GET", "/api/notebooks"): "sesity_seznam",
    ("POST", "/api/notebooks"): "sesit_vytvor",
    ("GET", "/api/notebooks/{notebook_id}"): "sesit_cti",
    ("PUT", "/api/notebooks/{notebook_id}"): "sesit_uprav",
    ("DELETE", "/api/notebooks/{notebook_id}"): "sesit_smaz",
    ("GET", "/api/notebooks/{notebook_id}/guide"): "sesit_pruvodce_cti",
    ("POST", "/api/notebooks/{notebook_id}/guide"): "sesit_pruvodce_generuj",
    ("POST", "/api/notebooks/{notebook_id}/studio"): "sesit_studio",
    # Návrhy šablon a odhad doby zaměstnají model nebo čtou zdroje: jen editor
    ("POST", "/api/notebooks/{notebook_id}/studio/report-suggestions"): "sesit_uprav",
    ("POST", "/api/notebooks/{notebook_id}/studio/estimate"): "sesit_uprav",
    ("POST", "/api/notebooks/{notebook_id}/studio/outline"): "sesit_uprav",
    # Konfigurace chatu sešitu: číst smí každý, kdo sešit vidí, měnit editor
    ("GET", "/api/notebooks/{notebook_id}/chat-config"): "sesit_cti",
    ("PUT", "/api/notebooks/{notebook_id}/chat-config"): "sesit_uprav",
    ("GET", "/api/notebooks/{notebook_id}/delete-preview"): "sesit_vlastnik",
    ("POST", "/api/notebooks/{notebook_id}/sources/{source_id}"): "sesit_pridej_zdroj",
    (
        "DELETE",
        "/api/notebooks/{notebook_id}/sources/{source_id}",
    ): "sesit_odeber_zdroj",
    ("GET", "/api/recently-viewed"): "nedavne",
    # --- zdroje ---------------------------------------------------------------
    ("GET", "/api/sources"): "zdroje_seznam",
    ("POST", "/api/sources"): "zdroj_vytvor",
    ("POST", "/api/sources/json"): "zdroj_vytvor",
    ("POST", "/api/sources/check-duplicates"): "zdroj_duplicity",
    ("GET", "/api/sources/{source_id}"): "zdroj_cti",
    ("PUT", "/api/sources/{source_id}"): "zdroj_uprav",
    ("DELETE", "/api/sources/{source_id}"): "zdroj_smaz",
    ("HEAD", "/api/sources/{source_id}/download"): "zdroj_cti",
    ("GET", "/api/sources/{source_id}/download"): "zdroj_cti",
    ("GET", "/api/sources/{source_id}/insights"): "zdroj_cti",
    ("POST", "/api/sources/{source_id}/insights"): "zdroj_uprav",
    ("POST", "/api/sources/{source_id}/retry"): "zdroj_uprav",
    ("GET", "/api/sources/{source_id}/status"): "zdroj_cti",
    ("POST", "/api/sources/{source_id}/chat/sessions"): "zdroj_chat_vytvor",
    ("GET", "/api/sources/{source_id}/chat/sessions"): "zdroj_chat_seznam",
    ("GET", "/api/sources/{source_id}/chat/sessions/{session_id}"): "zdroj_chat_relace",
    ("PUT", "/api/sources/{source_id}/chat/sessions/{session_id}"): "zdroj_chat_relace",
    (
        "DELETE",
        "/api/sources/{source_id}/chat/sessions/{session_id}",
    ): "zdroj_chat_relace",
    (
        "POST",
        "/api/sources/{source_id}/chat/sessions/{session_id}/messages",
    ): "zdroj_chat_relace",
    # --- poznatky (insights) ----------------------------------------------------
    ("GET", "/api/insights/{insight_id}"): "vhled_cti",
    ("DELETE", "/api/insights/{insight_id}"): "vhled_uprav",
    ("POST", "/api/insights/{insight_id}/save-as-note"): "vhled_jako_poznamka",
    # --- poznámky ---------------------------------------------------------------
    ("GET", "/api/notes"): "poznamky_seznam",
    ("POST", "/api/notes"): "poznamka_vytvor",
    ("POST", "/api/notes/generate"): "poznamka_generuj",
    ("GET", "/api/notes/generate/progress/{progress_id}"): "poznamka_prubeh",
    ("GET", "/api/notes/{note_id}"): "poznamka_cti",
    ("GET", "/api/notes/{note_id}/export"): "poznamka_cti",
    ("PUT", "/api/notes/{note_id}"): "poznamka_uprav",
    ("DELETE", "/api/notes/{note_id}"): "poznamka_smaz",
    # --- chat sešitu (soukromý pro každého uživatele) ---------------------------
    ("GET", "/api/chat/sessions"): "chat_seznam",
    ("POST", "/api/chat/sessions"): "chat_vytvor",
    ("GET", "/api/chat/sessions/{session_id}"): "chat_relace",
    ("PUT", "/api/chat/sessions/{session_id}"): "chat_relace",
    ("DELETE", "/api/chat/sessions/{session_id}"): "chat_relace",
    ("POST", "/api/chat/execute"): "chat_spust",
    ("POST", "/api/chat/context"): "chat_kontext",
    # --- hledání a Zeptat se (omezené na přístupné sešity) ----------------------
    ("POST", "/api/search"): "hledani",
    ("POST", "/api/search/ask"): "hledani",
    ("POST", "/api/search/ask/simple"): "hledani",
    # --- podcasty (soukromé pro každého uživatele) ------------------------------
    ("POST", "/api/podcasts/generate"): "podcast_generuj",
    ("GET", "/api/podcasts/jobs/{job_id}"): "uloha",
    ("GET", "/api/podcasts/episodes"): "podcast_seznam",
    ("GET", "/api/podcasts/episodes/{episode_id}"): "podcast_epizoda",
    ("DELETE", "/api/podcasts/episodes/{episode_id}"): "podcast_epizoda",
    ("GET", "/api/podcasts/episodes/{episode_id}/audio"): "podcast_epizoda",
    ("POST", "/api/podcasts/episodes/{episode_id}/retry"): "podcast_epizoda",
}

# Adresy mimo /api, které služba přístup do Open Notebooku nepouští vůbec
MIMO_API_IGNOROVAT = {("GET", "/"), ("GET", "/health")}

_PARAMETR = re.compile(r"\{([a-z_]+)\}")


class Pravidlo:
    def __init__(self, metoda: str, vzor: str, druh: str) -> None:
        self.metoda = metoda
        self.vzor = vzor
        self.druh = druh
        self.regex = re.compile(
            "^" + _PARAMETR.sub(lambda m: f"(?P<{m.group(1)}>[^/]+)", vzor) + "$"
        )
        # Pevné části mají přednost před parametry (/sources/json před /sources/{id})
        self.pevnych = len(_PARAMETR.sub("", vzor))


_SERAZENA = sorted(
    (Pravidlo(m, v, d) for (m, v), d in PRAVIDLA.items()),
    key=lambda p: (-p.pevnych, p.vzor.count("{")),
)


def najdi(metoda: str, cesta: str) -> tuple[Pravidlo, dict[str, str]] | None:
    for pravidlo in _SERAZENA:
        if pravidlo.metoda != metoda:
            continue
        shoda = pravidlo.regex.match(cesta)
        if shoda:
            return pravidlo, shoda.groupdict()
    return None


def nepokryte(cesty_api: dict[str, dict]) -> list[str]:
    """Adresy z OpenAPI Open Notebooku, které nemají pravidlo."""
    chybi = []
    for cesta, operace in cesty_api.items():
        for metoda in operace:
            klic = (metoda.upper(), cesta)
            if metoda.upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}:
                continue
            if klic in MIMO_API_IGNOROVAT:
                continue
            if klic not in PRAVIDLA:
                chybi.append(f"{metoda.upper()} {cesta}")
    return sorted(chybi)


def zastarale(cesty_api: dict[str, dict]) -> list[str]:
    """Pravidla pro adresy, které nová verze už nemá."""
    zname = {(m.upper(), c) for c, ops in cesty_api.items() for m in ops}
    return sorted(f"{m} {c}" for (m, c) in PRAVIDLA if (m, c) not in zname)

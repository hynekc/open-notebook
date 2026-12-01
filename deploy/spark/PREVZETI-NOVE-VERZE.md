# Převzetí nové verze Open Notebooku (s vlastními prostory a sdílením)

Autor: **Hynek Cihlář** (Bc. Hynek Cihlář)

> Návod používá ukázkové hodnoty (`spark-host`, `/home/user`) jako [VICE-UZIVATELU.md](VICE-UZIVATELU.md). Nahraďte je svými.

Vlastní prostory a sdílení zajišťuje služba **přístup** (`pristup/`), ne kód Open Notebooku. Nová verze od lfnovo proto do sdílení zasahuje jen jedním způsobem: když přidá nebo změní adresy API.

- **Nová adresa API:** služba přístup ji **zakáže** (výchozí zákaz) a zapíše do logu. Nic se tedy nezpřístupní nechtěně, nová funkce ale nebude fungovat, dokud se adresa nezařadí do pravidel.
- **Zrušená adresa:** její pravidlo je zbytečné. Neškodí, jen se ukáže v kontrole.

Postup má dvě části: úpravu forku (kód, testy, pravidla) a nasazení na server.

## 1. Fork: sloučení nové verze a kontrola pravidel

Dělá se ve vývojovém prostředí s klonem forku (větev `cs-CZ`), ne na serveru.

```bash
git fetch origin --tags && git merge --no-ff v<nová verze>
```

Po vyřešení případných konfliktů (obvykle `CHANGELOG.md` a překlady) spusťte kontrolu pravidel:

```bash
uv run pytest -q deploy/spark/pristup/tests
```

**Úspěch:** `… passed`. Pokud selže `test_kazda_adresa_api_ma_pravidlo`, chybové hlášení vypíše adresy API bez pravidla. Každou zařaďte v `deploy/spark/pristup/pristup/pravidla.py` podle tabulky:

| Adresa API | Pravidlo |
|---|---|
| čte jen společné nastavení nebo číselníky (modely, jazyky, profily) | `VSICHNI` |
| mění společné nastavení (modely, přístupy, transformace, profily) | `SPRAVCE` |
| pracuje se sešitem (`notebook_id` v cestě nebo v těle) | podle druhu: `sesit_cti`, `sesit_uprav`, `sesit_vlastnik` |
| pracuje se zdrojem, poznámkou, poznatkem | `zdroj_cti` / `zdroj_uprav`, `poznamka_cti` / `poznamka_uprav`, `vhled_cti` / `vhled_uprav` |
| vrací seznam napříč sešity | vlastní obsluha v `app.py`, která seznam vyfiltruje (vzor `sesity_seznam`, `zdroje_seznam`) |
| ladicí nebo hromadné správcovské akce | `ZAKAZANO` |

Pokud selže `test_zadne_zastarale_pravidlo`, smažte z tabulky pravidla pro adresy, které nová verze už nemá.

Pak spusťte všechny kontroly:

```bash
uv run ruff check . && uv run ruff format --check . && uv run python -m mypy . && uv run pytest -q deploy/spark/pristup/tests tests
```

```bash
cd frontend && npm run lint && npm run test && cd ..
```

Pokud nová verze přidala texty do `frontend/src/lib/locales/en-US/index.ts`, doplňte je do `cs-CZ` (kontrola: `npx tsc --noEmit` ve složce `frontend`). Pak commit a push do `cs-CZ`.

## 2. Server: nasazení

Skript `aktualizovat.sh` udělá vše v jednom běhu a v tomto pořadí: stáhne novou verzi (`git pull`), v režimu více uživatelů znovu vygeneruje konfiguraci přihlašování (`generovat-vice-uzivatelu.py`: nginx, Dex, přihlašovací stránka), sestaví image (Open Notebook a v režimu více uživatelů i službu přístup), spustí kontejnery znovu (v režimu více uživatelů i Dex a nginx) a ověří, že v nich běží právě stažený commit. Commit zapíše do image jako štítek `open-notebook.commit`. Při jakékoli chybě skončí řádkem `AKTUALIZACE_CHYBA`.

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

```bash
sudo -v
```

Stažení skriptu v popředí (při prvním použití nebo když se skript změnil):

```bash
cd /home/user/open-notebook && git --no-pager pull --ff-only
```

Spuštění na pozadí. Na pozadí se spouští jen samotný skript: příkaz `git` v řetězci za `&` by se zastavil (`Stopped`), protože na pozadí nesmí číst z terminálu.

```bash
cd /home/user/open-notebook/deploy/spark && nohup ./aktualizovat.sh > /home/user/open-notebook-data/aktualizace.log 2>&1 &
```

**Očekávaný výstup:** `PID: <číslo>`. Sestavení trvá obvykle 5–25 minut.

Průběh (opakujte, dokud poslední řádek nezačíná `AKTUALIZACE_`):

```bash
tail -3 /home/user/open-notebook-data/aktualizace.log
```

**Úspěch:** poslední řádek `AKTUALIZACE_OK <commit>`, nad ním `on-app běží s verzí <commit>` (a `on-pristup běží s verzí <commit>`). Při `AKTUALIZACE_CHYBA` pošlete výstup:

```bash
tail -40 /home/user/open-notebook-data/aktualizace.log
```

Kterou verzi kontejner právě běží, ukáže kdykoli:

```bash
sudo docker inspect -f '{{index .Config.Labels "open-notebook.commit"}}' on-app
```

<a id="kontrola-pravidel"></a>
### Kontrola pravidel na běžícím serveru

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

```bash
sudo docker exec on-pristup python -c "import os, json, urllib.request; r = urllib.request.Request('http://127.0.0.1:8090/pristup/kontrola', headers={'X-Pristup-Token': os.environ['PRISTUP_TOKEN']}); print(json.dumps(json.load(urllib.request.urlopen(r)), ensure_ascii=False))"
```

**Očekávaný výstup:**
```
{"nepokryte": [], "zastarale": []}
```

Pokud `nepokryte` něco obsahuje, běží verze, pro kterou chybí pravidla (část 1 neproběhla celá). Tyto adresy jsou zatím zakázané, zbytek aplikace funguje.

### Zkouška

**Stroj:** Mac · **Prohlížeč:** https://notebook.example.lab, obnovit `Cmd+Shift+R`

Otevřete vlastní sešit a sešit sdílený s vámi (karta se štítkem „Sdíleno“). V obou zkuste chat. U sdíleného sešitu ověřte, že role sedí, třeba že čtenář nemůže přidat zdroj.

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

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook` · **Terminál:** SSH

```bash
cd /home/user/open-notebook && git pull && git log -1 --format='%h %an %s'
```

**Očekávaný výstup:** poslední commit z části 1.

```bash
sudo -v
```

Sestavení obou image na pozadí (10–25 minut):

```bash
cd /home/user/open-notebook/deploy/spark && nohup sh -c 'sudo -n docker compose build open_notebook pristup' > /home/user/open-notebook-data/build.log 2>&1 & echo "PID: $!"
```

Jestli build ještě běží:

```bash
pgrep -f "docker compose build" > /dev/null && echo BEZI || echo DOBEHLO
```

Jestli se podařil (až předchozí příkaz vypíše `DOBEHLO`):

```bash
tail -5 /home/user/open-notebook-data/build.log
```

**Úspěch:** `open_notebook  Built` a `pristup  Built`. Při `ERROR` nebo `failed to solve` pošlete výstup tohoto příkazu:

```bash
tail -40 /home/user/open-notebook-data/build.log
```

Spuštění nové verze (modely vLLM poběží dál):

```bash
cd /home/user/open-notebook/deploy/spark && sudo docker compose up -d && sleep 60 && sudo docker compose ps --format 'table {{.Name}}\t{{.Status}}'
```

**Očekávaný výstup:** všechny kontejnery `Up …`.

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

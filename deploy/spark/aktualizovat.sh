#!/usr/bin/env bash
# Aktualizace Open Notebooku na serveru jedním příkazem.
# Autor: Hynek Cihlář (Bc. Hynek Cihlář)
#
# Stáhne novou verzi z gitu, sestaví image (Open Notebook a v režimu více
# uživatelů i službu přístup), spustí kontejnery znovu a ověří, že v nich
# běží právě stažený commit. Při jakékoli chybě skončí s AKTUALIZACE_CHYBA.
#
# Spuštění (nejdřív v popředí `sudo -v`):
#   nohup ./aktualizovat.sh > $ON_DATA_DIR/aktualizace.log 2>&1 &
# Konec logu: AKTUALIZACE_OK <commit> nebo AKTUALIZACE_CHYBA.

set -Eeuo pipefail
export GIT_PAGER=cat PAGER=cat
trap 'echo "AKTUALIZACE_CHYBA (řádek $LINENO: $BASH_COMMAND)"' ERR

cd "$(dirname "$(readlink -f "$0")")"
cas() { date '+%H:%M:%S'; }

sudo -n true 2>/dev/null || {
	echo "sudo chce heslo: spusťte nejdřív v popředí 'sudo -v'"
	echo "AKTUALIZACE_CHYBA"
	exit 1
}

echo "$(cas) stahuji novou verzi"
git --no-pager pull --ff-only
ON_COMMIT=$(git --no-pager rev-parse --short HEAD)
export ON_COMMIT
echo "$(cas) verze $ON_COMMIT: $(git --no-pager log -1 --format=%s)"

SLUZBY=$(sudo -n env ON_COMMIT="$ON_COMMIT" docker compose config --services)
CILE=(open_notebook)
VICE_UZIVATELU=0
if grep -qx pristup <<<"$SLUZBY"; then
	CILE+=(pristup)
	VICE_UZIVATELU=1
fi

if [ "$VICE_UZIVATELU" -eq 1 ]; then
	# Konfigurace nginx a Dexu a přihlašovací stránka z aktuální verze
	echo "$(cas) generuji konfiguraci přihlašování"
	python3 generovat-vice-uzivatelu.py
fi

echo "$(cas) sestavuji ${CILE[*]} (obvykle 5–15 minut)"
sudo -n env ON_COMMIT="$ON_COMMIT" docker compose build "${CILE[@]}"

SPUSTIT=("${CILE[@]}")
if [ "$VICE_UZIVATELU" -eq 1 ]; then
	# Dex a nginx čtou vygenerované soubory jen při startu
	SPUSTIT+=(dex nginx)
fi
echo "$(cas) spouštím znovu ${SPUSTIT[*]}"
sudo -n env ON_COMMIT="$ON_COMMIT" docker compose up -d --force-recreate "${SPUSTIT[@]}"

# Se zapnutým Doclingem se při startu kontejneru doinstalovává (minuty)
echo "$(cas) čekám, až API odpoví (se zapnutým Doclingem i 20 minut)"
for _ in $(seq 1 240); do
	if sudo -n docker exec on-app python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5055/health', timeout=5)" 2>/dev/null; then
		break
	fi
	sleep 5
done
sudo -n docker exec on-app python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5055/health', timeout=5)"

CHYBA=0
for KONTEJNER in on-app $(grep -qx pristup <<<"$SLUZBY" && echo on-pristup); do
	BEZI=$(sudo -n docker inspect -f '{{index .Config.Labels "open-notebook.commit"}}' "$KONTEJNER")
	if [ "$BEZI" = "$ON_COMMIT" ]; then
		echo "$(cas) $KONTEJNER běží s verzí $BEZI"
	else
		echo "$(cas) $KONTEJNER běží s verzí $BEZI, očekávána $ON_COMMIT"
		CHYBA=1
	fi
done

if grep -qx pristup <<<"$SLUZBY"; then
	echo "$(cas) kontrola pravidel služby přístup"
	sudo -n docker exec on-pristup python -c "import json,os,urllib.request as u; r=u.Request('http://127.0.0.1:8090/pristup/kontrola', headers={'X-Pristup-Token': os.environ['PRISTUP_TOKEN']}); d=json.load(u.urlopen(r)); print(d); raise SystemExit(1 if d['nepokryte'] or d['zastarale'] else 0)" || CHYBA=1
fi

if [ "$CHYBA" -ne 0 ]; then
	echo "AKTUALIZACE_CHYBA"
	exit 1
fi
echo "AKTUALIZACE_OK $ON_COMMIT"

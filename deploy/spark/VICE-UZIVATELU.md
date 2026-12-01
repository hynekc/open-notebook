# Open Notebook pro více uživatelů na `spark-host`

Autor nasazení: **Hynek Cihlář** (Bc. Hynek Cihlář)

> **Ukázkové hodnoty.** Návod používá místo skutečných údajů ukázky. Nahraďte je svými, ty patří jen do `.env` (soubor není v gitu):
>
> | V návodu | Význam |
> |---|---|
> | `spark-host`, `192.0.2.20` | server DGX Spark s Open Notebookem |
> | `user`, `/home/user` | uživatel na serveru a jeho domovská složka |
> | `ldap.example.lab`, `192.0.2.10` | server UCS (DNS, CA, LDAP) |
> | `example.lab`, `dc=example,dc=lab` | doména a LDAP báze |
> | `notebook.example.lab` | adresa Open Notebooku pro uživatele |
> | `jnovak` | vaše uživatelské jméno v UCS |
> | `Mac` | počítač, ze kterého se k serverům připojujete |
>
> Když přejmenujete složku nasazení nebo začnete z jiné, nastavte v `.env` `COMPOSE_PROJECT_NAME` na dosavadní název projektu (`sudo docker compose ls`). Jinak compose nepozná už běžící kontejnery.

## Co uživatelé dostanou

- **Vlastní prostor:** každý má své sešity, zdroje, poznámky, chaty a podcasty. Nikdo jiný do nich nevidí, ani správce aplikace.
- **Sdílení konkrétního sešitu:** vlastník v hlavičce sešitu klikne na **Sdílet** a zvolí:
  - **Nikomu**: výchozí stav,
  - **Vybraným**: lidé s účtem v Open Notebooku, každý s rolí **Editor** nebo **Čtenář**,
  - **Všem na platformě**: všichni s účtem, se zvolenou rolí. Vybraným lidem lze dát vyšší roli.
- **Příjemce** vidí sdílený sešit mezi svými sešity se štítkem **„Sdíleno · Editor / Čtenář“** a jménem vlastníka. Přepínač **Vše / Moje sešity / Sdílené se mnou** je nad seznamem sešitů.
- **Role:**
  - **Čtenář:** čte a chatuje.
  - **Editor:** navíc přidává zdroje, poznámky a mění název.
  - **Vlastník:** jediný sdílí a maže a vlastnictví se nepřevádí.
- **Soukromí uvnitř sdíleného sešitu:** chat je pro každého soukromý. Zdroj ze sdíleného sešitu si nikdo nepřidá do svého, takže po zrušení sdílení nic neodnese.
- **Hledání a „Zeptat se“:** prohledávají jen vlastní a sdílené sešity.
- **Správci** (`PRISTUP_SPRAVCI`) spravují modely, nastavení, transformace a profily podcastů. Do cizích sešitů nevidí.
- **Účet:** zpřístupnit lze jen lidem, kteří mají účet a aspoň jednou se přihlásili. Uživatel z UCS se přihlašuje doménovým jménem a heslem (v aplikaci je veden jako `jméno@example.lab`). Místní účet se přihlašuje e-mailem a heslem z `uzivatele.conf`.

## Jak to funguje

```
prohlížeč ──HTTPS──> nginx (443) ──> oauth2-proxy ──> dex ──┬─ místní účty (uzivatele.conf)
https://notebook.example.lab │                              └─ LDAP ldap.example.lab (doménové účty UCS)
                            │
                            ├── /api/*  ──> pristup (práva) ──heslo API──> open_notebook :5055 ──> surrealdb
                            └── ostatní ──> open_notebook :8502 (rozhraní)          └──> vllm-qwen / vllm-embed / vllm-whisper, searxng
```

| Kontejner | Co dělá |
|---|---|
| `on-nginx` | HTTPS (certifikát z CA UCS), kontrola přihlášení, `/api/*` posílá do služby přístup |
| `on-oauth2-proxy` | Hlídá přihlášení (cookie `_on_sso`) a předá e-mail přihlášeného uživatele |
| `on-dex` | Přihlašovací stránka: doménové účty z UCS (LDAP) a místní účty |
| `on-pristup` | Služba přístup: vlastní prostory, sdílení, role. Vlastníky a sdílení ukládá do `ON_DATA_DIR/pristup/pristup.sqlite3` |
| `on-app` | Jedna instance Open Notebooku pro všechny. API má heslo, které zná jen služba přístup. Ven nepublikuje žádné porty |

- **Dosavadní sešity, zdroje, chaty a podcasty** patří výchozímu vlastníkovi (`PRISTUP_VYCHOZI_VLASTNIK`, vy). Nic se nekopíruje.
- **Nové adresy API** z budoucích verzí Open Notebooku služba přístup zakáže, dokud je nikdo nezařadí do pravidel (viz [PREVZETI-NOVE-VERZE.md](PREVZETI-NOVE-VERZE.md)).
- **Přihlašovací stránka** má vzhled Open Notebooku: jedna obrazovka se jménem a heslem, pod nimi volba způsobu přihlášení (doménový účet / místní účet) a přepínač jazyka. Barvy se při generování konfigurace berou z Open Notebooku (`frontend/src/app/globals.css`), světlý / tmavý režim a jazyk sdílí s aplikací: jazyk zvolený při přihlášení platí i v aplikaci a naopak. Šablony jsou ve složce `deploy/spark/dex-web`.
- **Správce serveru** (`user`, `sudo`) technicky vidí do databáze. Oddělení platí pro uživatele aplikace.

**Předpoklad:** nejdřív proveďte v [README.md](README.md) oddíl **Vyhledávání zdrojů na webu (SearXNG)**. Sestaví se v něm image Open Notebooku s českým rozhraním a sdílením a do `.env` se doplní `SEARXNG_SECRET`.

**Co je potřeba od vás:** heslo uživatele `root` na `ldap.example.lab` (kroky 1–3, přes `su -`) a vaše uživatelské jméno v UCS (krok 8).

---

## Krok 1 – DNS záznamy `spark-host` a `notebook.example.lab`

### 1a – adresa a DNS spark-host

**Stroj:** spark-host · **Složka:** `/home/user` · **Terminál:** SSH z Macu (`ssh user@spark-host`)

```bash
cd /home/user
hostname -I
ip -4 route get 192.0.2.10
resolvectl status | grep -E 'DNS Servers|DNS Domain'
getent hosts ldap.example.lab
```

**Očekávaný výstup:**
```
192.0.2.xxx 172.17.0.1 ...
192.0.2.10 dev <rozhraní> src 192.0.2.xxx uid 1000
       DNS Servers: 192.0.2.10
        DNS Domain: example.lab
192.0.2.10  ldap.example.lab
```

Adresa za `src` je adresa spark-host v síti laboratoře. Budete ji potřebovat v kroku 1b.

- Pokud `DNS Servers` neobsahuje `192.0.2.10`, spark-host nepoužívá DNS z UCS. Napište mi a doplníme to.
- Jsou-li v `DNS Servers` i jiné servery (např. `192.0.2.1`, `8.8.8.8`), nevadí to: Dex se ptá jen DNS z UCS (`UCS_DNS` v `.env`).
- Pokud `getent` nic nevypíše, spark-host nezná `ldap.example.lab` a přihlašování přes LDAP by nefungovalo.

### 1b – záznamy v DNS UCS

Příkazy `ucr`, `udm` a `univention-certificate` potřebují uživatele **root**. Uživatel `Administrator` je nemá v cestě a do `/root` nesmí. Proto se nejdřív přepnete na roota příkazem `su -` a zadáte heslo uživatele root na ldap-server.

**Stroj:** ldap.example.lab · **Složka:** `/root` · **Terminál:** SSH z Macu (`ssh Administrator@ldap.example.lab`), po `su -` jako root

```bash
su -
```

**Očekávaný výstup:** výzva `Heslo:`. Po zadání hesla roota se výzva změní na `root@ldap-server:~#`.

Místo `192.0.2.xxx` napište adresu spark-host z kroku 1a.

```bash
cd /root
ucr get ldap/base
udm dns/host_record create \
  --superordinate "zoneName=example.lab,cn=dns,$(ucr get ldap/base)" \
  --set name=spark-host \
  --set a=192.0.2.xxx
udm dns/alias create \
  --superordinate "zoneName=example.lab,cn=dns,$(ucr get ldap/base)" \
  --set name=notebook \
  --set cname=spark-host.example.lab.
sleep 5
host spark-host.example.lab
host notebook.example.lab
```

**Očekávaný výstup:**
```
dc=example,dc=lab
Object created: relativeDomainName=spark-host,zoneName=example.lab,cn=dns,dc=example,dc=lab
Object created: relativeDomainName=notebook,zoneName=example.lab,cn=dns,dc=example,dc=lab
spark-host.example.lab has address 192.0.2.xxx
notebook.example.lab is an alias for spark-host.example.lab.
spark-host.example.lab has address 192.0.2.xxx
```

- Pokud `ldap/base` vypíše jinou hodnotu než `dc=example,dc=lab`, použijte ji ve všech dalších krocích.
- Hláška `Object exists` u `spark-host` znamená, že záznam už je (např. v jiné podobě). Pokračujte, jen ověřte, že `host spark-host.example.lab` vrací správnou adresu.
- Okno s `root@ldap-server:~#` nechte otevřené, použijete ho v krocích 2 a 3.

---

## Krok 2 – certifikát pro `notebook.example.lab` z CA UCS

**Stroj:** ldap.example.lab · **Složka:** `/root` · **Terminál:** SSH jako root (`su -` z kroku 1b, výzva `root@ldap-server:~#`)

```bash
cd /root
univention-certificate new -name notebook.example.lab -days 1825
ls /etc/univention/ssl/notebook.example.lab/
openssl x509 -noout -subject -enddate -in /etc/univention/ssl/notebook.example.lab/cert.pem
```

**Očekávaný výstup:**
```
cert.pem  openssl.cnf  private.key  req.pem
subject=C = CZ, ..., CN = notebook.example.lab, ...
notAfter=<datum za 5 let>
```

Počítače v doméně důvěřují kořenové CA UCS, takže prohlížeč nebude varovat.

---

## Krok 3 – servisní účet `svc-notebook` pro čtení LDAP

Dex se přes tento účet do LDAP jen dívá, jestli uživatel existuje, a pak ověří jeho heslo. Účet typu `users/ldap` se nemůže přihlásit k počítačům ani do UMC.

**Stroj:** ldap.example.lab · **Složka:** `/root` · **Terminál:** SSH jako root (`su -` z kroku 1b, výzva `root@ldap-server:~#`)

```bash
cd /root
SVC_HESLO=$(openssl rand -hex 24)
udm users/ldap create \
  --position "cn=users,$(ucr get ldap/base)" \
  --set username=svc-notebook \
  --set lastname=Notebook \
  --set password="$SVC_HESLO"
echo "Heslo svc-notebook: $SVC_HESLO"
unset SVC_HESLO
```

**Očekávaný výstup:**
```
Object created: uid=svc-notebook,cn=users,dc=example,dc=lab
Heslo svc-notebook: <48 znaků 0-9a-f>
```

Heslo si zkopírujte do správce hesel. Budete ho potřebovat v krocích 7 a 8.

---

## Krok 4 – stažení nové verze repozitáře

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook` · **Terminál:** SSH z Macu (`ssh user@spark-host`)

```bash
cd /home/user/open-notebook
git pull
git log -1 --format='%h %an %s'
ls /home/user/open-notebook/deploy/spark
```

**Očekávaný výstup:**
```
<hash> Hynek Cihlář <poslední commit>
PREVZETI-NOVE-VERZE.md  README.md  VICE-UZIVATELU.md  docker-compose.vice-uzivatelu.yml  docker-compose.yml
generovat-vice-uzivatelu.py  prelozit-transformace.py  pristup  searxng
stav-stahovani.sh  uzivatele.conf.example  whisper.Dockerfile
```

---

## Krok 5 – volné porty 80 a 443

**Stroj:** spark-host · **Složka:** `/home/user` · **Terminál:** SSH

```bash
cd /home/user
sudo -v
sudo ss -ltnp | grep -E ':(80|443)\s' || echo PORTY_VOLNE
sudo ufw status | head -1
id -u; id -g
```

**Očekávaný výstup:**
```
PORTY_VOLNE
Status: inactive
1000
1000
```

- Pokud místo `PORTY_VOLNE` vidíte proces (např. `apache2` nebo `nginx` nainstalovaný přímo na serveru), port obsadila jiná služba. Napište mi, co tam běží.
- Pokud `ufw` hlásí `Status: active`, povolte porty: `sudo ufw allow 80/tcp && sudo ufw allow 443/tcp`.
- Pokud `id -u` nebo `id -g` nevypíše `1000`, zapamatujte si čísla pro krok 8.

---

## Krok 6 – certifikáty na spark-host

Certifikát a klíč jsou tajné, proto se do gitu nedávají. Na spark-host se jednorázově zkopírují ze serveru UCS.

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook-data/certs` · **Terminál:** SSH

```bash
mkdir -p /home/user/open-notebook-data/certs && cd /home/user/open-notebook-data/certs && pwd
```

**Očekávaný výstup:** `/home/user/open-notebook-data/certs`

Každý z následujících tří příkazů se zeptá na heslo uživatele root na ldap-server:

```bash
scp root@ldap.example.lab:/etc/univention/ssl/notebook.example.lab/cert.pem /home/user/open-notebook-data/certs/notebook.crt
```

```bash
scp root@ldap.example.lab:/etc/univention/ssl/notebook.example.lab/private.key /home/user/open-notebook-data/certs/notebook.key
```

```bash
scp root@ldap.example.lab:/etc/univention/ssl/ucsCA/CAcert.pem /home/user/open-notebook-data/certs/ucs-root-ca.crt
```

**Očekávaný výstup** u každého: název souboru a `100%`. Pokud ldap-server nepovoluje přihlášení roota přes SSH (`Permission denied`), napište mi, zkopírujeme soubory přes uživatele Administrator.

```bash
cd /home/user/open-notebook-data/certs && test -f notebook.crt && test -f notebook.key && test -f ucs-root-ca.crt && chmod 600 notebook.key && chmod 644 notebook.crt ucs-root-ca.crt && ls -l && openssl x509 -noout -subject -in ucs-root-ca.crt && openssl verify -CAfile ucs-root-ca.crt notebook.crt
```

**Očekávaný výstup:**
```
-rw-r--r-- 1 user user ... notebook.crt
-rw------- 1 user user ... notebook.key
-rw-r--r-- 1 user user ... ucs-root-ca.crt
subject=C=DE, ..., CN=Univention Corporate Server Root CA (ID=...), ...
notebook.crt: OK
```

Pozor: dokud `ucs-root-ca.crt` neexistuje, nespouštějte příkazy s `docker run -v …/ucs-root-ca.crt`. Docker by na jeho místě vytvořil prázdnou složku patřící uživateli root (pak ji smažte příkazem `sudo rmdir /home/user/open-notebook-data/certs/ucs-root-ca.crt` a soubor zkopírujte znovu).

---

## Krok 7 – zkouška LDAP z spark-host

Ověří, že spark-host se dostane na LDAPS serveru UCS, že CA sedí a že heslo `svc-notebook` platí. Místo `VASE_JMENO` napište svoje uživatelské jméno v UCS.

**Stroj:** spark-host · **Složka:** `/home/user` · **Terminál:** SSH

```bash
cd /home/user && test -f /home/user/open-notebook-data/certs/ucs-root-ca.crt && sudo docker run --rm -it --dns 192.0.2.10 \
  -v /home/user/open-notebook-data/certs/ucs-root-ca.crt:/ca.crt:ro \
  -e LDAPTLS_CACERT=/ca.crt \
  alpine:3 sh -c "apk add -q openldap-clients && ldapsearch -LLL -H ldaps://ldap.example.lab:636 -D 'uid=svc-notebook,cn=users,dc=example,dc=lab' -W -b 'cn=users,dc=example,dc=lab' '(uid=VASE_JMENO)' uid displayName"
```

Na výzvu `Enter LDAP Password:` vložte heslo `svc-notebook` z kroku 3.

**Očekávaný výstup:**
```
Enter LDAP Password:
dn: uid=VASE_JMENO,cn=users,dc=example,dc=lab
uid: VASE_JMENO
displayName: <vaše jméno>
```

`ldap_bind: Invalid credentials (49)` znamená špatné heslo. `Can't contact LDAP server (-1)` znamená, že nesedí DNS, port 636 nebo CA. Spojení a certifikát ověří `openssl s_client -connect ldap.example.lab:636 -CAfile /home/user/open-notebook-data/certs/ucs-root-ca.crt </dev/null 2>&1 | grep -E '^subject=|Verify return code'` (má skončit `Verify return code: 0 (ok)`). `--dns` je adresa DNS serveru UCS: alpine se jinak ptá všech DNS serverů najednou a odpověď veřejného DNS (např. 8.8.8.8) může vyhrát.

---

## Krok 8 – doplnění `.env`

Místo `jnovak` napište své uživatelské jméno v UCS. Tento e-mail bude vlastníkem všech dosavadních sešitů a zároveň správcem.

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

Záloha `.env`:

```bash
cd /home/user/open-notebook/deploy/spark && cp .env /home/user/open-notebook-data/env-zaloha-$(date +%Y%m%d-%H%M%S) && ls -1t /home/user/open-notebook-data/env-zaloha-* | head -1
```

**Očekávaný výstup:** cesta k nové záloze.

Doplnění chybějících řádků (už existující řádky zůstanou beze změny):

```bash
cd /home/user/open-notebook/deploy/spark && for K in ON_HOSTNAME OAUTH2_CLIENT_SECRET OAUTH2_COOKIE_SECRET SSO_PRIHLASENI_PLATI LDAP_ZAPNUTO LDAP_NAZEV LDAP_HOST UCS_DNS LDAP_BIND_DN LDAP_BIND_PW LDAP_USERS_DN LDAP_FILTR LDAP_EMAIL_PRIPONA PRISTUP_TOKEN PRISTUP_VYCHOZI_VLASTNIK PRISTUP_SPRAVCI ON_MAX_UPLOAD_MB; do grep -q "^$K=" .env || grep -m1 "^$K=" .env.example >> .env; done && (grep -q '^# COMPOSE_FILE=\|^COMPOSE_FILE=' .env || echo '# COMPOSE_FILE=docker-compose.yml:docker-compose.vice-uzivatelu.yml' >> .env) && grep -c -E '^(ON_HOSTNAME|LDAP_HOST|PRISTUP_TOKEN)=' .env && echo DOPLNENO
```

**Očekávaný výstup:** `3` a `DOPLNENO`

Ukázkové hodnoty nahraďte svými (doména, LDAP, DNS UCS):

```bash
cd /home/user/open-notebook/deploy/spark && nano .env
```

V editoru zkontrolujte a upravte řádky `ON_HOSTNAME`, `LDAP_HOST`, `UCS_DNS`, `LDAP_BIND_DN`, `LDAP_USERS_DN` a `LDAP_EMAIL_PRIPONA`. Uložení a zavření: `Ctrl+O`, `Enter`, `Ctrl+X`.

Vygenerování tajemství (prázdné hodnoty se vyplní, existující zůstanou):

```bash
cd /home/user/open-notebook/deploy/spark && for K in OAUTH2_CLIENT_SECRET:16 OAUTH2_COOKIE_SECRET:16 PRISTUP_TOKEN:24; do N=${K%%:*}; D=${K##*:}; grep -q "^$N=[[:space:]]*$" .env && sed -i "s/^$N=.*/$N=$(openssl rand -hex $D)/" .env; true; done && echo TAJEMSTVI_OK
```

**Očekávaný výstup:** `TAJEMSTVI_OK`

Heslo `svc-notebook` z kroku 3. Na výzvu ho vložte, při psaní se nezobrazuje:

```bash
cd /home/user/open-notebook/deploy/spark && read -rs -p 'Heslo svc-notebook: ' P && echo && test -n "$P" && sed -i "s/^LDAP_BIND_PW=.*/LDAP_BIND_PW=$P/" .env && unset P && echo HESLO_ULOZENO
```

**Očekávaný výstup:** `HESLO_ULOZENO`

Vlastník dosavadních sešitů a správce. Na výzvu napište své uživatelské jméno v UCS (bez `@` a domény), e-mail se složí s `LDAP_EMAIL_PRIPONA` (zde `example.lab`):

```bash
cd /home/user/open-notebook/deploy/spark && read -r -p 'Vaše uživatelské jméno v UCS: ' J && test -n "$J" && sed -i "s/^PRISTUP_VYCHOZI_VLASTNIK=.*/PRISTUP_VYCHOZI_VLASTNIK=$J@example.lab/; s/^PRISTUP_SPRAVCI=.*/PRISTUP_SPRAVCI=$J@example.lab/" .env && unset J && echo VLASTNIK_OK
```

**Očekávaný výstup:** `VLASTNIK_OK`

Kontrola:

```bash
cd /home/user/open-notebook/deploy/spark && awk -F= '/^(ON_HOSTNAME|LDAP_ZAPNUTO|LDAP_HOST|UCS_DNS|LDAP_USERS_DN|LDAP_EMAIL_PRIPONA|PRISTUP_VYCHOZI_VLASTNIK|PRISTUP_SPRAVCI|OPEN_NOTEBOOK_PASSWORD)=/{if ($1=="OPEN_NOTEBOOK_PASSWORD") print $1, length($2); else print} /^(OAUTH2_CLIENT_SECRET|OAUTH2_COOKIE_SECRET|LDAP_BIND_PW|PRISTUP_TOKEN)=/{print $1, length($2)}' .env
```

**Očekávaný výstup** (pořadí může být jiné):
```
OPEN_NOTEBOOK_PASSWORD <číslo větší než 0>
ON_HOSTNAME=notebook.example.lab
OAUTH2_CLIENT_SECRET 32
OAUTH2_COOKIE_SECRET 32
LDAP_ZAPNUTO=true
LDAP_HOST=ldap.example.lab:636
UCS_DNS=192.0.2.10
LDAP_BIND_PW 48
LDAP_USERS_DN=cn=users,dc=example,dc=lab
LDAP_EMAIL_PRIPONA=example.lab
PRISTUP_TOKEN 48
PRISTUP_VYCHOZI_VLASTNIK=jnovak@example.lab
PRISTUP_SPRAVCI=jnovak@example.lab
```

`OPEN_NOTEBOOK_PASSWORD` musí mít délku větší než 0. Toto heslo zná jen služba přístup. Pokud je prázdné, vygenerujte ho příkazem `sed -i "s/^OPEN_NOTEBOOK_PASSWORD=.*/OPEN_NOTEBOOK_PASSWORD=$(openssl rand -hex 24)/" .env`.

Pokud v kroku 5 `id -u` nebo `id -g` nevypsaly `1000`, doplňte (čísla nahraďte):

```bash
cd /home/user/open-notebook/deploy/spark && echo 'ON_UID=1001' >> .env && echo 'ON_GID=1001' >> .env
```

---

## Krok 9 – místní účty (jen pro lidi bez účtu v UCS)

Uživatelé z UCS se nikam nezapisují, stačí, když se přihlásí. Pokud místní účty nepotřebujete, krok přeskočte.

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

Otisk hesla. Heslo se zadá dvakrát a nikam se neuloží:

```bash
sudo -v
```

```bash
cd /home/user/open-notebook/deploy/spark && read -rs -p 'Heslo nového místního účtu: ' P && echo && printf '%s\n' "$P" | sudo -n docker run --rm -i httpd:2.4-alpine htpasswd -niBC 12 x | cut -d: -f2; unset P
```

**Očekávaný výstup:** výzva `Heslo nového místního účtu:` (heslo se při psaní nezobrazuje), pak řádek začínající `$2y$12$`.

```bash
cd /home/user/open-notebook/deploy/spark && test -f uzivatele.conf || cp uzivatele.conf.example uzivatele.conf && chmod 600 uzivatele.conf && nano uzivatele.conf
```

Na konec souboru přidejte řádek `e-mail heslo=<otisk>`, např. `host1@notebook.local heslo=$2y$12$…`. Uložení a zavření: `Ctrl+O`, `Enter`, `Ctrl+X`.

---

## Krok 10 – vygenerování konfigurace a sestavení služby přístup

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

```bash
cd /home/user/open-notebook/deploy/spark && python3 generovat-vice-uzivatelu.py
```

**Očekávaný výstup:**
```
Přihlášení: LDAP zapnuté, místních účtů 0
Výchozí vlastník dosavadních sešitů: jnovak@example.lab
Správci: jnovak@example.lab
  zapsáno: /home/user/open-notebook/deploy/spark/vice-uzivatelu/nginx.conf
  zapsáno: /home/user/open-notebook/deploy/spark/vice-uzivatelu/dex.yaml
  vytvořena složka: /home/user/open-notebook-data/pristup
HOTOVO
```

Řádek `CHYBA:` řekne, co v `.env` nebo `uzivatele.conf` opravit.

Zapnutí režimu více uživatelů a kontrola:

```bash
cd /home/user/open-notebook/deploy/spark && sed -i 's/^# COMPOSE_FILE=/COMPOSE_FILE=/' .env && grep '^COMPOSE_FILE=' .env && sudo docker compose config --quiet && sudo docker compose config --services | sort | tr '\n' ' ' && echo
```

**Očekávaný výstup:**
```
COMPOSE_FILE=docker-compose.yml:docker-compose.vice-uzivatelu.yml
dex nginx oauth2-proxy open_notebook pristup searxng surrealdb vllm-embed vllm-qwen vllm-whisper
```

```bash
sudo -v
```

```bash
cd /home/user/open-notebook/deploy/spark && sudo -n docker compose pull nginx oauth2-proxy dex && sudo -n docker compose build pristup 2>&1 | tail -3
```

**Očekávaný výstup:** `✔ nginx Pulled`, `✔ oauth2-proxy Pulled`, `✔ dex Pulled` a na konci `pristup  Built` (nebo `naming to docker.io/library/open-notebook-pristup:local`).

```bash
cd /home/user/open-notebook/deploy/spark && sudo -n docker compose run --rm --no-deps nginx nginx -t 2>&1 | tail -1
```

**Očekávaný výstup:** `nginx: configuration file /etc/nginx/nginx.conf test is successful`

---

## Krok 11 – záloha

Databáze se na chvíli zastaví, aby byla záloha konzistentní. Modely vLLM běží dál.

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook-data` · **Terminál:** SSH

```bash
cd /home/user/open-notebook-data && sudo docker stop on-app on-surrealdb && sudo tar czf /home/user/zaloha-pred-sdilenim-$(date +%Y%m%d-%H%M).tgz -C /home/user/open-notebook-data surreal_data notebook_data && ls -lh /home/user/zaloha-pred-sdilenim-*.tgz
```

**Očekávaný výstup:**
```
on-app
on-surrealdb
-rw-r--r-- 1 root root <velikost> … /home/user/zaloha-pred-sdilenim-<datum>.tgz
```

---

## Krok 12 – spuštění

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

```bash
cd /home/user/open-notebook/deploy/spark && sudo docker compose up -d && sleep 60 && sudo docker compose ps --format 'table {{.Name}}\t{{.Status}}'
```

**Očekávaný výstup:** všechny kontejnery `Up …`, `on-pristup` a vLLM `Up … (healthy)`. `on-app` už nemá u sebe porty 8502 a 5055.

```bash
sudo docker logs on-pristup 2>&1 | grep -E 'Pravidla|bez pravidla|Kontrolu' | tail -5
```

**Očekávaný výstup:** `Pravidla pokrývají všechny adresy API Open Notebooku`. Pokud se objeví `Kontrolu pravidel se nepodařilo provést`, služba startovala dřív než API. Ověřte ji znovu příkazem z oddílu [Převzetí nové verze](PREVZETI-NOVE-VERZE.md#kontrola-pravidel), za minutu už bude API běžet.

```bash
sudo docker logs on-dex 2>&1 | grep -E 'listening|config connector|error' | tail -5
```

**Očekávaný výstup:** `config connector: ucs` (a případně `local`) a `listening … 0.0.0.0:5556`.

---

## Krok 13 – zkouška přihlášení a zabezpečení

**Stroj:** Mac · **Složka:** `~` · **Terminál:** zsh

```bash
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' https://notebook.example.lab/
```

```bash
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' -H 'X-Auth-Request-Email: jnovak@example.lab' -H 'X-Pristup-Token: podvrh' https://notebook.example.lab/api/notebooks
```

```bash
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://spark-host.example.lab:8502/ ; curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://spark-host.example.lab:5055/api/notebooks
```

**Očekávaný výstup:**
```
302 https://notebook.example.lab/oauth2/sign_in?rd=https://notebook.example.lab/
302 https://notebook.example.lab/oauth2/sign_in?rd=https://notebook.example.lab/api/notebooks
000
000
```

Druhý příkaz ověřuje, že podvržené hlavičky nikam nepustí. Třetí ověřuje, že aplikace není dostupná mimo nginx. `curl` při chybě certifikátu znamená, že Mac nedůvěřuje CA UCS: kořenový certifikát `http://ldap.example.lab/ucs-root-ca.crt` přidejte do Klíčenky jako důvěryhodný.

**Stroj:** Mac · **Prohlížeč**

1. Otevřete **https://notebook.example.lab**, zvolte **Doménový účet (UCS)** a přihlaste se.
2. Otevřete **https://notebook.example.lab/api/pristup/ja**. Musí ukázat `{"email":"jnovak@example.lab","spravce":true}`, tedy stejný e-mail jako `PRISTUP_VYCHOZI_VLASTNIK`. Pokud se liší, opravte `PRISTUP_VYCHOZI_VLASTNIK` a `PRISTUP_SPRAVCI` v `.env` a spusťte `sudo docker compose up -d pristup`.
3. Vraťte se na **https://notebook.example.lab**. Uvidíte své dosavadní sešity a nad nimi přepínač **Vše / Moje sešity / Sdílené se mnou**.

---

## Krok 14 – zkouška sdílení se dvěma účty

**Stroj:** Mac · **Prohlížeč:** běžné okno (vy) a anonymní okno (druhý uživatel, z UCS nebo místní účet)

1. **Druhý uživatel** se v anonymním okně přihlásí. Uvidí prázdný seznam sešitů: do vašeho prostoru nevidí.
2. **Vy** otevřete jeden sešit a klikněte na **Sdílet** → **Vybraným**. Do pole napište začátek e-mailu druhého uživatele, vyberte ho, nechte roli **Čtenář** a klikněte na **Uložit**. Na kartě sešitu se objeví „Sdíleno: 1“.
3. **Druhý uživatel** obnoví stránku. Sešit uvidí se štítkem **„Sdíleno · Čtenář“**. Může ho číst a chatovat, ale nemůže přidat zdroj ani poznámku: aplikace ohlásí „K tomu nemáte oprávnění“.
4. **Vy** v dialogu Sdílet zvolte **Nikomu** a uložte. Druhému uživateli sešit po obnovení stránky zmizí.

---

## Přidání a odebrání uživatelů

- **Uživatel z UCS:** nic se nezakládá. Přihlásí se doménovým účtem a od té chvíle mu lze sdílet sešity. Pokud je v `.env` `LDAP_FILTR` omezený na skupinu, přidejte ho do ní v UCS.
- **Odebrání uživatele z UCS:** zablokujte nebo smažte jeho účet v UCS. Jeho sešity zůstanou uložené.
- **Místní účet:** postup z kroku 9 a pak:

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

```bash
cd /home/user/open-notebook/deploy/spark && python3 generovat-vice-uzivatelu.py && sudo docker compose restart dex
```

**Očekávaný výstup:** výpis s `místní účet: …` a `HOTOVO`, pak `Container on-dex Started`.

Změna správců nebo výchozího vlastníka v `.env`:

```bash
cd /home/user/open-notebook/deploy/spark && sudo docker compose up -d pristup
```

## Převzetí nové verze Open Notebooku

Postup je v [PREVZETI-NOVE-VERZE.md](PREVZETI-NOVE-VERZE.md). Služba přístup u nové verze zakáže každou adresu API, kterou nezná, a vypíše ji do logu.

## Záloha

Zálohujte celou složku `/home/user/open-notebook-data`:

| Složka nebo soubor | Obsah |
|---|---|
| `surreal_data` | databáze |
| `notebook_data` | nahrané soubory |
| **`pristup/pristup.sqlite3`** | vlastníci a sdílení sešitů |
| `certs` | certifikáty |

Navíc zálohujte `/home/user/open-notebook/deploy/spark/.env` a `uzivatele.conf`. **Bez `pristup.sqlite3` by se všechny sešity po obnově přiřadily výchozímu vlastníkovi.**

## Návrat do režimu jednoho uživatele

**Stroj:** spark-host · **Složka:** `/home/user/open-notebook/deploy/spark` · **Terminál:** SSH

```bash
cd /home/user/open-notebook/deploy/spark && sudo docker compose down nginx oauth2-proxy dex pristup && sed -i 's/^COMPOSE_FILE=/# COMPOSE_FILE=/' .env && sudo docker compose up -d open_notebook
```

**Očekávaný výstup:** kontejnery zastavené a `Container on-app Started`. Open Notebook je pak opět na portu 8502 se sdíleným heslem (`OPEN_NOTEBOOK_PASSWORD`) a všichni vidí všechno. Údaje o vlastnících a sdílení zůstanou v `pristup.sqlite3` pro případný návrat.

## Řešení potíží

| Příznak | Příčina a řešení |
|---|---|
| Po přihlášení prázdný seznam sešitů u vás | E-mail z `/api/pristup/ja` se liší od `PRISTUP_VYCHOZI_VLASTNIK` (krok 13). |
| Aplikace chce heslo (přihlašovací stránka Open Notebooku) | Prohlížeč volá API mimo službu přístup. Zkontrolujte `API_URL` v `sudo docker compose config` (musí být `https://notebook.example.lab`) a obnovte stránku `Cmd+Shift+R`. |
| „Tato funkce není v pravidlech přístupu povolená“ | Nová verze Open Notebooku přidala adresu API. Viz [PREVZETI-NOVE-VERZE.md](PREVZETI-NOVE-VERZE.md). |
| „Tato osoba nemá účet v Open Notebooku“ při sdílení | Dotyčný se ještě nikdy nepřihlásil. Po prvním přihlášení ho dialog nabídne. |
| Přihlašovací stránka hlásí „Přihlašovací služba neodpovídá“ | Dex neběží nebo nemá zvolený způsob přihlášení: `sudo docker logs on-dex 2>&1 \| tail -20`. |
| Dex: „Login error“ po zadání hesla | `sudo docker logs on-dex 2>&1 \| tail -20`. `Invalid credentials` znamená špatné heslo `svc-notebook` v `.env`. `no such host` je problém s DNS (`UCS_DNS`). `x509` znamená, že chybí `ucs-root-ca.crt`. |
| Smyčka přesměrování / „Unable to find a valid CSRF token“ | Smažte cookies pro `notebook.example.lab`. Zkontrolujte, že `OAUTH2_COOKIE_SECRET` má 32 znaků. |
| `on-pristup` se restartuje | `sudo docker logs on-pristup 2>&1 \| tail -20`. `PRISTUP_TOKEN musí mít…` nebo `OPEN_NOTEBOOK_PASSWORD musí být…` znamená doplnit `.env`. `unable to open database file` znamená, že `ON_UID` / `ON_GID` neodpovídá vlastníkovi složky `/home/user/open-notebook-data/pristup`. |
| `on-dex` hlásí `permission denied` u `config.yaml` | `ON_UID` / `ON_GID` v `.env` neodpovídá vlastníkovi `vice-uzivatelu/dex.yaml` (`ls -ln vice-uzivatelu/dex.yaml`). |

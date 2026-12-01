# Přihlašovací stránky Dexu ve vzhledu Open Notebooku

Autor úprav: Hynek Cihlář (Bc. Hynek Cihlář)

Šablony a statické soubory vycházejí z Dexu v2.45.1 (`web/`,
https://github.com/dexidp/dex, licence Apache 2.0). Upravené jsou
`templates/header.html`, `footer.html`, `login.html`, `password.html` a
`error.html` a přidané téma `themes/opennotebook`.

- **Jedna obrazovka:** `login.html` ukazuje rovnou jméno a heslo, pod nimi
  volbu způsobu přihlášení (doménový účet UCS, místní účet). Po odeslání
  stránka otevře adresu zvoleného způsobu (Dex tím založí přihlašovací
  požadavek) a údaje pošle na jeho formulář.
- **Vzhled:** barvy se při generování konfigurace (`generovat-vice-uzivatelu.py`)
  vytáhnou z `frontend/src/app/globals.css` do `themes/opennotebook/tokens.css`,
  takže odpovídají Open Notebooku i po změnách jeho barev a témat.
- **Světlý / tmavý režim a jazyk** se převezmou z nastavení Open Notebooku
  v prohlížeči (`theme-storage`, `i18nextLng`); stránka běží na stejné adrese.

Generátor kopíruje tuto složku do `vice-uzivatelu/dex-web`, kterou čte Dex.

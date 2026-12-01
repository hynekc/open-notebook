"""Služba „přístup“: práva ke sdíleným sešitům Open Notebooku.

Autor: Hynek Cihlář (Bc. Hynek Cihlář)

Stojí mezi Caddy a API Open Notebooku. Zná přihlášeného uživatele (hlavičky
od oauth2-proxy), u každého požadavku na API ověří jeho právo k sešitu
(vlastník / editor / čtenář) a seznamy a výsledky hledání omezí na sešity,
ke kterým má přístup. Kód Open Notebooku se nemění.
"""

__version__ = "1.0.0"

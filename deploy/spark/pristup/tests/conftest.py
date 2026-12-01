import sys
from pathlib import Path

# Balíček pristup a kořen repozitáře (api.main pro kontrolu pravidel)
SLOZKA = Path(__file__).resolve().parents[1]
KOREN = Path(__file__).resolve().parents[4]
for cesta in (SLOZKA, KOREN):
    if str(cesta) not in sys.path:
        sys.path.insert(0, str(cesta))

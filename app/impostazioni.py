"""Impostazioni dell'app, salvate in `impostazioni.json` accanto al codice (fuori dal repository)."""

import json
import os
import threading
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FILE = RADICE / "impostazioni.json"

PREDEFINITE = {
    # Dove stanno i PDF e gli esercizi segnati. Può essere spostata (anche in iCloud Drive).
    "cartella_libreria": str(RADICE / "Libreria"),
    # Se vero, l'app si apre anche dall'iPad sulla stessa rete Wi-Fi di casa.
    "accesso_ipad": True,
}

_blocco = threading.Lock()


def leggi() -> dict:
    dati = dict(PREDEFINITE)
    try:
        dati.update(json.loads(FILE.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return dati


def salva(**valori) -> dict:
    with _blocco:
        dati = leggi()
        dati.update(valori)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, FILE)
        return dati


def cartella_libreria() -> Path:
    percorso = os.environ.get("METRONOMO_LIBRERIA") or leggi()["cartella_libreria"]
    return Path(percorso).expanduser()

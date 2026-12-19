"""Indirizzo sicuro (HTTPS) per l'iPad tramite Tailscale.

Safari sull'iPad dà il microfono solo alle pagine in HTTPS. Sulla Wi-Fi di casa l'app è in HTTP,
quindi per l'analisi dei colpi dall'iPad si pubblica l'app con `tailscale serve` sulla porta 8443
(la 443 resta a Postilla). Serve l'app Tailscale accesa sul Mac e sull'iPad.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
from pathlib import Path

PORTA_HTTPS = 8443


def trova() -> str | None:
    for p in (Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale"), Path("/opt/homebrew/bin/tailscale"),
              Path("/usr/local/bin/tailscale")):
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return shutil.which("tailscale")


# Il programma dell'app Tailscale per Mac funziona da comando solo se lanciato da una shell
# (lo stesso accorgimento usato in Postilla): "; exit $?" impedisce alla shell di sostituirsi al programma.
LANCIO_DA_SHELL = '"$0" "$@"; exit $?'


def _esegui(*argomenti: str, attesa: float = 15) -> tuple[int, str]:
    programma = trova()
    if not programma:
        return 127, ""
    try:
        p = subprocess.Popen(["/bin/sh", "-c", LANCIO_DA_SHELL, programma, *argomenti], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    except OSError:
        return 126, ""
    try:
        out, err = p.communicate(timeout=attesa)
        return p.returncode, (out or "") + (err or "")
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            p.kill()
        out, err = p.communicate()
        return 124, (out or "") + (err or "")


def stato(porta_app: int) -> dict:
    """{'installato', 'connesso', 'attivo', 'indirizzo', 'errore'}"""
    if not trova():
        return {"installato": False, "connesso": False, "attivo": False, "indirizzo": None}
    codice, testo = _esegui("status", "--json")
    nome = None
    try:
        dati = json.loads(testo[testo.index("{"):])
        nome = (dati.get("Self") or {}).get("DNSName", "").rstrip(".") or None
        connesso = dati.get("BackendState") == "Running"
    except (ValueError, AttributeError):
        connesso = False
    _, servizio = _esegui("serve", "status", "--json")
    attivo = f"127.0.0.1:{porta_app}" in servizio and str(PORTA_HTTPS) in servizio
    return {
        "installato": True, "connesso": connesso, "attivo": attivo,
        "indirizzo": f"https://{nome}:{PORTA_HTTPS}" if nome else None,
    }


def attiva(porta_app: int) -> dict:
    codice, testo = _esegui("serve", "--bg", f"--https={PORTA_HTTPS}", f"http://127.0.0.1:{porta_app}", attesa=25)
    if "login.tailscale.com" in testo:
        import re
        link = re.search(r"https://login\.tailscale\.com/\S+", testo)
        return {"errore": "Tailscale chiede di abilitare HTTPS per la tua rete: apri il link e conferma.",
                "link": link.group(0).rstrip(".,;)") if link else None}
    if codice != 0:
        return {"errore": "Tailscale non è riuscito a pubblicare l'app: " + (testo.strip()[:300] or f"codice {codice}")}
    return stato(porta_app)


def disattiva(porta_app: int) -> dict:
    _esegui("serve", f"--https={PORTA_HTTPS}", "off")
    return stato(porta_app)

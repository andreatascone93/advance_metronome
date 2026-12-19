"""Apre l'app in una finestra nativa del Mac (pywebview + server locale).

Chiudendo la finestra si chiude anche il server. Se l'app è già aperta, apre solo
un'altra finestra sullo stesso server.
"""

import sys
import time
from pathlib import Path

import requests
import webview

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
import server  # noqa: E402

URL = f"http://127.0.0.1:{server.PORTA}/"


def gia_attivo(attesa: float = 1) -> bool:
    try:
        return requests.get(URL + "api/stato", timeout=attesa).json().get("app") == server.NOME_APP
    except Exception:
        return False


def icona_dock() -> None:
    """Mostra l'icona dell'app nel Dock (altrimenti comparirebbe quella di Python)."""
    try:
        from AppKit import NSApplication, NSImage
        img = NSImage.alloc().initWithContentsOfFile_(str(QUI / "static" / "icona.png"))
        if img:
            NSApplication.sharedApplication().setApplicationIconImage_(img)
    except Exception:
        pass


ITALIANO = {
    "global.quit": "Chiudi",
    "global.cancel": "Annulla",
    "global.ok": "OK",
    "cocoa.menu.about": f"Informazioni su {server.NOME_APP}",
    "cocoa.menu.hide": "Nascondi",
    "cocoa.menu.hideOthers": "Nascondi altre",
    "cocoa.menu.showAll": "Mostra tutte",
    "cocoa.menu.quit": "Esci",
    "cocoa.menu.edit": "Modifica",
    "cocoa.menu.cut": "Taglia",
    "cocoa.menu.copy": "Copia",
    "cocoa.menu.paste": "Incolla",
    "cocoa.menu.selectAll": "Seleziona tutto",
    "cocoa.menu.window": "Finestra",
    "cocoa.menu.minimize": "Contrai",
    "cocoa.menu.fullscreen": "Schermo intero",
}


def main() -> None:
    if not gia_attivo():
        server.avvia(in_sottofondo=True)
        for _ in range(100):
            if gia_attivo(0.3):
                break
            time.sleep(0.1)
    webview.create_window(server.NOME_APP, URL, width=1320, height=880, min_size=(900, 600))
    webview.start(icona_dock, localization=ITALIANO)


if __name__ == "__main__":
    main()

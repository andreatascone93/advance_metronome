"""Lettura del testo nelle pagine scansionate (titoli, numeri degli esercizi, intestazioni).

Sul Mac usa il riconoscimento del testo di macOS (framework Vision), che non richiede installazioni.
Se non è disponibile prova RapidOCR (se installato); altrimenti non legge niente e l'estrazione
degli esercizi si basa solo sui pentagrammi.
"""

from __future__ import annotations

import io
import logging
import sys
from dataclasses import dataclass

from PIL import Image

log = logging.getLogger("metronomo.ocr")


@dataclass
class Riga:
    testo: str
    x0: float   # pixel dell'immagine passata, origine in alto a sinistra
    y0: float
    x1: float
    y1: float
    fiducia: float = 1.0

    @property
    def altezza(self) -> float:
        return self.y1 - self.y0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


class _Vision:
    nome = "Vision (macOS)"

    def __init__(self):
        import Vision  # noqa: F401  (pyobjc-framework-Vision)
        from Foundation import NSData  # noqa: F401
        self.Vision = Vision
        self.NSData = NSData

    def leggi(self, img: Image.Image) -> list[Riga]:
        V = self.Vision
        buf = io.BytesIO()
        img.convert("L").save(buf, format="PNG")
        dati = self.NSData.dataWithBytes_length_(buf.getvalue(), len(buf.getvalue()))
        gestore = V.VNImageRequestHandler.alloc().initWithData_options_(dati, None)
        richiesta = V.VNRecognizeTextRequest.alloc().init()
        richiesta.setRecognitionLevel_(V.VNRequestTextRecognitionLevelAccurate)
        richiesta.setUsesLanguageCorrection_(True)
        try:
            richiesta.setRecognitionLanguages_(["en-US", "it-IT", "de-DE", "fr-FR", "es-ES", "pt-BR"])
        except Exception:  # pragma: no cover - versioni vecchie di macOS
            pass
        ok, errore = gestore.performRequests_error_([richiesta], None)
        if not ok:
            raise RuntimeError(f"Vision: {errore}")
        w, h = img.size
        righe = []
        for oss in richiesta.results() or []:
            candidati = oss.topCandidates_(1)
            if not candidati:
                continue
            c = candidati[0]
            bb = oss.boundingBox()  # normalizzato, origine in basso a sinistra
            x0 = bb.origin.x * w
            x1 = (bb.origin.x + bb.size.width) * w
            y1 = (1 - bb.origin.y) * h
            y0 = (1 - bb.origin.y - bb.size.height) * h
            testo = str(c.string())
            fiducia = float(c.confidence())
            # Vision unisce in una riga i testi allineati anche se lontani (due titoli affiancati):
            # li separo dove tra due parole c'è un vuoto largo
            pezzi = dividi_per_vuoti(self._parole(c, testo, w), y1 - y0, w) if " " in testo.strip() else None
            if pezzi and len(pezzi) > 1:
                for t, a, b in pezzi:
                    righe.append(Riga(t, a, y0, b, y1, fiducia))
            else:
                righe.append(Riga(testo, x0, y0, x1, y1, fiducia))
        return righe

    @staticmethod
    def _parole(candidato, testo: str, w: int):
        """(parola, x0, x1) in pixel per ogni parola della riga; None se Vision non dà i riquadri."""
        import re
        parole = []
        try:
            for m in re.finditer(r"\S+", testo):
                rett, _err = candidato.boundingBoxForRange_error_((m.start(), m.end() - m.start()), None)
                if rett is None:
                    return None
                bb = rett.boundingBox()
                parole.append((m.group(0), bb.origin.x * w, (bb.origin.x + bb.size.width) * w))
        except Exception:
            return None
        return parole


def dividi_per_vuoti(parole, altezza: float, larghezza: int):
    """Divide una riga in pezzi dove tra due parole c'è un vuoto più largo di ~3 caratteri.
    `parole` = [(testo, x0, x1)]; restituisce [(testo, x0, x1)] oppure None."""
    if not parole or len(parole) < 2:
        return None
    tot = parole[-1][2] - parole[0][1]
    # riquadri che coprono tutta la riga: Vision non ha dato le singole parole
    if any(b - a > tot * 0.9 for _, a, b in parole):
        return None
    soglia = max(altezza * 2.2, larghezza * 0.035)
    pezzi = [[parole[0]]]
    for prec, p in zip(parole, parole[1:]):
        if p[1] - prec[2] > soglia:
            pezzi.append([p])
        else:
            pezzi[-1].append(p)
    return [(" ".join(t for t, _, _ in g), g[0][1], g[-1][2]) for g in pezzi]


class _Rapid:
    nome = "RapidOCR"

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        self.motore = RapidOCR()

    def leggi(self, img: Image.Image) -> list[Riga]:
        import numpy as np
        risultato, _ = self.motore(np.asarray(img.convert("RGB")))
        righe = []
        for punti, testo, fiducia in risultato or []:
            xs = [p[0] for p in punti]
            ys = [p[1] for p in punti]
            righe.append(Riga(str(testo), min(xs), min(ys), max(xs), max(ys), float(fiducia)))
        return righe


_motore = None
_provato = False
_blocco = __import__("threading").Lock()   # un riconoscimento alla volta (i motori non sono pensati per i thread)


def motore():
    """Il lettore di testo disponibile, oppure None."""
    global _motore, _provato
    if _provato:
        return _motore
    _provato = True
    candidati = [_Vision, _Rapid] if sys.platform == "darwin" else [_Rapid]
    for classe in candidati:
        try:
            _motore = classe()
            log.info("OCR: %s", classe.nome)
            return _motore
        except Exception as e:  # modulo assente o framework non disponibile
            log.info("OCR %s non disponibile: %s", classe.nome, e)
    return None


def nome_motore() -> str | None:
    m = motore()
    return m.nome if m else None


def leggi(img: Image.Image) -> list[Riga]:
    m = motore()
    if not m:
        return []
    try:
        with _blocco:
            return [r for r in m.leggi(img) if r.testo.strip()]
    except Exception:
        log.exception("Lettura del testo non riuscita")
        return []

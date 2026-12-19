"""Analisi geometrica di una pagina di spartito scansionata: trova i righi (pentagrammi o righi
a una linea) e la zona d'inchiostro che appartiene a ciascuno.

Tutto con numpy, senza dipendenze di visione artificiale. Le coordinate restituite sono in pixel
dell'immagine raddrizzata; `Pagina.normalizza` le riporta a frazioni della pagina originale.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image


@dataclass
class Linea:
    y: float
    x0: int
    x1: int
    spessore: int


@dataclass
class Rigo:
    linee: list[Linea]
    x0: int
    x1: int
    alto: float          # y della linea più alta
    basso: float         # y della linea più bassa
    spazio: float        # distanza tra le linee (0 per i righi a una linea)
    zona: tuple[int, int, int, int] = (0, 0, 0, 0)  # x0, y0, x1, y1 con l'inchiostro attorno
    etichetta: tuple[int, int, int, int] | None = None  # numero/lettera a sinistra del rigo, se c'è
    rientro: bool = False

    @property
    def n_linee(self) -> int:
        return len(self.linee)

    @property
    def centro(self) -> float:
        return (self.alto + self.basso) / 2


@dataclass
class Pagina:
    larghezza: int
    altezza: int
    angolo: float                      # gradi di raddrizzamento applicati
    inchiostro: np.ndarray             # immagine binaria raddrizzata (True = inchiostro)
    immagine: Image.Image | None = None  # la pagina raddrizzata in grigi (per leggere il testo)
    righi: list[Rigo] = field(default_factory=list)
    margine_sx: int = 0
    margine_dx: int = 0

    def normalizza(self, x0: float, y0: float, x1: float, y1: float) -> list[float]:
        """Riquadro [x, y, w, h] in frazioni della pagina originale (prima del raddrizzamento)."""
        w, h = self.larghezza, self.altezza
        cx, cy = w / 2, h / 2
        a = math.radians(self.angolo)
        punti = []
        for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            # l'immagine è stata ruotata di +angolo: torno indietro di -angolo
            dx, dy = x - cx, y - cy
            xr = cx + dx * math.cos(a) - dy * math.sin(a)
            yr = cy + dx * math.sin(a) + dy * math.cos(a)
            punti.append((xr, yr))
        xs = [p[0] for p in punti]
        ys = [p[1] for p in punti]
        nx0, ny0 = max(0.0, min(xs) / w), max(0.0, min(ys) / h)
        nx1, ny1 = min(1.0, max(xs) / w), min(1.0, max(ys) / h)
        return [round(nx0, 5), round(ny0, 5), round(nx1 - nx0, 5), round(ny1 - ny0, 5)]


# ---------------------------------------------------------------- utilità

def _soglia_otsu(grigi: np.ndarray) -> int:
    ist = np.bincount(grigi.ravel(), minlength=256).astype(np.float64)
    tot = ist.sum()
    somma = np.dot(np.arange(256), ist)
    peso_b = np.cumsum(ist)
    somma_b = np.cumsum(np.arange(256) * ist)
    peso_f = tot - peso_b
    with np.errstate(divide="ignore", invalid="ignore"):
        media_b = somma_b / peso_b
        media_f = (somma - somma_b) / peso_f
        varianza = peso_b * peso_f * (media_b - media_f) ** 2
    varianza = np.nan_to_num(varianza)
    return int(np.argmax(varianza))


def binarizza(grigi: np.ndarray) -> np.ndarray:
    soglia = _soglia_otsu(grigi)
    # le scansioni chiare hanno soglie alte per via della carta: tengo un tetto prudente
    soglia = min(soglia, 200)
    return grigi <= soglia   # la classe "scura" di Otsu comprende la soglia (con pagine solo bianco e nero è 0)


def binarizza_linee(grigi: np.ndarray) -> np.ndarray:
    """Soglia più chiara per le linee del rigo, che nelle scansioni escono spesso grigie e puntinate."""
    fondo = float(np.percentile(grigi, 75))
    b = grigi < max(120.0, fondo - 40)
    return _chiudi_orizzontale(b, 2)


def _chiudi_orizzontale(b: np.ndarray, k: int) -> np.ndarray:
    """Chiusura orizzontale: riempie i buchi lunghi fino a 2k pixel."""
    h, w = b.shape
    def somma_finestra(m, r):
        c = np.zeros((h, w + 1), dtype=np.int32)
        np.cumsum(m, axis=1, out=c[:, 1:])
        idx = np.arange(w)
        return c[:, np.clip(idx + r + 1, 0, w)] - c[:, np.clip(idx - r, 0, w)]
    dilatata = somma_finestra(b, k) > 0
    larghezze = np.clip(np.arange(w) + k + 1, 0, w) - np.clip(np.arange(w) - k, 0, w)
    return somma_finestra(dilatata, k) == larghezze[None, :]


def _segmenti_orizzontali(b: np.ndarray, lunghezza: int) -> np.ndarray:
    """Pixel che fanno parte di un tratto orizzontale continuo lungo almeno `lunghezza`."""
    h, w = b.shape
    if lunghezza >= w:
        return np.zeros_like(b)
    c = np.zeros((h, w + 1), dtype=np.int32)
    np.cumsum(b, axis=1, out=c[:, 1:])
    pieno = (c[:, lunghezza:] - c[:, :-lunghezza]) == lunghezza      # h × (w - L + 1): il tratto parte da x
    c2 = np.zeros((h, pieno.shape[1] + 1), dtype=np.int32)
    np.cumsum(pieno, axis=1, out=c2[:, 1:])
    # il pixel x è coperto se un tratto parte in [x - L + 1, x]
    idx = np.arange(w)
    da = np.clip(idx - lunghezza + 1, 0, pieno.shape[1])
    a = np.clip(idx + 1, 0, pieno.shape[1])
    return (c2[:, a] - c2[:, da]) > 0


def stima_angolo(b: np.ndarray, massimo: float = 2.0, passo: float = 0.1) -> float:
    """Angolo (gradi) che rende più nette le linee orizzontali: massimizza la varianza
    del profilo per righe su un'immagine ridotta."""
    h, w = b.shape
    fattore = max(1, w // 700)
    piccola = Image.fromarray((b[::fattore, ::fattore] * 255).astype(np.uint8))
    migliore, punteggio = 0.0, -1.0
    for i in range(int(round(-massimo / passo)), int(round(massimo / passo)) + 1):
        ang = i * passo
        r = np.asarray(piccola.rotate(ang, resample=Image.NEAREST, fillcolor=0)) > 0
        profilo = r.sum(axis=1).astype(np.float64)
        p = float(np.sum(profilo ** 2))
        if p > punteggio:
            migliore, punteggio = ang, p
    return migliore


# ---------------------------------------------------------------- righi

def _linee(b: np.ndarray) -> list[Linea]:
    h, w = b.shape
    seg = _segmenti_orizzontali(b, max(20, w // 30))
    profilo = seg.sum(axis=1)
    righe = profilo >= w * 0.12
    linee: list[Linea] = []
    y = 0
    while y < h:
        if not righe[y]:
            y += 1
            continue
        y0 = y
        while y < h and righe[y]:
            y += 1
        y1 = y  # esclusivo
        spessore = y1 - y0
        if spessore > max(6, h // 300):
            continue  # troppo spessa: bordo di scansione o barra
        copertura = seg[y0:y1].any(axis=0)
        # divido in tratti separati (pagine a due colonne)
        xs = np.flatnonzero(copertura)
        if not len(xs):
            continue
        # le linee del rigo sono continue; le travi delle note hanno buchi regolari tra un gruppo e l'altro
        salti = np.flatnonzero(np.diff(xs) > max(4, w * 0.008))
        inizi = np.concatenate([[xs[0]], xs[salti + 1]])
        fini = np.concatenate([xs[salti], [xs[-1]]])
        for xa, xb in zip(inizi, fini):
            lung = xb - xa + 1
            if lung < w * 0.18:
                continue
            if copertura[xa:xb + 1].mean() < 0.75:
                continue
            # spessore vero del tratto (la banda di righe può essere più larga se la linea è un po' storta)
            sp = int(np.median(seg[y0:y1, xa:xb + 1].sum(axis=0)))
            linee.append(Linea(y=(y0 + y1 - 1) / 2, x0=int(xa), x1=int(xb), spessore=max(1, sp)))
    if linee:
        # le travi sono più spesse delle linee del rigo: scarto quello che è molto più spesso della norma
        tipico = float(np.median([l.spessore for l in linee]))
        linee = [l for l in linee if l.spessore <= max(tipico * 1.8, tipico + 2)]
    return linee


def _sovrapposizione(a0, a1, b0, b1) -> float:
    inter = min(a1, b1) - max(a0, b0)
    return max(0.0, inter) / max(1, min(a1 - a0, b1 - b0))


def _raggruppa(linee: list[Linea], altezza: int) -> list[Rigo]:
    """Unisce linee parallele a distanza regolare in pentagrammi (fino a 5 linee)."""
    linee = sorted(linee, key=lambda l: l.y)
    usate = [False] * len(linee)
    righi: list[Rigo] = []
    spazio_max = altezza / 45
    for i, l in enumerate(linee):
        if usate[i]:
            continue
        gruppo = [l]
        usate[i] = True
        spazio = None
        for j in range(i + 1, len(linee)):
            if usate[j] or len(gruppo) == 5:
                continue
            m = linee[j]
            if _sovrapposizione(gruppo[-1].x0, gruppo[-1].x1, m.x0, m.x1) < 0.8:
                continue
            d = m.y - gruppo[-1].y
            if d > (spazio * 1.35 if spazio else spazio_max):
                break
            if d < 3:
                continue
            if spazio is None or abs(d - spazio) <= max(2.0, spazio * 0.3):
                spazio = d if spazio is None else (spazio * (len(gruppo) - 1) + d) / len(gruppo)
                gruppo.append(m)
                usate[j] = True
        x0 = int(np.median([g.x0 for g in gruppo]))
        x1 = int(np.median([g.x1 for g in gruppo]))
        righi.append(Rigo(linee=gruppo, x0=x0, x1=x1, alto=gruppo[0].y, basso=gruppo[-1].y,
                          spazio=float(spazio or 0.0)))
    # tengo i pentagrammi a 5 linee e i righi a 1 linea; 2-4 linee solo se coerenti tra loro
    return [r for r in righi if r.n_linee in (1, 5) or (r.n_linee >= 2 and r.spazio > 0)]


def _unisci(righi: list[Rigo], w: int) -> list[Rigo]:
    """Unisce i pezzi dello stesso rigo (linee sbiadite trovate a tratti)."""
    righi = sorted(righi, key=lambda r: r.x0)
    cambiato = True
    while cambiato:
        cambiato = False
        for i, a in enumerate(righi):
            for j in range(i + 1, len(righi)):
                b = righi[j]
                tol = max(a.spazio, b.spazio, 3)
                vert = min(a.basso, b.basso) - max(a.alto, b.alto) >= -tol * 0.6
                if not vert:
                    continue
                vicini = b.x0 - a.x1 <= w * 0.06 and a.x0 - b.x1 <= w * 0.06
                contenuto = _sovrapposizione(a.x0, a.x1, b.x0, b.x1) > 0.5
                if not (vicini or contenuto):
                    continue
                linee = sorted(a.linee + b.linee, key=lambda l: l.y)
                uniche: list[Linea] = []
                for l in linee:
                    if uniche and abs(l.y - uniche[-1].y) < max(2.0, tol * 0.4):
                        u = uniche[-1]
                        uniche[-1] = Linea(y=(u.y + l.y) / 2, x0=min(u.x0, l.x0), x1=max(u.x1, l.x1), spessore=max(u.spessore, l.spessore))
                    else:
                        uniche.append(l)
                spazi = np.diff([l.y for l in uniche])
                nuovo = Rigo(linee=uniche, x0=min(a.x0, b.x0), x1=max(a.x1, b.x1), alto=uniche[0].y, basso=uniche[-1].y,
                             spazio=float(np.median(spazi)) if len(spazi) else 0.0)
                righi[i] = nuovo
                del righi[j]
                cambiato = True
                break
            if cambiato:
                break
    return righi


def _allunga(r: Rigo, bl: np.ndarray) -> None:
    """Estende il rigo a destra e a sinistra finché le sue linee continuano (anche sbiadite o interrotte)."""
    h, w = bl.shape
    ys = sorted({int(round(l.y)) for l in r.linee})
    presenza = np.zeros(w, dtype=np.int32)
    for y in ys:
        presenza += bl[max(0, y - 1):min(h, y + 2)].any(axis=0)
    serve = max(1, int(np.ceil(len(ys) * 0.6)))
    ok = presenza >= serve
    buco = max(6, int(w * 0.015))
    x = r.x0
    vuoti = 0
    while x > 0 and vuoti <= buco:
        x -= 1
        vuoti = 0 if ok[x] else vuoti + 1
        if ok[x]:
            r.x0 = x
    x = r.x1
    vuoti = 0
    while x < w - 1 and vuoti <= buco:
        x += 1
        vuoti = 0 if ok[x] else vuoti + 1
        if ok[x]:
            r.x1 = x


def _zone(p: Pagina) -> None:
    """Per ogni rigo, la zona d'inchiostro attorno (gambi, travi, accenti, diteggiature)."""
    b = p.inchiostro
    h, w = b.shape
    spazi = [r.spazio for r in p.righi if r.spazio > 0]
    s = float(np.median(spazi)) if spazi else h / 110
    vuoto = max(6, int(round(s * 1.6)))
    for i, r in enumerate(p.righi):
        # vicini nella stessa colonna
        sopra = [q for q in p.righi if q is not r and q.basso < r.alto and _sovrapposizione(q.x0, q.x1, r.x0, r.x1) > 0.3]
        sotto = [q for q in p.righi if q is not r and q.alto > r.basso and _sovrapposizione(q.x0, q.x1, r.x0, r.x1) > 0.3]
        lim_su = max([(q.basso + r.alto) / 2 for q in sopra], default=0)
        lim_giu = min([(q.alto + r.basso) / 2 for q in sotto], default=h - 1)
        xa, xb = r.x0, r.x1 + 1
        righe_ink = b[:, xa:xb].sum(axis=1) > max(1, (xb - xa) * 0.002)

        def estendi(y, direzione, limite):
            ultimo, bianche = y, 0
            while 0 <= y + direzione < h and (y + direzione - limite) * direzione <= 0:
                y += direzione
                if righe_ink[y]:
                    ultimo, bianche = y, 0
                else:
                    bianche += 1
                    if bianche >= vuoto:
                        break
            return ultimo

        y0 = estendi(int(r.alto), -1, lim_su)
        y1 = estendi(int(r.basso), 1, lim_giu)
        # rigo sbiadito a destra: se gli altri righi della colonna arrivano più in là e c'è inchiostro, allungo
        compagni = [q.x1 for q in p.righi if q is not r and _sovrapposizione(q.x0, q.x1, r.x0, r.x1) > 0.5]
        if compagni:
            fine_tipica = int(np.median(compagni))
            if fine_tipica - r.x1 > w * 0.03:
                fascia = b[int(r.alto):int(r.basso) + 1, r.x1:fine_tipica].any(axis=0)
                if fascia.mean() > 0.3:
                    xb = fine_tipica + 1
        # a sinistra può esserci il numero dell'esercizio o la chiave fuori dal rigo
        r.zona = (xa, y0, xb, y1)


def _etichette(p: Pagina) -> None:
    """Cerca un numero o una lettera a sinistra dell'inizio del rigo (es. «56», «(1)», «A»)."""
    b = p.inchiostro
    h, w = b.shape
    if not p.righi:
        return
    # inizio tipico dei righi per colonna
    for r in p.righi:
        stessa_col = [q for q in p.righi if _sovrapposizione(q.x0, q.x1, r.x0, r.x1) > 0.5]
        x_tipico = int(np.median([q.x0 for q in stessa_col]))
        r.rientro = r.x0 - x_tipico > w * 0.02
        sx = max(0, r.x0 - int(w * 0.12))
        y0 = int(r.alto - max(r.spazio, 8) * 2)
        y1 = int(r.basso + max(r.spazio, 8) * 1)
        y0, y1 = max(0, y0), min(h, y1)
        r.etichetta = _etichetta_sinistra(b, r, w, sx, y0, y1) or _etichetta_sopra(b, r, w)


def _etichetta_sinistra(b: np.ndarray, r: Rigo, w: int, sx: int, y0: int, y1: int):
    regione = b[y0:y1, sx:max(sx, r.x0 - 3)]
    if regione.size == 0 or not regione.any():
        return None
    colonne = np.flatnonzero(regione.sum(axis=0) > 0)
    righe = np.flatnonzero(regione.sum(axis=1) > 0)
    if len(colonne) < 3 or len(righe) < 4:
        return None
    # tengo il gruppo d'inchiostro più vicino al rigo
    salti = np.flatnonzero(np.diff(colonne) > max(10, w * 0.015))
    inizio = colonne[salti[-1] + 1] if len(salti) else colonne[0]
    fine = colonne[-1]
    if regione[:, inizio:fine + 1].sum() < 25:
        return None
    rr = np.flatnonzero(regione[:, inizio:fine + 1].sum(axis=1) > 0)
    alto = rr[-1] - rr[0] + 1
    largo = fine - inizio + 1
    # un numero o una lettera: piccolo e non una riga verticale (bordo della scansione)
    if alto > max(r.basso - r.alto, r.spazio * 4, 12) * 1.5 or largo < 4 or alto > largo * 6:
        return None
    return (sx + int(inizio), y0 + int(rr[0]), sx + int(fine) + 1, y0 + int(rr[-1]) + 1)


def _etichetta_sopra(b: np.ndarray, r: Rigo, w: int):
    """Una lettera o un numero isolato appena sopra l'inizio del rigo (es. «K» sopra la chiave)."""
    s = max(r.spazio, 6)
    y0, y1 = max(0, int(r.alto - s * 3.2)), int(r.alto - 2)
    x0, x1 = max(0, r.x0 - int(w * 0.01)), r.x0 + int(w * 0.035)
    reg = b[y0:y1, x0:x1]
    if reg.sum() < 15:
        return None
    righe = np.flatnonzero(reg.any(axis=1))
    colonne = np.flatnonzero(reg.any(axis=0))
    alto, basso = righe[0], righe[-1]
    # deve essere staccata dal rigo (non la punta di una chiave o di un gambo)
    if y1 - (y0 + basso) < 3:
        return None
    if not (s * 0.7 <= basso - alto + 1 <= s * 3):
        return None
    return (x0 + int(colonne[0]), y0 + int(alto), x0 + int(colonne[-1]) + 1, y0 + int(basso) + 1)


def analizza(img: Image.Image) -> Pagina:
    grigi = np.asarray(img.convert("L"), dtype=np.uint8)
    angolo = stima_angolo(binarizza(grigi))
    if abs(angolo) >= 0.05:
        grigi = np.asarray(Image.fromarray(grigi).rotate(angolo, resample=Image.BILINEAR, fillcolor=255))
    b = binarizza(grigi)
    h, w = b.shape
    p = Pagina(larghezza=w, altezza=h, angolo=angolo, inchiostro=b, immagine=Image.fromarray(grigi))
    bl = binarizza_linee(grigi)
    righi = _raggruppa(_linee(bl), h)
    righi = _unisci(righi, w)
    for r in righi:
        _allunga(r, bl)
    righi = _unisci(righi, w)
    # i righi a una linea corti sono quasi sempre testo sottolineato o travi
    larghi = [r.x1 - r.x0 for r in righi if r.n_linee >= 3]
    minimo = 0.3 * (max(larghi) if larghi else w)
    p.righi = [r for r in righi if r.n_linee > 1 or r.x1 - r.x0 >= minimo]
    p.righi.sort(key=lambda r: (r.alto, r.x0))
    if p.righi:
        p.margine_sx = min(r.x0 for r in p.righi)
        p.margine_dx = max(r.x1 for r in p.righi)
    _zone(p)
    _etichette(p)
    return p

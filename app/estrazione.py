"""Estrazione automatica degli esercizi da un libro in PDF.

Per ogni pagina: trova i righi (pentagrammi.py), legge il testo (ocr.py), divide i righi in esercizi
usando numeri ed etichette («56», «(3)», «K», «Exercise #2») e titoli sopra i righi, e classifica
ogni esercizio (classifica.py) per rudimento, genere e tipo. Il risultato sono *proposte* salvate in
`proposte.json` nella cartella del libro: diventano esercizi solo quando l'utente le conferma.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass, field

import pypdfium2 as pdfium

import classifica
import libreria
import ocr
import pentagrammi

log = logging.getLogger("metronomo.estrazione")

DPI_ANALISI = 150
FILE_PROPOSTE = "proposte.json"

# ---------------------------------------------------------------- testo

_RE_ETICHETTA = re.compile(
    r"^(?:(?:ex(?:ercise|\.)?|es(?:ercizio|\.)?|no\.?|n\.|#)\s*#?\s*)?[\(\[]?\s*(\d{1,3}[a-c]?|[A-Z])\s*[\)\]\.:]?$",
    re.IGNORECASE)
_RE_TITOLO_NUMERATO = re.compile(r"^(?:ex(?:ercise)?|esercizio|es\.|lesson|lezione|study|studio|etude|pattern)\s*(?:#|n\.|no\.)?\s*(\d{1,3})",
                                 re.IGNORECASE)
_CARATTERI_MUSICALI = set("RLrlBDHSKFTXxo0+().,&-–><|/\\:;'\"`^~*=_[]{}%1234567890 ")


def _pulisci(t: str) -> str:
    t = t.replace("（", "(").replace("）", ")").replace("＃", "#").replace("：", ":")
    t = re.sub(r"#\s*[lI|](?=\b|\.|\s|$)", "#1", t)
    return re.sub(r"\s+", " ", t).strip()


_RE_RUMORE = re.compile(r"(www\.|https?:|\.(com|ru|org|net|it)\b|^(track|cd|traccia|tr\.)\s*\d+|^\d{1,3}$|^page \d+)",
                       re.IGNORECASE)


def _rumore(t: str) -> bool:
    """Testo da non usare come titolo: indirizzi web, tracce del CD, numeri di pagina."""
    t = _pulisci(t)
    return bool(_RE_RUMORE.search(t.replace(" ", "")) or _RE_RUMORE.search(t) or re.match(r"^w{3}", t, re.I))


def etichetta(t: str) -> str | None:
    """«(12)» → «12», «K» → «K», «Ex. 3» → «3»; None se non è un'etichetta d'esercizio."""
    t = _pulisci(t)
    if len(t) > 14:
        return None
    m = _RE_ETICHETTA.match(t)
    if not m:
        return None
    v = m.group(1)
    # una lettera sola vale solo maiuscola (le minuscole sono diteggiature r/l)
    if v.isalpha() and (not v.isupper() or v in "RLXO"):
        return None
    return v.upper() if v.isalpha() else v


_PAROLE_MUSICALI = {"etc", "simile", "sim", "loco", "fine", "coda", "segno", "rit", "rall", "accel", "cresc", "dim",
                    "mf", "mp", "ff", "pp", "fff", "ppp", "sfz", "fp", "tr", "ord", "open", "closed", "repeat"}


def musicale(t: str) -> bool:
    """Diteggiature e simboli (R L R R, (L, >, H.H., 3, etc.) più che parole."""
    t = _pulisci(t)
    if not t:
        return True
    # note e travi lette come lettere: «nn innnnnnnn», «mmm»
    if re.fullmatch(r"[nmuvwilrIJ1|\s.:;,'`-]+", t):
        return True
    parole = re.findall(r"[A-Za-zÀ-ÿ]{3,}", t)
    for p in parole:
        q = p.lower()
        if q in _PAROLE_MUSICALI:
            continue
        # diteggiature lette come una parola (LLRLRRL, anche con qualche errore di lettura)
        if sum(c in "rl" for c in q) >= len(q) * 0.8:
            continue
        return False
    return True


# ---------------------------------------------------------------- una pagina

@dataclass
class Proposta:
    pagina: int
    zona: list  # x0, y0, x1, y1 in pixel della pagina raddrizzata
    numero: str | None = None
    titolo: str | None = None
    testo_sopra: list[str] = field(default_factory=list)
    righi: int = 1


def _stessa_altezza(a, b) -> bool:
    """Righe dello stesso corpo di testo (un paragrafo non mescola titoli grandi e testo piccolo)."""
    return max(a.altezza, b.altezza) <= min(a.altezza, b.altezza) * 1.4


def _sovrapp_x(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0)) / max(1.0, min(a1 - a0, b1 - b0))


def _leggi_etichetta(immagine, riquadro) -> str | None:
    """Rilegge da vicino un numero o una lettera trovati accanto al rigo (i numeri isolati e piccoli
    sfuggono spesso alla lettura della pagina intera)."""
    from PIL import Image
    x0, y0, x1, y1 = (int(v) for v in riquadro)
    pad = 4
    pezzo = immagine.crop((max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad)).convert("L")
    if pezzo.width < 2 or pezzo.height < 2:
        return None
    scala = max(1.0, 72 / pezzo.height)
    pezzo = pezzo.resize((max(1, round(pezzo.width * scala)), max(1, round(pezzo.height * scala))), Image.LANCZOS)
    tela = Image.new("L", (pezzo.width + 120, pezzo.height + 80), 255)
    tela.paste(pezzo, (60, 40))
    testo = " ".join(r.testo for r in ocr.leggi(tela)).strip()
    return etichetta(testo) if testo else None


def _dividi_righe(righe, inchiostro) -> list:
    """Due titoli affiancati letti come una riga sola («Flamacue Flam paradiddle»): se nell'immagine
    tra i due c'è un vuoto largo, divido la riga e assegno le parole in proporzione alla larghezza."""
    import numpy as np
    H, W = inchiostro.shape
    risultato = []
    for t in righe:
        parole = t.testo.split()
        # le filigrane («www.drumnet.ru Books, Drums…») restano intere, così si riconoscono e si scartano
        if len(parole) < 2 or t.x1 - t.x0 < W * 0.2 or _rumore(t.testo):
            risultato.append(t)
            continue
        x0, x1 = max(0, int(t.x0)), min(W, int(t.x1) + 1)
        zona = inchiostro[max(0, int(t.y0)):min(H, int(t.y1) + 1), x0:x1]
        colonne = zona.sum(axis=0) > 0
        soglia = max(t.altezza * 2.2, W * 0.035)
        pezzi, inizio, vuoto = [], None, 0
        for i, c in enumerate(colonne):
            if c:
                if inizio is None:
                    inizio = i
                elif vuoto > soglia:
                    pezzi.append([inizio, i - vuoto])
                    inizio = i
                vuoto = 0
                fine = i
            elif inizio is not None:
                vuoto += 1
        if inizio is not None:
            pezzi.append([inizio, fine + 1])
        pezzi = [q for q in pezzi if q[1] - q[0] >= t.altezza * 0.8]   # via i puntini isolati
        if len(pezzi) < 2:
            risultato.append(t)
            continue
        # scelgo dove tagliare la frase in modo che ogni pezzo abbia circa la stessa larghezza per lettera
        import itertools
        import math
        # colonne con inchiostro (non l'estensione): i buchi e le note vicine pesano meno
        larghezze = [max(1, int(colonne[a:b].sum())) for a, b in pezzi]
        k = len(pezzi)
        if k > len(parole) or k > 6:
            risultato.append(t)
            continue
        migliore, errore = None, None
        for tagli in itertools.combinations(range(1, len(parole)), k - 1):
            confini = (0, *tagli, len(parole))
            gruppi_c = [parole[confini[i]:confini[i + 1]] for i in range(k)]
            rapporti = [math.log(l / max(1, len(" ".join(g)))) for l, g in zip(larghezze, gruppi_c)]
            e = max(rapporti) - min(rapporti)
            if errore is None or e < errore:
                migliore, errore = gruppi_c, e
        if migliore is None or errore > math.log(2.2):
            risultato.append(t)
            continue
        gruppi = migliore
        for (a, b), g in zip(pezzi, gruppi):
            risultato.append(ocr.Riga(" ".join(g), x0 + a, t.y0, x0 + b, t.y1, t.fiducia))
    return risultato


def _senza_rigo(p, righe, n_pagina: int) -> list:
    """Pagine senza righi: propone come esercizi (da controllare) le fasce di note che non sono testo.
    Serve per i ritmi scritti senza pentagramma, come negli esempi di piatto ride."""
    import numpy as np
    b = p.inchiostro
    H, W = b.shape
    # via i bordi scuri delle scansioni: colonne quasi tutte nere e i margini estremi
    colonne_bordo = b.mean(axis=0) > 0.45
    utile = b.copy()
    utile[:, colonne_bordo] = False
    utile[:, : int(W * 0.03)] = False
    utile[:, int(W * 0.97):] = False
    utile[: int(H * 0.02)] = False
    utile[int(H * 0.98):] = False
    # il testo (non musicale) non conta: lo tolgo prima di cercare le fasce
    for t in righe:
        if not musicale(t.testo) and t.fiducia >= 0.45:
            utile[max(0, int(t.y0) - 2): int(t.y1) + 3, max(0, int(t.x0) - 2): int(t.x1) + 3] = False
    profilo = utile.sum(axis=1)
    piene = profilo >= 3
    unione = max(6, int(H * 0.012))
    fasce, y = [], 0
    while y < H:
        if not piene[y]:
            y += 1
            continue
        y0 = y
        vuoti = 0
        while y < H and vuoti <= unione:
            vuoti = 0 if piene[y] else vuoti + 1
            y += 1
        fasce.append((y0, y - vuoti))
    proposte = []
    for y0, y1 in fasce:
        if y1 - y0 < H * 0.018:
            continue
        fascia = utile[y0:y1]
        cols = np.flatnonzero(fascia.sum(axis=0) > 0)
        if len(cols) == 0 or cols[-1] - cols[0] < W * 0.15:
            continue
        # una fascia di note ha inchiostro sparso su tutta la larghezza, non un blocco pieno (foto, disegni)
        if fascia[:, cols[0]:cols[-1] + 1].mean() > 0.35:
            continue
        # le foto a retino hanno puntini su quasi ogni riga; le note solo gambi sparsi (e qualche trave)
        copertura = np.median(fascia[:, cols[0]:cols[-1] + 1].mean(axis=1))
        if copertura > 0.12 or y1 - y0 > H * 0.16:
            continue
        # e ha i gambi delle note: tratti verticali più alti delle lettere
        corsa = np.zeros(W, dtype=np.int32)
        massimo = np.zeros(W, dtype=np.int32)
        for riga in fascia:
            corsa = (corsa + 1) * riga
            np.maximum(massimo, corsa, out=massimo)
        if np.count_nonzero(massimo >= max(14, H * 0.016)) < 3:
            continue
        pr = Proposta(pagina=n_pagina, zona=[int(cols[0]), y0, int(cols[-1]) + 1, y1])
        m = max(4, int(W * 0.008))
        pr.riquadro = p.normalizza(max(0, pr.zona[0] - m), max(0, y0 - m), min(W, pr.zona[2] + m), min(H, y1 + m))
        proposte.append(pr)
    return proposte


def analizza_pagina(img, n_pagina: int, leggi_testo: bool = True):
    """Restituisce (pagina analizzata, righe di testo, proposte) per una pagina."""
    p = pentagrammi.analizza(img)
    righe = ocr.leggi(p.immagine) if leggi_testo else []
    for r in righe:
        r.testo = _pulisci(r.testo)
    W, H = p.larghezza, p.altezza
    righe = _dividi_righe(righe, p.inchiostro)
    # pezzi della stessa riga di una filigrana («www.drumnet.ru Books,» + «Drums play…»): via anche loro
    filigrane = [r for r in righe if _rumore(r.testo) and r.x1 - r.x0 > W * 0.15]
    righe = [r for r in righe if r in filigrane or not any(
        min(r.y1, f.y1) - max(r.y0, f.y0) > 0.5 * min(r.altezza, f.altezza) for f in filigrane)]
    if not p.righi:
        # ritmi scritti senza rigo (solo note e travi): le fasce d'inchiostro che non sono testo
        return p, righe, _senza_rigo(p, righe, n_pagina) if leggi_testo else []

    # 1. via i "righi" che in realtà sono testo (sottolineature, grassetti)
    tenuti = []
    for rg in p.righi:
        if rg.n_linee <= 2:
            sopra_testo = any(
                not musicale(t.testo) and t.fiducia >= 0.45 and len(t.testo) >= 6 and t.y0 - 4 <= rg.alto <= t.y1 + 4
                and _sovrapp_x(t.x0, t.x1, rg.x0, rg.x1) > 0.5
                for t in righe)
            if sopra_testo:
                continue
        tenuti.append(rg)
    p.righi = tenuti
    if not p.righi:
        return p, righe, _senza_rigo(p, righe, n_pagina) if leggi_testo else []

    altezze_rigo = [max(rg.basso - rg.alto, rg.spazio * 4, 12) for rg in p.righi]
    alt_rigo = sorted(altezze_rigo)[len(altezze_rigo) // 2]

    def in_zona(t, rg, margine=0.0):
        x0, y0, x1, y1 = rg.zona
        return x0 - margine <= t.cx <= x1 + margine and y0 - margine <= t.cy <= y1 + margine

    # 2. etichette: numeri/lettere vicino all'inizio di un rigo o dentro il rigo (esercizi affiancati)
    etichette_rigo: dict[int, list] = {i: [] for i in range(len(p.righi))}
    usate = set()

    def etichetta_geometrica(rg):
        if not rg.etichetta:
            return False
        ex0, ey0, ex1, ey1 = rg.etichetta
        return (ex1 - ex0) < W * 0.06 and (ey1 - ey0) < alt_rigo * 1.5 and (rg.x0 - ex1 >= 3 or ey1 <= rg.alto - 2)

    # il numero accanto al rigo, riletto da vicino: più affidabile della lettura della pagina intera
    riletture = {i: _leggi_etichetta(p.immagine, rg.etichetta) for i, rg in enumerate(p.righi)
                 if leggi_testo and etichetta_geometrica(rg)}
    for k, t in enumerate(righe):
        v = etichetta(t.testo)
        if not v:
            continue
        marcata = bool(re.search(r"[\(\)#]|^(ex|es|no|n\.)", t.testo, re.IGNORECASE))
        for i, rg in enumerate(p.righi):
            x0, y0, x1, y1 = rg.zona
            margine = max(rg.spazio, 4)
            a_sinistra = t.x1 <= rg.x0 + W * 0.01
            sopra = t.y1 <= rg.alto + margine
            vert = (rg.alto - alt_rigo * 1.6) <= t.cy <= rg.basso + margine
            if not vert or not (a_sinistra or sopra):
                continue  # dentro il rigo: indicazione di tempo, terzina, ecc.
            if marcata:
                ok = rg.x0 - W * 0.12 <= t.cx <= x1
            else:
                # numeri e lettere "nudi" solo all'inizio del rigo (le terzine «3» stanno sopra le note)
                ok = rg.x0 - W * 0.12 <= t.cx and t.x0 <= rg.x0 + W * 0.04
            if ok:
                if riletture.get(i) and _sovrapp_x(t.x0, t.x1, rg.etichetta[0], rg.etichetta[2]) > 0.3 \
                        and t.y0 < rg.etichetta[3] and t.y1 > rg.etichetta[1]:
                    v = riletture.pop(i)
                etichette_rigo[i].append((t.x0, v, t))
                usate.add(k)
                break
    # numero non letto: quello trovato a sinistra del rigo, o il rigo che rientra rispetto agli altri
    for i, rg in enumerate(p.righi):
        # conta solo un'etichetta all'inizio del rigo (quelle a metà sono di un esercizio affiancato)
        if any(e[0] <= rg.x0 + (rg.x1 - rg.x0) * 0.12 for e in etichette_rigo[i]):
            continue
        if etichetta_geometrica(rg):
            etichette_rigo[i].append((rg.etichetta[0], riletture.get(i) or "?", None))
            continue
        if rg.rientro:
            etichette_rigo[i].append((rg.x0, "?", None))

    # 3. testo fuori dai righi (titoli, intestazioni, paragrafi)
    liberi = []
    for k, t in enumerate(righe):
        if k in usate or musicale(t.testo) or t.fiducia < 0.45:
            continue  # indicazioni musicali, o note lette come lettere (lettura poco sicura)
        # dentro le linee di un rigo (o subito attorno) è un'indicazione musicale; sopra o sotto
        # può essere il titolo dell'esercizio, anche se cade nella zona del rigo vicino
        dentro = [rg for rg in p.righi if rg.zona[0] <= t.cx <= rg.zona[2]
                  and rg.alto - max(rg.spazio, 4) * 0.8 < t.cy < rg.basso + max(rg.spazio, 4) * 0.8]
        if dentro:
            continue
        liberi.append(t)
    # righe di un paragrafo (testo corrente): segnano un confine ma non danno titoli né rudimenti
    for t in liberi:
        vicine = [u for u in liberi if u is not t and abs(u.cy - t.cy) <= max(t.altezza, u.altezza) * 1.9
                  and _sovrapp_x(u.x0, u.x1, t.x0, t.x1) > 0.5 and _stessa_altezza(u, t)]
        t.paragrafo = len(vicine) >= 2 or (len(vicine) == 1 and len(t.testo) >= 45)
    # l'ultima riga di un paragrafo è corta e ha una sola vicina: la riconosco perché continua
    # la frase della riga sopra (che non finisce con un punto) o perché comincia in minuscolo
    cambiato = True
    while cambiato:
        cambiato = False
        for t in liberi:
            if t.paragrafo:
                continue
            for u in liberi:
                if not u.paragrafo or u.y0 >= t.y0 or not _stessa_altezza(u, t):
                    continue
                stacco = t.y0 - u.y1
                if stacco > max(t.altezza, u.altezza) * 0.9 or abs(u.x0 - t.x0) > max(u.altezza * 1.5, W * 0.012):
                    continue
                if not re.search(r"[.!?:;]\W*$", u.testo) or (t.testo[:1].islower() and len(t.testo) >= 12):
                    t.paragrafo = cambiato = True
                    break

    def rigo_sopra(rg):
        cand = [q for q in p.righi if q is not rg and q.basso < rg.alto and _sovrapp_x(q.x0, q.x1, rg.x0, rg.x1) > 0.3]
        return max(cand, key=lambda q: q.basso, default=None)

    def distanza_sotto(t, rg):
        # dal testo all'inizio della notazione del rigo (nei righi a una linea le note stanno sopra la linea)
        return max(0.0, min(rg.alto, rg.zona[1]) - t.y1)

    def del_rigo_sotto(t, rg):
        """La riga di testo sta sopra `rg` ed è più vicina a lui che al rigo precedente (non è un'annotazione di quello)."""
        if t.y1 > rg.alto + 2:
            return False
        if distanza_sotto(t, rg) > max(alt_rigo * 1.5, H * 0.04):
            return False
        sopra = rigo_sopra(rg)
        return sopra is None or (t.y0 - sopra.basso) > distanza_sotto(t, rg)

    # titoli a metà rigo: due esercizi affiancati sulla stessa riga, ognuno col suo nome sopra
    for i, rg in enumerate(p.righi):
        for t in liberi:
            if t.paragrafo or _rumore(t.testo) or len(t.testo) > 60:
                continue
            # un titolo centrato nella pagina è un'intestazione, a meno che accanto ci sia il titolo
            # dell'esercizio di sinistra sulla stessa linea
            affiancato = any(u is not t and not u.paragrafo and u.x1 < t.x0
                             and min(t.y1, u.y1) - max(t.y0, u.y0) > 0.3 * min(t.altezza, u.altezza)
                             for u in liberi)
            centrato = t.x1 - t.x0 >= W * 0.12 and abs(t.cx - W / 2) < W * 0.08 and not affiancato
            fine_rigo = max(rg.x1, rg.zona[2])
            if t.x0 > rg.x0 + (rg.x1 - rg.x0) * 0.2 and t.x0 < fine_rigo - W * 0.1 and del_rigo_sotto(t, rg) \
                    and not centrato:
                if not any(abs(e[0] - t.x0) < W * 0.05 for e in etichette_rigo[i]):
                    etichette_rigo[i].append((t.x0, None, None))

    # 4. divido i righi in pezzi (esercizi affiancati sulla stessa riga) e li metto in ordine di lettura
    pezzi = []  # (rigo, x0, x1, etichetta|None, oggetto testo etichetta|None)
    for i, rg in enumerate(p.righi):
        x0, y0, x1, y1 = rg.zona
        tagli = sorted(etichette_rigo[i], key=lambda e: e[0])
        interni = [e for e in tagli if e[0] > rg.x0 + (rg.x1 - rg.x0) * 0.12]
        iniziale = next((e for e in tagli if e not in interni), None)
        inizi = [x0] + [max(x0, int(e[0]) - int(W * 0.01)) for e in interni]
        fini = inizi[1:] + [x1]
        nomi = [iniziale] + interni
        for a, b, e in zip(inizi, fini, nomi):
            if b - a > W * 0.08:
                pezzi.append((rg, a, b, e[1] if e else None, e[2] if e else None))

    proposte: list[Proposta] = []
    zone_alte = sorted(rg.zona[3] - rg.zona[1] for rg in p.righi)
    alt_zona = zone_alte[len(zone_alte) // 2]
    piazzati = []  # (rigo, a, b, proposta)
    # ordine di lettura: per file di righi (righi affiancati che si sovrappongono in altezza), poi da sinistra
    file_righi = []
    for q in sorted(pezzi, key=lambda q: q[0].alto):
        rg = q[0]
        tolleranza = max(rg.basso - rg.alto, alt_rigo * 1.5, 8)
        if file_righi and abs(rg.alto - file_righi[-1][0]) <= tolleranza:
            file_righi[-1][1].append(q)
        else:
            file_righi.append((rg.alto, [q]))
    ordinati = [q for _, fila in file_righi for q in sorted(fila, key=lambda q: q[1])]
    for rg, a, b, num, tnum in ordinati:
        _, y0, _, y1 = rg.zona
        # il pezzo già piazzato subito sopra, nella stessa fascia orizzontale
        sopra_pezzi = [q for q in piazzati if _sovrapp_x(q[1], q[2], a, b) > 0.3 and q[0].basso < rg.alto]
        precedente = max(sopra_pezzi, key=lambda q: q[0].basso, default=None)
        sopra_da = precedente[0].basso + max(precedente[0].spazio, 4) * 0.8 if precedente else 0
        tra = [t for t in liberi if sopra_da <= t.cy <= rg.alto
               and (_sovrapp_x(t.x0, t.x1, a, b) > 0.3 or a - W * 0.05 <= t.x0 <= b)]
        tra.sort(key=lambda t: t.y0)

        def allineata(t):
            # i titoli partono dall'inizio del rigo o sono centrati sul rigo; le annotazioni stanno in mezzo
            larga = t.x1 - t.x0 >= W * 0.12
            return a - W * 0.05 <= t.x0 <= a + (b - a) * 0.22 or (larga and abs(t.cx - (a + b) / 2) < W * 0.08)

        def centrata_pagina(t):
            return t.x1 - t.x0 >= W * 0.12 and abs(t.cx - W / 2) < W * 0.08

        candidati = [t for t in tra if allineata(t) and not t.paragrafo and not _rumore(t.testo) and len(t.testo) <= 90
                     and (precedente is None or (t.y0 - precedente[0].basso) > distanza_sotto(t, rg))]
        vicini = [t for t in candidati if del_rigo_sotto(t, rg)]
        titolo = None
        if vicini:
            # il titolo è la riga (o i pezzi di riga) subito sopra il rigo
            ultima = vicini[-1]
            gruppo = [t for t in vicini if abs(t.y0 - ultima.y0) < ultima.altezza * 0.6]
            titolo = " ".join(t.testo for t in sorted(gruppo, key=lambda t: t.x0))
        # «V Shuffle-like»: la lettera dell'esercizio letta insieme al titolo
        lettera = re.match(r"^([A-Za-z]|\d{1,3})[\.\):]?\s+(\S.{2,})$", titolo or "")
        if num == "?" and lettera:
            num, titolo = lettera.group(1).upper(), lettera.group(2).strip(" \"'“”")
        numerato = _RE_TITOLO_NUMERATO.match(titolo or "")
        if not num and numerato:
            num = numerato.group(1)
        confine = bool(candidati) or any(t.paragrafo or centrata_pagina(t) for t in tra)
        corrente = precedente[3] if precedente else None
        nuovo = (corrente is None or num is not None or confine
                 or y0 - precedente[0].zona[3] > alt_zona * 1.5
                 or abs(a - corrente.zona[0]) > W * 0.15)
        if nuovo:
            zona = [a, y0, b, y1]
            if tnum is not None:
                zona = [min(a, int(tnum.x0)), min(y0, int(tnum.y0)), b, y1]
            if vicini:
                zona[1] = min(zona[1], int(min(t.y0 for t in vicini)))
            corrente = Proposta(pagina=n_pagina, zona=zona, numero=num, titolo=titolo,
                                testo_sopra=[t.testo for t in tra if not t.paragrafo and not _rumore(t.testo)
                                             and (allineata(t) or centrata_pagina(t))])
            proposte.append(corrente)
        else:
            z = corrente.zona
            corrente.zona = [min(z[0], a), min(z[1], y0), max(z[2], b), max(z[3], y1)]
            corrente.righi += 1
        piazzati.append((rg, a, b, corrente))

    # il riquadro non scende sul titolo dell'esercizio sotto
    titoli_sotto = [t for t in liberi if not t.paragrafo and not _rumore(t.testo)
                    and any(del_rigo_sotto(t, rg) for rg in p.righi)]
    for pr in proposte:
        x0, y0, x1, y1 = pr.zona
        for t in titoli_sotto:
            if y0 + (y1 - y0) * 0.4 < t.y0 < y1 and _sovrapp_x(t.x0, t.x1, x0, x1) > 0.5:
                y1 = int(t.y0) - 2
        pr.zona = [x0, y0, x1, y1]

    for pr in proposte:
        x0, y0, x1, y1 = pr.zona
        m = max(4, int(W * 0.006))
        pr.riquadro = p.normalizza(max(0, x0 - m), max(0, y0 - m), min(W, x1 + m), min(H, y1 + m))
    return p, righe, proposte


def _intestazioni(righe, p) -> list[str]:
    """Le righe di testo che sembrano intestazioni di sezione (grandi o in maiuscolo, fuori dai righi)."""
    testi = [r for r in righe if not musicale(r.testo) and len(r.testo) >= 4 and not etichetta(r.testo)]
    if not testi:
        return []
    altezze = sorted(r.altezza for r in testi)
    tipica = altezze[len(altezze) // 2]
    fuori = [r for r in testi if not any(
        rg.zona[0] <= r.cx <= rg.zona[2] and rg.zona[1] <= r.cy <= rg.zona[3] for rg in p.righi)]
    risultato = []
    for r in sorted(fuori, key=lambda r: r.y0):
        lettere = re.sub(r"[^A-Za-z]", "", r.testo)
        maiuscolo = len(lettere) >= 4 and lettere.isupper()
        if (r.altezza >= tipica * 1.25 or maiuscolo) and len(r.testo) <= 70:
            risultato.append(r.testo)
    return risultato


# ---------------------------------------------------------------- un libro intero

def _rendi(pdf, indice: int):
    pagina = pdf[indice]
    return pagina.render(scale=DPI_ANALISI / 72, grayscale=True).to_pil()


def _iou(a, b) -> float:
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    ix = max(0.0, min(ax0 + aw, bx0 + bw) - max(ax0, bx0))
    iy = max(0.0, min(ay0 + ah, by0 + bh) - max(ay0, by0))
    inter = ix * iy
    unione = aw * ah + bw * bh - inter
    return inter / unione if unione > 0 else 0.0


_PAROLE_GENERICHE = {"variation", "variations", "variazione", "variazioni", "var", "exercise", "exercises", "ex",
                     "esercizio", "esercizi", "es", "pattern", "patterns", "study", "studio", "etude", "example",
                     "esempio", "part", "parte", "no", "n", "num", "number", "numero", "page", "pag", "a", "b", "c"}


def titolo_generico(t: str) -> bool:
    """«Variation 2», «Ex. 5», «#3»: un titolo che non dice di che rudimento o genere si tratta."""
    parole = re.findall(r"[a-zà-ÿ]+", t.lower())
    return all(p in _PAROLE_GENERICHE for p in parole)


def _titolo_finale(pr: Proposta, sezione: str | None, indice: int) -> str:
    if pr.titolo and not musicale(pr.titolo):
        t = pr.titolo.rstrip(":")
        if pr.numero and pr.numero != "?" and pr.numero not in t:
            t = f"{t} · {pr.numero}"
        return t[:120]
    if pr.numero and pr.numero != "?":
        return f"{sezione} · {pr.numero}"[:120] if sezione else f"Esercizio {pr.numero}"
    return f"Pag. {pr.pagina} · es. {indice}"


class Lavoro:
    """Un'estrazione in corso su un libro (in un thread a parte)."""

    def __init__(self, id_libro: str, pagine: list[int]):
        self.id_libro = id_libro
        self.pagine = pagine
        self.fatte = 0
        self.trovati = 0
        self.stato = "in_corso"
        self.errore = None
        self.fermare = False
        self.inizio = time.time()
        self.thread = threading.Thread(target=self._esegui, daemon=True, name=f"estrazione-{id_libro}")

    def info(self) -> dict:
        return {"stato": self.stato, "fatte": self.fatte, "totale": len(self.pagine), "trovati": self.trovati,
                "errore": self.errore, "secondi": round(time.time() - self.inizio), "ocr": ocr.nome_motore()}

    def _esegui(self):
        try:
            l = libreria.libro(self.id_libro)
            percorso = libreria.percorso_pdf(l)
            pdf = pdfium.PdfDocument(str(percorso))
            precedenti = leggi_proposte(self.id_libro)
            rifatte = set(self.pagine)
            tenute = [x for x in precedenti.get("proposte", []) if x["pagina"] not in rifatte]
            nuove = []
            sezione = None
            contesto: list[str] = []   # sottotitoli e righe brevi dall'ultima intestazione
            contatore = {}
            for n in self.pagine:
                if self.fermare:
                    break
                try:
                    img = _rendi(pdf, n - 1)
                    pag, righe, proposte = analizza_pagina(img, n)
                except Exception:
                    log.exception("Pagina %s non analizzata", n)
                    self.fatte += 1
                    continue
                intest = [t for t in _intestazioni(righe, pag) if not _rumore(t)]
                for pr in proposte:
                    # l'intestazione di sezione più recente sopra l'esercizio, anche dalle pagine prima
                    sopra = [t for t in pr.testo_sopra if t in intest]
                    if sopra:
                        sezione = sopra[-1]
                        contesto = pr.testo_sopra[pr.testo_sopra.index(sezione) + 1:]
                    else:
                        contesto = (contesto + pr.testo_sopra)[-6:]
                    contatore[n] = contatore.get(n, 0) + 1
                    vicini = [pr.titolo or "", *reversed(pr.testo_sopra), sezione or ""]
                    if not pr.titolo or titolo_generico(pr.titolo):
                        # «Variation 2», «Exercise 5» o nessun titolo: vale quel che c'è scritto prima
                        vicini += list(reversed(contesto))
                    testi = [pr.titolo or "", *pr.testo_sopra, sezione or "", *contesto]
                    nuove.append({
                        "id": libreria.nuovo_id(),
                        "pagina": n,
                        "ordine": contatore[n],
                        "riquadro": pr.riquadro,
                        "titolo": _titolo_finale(pr, sezione, contatore[n]),
                        "numero": pr.numero if pr.numero != "?" else None,
                        "sezione": sezione,
                        "righi": pr.righi,
                        "rudimento": classifica.rudimento(*vicini),
                        "genere": classifica.genere(*vicini, l["titolo"]),
                        "etichette": classifica.etichette(*testi),
                        "testo": " · ".join(t for t in [*pr.testo_sopra] if t)[:300],
                        "certa": bool(pr.titolo or (pr.numero and pr.numero != "?")),
                        "rapporto": round(img.height / img.width, 4),
                    })
                    self.trovati += 1
                # pagine con intestazioni ma senza esercizi aggiornano comunque la sezione
                if intest and not proposte:
                    sezione, contesto = intest[-1], []
                self.fatte += 1
            pdf.close()
            esistenti = [(e["pagina"], e["riquadro"]) for e in l["esercizi"]]
            for x in nuove:
                x["gia_presente"] = any(pg == x["pagina"] and _iou(rq, x["riquadro"]) > 0.4 for pg, rq in esistenti)
            tutte = sorted(tenute + nuove, key=lambda x: (x["pagina"], x.get("ordine", 0), x["riquadro"][1], x["riquadro"][0]))
            pagine_fatte = sorted(set(precedenti.get("pagine_analizzate", [])) | set(self.pagine[:self.fatte]))
            salva_proposte(self.id_libro, {"proposte": tutte, "pagine_analizzate": pagine_fatte,
                                           "ocr": ocr.nome_motore(), "aggiornato": libreria.adesso()})
            self.stato = "fermato" if self.fermare else "finito"
        except Exception as e:
            log.exception("Estrazione non riuscita")
            self.stato = "errore"
            self.errore = str(e)


_lavori: dict[str, Lavoro] = {}
_blocco = threading.Lock()


def avvia(id_libro: str, pagine: list[int] | None = None) -> dict:
    l = libreria.libro(id_libro)
    totale = l.get("pagine") or 0
    if not pagine:
        pagine = list(range(1, totale + 1))
    pagine = sorted({n for n in pagine if 1 <= n <= max(totale, 1)})
    if not pagine:
        raise libreria.Errore("Nessuna pagina da analizzare.")
    with _blocco:
        attuale = _lavori.get(id_libro)
        if attuale and attuale.stato == "in_corso":
            return attuale.info()
        lavoro = Lavoro(id_libro, pagine)
        _lavori[id_libro] = lavoro
        lavoro.thread.start()
        return lavoro.info()


def ferma(id_libro: str) -> None:
    lavoro = _lavori.get(id_libro)
    if lavoro:
        lavoro.fermare = True


def stato(id_libro: str) -> dict | None:
    lavoro = _lavori.get(id_libro)
    return lavoro.info() if lavoro else None


def leggi_proposte(id_libro: str) -> dict:
    l = libreria.libro(id_libro)
    f = l["_cartella"] / FILE_PROPOSTE
    if not f.exists():
        return {"proposte": [], "pagine_analizzate": []}
    import json
    try:
        return json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return {"proposte": [], "pagine_analizzate": []}


def salva_proposte(id_libro: str, dati: dict) -> None:
    l = libreria.libro(id_libro)
    libreria.scrivi_json(l["_cartella"] / FILE_PROPOSTE, dati)


def scarta(id_libro: str, ids: list[str]) -> int:
    with _blocco:
        dati = leggi_proposte(id_libro)
        prima = len(dati["proposte"])
        dati["proposte"] = [x for x in dati["proposte"] if x["id"] not in set(ids)]
        salva_proposte(id_libro, dati)
        return prima - len(dati["proposte"])


def unisci(id_libro: str, ids: list[str]) -> dict:
    """Unisce più proposte della stessa pagina in una sola (quando un esercizio è stato diviso troppo)."""
    with _blocco:
        dati = leggi_proposte(id_libro)
        scelte = [x for x in dati["proposte"] if x["id"] in set(ids)]
        if len(scelte) < 2 or len({x["pagina"] for x in scelte}) != 1:
            raise libreria.Errore("Si uniscono due o più proposte della stessa pagina.")
        scelte.sort(key=lambda x: (x["riquadro"][1], x["riquadro"][0]))
        x0 = min(x["riquadro"][0] for x in scelte)
        y0 = min(x["riquadro"][1] for x in scelte)
        x1 = max(x["riquadro"][0] + x["riquadro"][2] for x in scelte)
        y1 = max(x["riquadro"][1] + x["riquadro"][3] for x in scelte)
        prima = scelte[0]
        prima["riquadro"] = [round(x0, 5), round(y0, 5), round(x1 - x0, 5), round(y1 - y0, 5)]
        prima["righi"] = sum(x.get("righi", 1) for x in scelte)
        via = {x["id"] for x in scelte[1:]}
        dati["proposte"] = [x for x in dati["proposte"] if x["id"] not in via]
        salva_proposte(id_libro, dati)
        return prima


def accetta(id_libro: str, voci: list[dict]) -> list[dict]:
    """Trasforma le proposte scelte in esercizi (con le correzioni dell'utente) e ritaglia le immagini."""
    dati = leggi_proposte(id_libro)
    per_id = {x["id"]: x for x in dati["proposte"]}
    creati = []
    fatti = set()
    for v in voci:
        x = per_id.get(v.get("id"))
        if not x:
            continue
        valori = {
            "pagina": x["pagina"], "riquadro": v.get("riquadro") or x["riquadro"],
            "titolo": v.get("titolo", x["titolo"]), "rudimento": v.get("rudimento", x.get("rudimento")),
            "genere": v.get("genere", x.get("genere")), "etichette": v.get("etichette", x.get("etichette", [])),
            "categoria": v.get("categoria") or None, "note": "",
        }
        e = libreria.aggiungi_esercizio(id_libro, valori)
        try:
            libreria.ritaglia_esercizio(id_libro, e["id"])
        except Exception:
            log.exception("Ritaglio non riuscito per %s", e["id"])
        creati.append(e)
        fatti.add(x["id"])
    with _blocco:
        dati = leggi_proposte(id_libro)
        dati["proposte"] = [x for x in dati["proposte"] if x["id"] not in fatti]
        salva_proposte(id_libro, dati)
    return creati

"""La libreria dei PDF di esercizi e gli esercizi segnati sulle pagine.

Struttura su disco (le cartelle sono la fonte di verità, non c'è un database):

    Libreria/
      Pad/
        Gary Chaffee - Sticking Patterns/
          Gary Chaffee - Sticking Patterns.pdf
          libro.json          ← id, titolo, pagine, esercizi segnati
          copertina.jpg       ← creata dall'app la prima volta che mostra il libro
          esercizi/<id>.png   ← il ritaglio di ogni esercizio
      Set/ …
      Rudimenti/ …
      _Rimossi/               ← i libri tolti dalla libreria (mai cancellati)

Un PDF lasciato direttamente in `Pad/`, `Set/` o `Rudimenti/` viene messo nella sua cartella
alla prima lettura. Un libro si sposta di categoria spostando la sua cartella; l'id resta lo stesso.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path

import impostazioni
import classifica
import rudimenti

CATEGORIE = ["Pad", "Set", "Rudimenti"]
RIMOSSI = "_Rimossi"
FILE_LIBRO = "libro.json"

_blocco = threading.RLock()


class Errore(ValueError):
    """Errore da mostrare all'utente così com'è."""


# ---------------------------------------------------------------- utilità

def adesso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def nuovo_id() -> str:
    return uuid.uuid4().hex[:12]


def nome_sicuro(testo: str) -> str:
    """Un nome di file o cartella valido sul Mac, senza barre né punti iniziali."""
    testo = re.sub(r"[/\\:*?\"<>|\x00-\x1f]", " ", testo or "")
    testo = re.sub(r"\s+", " ", testo).strip().lstrip(".")
    return testo[:120] or "Senza titolo"


def scrivi_json(percorso: Path, dati) -> None:
    tmp = percorso.with_name(percorso.name + ".tmp")
    tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, percorso)


def radice() -> Path:
    r = impostazioni.cartella_libreria()
    for c in CATEGORIE:
        (r / c).mkdir(parents=True, exist_ok=True)
    return r


def conta_pagine(pdf: Path) -> int | None:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(pdf)).pages)
    except Exception:
        return None


def cartella_libera(base: Path, nome: str) -> Path:
    candidato, n = base / nome, 2
    while candidato.exists():
        candidato, n = base / f"{nome} ({n})", n + 1
    return candidato


# ---------------------------------------------------------------- lettura della libreria

def _pdf_in(cartella: Path) -> Path | None:
    pdf = sorted(p for p in cartella.iterdir() if p.suffix.lower() == ".pdf" and not p.name.startswith("."))
    return pdf[0] if pdf else None


def _sistema_sciolti(cartella_cat: Path) -> None:
    """Mette nella sua cartella ogni PDF lasciato sciolto in una categoria."""
    for pdf in list(cartella_cat.glob("*")):
        if pdf.is_file() and pdf.suffix.lower() == ".pdf" and not pdf.name.startswith("."):
            dest = cartella_libera(cartella_cat, nome_sicuro(pdf.stem))
            dest.mkdir()
            shutil.move(str(pdf), dest / pdf.name)


def _leggi_libro(cartella: Path, categoria: str) -> dict | None:
    pdf = _pdf_in(cartella)
    if not pdf:
        return None
    file_json = cartella / FILE_LIBRO
    try:
        dati = json.loads(file_json.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        dati = {}
    cambiato = False
    if not dati.get("id"):
        dati["id"], cambiato = nuovo_id(), True
    if not dati.get("titolo"):
        dati["titolo"], cambiato = cartella.name, True
    if dati.get("pdf") != pdf.name:
        dati["pdf"], cambiato = pdf.name, True
    if not dati.get("pagine"):
        n = conta_pagine(pdf)
        if n:
            dati["pagine"], cambiato = n, True
    dati.setdefault("aggiunto", adesso())
    dati.setdefault("esercizi", [])
    if cambiato or not file_json.exists():
        scrivi_json(file_json, dati)
    dati["categoria"] = categoria
    dati["_cartella"] = cartella
    return dati


def libri() -> list[dict]:
    """Tutti i libri della libreria, ordinati per categoria e titolo."""
    with _blocco:
        r = radice()
        risultato = []
        for cat in CATEGORIE:
            _sistema_sciolti(r / cat)
            for cartella in sorted((r / cat).iterdir()):
                if cartella.is_dir() and not cartella.name.startswith("."):
                    libro = _leggi_libro(cartella, cat)
                    if libro:
                        risultato.append(libro)
        risultato.sort(key=lambda l: (CATEGORIE.index(l["categoria"]), l["titolo"].lower()))
        return risultato


def libro(id_libro: str) -> dict:
    for l in libri():
        if l["id"] == id_libro:
            return l
    raise KeyError(id_libro)


def pubblico(l: dict) -> dict:
    """Il libro come lo vede l'interfaccia (senza percorsi del Mac)."""
    return {
        "id": l["id"], "titolo": l["titolo"], "categoria": l["categoria"], "pagine": l.get("pagine"),
        "aggiunto": l.get("aggiunto"), "n_esercizi": len(l.get("esercizi", [])),
        "copertina": (l["_cartella"] / "copertina.jpg").exists(),
        "fonte": l.get("fonte"),
        "esercizi": [esercizio_pubblico(l, e) for e in l.get("esercizi", [])],
    }


def esercizio_pubblico(l: dict, e: dict) -> dict:
    return {
        **{k: v for k, v in e.items() if not k.startswith("_")},
        "libro": l["id"], "libro_titolo": l["titolo"],
        "categoria_effettiva": e.get("categoria") or l["categoria"],
        "immagine": (l["_cartella"] / "esercizi" / f"{e['id']}.png").exists(),
    }


def _salva_libro(l: dict) -> None:
    dati = {k: v for k, v in l.items() if not k.startswith("_") and k != "categoria"}
    scrivi_json(l["_cartella"] / FILE_LIBRO, dati)


def percorso_pdf(l: dict) -> Path:
    return l["_cartella"] / l["pdf"]


# ---------------------------------------------------------------- libri: aggiungere, cambiare, togliere

def aggiungi_pdf(sorgente, nome_file: str, categoria: str) -> dict:
    """Copia un PDF nella libreria. `sorgente` è un file aperto in lettura binaria."""
    if categoria not in CATEGORIE:
        raise Errore(f"Categoria sconosciuta: {categoria}")
    if not nome_file.lower().endswith(".pdf"):
        raise Errore("Si possono aggiungere solo file PDF.")
    with _blocco:
        base = radice() / categoria
        nome = nome_sicuro(Path(nome_file).stem)
        cartella = cartella_libera(base, nome)
        cartella.mkdir()
        dest = cartella / f"{nome}.pdf"
        with open(dest, "wb") as out:
            shutil.copyfileobj(sorgente, out)
        intestazione = dest.read_bytes()[:1024]
        if b"%PDF" not in intestazione:
            shutil.rmtree(cartella)
            raise Errore(f"«{nome_file}» non sembra un PDF valido.")
        return _leggi_libro(cartella, categoria)


def segna_fonte(id_libro: str, fonte: dict, titolo: str | None = None) -> dict:
    """Ricorda da dove viene un PDF scaricato dal web (e gli dà un titolo leggibile)."""
    with _blocco:
        l = libro(id_libro)
        l["fonte"] = {k: v for k, v in fonte.items() if v is not None}
        if titolo and titolo.strip():
            l["titolo"] = titolo.strip()[:160]
        _salva_libro(l)
        return l


def aggiorna_libro(id_libro: str, titolo: str | None = None, categoria: str | None = None) -> dict:
    with _blocco:
        l = libro(id_libro)
        if titolo is not None:
            titolo = titolo.strip()
            if not titolo:
                raise Errore("Il titolo non può essere vuoto.")
            l["titolo"] = titolo
            _salva_libro(l)
        if categoria and categoria != l["categoria"]:
            if categoria not in CATEGORIE:
                raise Errore(f"Categoria sconosciuta: {categoria}")
            dest = cartella_libera(radice() / categoria, l["_cartella"].name)
            shutil.move(str(l["_cartella"]), dest)
        return libro(id_libro)


def rimuovi_libro(id_libro: str) -> Path:
    """Toglie il libro dalla libreria spostandolo in `_Rimossi` (non cancella niente)."""
    with _blocco:
        l = libro(id_libro)
        cestino = radice() / RIMOSSI
        cestino.mkdir(exist_ok=True)
        dest = cartella_libera(cestino, l["_cartella"].name)
        shutil.move(str(l["_cartella"]), dest)
        return dest


def salva_copertina(id_libro: str, dati: bytes) -> None:
    with _blocco:
        l = libro(id_libro)
        (l["_cartella"] / "copertina.jpg").write_bytes(dati)


# ---------------------------------------------------------------- esercizi

def _pulisci_esercizio(valori: dict, l: dict, esistente: dict | None = None) -> dict:
    e = dict(esistente or {})
    if "titolo" in valori:
        e["titolo"] = (valori["titolo"] or "").strip()
    if "pagina" in valori:
        pagina = int(valori["pagina"])
        if pagina < 1 or (l.get("pagine") and pagina > l["pagine"]):
            raise Errore(f"Pagina {pagina} fuori dal libro.")
        e["pagina"] = pagina
    if "riquadro" in valori:
        r = valori["riquadro"]
        if not (isinstance(r, (list, tuple)) and len(r) == 4):
            raise Errore("Riquadro non valido.")
        x, y, w, h = (max(0.0, min(1.0, float(v))) for v in r)
        if w < 0.01 or h < 0.01:
            raise Errore("Il riquadro è troppo piccolo.")
        e["riquadro"] = [round(x, 5), round(y, 5), round(min(w, 1 - x), 5), round(min(h, 1 - y), 5)]
    if "categoria" in valori:
        cat = valori["categoria"] or None
        if cat and cat not in CATEGORIE:
            raise Errore(f"Categoria sconosciuta: {cat}")
        e["categoria"] = cat
    if "rudimento" in valori:
        rud = valori["rudimento"] or None
        if rud and rud not in rudimenti.NOMI:
            raise Errore(f"Rudimento sconosciuto: {rud}")
        e["rudimento"] = rud
    if "genere" in valori:
        gen = valori["genere"] or None
        if gen and gen not in classifica.GENERI:
            raise Errore(f"Genere sconosciuto: {gen}")
        e["genere"] = gen
    if "etichette" in valori:
        etichette = valori["etichette"] or []
        if isinstance(etichette, str):
            etichette = etichette.split(",")
        visti, pulite = set(), []
        for t in etichette:
            t = re.sub(r"\s+", " ", str(t)).strip()
            if t and t.lower() not in visti:
                visti.add(t.lower())
                pulite.append(t)
        e["etichette"] = pulite
    if "note" in valori:
        e["note"] = (valori["note"] or "").strip()
    if "ritmo" in valori:
        e["ritmo"] = pulisci_ritmo(valori["ritmo"])
    if "bpm_obiettivo" in valori:
        try:
            bpm = int(valori["bpm_obiettivo"] or 0)
        except (TypeError, ValueError):
            bpm = 0
        e["bpm_obiettivo"] = bpm if 20 <= bpm <= 400 else None
    return e


def pulisci_ritmo(r) -> dict | None:
    """Il ritmo scritto di un esercizio, per l'analisi dei colpi.

    `passi` ha un carattere per ogni suddivisione: X colpo accentato, x colpo, . pausa.
    """
    if not r or not isinstance(r, dict):
        return None
    try:
        battiti = int(r.get("battiti", 4))
        sudd = int(r.get("suddivisione", 4))
        battute = int(r.get("battute", 1))
    except (TypeError, ValueError):
        raise Errore("Ritmo non valido.")
    if not (1 <= battiti <= 16 and sudd in (1, 2, 3, 4, 6, 8) and 1 <= battute <= 8):
        raise Errore("Ritmo non valido.")
    passi = re.sub(r"[^Xx.]", "", str(r.get("passi", "")))
    lunghezza = battiti * sudd * battute
    passi = (passi + "." * lunghezza)[:lunghezza]
    if not any(c in "Xx" for c in passi):
        return None
    return {"battiti": battiti, "suddivisione": sudd, "battute": battute, "passi": passi}


def aggiungi_esercizio(id_libro: str, valori: dict) -> dict:
    with _blocco:
        l = libro(id_libro)
        if "pagina" not in valori or "riquadro" not in valori:
            raise Errore("Servono la pagina e il riquadro dell'esercizio.")
        e = _pulisci_esercizio(valori, l)
        e.setdefault("categoria", None)
        e.setdefault("rudimento", None)
        e.setdefault("genere", None)
        e.setdefault("etichette", [])
        e.setdefault("note", "")
        e["id"] = nuovo_id()
        e["creato"] = adesso()
        if not e.get("titolo"):
            sulla_pagina = sum(1 for x in l["esercizi"] if x["pagina"] == e["pagina"])
            e["titolo"] = f"Pag. {e['pagina']} · es. {sulla_pagina + 1}"
        l["esercizi"].append(e)
        l["esercizi"].sort(key=lambda x: (x["pagina"], x["riquadro"][1], x["riquadro"][0]))
        _salva_libro(l)
        return esercizio_pubblico(l, e)


def _trova(l: dict, id_es: str) -> dict:
    for e in l["esercizi"]:
        if e["id"] == id_es:
            return e
    raise KeyError(id_es)


def aggiorna_esercizio(id_libro: str, id_es: str, valori: dict) -> dict:
    with _blocco:
        l = libro(id_libro)
        e = _trova(l, id_es)
        e.update(_pulisci_esercizio(valori, l, e))
        if not e.get("titolo"):
            e["titolo"] = f"Pag. {e['pagina']}"
        e["modificato"] = adesso()
        _salva_libro(l)
        return esercizio_pubblico(l, e)


def elimina_esercizio(id_libro: str, id_es: str) -> None:
    with _blocco:
        l = libro(id_libro)
        _trova(l, id_es)
        l["esercizi"] = [e for e in l["esercizi"] if e["id"] != id_es]
        _salva_libro(l)
        img = l["_cartella"] / "esercizi" / f"{id_es}.png"
        if img.exists():
            img.unlink()


def salva_immagine_esercizio(id_libro: str, id_es: str, dati: bytes) -> None:
    with _blocco:
        l = libro(id_libro)
        _trova(l, id_es)
        cartella = l["_cartella"] / "esercizi"
        cartella.mkdir(exist_ok=True)
        (cartella / f"{id_es}.png").write_bytes(dati)


def rendi_pagina(id_libro: str, pagina: int, larghezza: int = 1400):
    """La pagina del PDF come immagine (Pillow), larga circa `larghezza` pixel."""
    import pypdfium2 as pdfium
    l = libro(id_libro)
    pdf = pdfium.PdfDocument(str(percorso_pdf(l)))
    try:
        if not 1 <= pagina <= len(pdf):
            raise Errore(f"Pagina {pagina} fuori dal libro.")
        p = pdf[pagina - 1]
        scala = larghezza / max(1.0, p.get_width())
        return p.render(scale=scala).to_pil()
    finally:
        pdf.close()


def ritaglia_esercizio(id_libro: str, id_es: str, larghezza: int = 1400) -> None:
    """Ritaglia l'esercizio dalla pagina del PDF (sul server: per gli esercizi trovati in automatico)."""
    import io
    l = libro(id_libro)
    e = _trova(l, id_es)
    x, y, w, h = e["riquadro"]
    # rendo la pagina abbastanza grande perché il ritaglio sia largo `larghezza`
    img = rendi_pagina(id_libro, e["pagina"], int(min(6000, larghezza / max(w, 0.05))))
    W, H = img.size
    ritaglio = img.crop((int(x * W), int(y * H), int((x + w) * W), int((y + h) * H)))
    if ritaglio.width > larghezza:
        ritaglio = ritaglio.resize((larghezza, max(1, round(ritaglio.height * larghezza / ritaglio.width))))
    buf = io.BytesIO()
    ritaglio.convert("RGB").save(buf, format="PNG", optimize=True)
    salva_immagine_esercizio(id_libro, id_es, buf.getvalue())


def percorso_immagine_esercizio(id_libro: str, id_es: str) -> Path:
    return libro(id_libro)["_cartella"] / "esercizi" / f"{id_es}.png"


def esercizi(categoria: str | None = None, etichetta: str | None = None,
             rudimento: str | None = None, testo: str | None = None, genere: str | None = None) -> list[dict]:
    """Tutti gli esercizi segnati, con filtri facoltativi."""
    risultato = []
    for l in libri():
        for e in l["esercizi"]:
            p = esercizio_pubblico(l, e)
            if categoria and p["categoria_effettiva"] != categoria:
                continue
            if etichetta and etichetta.lower() not in (t.lower() for t in p["etichette"]):
                continue
            if rudimento and p.get("rudimento") != rudimento:
                continue
            if genere and p.get("genere") != genere:
                continue
            if testo:
                pagliaio = " ".join([p["titolo"], p["libro_titolo"], p.get("note", ""), p.get("rudimento") or "",
                                     p.get("genere") or "", *p["etichette"]]).lower()
                if testo.lower() not in pagliaio:
                    continue
            risultato.append(p)
    return risultato


def generi_usati() -> dict[str, int]:
    conta: dict[str, int] = {}
    for l in libri():
        for e in l["esercizi"]:
            if e.get("genere"):
                conta[e["genere"]] = conta.get(e["genere"], 0) + 1
    return conta


def etichette_usate() -> list[tuple[str, int]]:
    conta: dict[str, int] = {}
    nomi: dict[str, str] = {}
    for l in libri():
        for e in l["esercizi"]:
            for t in e.get("etichette", []):
                conta[t.lower()] = conta.get(t.lower(), 0) + 1
                nomi.setdefault(t.lower(), t)
    return sorted(((nomi[k], n) for k, n in conta.items()), key=lambda x: (-x[1], x[0].lower()))


def riepilogo() -> dict:
    """Conteggi per il menu laterale."""
    tutti = libri()
    per_cat = {c: {"libri": 0, "esercizi": 0} for c in CATEGORIE}
    for l in tutti:
        per_cat[l["categoria"]]["libri"] += 1
        for e in l["esercizi"]:
            per_cat[e.get("categoria") or l["categoria"]]["esercizi"] += 1
    return {
        "libri": len(tutti),
        "esercizi": sum(len(l["esercizi"]) for l in tutti),
        "categorie": per_cat,
    }

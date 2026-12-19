"""Estrazione automatica degli esercizi: classificazione, etichette, righi e flusso completo dall'API."""
import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw


# ---------------------------------------------------------------- classificazione

def test_rudimenti():
    import classifica
    assert classifica.rudimento("The Single Paradiddle as Eighth Notes") == "Single Paradiddle"
    assert classifica.rudimento("Double paradiddle") == "Double Paradiddle"
    # testo letto senza spazi (OCR)
    assert classifica.rudimento("SingleRatamacue") == "Single Ratamacue"
    # vince il nome più specifico
    assert classifica.rudimento("Flam paradiddle-diddle") == "Flam Paradiddle-diddle"
    assert classifica.rudimento("Esercizio 3", "") is None


def test_generi_ed_etichette():
    import classifica
    assert classifica.genere("Bossa nova groove") == "Brasiliano"
    assert classifica.genere("Medium swing comping") == "Swing"
    assert classifica.genere("Esercizio 12") is None
    assert all(g in classifica.GENERI for g in ["Rock", "Funk", "Jazz", "Afro-cubano"])
    et = classifica.etichette("Groove con fill in sedicesimi")
    assert "groove" in et and "fill" in et and "sedicesimi" in et


# ---------------------------------------------------------------- testo della pagina

def test_etichette_esercizio():
    import estrazione
    assert estrazione.etichetta("(12)") == "12"
    assert estrazione.etichetta("#3") == "3"
    assert estrazione.etichetta("Ex. 4") == "4"
    assert estrazione.etichetta("K") == "K"
    # le diteggiature e le note non sono etichette
    assert estrazione.etichetta("R") is None
    assert estrazione.etichetta("l") is None
    assert estrazione.etichetta("Single paradiddle") is None


def test_testo_musicale():
    import estrazione
    for t in ["R L R R", "LLRLRRL", "etc.", "(L)", "nn innnnn", "H.H. 3"]:
        assert estrazione.musicale(t), t
    for t in ["Single Paradiddle", "Exercise #1. Double accents", "Variation 2"]:
        assert not estrazione.musicale(t), t


# ---------------------------------------------------------------- righi

def _pagina_sintetica(gruppi=((2, 0), (2, 1))) -> Image.Image:
    """Una pagina con dei righi da 5 linee: ogni gruppo = (quanti righi, indice), con uno stacco largo tra i gruppi."""
    img = Image.new("L", (1275, 1650), 255)
    d = ImageDraw.Draw(img)
    y = 180
    for n, _ in gruppi:
        for _ in range(n):
            for k in range(5):
                d.rectangle([140, y + k * 12, 1140, y + k * 12 + 1], fill=0)
            # qualche "nota" sul rigo, perché sembri musica
            for x in range(220, 1100, 70):
                d.ellipse([x, y + 14, x + 12, y + 24], fill=0)
                d.rectangle([x + 11, y - 20, x + 12, y + 18], fill=0)
            y += 150
        y += 380
    return img


def test_trova_i_righi():
    import pentagrammi
    p = pentagrammi.analizza(_pagina_sintetica())
    assert len(p.righi) == 4
    assert all(r.n_linee == 5 for r in p.righi)


def test_stacco_largo_separa_gli_esercizi():
    import estrazione
    _, _, proposte = estrazione.analizza_pagina(_pagina_sintetica(), 1, leggi_testo=False)
    assert len(proposte) == 2
    assert [pr.righi for pr in proposte] == [2, 2]


# ---------------------------------------------------------------- dall'API

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("METRONOMO_LIBRERIA", str(tmp_path / "Libreria"))
    import ocr
    monkeypatch.setattr(ocr, "leggi", lambda img: [])
    import server
    return TestClient(server.app)


def _pdf_con_righi() -> bytes:
    buf = io.BytesIO()
    _pagina_sintetica().convert("RGB").save(buf, format="PDF", resolution=150)
    return buf.getvalue()


def test_estrai_rivedi_accetta(client):
    import libreria
    l = libreria.aggiungi_pdf(io.BytesIO(_pdf_con_righi()), "Groove rock.pdf", "Set")
    r = client.post(f"/api/libri/{l['id']}/estrai", json={"pagine": "1"})
    assert r.status_code == 200, r.text
    for _ in range(100):
        s = client.get(f"/api/libri/{l['id']}/estrazione").json()
        if s and s.get("stato") != "in_corso":
            break
        time.sleep(0.1)
    assert s["stato"] == "finito", s
    proposte = client.get(f"/api/libri/{l['id']}/proposte").json()["proposte"]
    assert len(proposte) == 2
    # il genere arriva anche dal titolo del libro
    assert proposte[0]["genere"] == "Rock"

    # la pagina di revisione si apre
    assert client.get(f"/libro/{l['id']}/proposte").status_code == 200

    # unisco le due proposte, poi le accetto con un titolo corretto
    unita = client.post(f"/api/libri/{l['id']}/proposte/unisci", json={"ids": [p["id"] for p in proposte]}).json()
    assert unita["righi"] == 4
    r = client.post(f"/api/libri/{l['id']}/proposte/accetta",
                    json={"voci": [{"id": unita["id"], "titolo": "Groove 1", "genere": "Funk"}]})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/libri/{l['id']}/proposte").json()["proposte"] == []

    es = libreria.libro(l["id"])["esercizi"]
    assert len(es) == 1 and es[0]["titolo"] == "Groove 1" and es[0]["genere"] == "Funk"
    assert libreria.percorso_immagine_esercizio(l["id"], es[0]["id"]).exists()
    assert [e["titolo"] for e in libreria.esercizi(genere="Funk")] == ["Groove 1"]
    assert client.get("/generi").status_code == 200
    assert client.get("/esercizi?genere=Funk").status_code == 200


def test_titoli_affiancati_separati():
    """Apple Vision legge come una riga due titoli affiancati: vanno separati dove c'è il vuoto."""
    import ocr
    parole = [("Flamacue", 100, 220), ("Flam", 700, 760), ("paradiddle", 768, 900)]
    assert ocr.dividi_per_vuoti(parole, 20, 1275) == [("Flamacue", 100, 220), ("Flam paradiddle", 700, 900)]
    vicine = [("Five-stroke", 100, 240), ("roll", 248, 300)]
    assert ocr.dividi_per_vuoti(vicine, 20, 1275) == [("Five-stroke roll", 100, 300)]
    # riquadri che coprono tutta la riga: niente divisione
    assert ocr.dividi_per_vuoti([("a", 0, 900), ("b", 0, 900)], 20, 1275) is None


def test_riga_unita_divisa_dove_ce_il_vuoto():
    import numpy as np
    import estrazione
    import ocr
    ink = np.zeros((200, 1275), dtype=bool)
    # «Flamacue» e «Flam paradiddle» lontani, con lettere fatte di tratti verticali
    for x in range(100, 180, 6):
        ink[50:70, x:x + 4] = True
    for x in range(600, 750, 6):
        ink[50:70, x:x + 4] = True
    riga = ocr.Riga("Flamacue Flam paradiddle", 100, 48, 750, 72, 1.0)
    divise = estrazione._dividi_righe([riga], ink)
    assert [d.testo for d in divise] == ["Flamacue", "Flam paradiddle"]
    assert divise[1].x0 >= 600


def test_ritmi_senza_rigo():
    """Note con gambi senza pentagramma (es. pattern del piatto) diventano proposte da controllare."""
    import estrazione
    img = Image.new("L", (1275, 1650), 255)
    d = ImageDraw.Draw(img)
    for y in (300, 900):
        for x in range(150, 1100, 90):
            d.ellipse([x, y + 30, x + 14, y + 40], fill=0)
            d.rectangle([x + 13, y, x + 15, y + 36], fill=0)
        d.rectangle([163, y, 1100, y + 5], fill=0)   # trave
    _, _, proposte = estrazione.analizza_pagina(img, 1, leggi_testo=True)
    assert len(proposte) == 2

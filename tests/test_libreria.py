import io

import pytest
from fastapi.testclient import TestClient

def _pdf_due_pagine() -> bytes:
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(200, 300)
    w.add_blank_page(200, 300)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


PDF_MINIMO = _pdf_due_pagine()


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("METRONOMO_LIBRERIA", str(tmp_path / "Libreria"))
    import libreria
    return libreria


@pytest.fixture
def client(lib):
    import server
    return TestClient(server.app)


def test_crea_le_categorie(lib):
    r = lib.radice()
    assert sorted(p.name for p in r.iterdir()) == ["Pad", "Rudimenti", "Set"]


def test_pdf_sciolto_va_nella_sua_cartella(lib):
    r = lib.radice()
    (r / "Pad" / "Stick Control.pdf").write_bytes(PDF_MINIMO)
    libri = lib.libri()
    assert len(libri) == 1
    l = libri[0]
    assert l["titolo"] == "Stick Control" and l["categoria"] == "Pad" and l["pagine"] == 2
    assert (r / "Pad" / "Stick Control" / "Stick Control.pdf").exists()
    assert (r / "Pad" / "Stick Control" / "libro.json").exists()
    # l'id resta lo stesso alla lettura successiva
    assert lib.libri()[0]["id"] == l["id"]


def test_aggiungi_sposta_rimuovi(lib):
    l = lib.aggiungi_pdf(io.BytesIO(PDF_MINIMO), "Future Sounds.pdf", "Set")
    assert l["categoria"] == "Set"
    l2 = lib.aggiorna_libro(l["id"], categoria="Rudimenti", titolo="Future Sounds (Garibaldi)")
    assert l2["categoria"] == "Rudimenti" and l2["titolo"] == "Future Sounds (Garibaldi)" and l2["id"] == l["id"]
    dest = lib.rimuovi_libro(l["id"])
    assert dest.parent.name == "_Rimossi" and (dest / "Future Sounds.pdf").exists()
    assert lib.libri() == []


def test_rifiuta_file_non_pdf(lib):
    with pytest.raises(lib.Errore):
        lib.aggiungi_pdf(io.BytesIO(b"ciao"), "nota.pdf", "Pad")
    with pytest.raises(lib.Errore):
        lib.aggiungi_pdf(io.BytesIO(PDF_MINIMO), "foto.jpg", "Pad")
    assert lib.libri() == []


def test_esercizi(lib):
    l = lib.aggiungi_pdf(io.BytesIO(PDF_MINIMO), "Chaffee.pdf", "Pad")
    e = lib.aggiungi_esercizio(l["id"], {"pagina": 2, "riquadro": [0.1, 0.2, 0.5, 0.1],
                                         "etichette": "sedicesimi, accenti, Sedicesimi", "rudimento": "Single Paradiddle"})
    assert e["titolo"] == "Pag. 2 · es. 1"
    assert e["etichette"] == ["sedicesimi", "accenti"]
    assert e["categoria_effettiva"] == "Pad"
    e = lib.aggiorna_esercizio(l["id"], e["id"], {"categoria": "Rudimenti", "titolo": "Paradiddle 1"})
    assert e["categoria_effettiva"] == "Rudimenti"
    assert [x["titolo"] for x in lib.esercizi(categoria="Rudimenti")] == ["Paradiddle 1"]
    assert lib.esercizi(categoria="Pad") == []
    assert len(lib.esercizi(rudimento="Single Paradiddle")) == 1
    assert len(lib.esercizi(testo="chaffee")) == 1
    assert lib.etichette_usate() == [("accenti", 1), ("sedicesimi", 1)]
    lib.elimina_esercizio(l["id"], e["id"])
    assert lib.esercizi() == []


def test_esercizio_non_valido(lib):
    l = lib.aggiungi_pdf(io.BytesIO(PDF_MINIMO), "Libro.pdf", "Pad")
    with pytest.raises(lib.Errore):
        lib.aggiungi_esercizio(l["id"], {"pagina": 3, "riquadro": [0, 0, .5, .5]})   # il libro ha 2 pagine
    with pytest.raises(lib.Errore):
        lib.aggiungi_esercizio(l["id"], {"pagina": 1, "riquadro": [0, 0, .001, .5]})
    with pytest.raises(lib.Errore):
        lib.aggiungi_esercizio(l["id"], {"pagina": 1, "riquadro": [0, 0, .5, .5], "rudimento": "Inventato"})


def test_pagine_e_api(client):
    r = client.post("/api/libri", data={"categoria": "Pad"},
                    files={"file": ("Agostini.pdf", PDF_MINIMO, "application/pdf")})
    assert r.status_code == 200, r.text
    id_libro = r.json()["id"]
    for url in ["/", "/?categoria=Pad", f"/libro/{id_libro}", "/esercizi", "/rudimenti", "/esercizi?categoria=Set"]:
        assert client.get(url).status_code == 200, url
    r = client.post(f"/api/libri/{id_libro}/esercizi", json={"pagina": 1, "riquadro": [.1, .1, .3, .2]})
    assert r.status_code == 200
    id_es = r.json()["id"]
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    assert client.put(f"/api/libri/{id_libro}/esercizi/{id_es}/immagine", content=png).status_code == 200
    assert client.get(f"/libri/{id_libro}/esercizi/{id_es}.png").content == png
    assert client.get(f"/libri/{id_libro}/pdf").content == PDF_MINIMO
    assert client.get(f"/libri/{id_libro}/pdf", headers={"Range": "bytes=0-3"}).status_code == 206
    assert client.post(f"/api/libri/{id_libro}/esercizi", json={"pagina": 9, "riquadro": [0, 0, .5, .5]}).status_code == 400
    assert client.get("/libro/inesistente").status_code == 404
    assert "Advanced Metronome" in client.get("/api/stato").text

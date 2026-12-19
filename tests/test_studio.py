import io
from datetime import date

import pytest
from fastapi.testclient import TestClient

from test_libreria import PDF_MINIMO


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("METRONOMO_LIBRERIA", str(tmp_path / "Libreria"))
    import libreria
    import studio
    l = libreria.aggiungi_pdf(io.BytesIO(PDF_MINIMO), "Chaffee.pdf", "Pad")
    e = libreria.aggiungi_esercizio(l["id"], {"pagina": 1, "riquadro": [.1, .1, .5, .2]})
    return libreria, studio, l, e


def test_blocco_sempre_valido(ambiente):
    _, studio, _, _ = ambiente
    b = studio.pulisci_blocco({"modo": "strano", "bpm": "9999", "suddivisione": 5, "click_no": -3})
    assert b["modo"] == "fisso" and b["bpm"] == 400 and b["suddivisione"] == 1 and b["click_no"] == 0
    assert studio.pulisci_blocco({"esercizio": {"libro": "x"}})["esercizio"] is None


def test_programmi(ambiente):
    libreria, studio, l, e = ambiente
    with pytest.raises(libreria.Errore):
        studio.salva_programma({"nome": "", "blocchi": [{}]})
    with pytest.raises(libreria.Errore):
        studio.salva_programma({"nome": "Vuoto", "blocchi": []})
    p = studio.salva_programma({"nome": "Riscaldamento", "blocchi": [
        {"esercizio": {"libro": l["id"], "id": e["id"]}, "modo": "rampa", "bpm": 80, "bpm_fine": 120}]})
    assert studio.programmi()[0]["nome"] == "Riscaldamento"
    p2 = studio.salva_programma({"nome": "Riscaldamento 2", "blocchi": p["blocchi"]}, p["id"])
    assert p2["id"] == p["id"] and len(studio.programmi()) == 1
    studio.elimina_programma(p["id"])
    assert studio.programmi() == []


def test_sessioni_registro_e_progressi(ambiente):
    libreria, studio, l, e = ambiente
    rif = {"libro": l["id"], "id": e["id"]}
    analisi = {"colpi": 100, "attesi": 104, "mancati": 4, "extra": 1, "media_ms": 6.2, "dev_ms": 11.5, "entro_20": 88.0,
               "per_posizione": [{"pos": 0, "n": 25, "media_ms": 3, "db": -12}], "campioni": [[0, 62, -12]], "suddivisione": 4}
    dati = {"id": "abcdef0123456789", "inizio": "2026-12-18T21:00:00", "programma": {"id": "", "nome": "Prova"},
            "blocchi": [{"esercizio": rif, "titolo": "Es 1", "modo": "rampa", "bpm_inizio": 80, "bpm_fine": 120,
                         "bpm_max": 120, "battute": 40, "durata_s": 300, "completato": True, "analisi": analisi}]}
    studio.salva_sessione(dati)
    # salvataggio ripetuto della stessa sessione (per esempio a ogni blocco): resta una sola
    dati["blocchi"].append({"titolo": "Solo metronomo", "modo": "fisso", "bpm_max": 90, "durata_s": 60})
    studio.salva_sessione({**dati, "inizio": "2026-12-19T00:00:00"})
    tutte = studio.sessioni()
    assert len(tutte) == 1 and len(tutte[0]["blocchi"]) == 2 and tutte[0]["inizio"] == "2026-12-18T21:00:00"
    assert tutte[0]["durata_s"] == 360
    studio.aggiorna_note("abcdef0123456789", "Mano sinistra in ritardo")
    assert studio.sessioni()[0]["note"] == "Mano sinistra in ritardo"
    r = studio.riepilogo(date(2026, 12, 19))
    assert r["sessioni"] == 1 and r["minuti_totali"] == 6 and r["giorni_di_fila"] == 1 and len(r["calendario"]) == 112
    p = studio.progressi(l["id"], e["id"])
    assert p == [{"sessione": "abcdef0123456789", "inizio": "2026-12-18T21:00:00", "giorno": "2026-12-18", "bpm_max": 120,
                  "minuti": 5.0, "dev_ms": 11.5, "media_ms": 6.2, "entro_20": 88.0, "colpi": 100}]
    with pytest.raises(libreria.Errore):
        studio.salva_sessione({"id": "../../x"})
    studio.elimina_sessione("abcdef0123456789")
    assert studio.sessioni() == []


def test_ritmo_esercizio(ambiente):
    libreria, _, l, e = ambiente
    e2 = libreria.aggiorna_esercizio(l["id"], e["id"], {"ritmo": {"battiti": 4, "suddivisione": 4, "battute": 1,
                                                                  "passi": "Xxxx x.x. XxXx"}, "bpm_obiettivo": 110})
    assert e2["ritmo"]["passi"] == "Xxxxx.x.XxXx...." and e2["bpm_obiettivo"] == 110
    assert libreria.aggiorna_esercizio(l["id"], e["id"], {"ritmo": {"passi": "...."}})["ritmo"] is None
    with pytest.raises(libreria.Errore):
        libreria.aggiorna_esercizio(l["id"], e["id"], {"ritmo": {"battiti": 4, "suddivisione": 5, "passi": "x"}})


def test_pagine(ambiente):
    _, _, l, e = ambiente
    import server
    c = TestClient(server.app)
    for url in ["/studio", "/studio/sessione", "/studio/sessione?libero=1", "/registro", "/impostazioni",
                f"/esercizio/{l['id']}/{e['id']}", f"/studio?esercizio={l['id']}:{e['id']}"]:
        assert c.get(url).status_code == 200, url
    assert c.get(f"/esercizio/{l['id']}/nonce").status_code == 404
    r = c.post("/api/sessioni", content=b'{"id":"0123456789abcdef","blocchi":[{"titolo":"x","durata_s":12}]}',
               headers={"Content-Type": "text/plain"})   # come lo manda sendBeacon
    assert r.status_code == 200
    assert c.get("/api/sessioni").json()[0]["id"] == "0123456789abcdef"

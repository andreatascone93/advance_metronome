"""PDF gratuiti dal web, provati contro un piccolo sito finto in locale."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj " \
      b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 300]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"

PAGINE = {
    "/robots.txt": ("text/plain", b"User-agent: *\nDisallow: /privato/\n"),
    "/edu/": ("text/html", b"""<html><head><title>Lezioni | Sito</title></head><body><h1>Lezioni gratuite</h1>
        <a href="/edu/lezione-1/">Lezione 1</a> <a href="lezione-2/#top">Lezione 2</a> <a href="lezione-3/">3</a> <a href="/negozio/">Negozio</a>
        <a href="/files/Poster.pdf">Click here to download a printable PDF of the poster!</a></body></html>"""),
    "/edu/lezione-1/": ("text/html", b"""<html><head><title>x</title></head><body><h1>Single Paradiddle Grooves</h1>
        <a href="/files/Lesson-1.pdf">DOWNLOAD A FREE PDF OF THIS LESSON</a></body></html>"""),
    "/edu/lezione-3/": ("text/html", b"""<html><body><h1>Beginner Lessons: 11</h1><a href="/files/FA-5.pdf"><img src="i.png"></a>
        <a href="/files/FA-5.pdf">CLICK HERE TO DOWNLOAD LESSON 5 FROM "A FRESH APPROACH"</a></body></html>"""),
    "/files/FA-5.pdf": ("application/pdf", PDF),
    "/edu/lezione-2/": ("text/html", b"""<html><body><h1>Lesson 2</h1>
        <a href="/files/funk.pdf">Funk groove sheet</a> <a href="/privato/segreto.pdf">Riservato</a>
        <a href="/files/finto.pdf">Bossa nova</a></body></html>"""),
    "/negozio/": ("text/html", b'<a href="/files/catalogo-prezzi.pdf">Prezzi</a>'),
    "/files/Poster.pdf": ("application/pdf", PDF),
    "/files/Lesson-1.pdf": ("application/pdf", PDF),
    "/files/funk.pdf": ("application/pdf", PDF),
    "/files/finto.pdf": ("text/html", b"<html>accedi per scaricare</html>"),
    "/privato/segreto.pdf": ("application/pdf", PDF),
    "/scarica?id=7": ("application/pdf", PDF),
}


class _Gestore(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in PAGINE:
            self.send_response(404)
            self.end_headers()
            return
        tipo, corpo = PAGINE[self.path]
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


@pytest.fixture
def sito(monkeypatch):
    for v in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(v, "127.0.0.1,localhost")
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Gestore)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture
def client(tmp_path, monkeypatch, sito):
    monkeypatch.setenv("METRONOMO_LIBRERIA", str(tmp_path / "Libreria"))
    import web
    monkeypatch.setattr(web, "PAUSA", 0)
    monkeypatch.setattr(web, "_robot", {})
    monkeypatch.setattr(web, "FONTI", [{
        "id": "prova", "nome": "Sito di prova", "sito": "127.0.0.1", "descrizione": "", "categoria": "Pad",
        "inizio": [sito + "/edu/"], "segui": "/edu/", "diretti": []}])
    import server
    return TestClient(server.app)


def _aspetta(client):
    import time
    for _ in range(100):
        s = client.get("/api/web/stato").json()
        if s["stato"] != "in_corso":
            return s
        time.sleep(0.05)
    raise AssertionError("aggiornamento bloccato")


def test_titoli_dei_link():
    import web
    t = lambda *a: web._titolo(*a)[0]
    assert t("Click here to download Lesson 5 from A Fresh Approach", "", "x.pdf") == "Lesson 5 from A Fresh Approach"
    assert t("DOWNLOAD A FREE PDF OF THIS LESSON", "Lesson 01: Your First Drum Beat", "x.pdf") == \
        "Lesson 01: Your First Drum Beat"
    assert t("", "", "https://a.it/wp/Zildjian_Drum_Method_Lesson_1.pdf") == "Zildjian Drum Method Lesson 1"
    assert t("Download the Rudiments (PDF)", "International Drum Rudiments", "x.pdf") == "International Drum Rudiments"
    assert t('CLICK HERE TO DOWNLOAD LESSON 5 FROM "A FRESH APPROACH"', "LESSON FIVE:", "x.pdf") == \
        "Lesson 5 From A Fresh Approach"
    assert t("Music Notation Here", "Lesson 09: Music Notation", "https://a.it/Lesson-3-Rock-Star.pdf") == \
        "Lesson 3 Rock Star"
    assert t("Download Music Notation Here", "Lesson 09", "https://a.it/Lesson-3-Rock-Star.pdf") == "Lesson 3 Rock Star"
    assert t("Click here to download the Introduction from", "Lessons: 01", "https://a.it/FA-Intro.pdf") == "Introduction"
    assert t("Download Lessons 1 &amp;amp; 2", "", "x.pdf") == "Lessons 1 & 2"


def test_catalogo_ricerca_download(client, sito):
    import libreria
    assert client.post("/api/web/aggiorna", json={"fonti": ["prova"]}).status_code == 200
    s = _aspetta(client)
    assert s["stato"] == "finito", s
    voci = {v["url"].split("/")[-1]: v for v in client.get("/api/web/cerca").json()["voci"]}
    # le sottopagine sotto /edu/ sì, il negozio no
    assert set(voci) == {"Poster.pdf", "Lesson-1.pdf", "funk.pdf", "segreto.pdf", "finto.pdf", "FA-5.pdf"}
    assert voci["FA-5.pdf"]["titolo"] == "Lesson 5 From A Fresh Approach"
    assert voci["Lesson-1.pdf"]["titolo"] == "Single Paradiddle Grooves"
    assert voci["Lesson-1.pdf"]["rudimento"] == "Single Paradiddle"
    assert voci["funk.pdf"]["genere"] == "Funk"
    # nelle fonti curate la categoria è quella della fonte
    assert {v["categoria"] for v in voci.values()} == {"Pad"}

    # ricerca per parola e per genere
    trovati = client.get("/api/web/cerca", params={"q": "paradiddle"}).json()["voci"]
    assert [v["url"].split("/")[-1] for v in trovati] == ["Lesson-1.pdf"]
    assert len(client.get("/api/web/cerca", params={"genere": "Funk"}).json()["voci"]) == 1

    # download nella libreria, con titolo e fonte; la seconda volta non lo riscarica
    r = client.post("/api/web/scarica", json={"url": voci["funk.pdf"]["url"], "categoria": "Set"})
    assert r.status_code == 200, r.text
    libro = r.json()["libro"]
    assert libro["categoria"] == "Set" and libro["titolo"] == "Funk groove sheet"
    assert libro["fonte"]["url"] == voci["funk.pdf"]["url"]
    assert client.post("/api/web/scarica", json={"url": voci["funk.pdf"]["url"]}).json()["libro"]["id"] == libro["id"]
    assert len(libreria.libri()) == 1
    marcato = [v for v in client.get("/api/web/cerca").json()["voci"] if v["libro"]]
    assert [v["url"] for v in marcato] == [voci["funk.pdf"]["url"]]

    # robots.txt vieta /privato/; un file che non è un PDF viene rifiutato
    r = client.post("/api/web/scarica", json={"url": voci["segreto.pdf"]["url"]})
    assert r.status_code == 400 and "robots" in r.json()["errore"]
    r = client.post("/api/web/scarica", json={"url": voci["finto.pdf"]["url"]})
    assert r.status_code == 400 and "non è un PDF" in r.json()["errore"]
    assert len(libreria.libri()) == 1

    # la pagina si apre
    pagina = client.get("/web")
    assert pagina.status_code == 200 and "Sito di prova" in pagina.text


def test_da_indirizzo(client, sito):
    r = client.post("/api/web/indirizzo", json={"url": sito + "/edu/lezione-2/"})
    assert r.status_code == 200, r.text
    per_file = {v["url"].split("/")[-1]: v for v in r.json()["voci"]}
    assert len(per_file) == 3
    # per un indirizzo qualsiasi la categoria la suggerisce il contenuto
    assert per_file["funk.pdf"]["categoria"] == "Set" and per_file["finto.pdf"]["categoria"] == "Set"
    # un indirizzo senza .pdf che restituisce un PDF
    r = client.post("/api/web/indirizzo", json={"url": sito + "/scarica?id=7"})
    assert r.status_code == 200 and len(r.json()["voci"]) == 1
    r = client.post("/api/web/indirizzo", json={"url": sito + "/negozio/nulla/"})
    assert r.status_code == 400

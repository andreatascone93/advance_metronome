"""Server locale dell'app: pagine e API.

Avvio di sviluppo:  uv run python app/server.py   → http://localhost:8520
Di solito si apre con la finestra dell'app (finestra.py).
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
import classifica  # noqa: E402
import estrazione  # noqa: E402
import impostazioni  # noqa: E402
import libreria  # noqa: E402
import rudimenti  # noqa: E402
import studio  # noqa: E402
import tailscale  # noqa: E402
import web  # noqa: E402

NOME_APP = "Advanced Metronome"
PORTA = 8520
VERSIONE_STATICI = "4"

app = FastAPI(title=NOME_APP, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=QUI / "static"), name="static")
modelli = Jinja2Templates(directory=QUI / "templates")


# ---------------------------------------------------------------- errori

@app.exception_handler(libreria.Errore)
async def _errore_utente(_req: Request, exc: libreria.Errore):
    return JSONResponse({"errore": str(exc)}, status_code=400)


@app.exception_handler(web.Errore)
async def _errore_web(_req: Request, exc: web.Errore):
    return JSONResponse({"errore": str(exc)}, status_code=400)


@app.exception_handler(KeyError)
async def _non_trovato(_req: Request, _exc: KeyError):
    return JSONResponse({"errore": "Non trovato: forse è stato spostato o tolto dalla libreria."}, status_code=404)


# ---------------------------------------------------------------- utilità

def indirizzi_ipad() -> list[str]:
    """Gli indirizzi da aprire sull'iPad (stessa rete Wi-Fi del Mac)."""
    if not impostazioni.leggi().get("accesso_ipad"):
        return []
    indirizzi = []
    nome = socket.gethostname()
    if nome:
        if not nome.endswith(".local"):
            nome += ".local"
        indirizzi.append(f"http://{nome}:{PORTA}")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # nessun pacchetto parte davvero: serve solo a sapere l'IP locale
            ip = s.getsockname()[0]
        if not ip.startswith("127."):
            indirizzi.append(f"http://{ip}:{PORTA}")
    except OSError:
        pass
    return indirizzi


def pagina(req: Request, modello: str, attivo: str, **contesto) -> HTMLResponse:
    return modelli.TemplateResponse(req, modello, {
        "nome_app": NOME_APP,
        "attivo": attivo,
        "riepilogo": libreria.riepilogo(),
        "categorie": libreria.CATEGORIE,
        "indirizzi_ipad": indirizzi_ipad(),
        "v": VERSIONE_STATICI,
        **contesto,
    })


# ---------------------------------------------------------------- pagine

@app.get("/", response_class=HTMLResponse)
def pagina_libreria(req: Request, categoria: str | None = None):
    if categoria not in libreria.CATEGORIE:
        categoria = None
    libri = [libreria.pubblico(l) for l in libreria.libri()]
    return pagina(req, "libreria.html", "libreria", libri=libri, filtro=categoria)


@app.get("/libro/{id_libro}", response_class=HTMLResponse)
def pagina_libro(req: Request, id_libro: str):
    try:
        l = libreria.libro(id_libro)
    except KeyError:
        raise HTTPException(404, "Libro non trovato")
    return pagina(req, "libro.html", "libreria", libro=libreria.pubblico(l),
                  rudimenti=rudimenti.FAMIGLIE, etichette=libreria.etichette_usate(), generi=classifica.GENERI,
                  n_proposte=len(estrazione.leggi_proposte(id_libro).get("proposte", [])))


@app.get("/libro/{id_libro}/proposte", response_class=HTMLResponse)
def pagina_proposte(req: Request, id_libro: str):
    try:
        l = libreria.libro(id_libro)
    except KeyError:
        raise HTTPException(404, "Libro non trovato")
    dati = estrazione.leggi_proposte(id_libro)
    return pagina(req, "proposte.html", "libreria", libro=libreria.pubblico(l), dati=dati,
                  rudimenti=rudimenti.FAMIGLIE, generi=classifica.GENERI, lavoro=estrazione.stato(id_libro))


@app.get("/esercizi", response_class=HTMLResponse)
def pagina_esercizi(req: Request, categoria: str | None = None, etichetta: str | None = None,
                    rudimento: str | None = None, q: str | None = None, genere: str | None = None):
    if categoria not in libreria.CATEGORIE:
        categoria = None
    elenco = libreria.esercizi(categoria=categoria, etichetta=etichetta, rudimento=rudimento, testo=q, genere=genere)
    return pagina(req, "esercizi.html", "esercizi", esercizi=elenco, filtro=categoria, etichetta=etichetta,
                  rudimento=rudimento, genere=genere, q=q or "", etichette=libreria.etichette_usate(),
                  rudimenti=rudimenti.FAMIGLIE, generi=classifica.GENERI)


@app.get("/generi", response_class=HTMLResponse)
def pagina_generi(req: Request):
    conta = libreria.generi_usati()
    elenco = [(g, conta.get(g, 0)) for g in classifica.GENERI]
    esempi = {}
    for e in libreria.esercizi():
        g = e.get("genere")
        if g and len(esempi.setdefault(g, [])) < 4:
            esempi[g].append(e)
    return pagina(req, "generi.html", "generi", generi=elenco, esempi=esempi)


@app.get("/web", response_class=HTMLResponse)
def pagina_web(req: Request):
    return pagina(req, "web.html", "web", fonti=web.fonti_pubbliche(), voci=web.cerca(), lavoro=web.stato(),
                  rudimenti=rudimenti.FAMIGLIE, generi=classifica.GENERI)


@app.get("/rudimenti", response_class=HTMLResponse)
def pagina_rudimenti(req: Request):
    conta: dict[str, int] = {}
    for e in libreria.esercizi():
        if e.get("rudimento"):
            conta[e["rudimento"]] = conta.get(e["rudimento"], 0) + 1
    famiglie = [(nome, [(r, conta.get(r["nome"], 0)) for r in rudimenti.elenco() if r["famiglia"] == nome])
                for nome, _ in rudimenti.FAMIGLIE]
    libri_rud = [libreria.pubblico(l) for l in libreria.libri() if l["categoria"] == "Rudimenti"]
    esercizi_rud = libreria.esercizi(categoria="Rudimenti")
    return pagina(req, "rudimenti.html", "rudimenti", famiglie=famiglie, libri=libri_rud,
                  n_esercizi_rud=len(esercizi_rud))


@app.get("/studio", response_class=HTMLResponse)
def pagina_studio(req: Request):
    return pagina(req, "studio.html", "studio", programmi=studio.programmi(), esercizi=libreria.esercizi())


@app.get("/studio/sessione", response_class=HTMLResponse)
def pagina_sessione(req: Request, libero: str | None = None):
    return pagina(req, "sessione.html", "libero" if libero else "studio",
                  esercizi=libreria.esercizi(), programmi=studio.programmi())


@app.get("/registro", response_class=HTMLResponse)
def pagina_registro(req: Request):
    elenco = studio.sessioni()
    titoli = {(e["libro"], e["id"]): e for e in libreria.esercizi()}
    return pagina(req, "registro.html", "registro", sessioni=elenco[:200], riepilogo_studio=studio.riepilogo(),
                  esercizi_noti=[f"{k[0]}:{k[1]}" for k in titoli])


@app.get("/esercizio/{id_libro}/{id_es}", response_class=HTMLResponse)
def pagina_esercizio(req: Request, id_libro: str, id_es: str):
    try:
        e = next(x for x in libreria.esercizi() if x["libro"] == id_libro and x["id"] == id_es)
    except StopIteration:
        raise HTTPException(404, "Esercizio non trovato")
    return pagina(req, "esercizio.html", "esercizi", esercizio=e, punti=studio.progressi(id_libro, id_es),
                  sessioni=studio.sessioni((id_libro, id_es))[:30])


@app.get("/impostazioni", response_class=HTMLResponse)
def pagina_impostazioni(req: Request):
    return pagina(req, "impostazioni.html", "impostazioni", imp=impostazioni.leggi(),
                  cartella=str(libreria.radice()), porta=PORTA)


# ---------------------------------------------------------------- API

@app.get("/api/stato")
def api_stato():
    return {"app": NOME_APP, "libreria": str(libreria.radice())}


@app.get("/api/libri")
def api_libri():
    return [libreria.pubblico(l) for l in libreria.libri()]


@app.post("/api/libri")
async def api_aggiungi(file: UploadFile = File(...), categoria: str = Form(...)):
    l = libreria.aggiungi_pdf(file.file, file.filename or "libro.pdf", categoria)
    return libreria.pubblico(l)


@app.get("/api/libri/{id_libro}")
def api_libro(id_libro: str):
    return libreria.pubblico(libreria.libro(id_libro))


@app.patch("/api/libri/{id_libro}")
async def api_aggiorna_libro(id_libro: str, req: Request):
    dati = await req.json()
    l = libreria.aggiorna_libro(id_libro, titolo=dati.get("titolo"), categoria=dati.get("categoria"))
    return libreria.pubblico(l)


@app.delete("/api/libri/{id_libro}")
def api_rimuovi_libro(id_libro: str):
    dest = libreria.rimuovi_libro(id_libro)
    return {"ok": True, "spostato_in": dest.name}


@app.get("/libri/{id_libro}/pdf")
def pdf_libro(id_libro: str):
    l = libreria.libro(id_libro)
    nome = quote(l["pdf"])
    return FileResponse(libreria.percorso_pdf(l), media_type="application/pdf",
                        headers={"Content-Disposition": f"inline; filename*=UTF-8''{nome}"})


@app.get("/libri/{id_libro}/copertina.jpg")
def copertina(id_libro: str):
    file = libreria.libro(id_libro)["_cartella"] / "copertina.jpg"
    if not file.exists():
        raise HTTPException(404)
    return FileResponse(file, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@app.put("/api/libri/{id_libro}/copertina")
async def api_copertina(id_libro: str, req: Request):
    dati = await req.body()
    if not dati.startswith(b"\xff\xd8"):
        raise libreria.Errore("La copertina deve essere un'immagine JPEG.")
    libreria.salva_copertina(id_libro, dati)
    return {"ok": True}


@app.post("/api/libri/{id_libro}/esercizi")
async def api_nuovo_esercizio(id_libro: str, req: Request):
    return libreria.aggiungi_esercizio(id_libro, await req.json())


@app.patch("/api/libri/{id_libro}/esercizi/{id_es}")
async def api_aggiorna_esercizio(id_libro: str, id_es: str, req: Request):
    return libreria.aggiorna_esercizio(id_libro, id_es, await req.json())


@app.delete("/api/libri/{id_libro}/esercizi/{id_es}")
def api_elimina_esercizio(id_libro: str, id_es: str):
    libreria.elimina_esercizio(id_libro, id_es)
    return {"ok": True}


@app.put("/api/libri/{id_libro}/esercizi/{id_es}/immagine")
async def api_immagine_esercizio(id_libro: str, id_es: str, req: Request):
    dati = await req.body()
    if not dati.startswith(b"\x89PNG"):
        raise libreria.Errore("L'immagine dell'esercizio deve essere un PNG.")
    libreria.salva_immagine_esercizio(id_libro, id_es, dati)
    return {"ok": True}


@app.get("/libri/{id_libro}/esercizi/{id_es}.png")
def immagine_esercizio(id_libro: str, id_es: str):
    file = libreria.percorso_immagine_esercizio(id_libro, id_es)
    if not file.exists():
        raise HTTPException(404)
    return FileResponse(file, media_type="image/png", headers={"Cache-Control": "no-cache"})


@app.get("/api/esercizi")
def api_esercizi(categoria: str | None = None, etichetta: str | None = None,
                 rudimento: str | None = None, q: str | None = None, genere: str | None = None):
    return libreria.esercizi(categoria=categoria, etichetta=etichetta, rudimento=rudimento, testo=q, genere=genere)


# ---------------------------------------------------------------- API: estrazione automatica

def _pagine(testo: str | None) -> list[int] | None:
    """«3-10, 15» → [3..10, 15]; vuoto → tutto il libro."""
    if not testo or not str(testo).strip():
        return None
    pagine = []
    for pezzo in str(testo).replace(";", ",").split(","):
        pezzo = pezzo.strip()
        if not pezzo:
            continue
        try:
            if "-" in pezzo:
                a, b = (int(x) for x in pezzo.split("-", 1))
                pagine.extend(range(min(a, b), max(a, b) + 1))
            else:
                pagine.append(int(pezzo))
        except ValueError:
            raise libreria.Errore(f"Pagine non valide: «{pezzo}». Scrivi per esempio 3-10, 15.")
    return pagine


@app.post("/api/libri/{id_libro}/estrai")
async def api_estrai(id_libro: str, req: Request):
    dati = await _json(req)
    return estrazione.avvia(id_libro, _pagine(dati.get("pagine")))


@app.get("/api/libri/{id_libro}/estrazione")
def api_stato_estrazione(id_libro: str):
    libreria.libro(id_libro)
    info = estrazione.stato(id_libro) or {"stato": "nessuno"}
    info["proposte"] = len(estrazione.leggi_proposte(id_libro).get("proposte", []))
    return info


@app.post("/api/libri/{id_libro}/estrazione/ferma")
def api_ferma_estrazione(id_libro: str):
    estrazione.ferma(id_libro)
    return {"ok": True}


@app.get("/api/libri/{id_libro}/proposte")
def api_proposte(id_libro: str):
    return estrazione.leggi_proposte(id_libro)


@app.post("/api/libri/{id_libro}/proposte/accetta")
async def api_accetta_proposte(id_libro: str, req: Request):
    dati = await _json(req)
    creati = estrazione.accetta(id_libro, dati.get("voci") or [])
    return {"creati": len(creati)}


@app.post("/api/libri/{id_libro}/proposte/scarta")
async def api_scarta_proposte(id_libro: str, req: Request):
    dati = await _json(req)
    return {"scartate": estrazione.scarta(id_libro, dati.get("ids") or [])}


@app.post("/api/libri/{id_libro}/proposte/unisci")
async def api_unisci_proposte(id_libro: str, req: Request):
    dati = await _json(req)
    return estrazione.unisci(id_libro, dati.get("ids") or [])


# ---------------------------------------------------------------- PDF gratuiti dal web

@app.get("/api/web/fonti")
def api_web_fonti():
    return {"fonti": web.fonti_pubbliche(), "lavoro": web.stato()}


@app.post("/api/web/aggiorna")
async def api_web_aggiorna(req: Request):
    dati = await _json(req)
    return web.aggiorna(dati.get("fonti") or None)


@app.get("/api/web/stato")
def api_web_stato():
    return web.stato() or {"stato": "nessuno"}


@app.post("/api/web/ferma")
def api_web_ferma():
    web.ferma()
    return {"ok": True}


@app.get("/api/web/cerca")
def api_web_cerca(q: str = "", categoria: str | None = None, genere: str | None = None,
                  rudimento: str | None = None, fonte: str | None = None):
    return {"voci": web.cerca(q, categoria or None, genere or None, rudimento or None, fonte or None)}


@app.post("/api/web/indirizzo")
async def api_web_indirizzo(req: Request):
    dati = await _json(req)
    url = (dati.get("url") or "").strip()
    if not url:
        raise web.Errore("Incolla l'indirizzo di un PDF o di una pagina che ne contiene.")
    return {"voci": await run_in_threadpool(web.da_indirizzo, url)}


@app.post("/api/web/scarica")
async def api_web_scarica(req: Request):
    dati = await _json(req)
    url = (dati.get("url") or "").strip()
    if not url:
        raise web.Errore("Manca l'indirizzo del PDF.")
    l = await run_in_threadpool(web.scarica, url, dati.get("categoria"), dati.get("titolo"))
    return {"libro": libreria.pubblico(l)}


@app.get("/libri/{id_libro}/pagine/{n}.jpg")
def immagine_pagina(id_libro: str, n: int, larghezza: int = 900):
    import io
    larghezza = max(300, min(2000, larghezza))
    cartella = libreria.libro(id_libro)["_cartella"] / ".anteprime"
    file = cartella / f"{n}-{larghezza}.jpg"
    if not file.exists():
        img = libreria.rendi_pagina(id_libro, n, larghezza)
        cartella.mkdir(exist_ok=True)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=80)
        file.write_bytes(buf.getvalue())
    return FileResponse(file, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


# ---------------------------------------------------------------- API: studio e registro

async def _json(req: Request) -> dict:
    try:
        import json
        return json.loads((await req.body()) or b"{}")
    except ValueError:
        raise libreria.Errore("Dati non validi.")


@app.get("/api/programmi")
def api_programmi():
    return studio.programmi()


@app.post("/api/programmi")
async def api_nuovo_programma(req: Request):
    return studio.salva_programma(await _json(req))


@app.put("/api/programmi/{id_prog}")
async def api_aggiorna_programma(id_prog: str, req: Request):
    return studio.salva_programma(await _json(req), id_prog)


@app.delete("/api/programmi/{id_prog}")
def api_elimina_programma(id_prog: str):
    studio.elimina_programma(id_prog)
    return {"ok": True}


@app.get("/api/sessioni")
def api_sessioni(libro: str | None = None, esercizio: str | None = None):
    return studio.sessioni((libro, esercizio) if libro and esercizio else None)


@app.post("/api/sessioni")
async def api_salva_sessione(req: Request):
    s = studio.salva_sessione(await _json(req))
    return {"ok": True, "id": s["id"]}


@app.put("/api/sessioni/{id_sess}/note")
async def api_note_sessione(id_sess: str, req: Request):
    return studio.aggiorna_note(id_sess, (await _json(req)).get("note", ""))


@app.delete("/api/sessioni/{id_sess}")
def api_elimina_sessione(id_sess: str):
    studio.elimina_sessione(id_sess)
    return {"ok": True}


@app.get("/api/progressi/{id_libro}/{id_es}")
def api_progressi(id_libro: str, id_es: str):
    return studio.progressi(id_libro, id_es)


@app.get("/api/tailscale")
def api_tailscale():
    return tailscale.stato(PORTA)


@app.post("/api/tailscale/{azione}")
def api_tailscale_azione(azione: str):
    if azione == "attiva":
        return tailscale.attiva(PORTA)
    if azione == "disattiva":
        return tailscale.disattiva(PORTA)
    raise HTTPException(404)


@app.patch("/api/impostazioni")
async def api_impostazioni(req: Request):
    dati = await _json(req)
    valori = {}
    if "accesso_ipad" in dati:
        valori["accesso_ipad"] = bool(dati["accesso_ipad"])
    return impostazioni.salva(**valori)


@app.get("/manifest.webmanifest")
def manifest():
    return JSONResponse({
        "name": NOME_APP, "short_name": "Metronome", "start_url": "/", "display": "standalone",
        "background_color": "#ffffff", "theme_color": "#ffffff",
        "icons": [{"src": "/static/icona_1024.png", "sizes": "1024x1024", "type": "image/png"}],
    }, media_type="application/manifest+json")


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


# ---------------------------------------------------------------- avvio

def avvia(in_sottofondo: bool = False):
    import uvicorn
    host = "0.0.0.0" if impostazioni.leggi().get("accesso_ipad") else "127.0.0.1"
    config = uvicorn.Config(app, host=host, port=PORTA, log_level="warning")
    server = uvicorn.Server(config)
    if in_sottofondo:
        import threading
        t = threading.Thread(target=server.run, daemon=True)
        t.start()
        return server
    server.run()


if __name__ == "__main__":
    print(f"{NOME_APP}: http://127.0.0.1:{PORTA}")
    for indirizzo in indirizzi_ipad():
        print(f"  dall'iPad: {indirizzo}")
    avvia()

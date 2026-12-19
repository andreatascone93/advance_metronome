"""PDF gratuiti dal web: lezioni e rudimenti pubblicati liberamente dai siti ufficiali (PAS, Vic Firth,
Zildjian…). L'app visita le pagine delle loro sezioni didattiche, raccoglie i link ai PDF in un catalogo
locale, li classifica (rudimento, genere, Pad/Set/Rudimenti) e li scarica nella libreria su richiesta.

Regole: solo le pagine delle fonti elencate (più gli indirizzi che incolla l'utente), rispetto di
robots.txt, una richiesta per volta con una pausa tra l'una e l'altra, nessun dato personale inviato.
"""

from __future__ import annotations

import io
import json
import logging
import re
import threading
import time
import urllib.parse
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path

import requests

import classifica
import libreria

log = logging.getLogger("metronomo.web")

AGENTE = "AdvancedMetronome/1.0 (app di studio personale)"
PAUSA = 1.0            # secondi tra due richieste allo stesso sito
LIMITE_PAGINA = 3_000_000
LIMITE_PDF = 60_000_000
TIMEOUT = 25

# Fonti curate: sezioni didattiche gratuite dei siti ufficiali. `segui` = prefisso dei percorsi delle
# sottopagine da visitare (un livello); `diretti` = PDF noti, aggiunti anche se la pagina cambia.
FONTI = [
    {
        "id": "pas",
        "nome": "PAS · International Drum Rudiments",
        "sito": "pas.org",
        "descrizione": "I 40 rudimenti internazionali della Percussive Arts Society, in un PDF da stampare.",
        "categoria": "Rudimenti",
        "inizio": ["https://www.pas.org/resources/rudiments"],
        "segui": None,
        "diretti": [],
    },
    {
        "id": "vicfirth-rudimenti",
        "nome": "Vic Firth · 40 Essential Rudiments",
        "sito": "vicfirth.com",
        "descrizione": "Il poster dei 40 rudimenti da stampare.",
        "categoria": "Rudimenti",
        "inizio": ["https://ae.vicfirth.com/education/40-essential-rudiments/"],
        "segui": None,   # le pagine dei singoli rudimenti hanno video e immagini, non PDF
        "diretti": [],
    },
    {
        "id": "vicfirth-groove",
        "nome": "Vic Firth · Groove Essentials (Tommy Igoe)",
        "sito": "vicfirth.com",
        "descrizione": "Groove per genere: rock, funk, R&B e hip hop, swing e altri.",
        "categoria": "Set",
        "inizio": ["https://ae.vicfirth.com/education/groove-essentials/"],
        "segui": "/education/groove-essentials/",
        "diretti": [],
    },
    {
        "id": "vicfirth-batteria",
        "nome": "Vic Firth · A Fresh Approach to the Drum Set",
        "sito": "vicfirth.com",
        "descrizione": "Lezioni di batteria per cominciare, una dispensa per lezione.",
        "categoria": "Set",
        "inizio": ["https://ae.vicfirth.com/education/beginner-drumset-lessons/beginner-drum-set-lessons-11/"],
        "segui": "/education/beginner-drumset-lessons/",
        "diretti": [],
    },
    {
        "id": "zildjian-metodo",
        "nome": "Zildjian Drum Method",
        "sito": "zildjian.com",
        "descrizione": "Metodo per batteria in lezioni, ognuna col suo PDF, più una raccolta di groove.",
        "categoria": "Set",
        "inizio": ["https://ae.zildjian.com/education/beginner-drum-set-lessons/zildjian-drum-set-method/"],
        "segui": "/education/beginner-drum-set-lessons/",
        "diretti": [{"url": "https://ae.zildjian.com/wp-content/uploads/Zildjian_Drum_Method_Groove_Library.pdf",
                     "titolo": "Zildjian Drum Method · Groove Library"}],
    },
]

FONTE_INDIRIZZO = {"id": "indirizzo", "nome": "Indirizzi incollati", "sito": "", "categoria": "Pad"}


class Errore(Exception):
    pass


# ---------------------------------------------------------------- rete

_robot: dict[str, urllib.robotparser.RobotFileParser | None] = {}
_ultima: dict[str, float] = {}
_blocco_rete = threading.Lock()


def _permesso(url: str) -> bool:
    p = urllib.parse.urlsplit(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robot:
        rp = urllib.robotparser.RobotFileParser()
        try:
            dati = _scarica(base + "/robots.txt", 500_000, controlla_robot=False)
            rp.parse(dati.decode("utf-8", "replace").splitlines())
        except Errore:
            rp = None   # robots.txt assente o irraggiungibile: nessuna regola
        _robot[base] = rp
    rp = _robot[base]
    return rp is None or rp.can_fetch(AGENTE, url)


def _scarica(url: str, limite: int, controlla_robot: bool = True) -> bytes:
    if not url.lower().startswith(("http://", "https://")):
        raise Errore("Serve un indirizzo che cominci con http:// o https://")
    if controlla_robot and not _permesso(url):
        raise Errore("Il sito chiede ai programmi di non scaricare questa pagina (robots.txt).")
    host = urllib.parse.urlsplit(url).netloc
    with _blocco_rete:
        attesa = _ultima.get(host, 0) + PAUSA - time.time()
        if attesa > 0:
            time.sleep(attesa)
        _ultima[host] = time.time()
    try:
        # requests usa i certificati di certifi: con il Python di uv sul Mac urllib non li troverebbe
        with requests.get(url, headers={"User-Agent": AGENTE, "Accept": "*/*"}, timeout=TIMEOUT, stream=True) as r:
            if r.status_code >= 400:
                raise Errore(f"Il sito ha risposto {r.status_code} per {url}")
            dati = bytearray()
            for pezzo in r.iter_content(65536):
                dati += pezzo
                if len(dati) > limite:
                    raise Errore(f"File troppo grande ({url})")
    except requests.RequestException as e:
        raise Errore(f"Non riesco a raggiungere {host}: {e.__class__.__name__}") from None
    return bytes(dati)


# ---------------------------------------------------------------- pagine HTML

class _Lettore(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.link: list[tuple[str, str]] = []
        self.titolo = ""
        self.h1 = ""
        self._a: list | None = None
        self._in = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self._a = [a["href"], ""]
        elif tag == "img" and self._a is not None and a.get("alt"):
            self._a[1] += " " + a["alt"]
        elif tag in ("title", "h1"):
            self._in = tag

    def handle_endtag(self, tag):
        if tag == "a" and self._a is not None:
            self.link.append((self._a[0], re.sub(r"\s+", " ", self._a[1]).strip()))
            self._a = None
        elif tag == self._in:
            self._in = None

    def handle_data(self, data):
        if self._a is not None:
            self._a[1] += data
        if self._in == "title":
            self.titolo += data
        elif self._in == "h1" and len(self.h1) < 200:
            self.h1 += data


def leggi_pagina(url: str, contenuto: bytes | None = None) -> dict:
    """Titolo della pagina e link assoluti (senza frammenti) con il loro testo."""
    html = (contenuto if contenuto is not None else _scarica(url, LIMITE_PAGINA)).decode("utf-8", "replace")
    lettore = _Lettore()
    lettore.feed(html)
    link = []
    for href, testo in lettore.link:
        assoluto = urllib.parse.urljoin(url, href.strip())
        assoluto = urllib.parse.urldefrag(assoluto)[0]
        if assoluto.startswith(("http://", "https://")):
            link.append((assoluto, testo))
    titolo = re.sub(r"\s+", " ", lettore.h1 or lettore.titolo).strip()
    titolo = re.split(r"\s+[|–—-]\s+(?:vic firth|zildjian|pas|percussive arts society)\b", titolo, flags=re.I)[0]
    return {"titolo": titolo, "link": link}


def _e_pdf(url: str) -> bool:
    return urllib.parse.urlsplit(url).path.lower().endswith(".pdf")


_RE_TESTO_VUOTO = re.compile(r"^(?:click|download|scarica|here|qui|pdf|printable|print|free|get|the|a|of|this|"
                             r"lesson|poster|high|resolution|to|\W|\d)*$", re.I)


def nome_da_url(url: str) -> str:
    nome = Path(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).stem
    nome = re.sub(r"[_+]+", " ", nome)
    nome = re.sub(r"(?<!\d)-|-(?!\d)", " ", nome)   # «Lesson-3-Rock» → «Lesson 3 Rock», ma «1-2» resta
    return re.sub(r"\s+", " ", nome).strip()


_RE_INVITO = re.compile(r"^(?:(?:click|tap)\s+here\s+(?:to\s+)?|download\s+|scarica\s+|get\s+)+"
                        r"(?:(?:a|the|your)\s+)?(?:(?:free|printable|high[- ]resolution|hi[- ]res)\s*,?\s+)*"
                        r"(?:pdf\s+)?(?:(?:of|for)\s+)?(?:(?:this|the)\s+)?", re.I)


def _bello(t: str) -> str:
    import html
    t = html.unescape(html.unescape(t))   # «&amp;amp;» di WordPress
    t = re.sub(r"\(?\bpdf\b\)?", " ", t, flags=re.I).replace('"', " ").replace("“", " ").replace("”", " ")
    t = re.sub(r"\s+", " ", t).strip(" :-–—'!.,")
    # «Introduction from» (il resto del titolo stava fuori dal link)
    t = re.sub(r"\s+(?:from|of|to|for|by|da|di|per)$", "", t, flags=re.I)
    lettere = [c for c in t if c.isalpha()]
    if lettere and sum(c.isupper() for c in lettere) > len(lettere) * 0.8:
        t = t.title()
    return t


def _titolo(testo_link: str, titolo_pagina: str, url: str) -> tuple[str, int]:
    """Il testo del link se dice qualcosa («Click here to download Lesson 5…» → «Lesson 5…»),
    altrimenti il titolo della pagina, altrimenti il nome del file. Con il titolo dà quanto è
    affidabile (2 testo del link, 1 titolo della pagina, 0 nome del file)."""
    t = re.sub(r"\s+", " ", testo_link or "").strip()
    file = nome_da_url(url)
    file_parlante = len(re.findall(r"[A-Za-z]{3,}", file)) >= 2
    t = _bello(_RE_INVITO.sub("", t))
    # «Download Music Notation Here»: il link rimanda a un altro file, il nome del file dice di più
    if re.search(r"\b(here|qui)\b", t, re.I) and file_parlante:
        return file[:140], 1
    if t and not _RE_TESTO_VUOTO.match(t):
        # «Rudiments» quando la pagina si chiama «International Drum Rudiments»: meglio il titolo della pagina
        parole_pagina = set(classifica.normalizza(titolo_pagina or "").split())
        if parole_pagina and set(classifica.normalizza(t).split()) <= parole_pagina:
            return _bello(titolo_pagina)[:140], 2
        return t[:140], 2
    if titolo_pagina and not _RE_TESTO_VUOTO.match(titolo_pagina):
        return _bello(titolo_pagina)[:140], 1
    return file[:140], 0


def voce(url: str, testo_link: str, pagina: str | None, titolo_pagina: str, fonte: dict) -> dict:
    titolo, qualita = _titolo(testo_link, titolo_pagina, url)
    testi = [titolo, titolo_pagina, nome_da_url(url)]
    rud = classifica.rudimento(*testi)
    gen = classifica.genere(*testi)
    categoria = fonte["categoria"]
    if fonte["id"] == FONTE_INDIRIZZO["id"]:
        # per un indirizzo qualsiasi la categoria la suggerisce il contenuto
        categoria = "Set" if gen else "Rudimenti" if rud else categoria
    return {
        "url": url, "titolo": titolo, "fonte": fonte["id"], "nome_fonte": fonte["nome"],
        "pagina": pagina, "titolo_pagina": _bello(titolo_pagina) if titolo_pagina else None, "file": nome_da_url(url) + ".pdf",
        "categoria": categoria, "rudimento": rud, "genere": gen, "etichette": classifica.etichette(*testi),
        "qualita": qualita,
    }


# ---------------------------------------------------------------- catalogo

def _file_catalogo() -> Path:
    cartella = libreria.radice() / ".web"
    cartella.mkdir(exist_ok=True)
    return cartella / "catalogo.json"


_blocco = threading.Lock()


def leggi_catalogo() -> dict:
    f = _file_catalogo()
    try:
        dati = json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        dati = {}
    dati.setdefault("pdf", [])
    dati.setdefault("fonti", {})
    return dati


def _salva_catalogo(dati: dict) -> None:
    libreria.scrivi_json(_file_catalogo(), dati)


def _aggiungi_al_catalogo(id_fonte: str, voci: list[dict], sostituisci: bool, errori: list[str]) -> None:
    with _blocco:
        dati = leggi_catalogo()
        if sostituisci:
            dati["pdf"] = [v for v in dati["pdf"] if v["fonte"] != id_fonte]
        presenti = {v["url"] for v in dati["pdf"]}
        for v in voci:
            if v["url"] not in presenti:
                dati["pdf"].append(v)
                presenti.add(v["url"])
        info = dati["fonti"].setdefault(id_fonte, {})
        info["aggiornato"] = libreria.adesso()
        info["n"] = sum(1 for v in dati["pdf"] if v["fonte"] == id_fonte)
        info["errori"] = errori[:5]
        _salva_catalogo(dati)


def esplora_fonte(fonte: dict, avanzamento=None) -> tuple[list[dict], list[str]]:
    """Visita le pagine di una fonte (e le sottopagine sotto `segui`) e restituisce i PDF trovati."""
    trovati: dict[str, dict] = {}
    errori: list[str] = []
    for d in fonte.get("diretti", []):
        trovati[d["url"]] = voce(d["url"], d["titolo"], None, "", fonte)
    da_visitare = list(fonte["inizio"])
    visitate: set[str] = set()
    prima = True
    while da_visitare:
        url = da_visitare.pop(0)
        if url in visitate or len(visitate) >= 80:
            continue
        visitate.add(url)
        if avanzamento:
            avanzamento(url, len(visitate), len(visitate) + len(da_visitare))
        try:
            pagina = leggi_pagina(url)
        except Errore as e:
            errori.append(str(e))
            continue
        for link, testo in pagina["link"]:
            if _e_pdf(link):
                nuova = voce(link, testo, url, pagina["titolo"], fonte)
                # lo stesso PDF linkato più volte (un'icona senza testo, poi «Download Lesson 5…»): tengo il titolo migliore
                if link not in trovati or nuova["qualita"] > trovati[link].get("qualita", 0):
                    trovati[link] = nuova
            elif prima and fonte.get("segui"):
                p = urllib.parse.urlsplit(link)
                inizio = urllib.parse.urlsplit(fonte["inizio"][0])
                if p.netloc == inizio.netloc and p.path.startswith(fonte["segui"]) and link not in visitate:
                    da_visitare.append(link)
        if url == fonte["inizio"][-1]:
            prima = False
    return list(trovati.values()), errori


class Aggiornamento:
    """Aggiorna il catalogo di una o più fonti in un thread a parte."""

    def __init__(self, fonti: list[dict]):
        self.fonti = fonti
        self.stato = "in_corso"
        self.fonte = None
        self.pagina = None
        self.fatte = 0
        self.trovati = 0
        self.errori: list[str] = []
        self.fermare = False
        self.thread = threading.Thread(target=self._esegui, daemon=True, name="web-catalogo")

    def info(self) -> dict:
        return {"stato": self.stato, "fonte": self.fonte, "pagina": self.pagina, "fatte": self.fatte,
                "totale": len(self.fonti), "trovati": self.trovati, "errori": self.errori[-5:]}

    def _esegui(self):
        try:
            for f in self.fonti:
                if self.fermare:
                    break
                self.fonte = f["nome"]

                def avanzamento(url, n, tot):
                    self.pagina = url
                    if self.fermare:
                        raise _Fermato()
                voci, errori = esplora_fonte(f, avanzamento)
                self.errori += errori
                self.trovati += len(voci)
                # se la fonte non risponde affatto, tengo quel che c'era
                _aggiungi_al_catalogo(f["id"], voci, sostituisci=bool(voci), errori=errori)
                self.fatte += 1
            self.stato = "fermato" if self.fermare else "finito"
        except _Fermato:
            self.stato = "fermato"
        except Exception as e:
            log.exception("Aggiornamento del catalogo non riuscito")
            self.errori.append(str(e))
            self.stato = "errore"


class _Fermato(Exception):
    pass


_lavoro: Aggiornamento | None = None


def aggiorna(ids: list[str] | None = None) -> dict:
    global _lavoro
    fonti = [f for f in FONTI if not ids or f["id"] in ids]
    if not fonti:
        raise Errore("Nessuna fonte scelta.")
    with _blocco:
        if _lavoro and _lavoro.stato == "in_corso":
            return _lavoro.info()
        _lavoro = Aggiornamento(fonti)
        _lavoro.thread.start()
        return _lavoro.info()


def ferma() -> None:
    if _lavoro:
        _lavoro.fermare = True


def stato() -> dict | None:
    return _lavoro.info() if _lavoro else None


# ---------------------------------------------------------------- ricerca e download

def _scaricati() -> dict[str, str]:
    """url del PDF → id del libro, per i PDF già scaricati."""
    return {l["fonte"]["url"]: l["id"] for l in libreria.libri() if isinstance(l.get("fonte"), dict)
            and l["fonte"].get("url")}


def cerca(testo: str = "", categoria: str | None = None, genere: str | None = None,
          rudimento: str | None = None, fonte: str | None = None) -> list[dict]:
    dati = leggi_catalogo()
    scaricati = _scaricati()
    parole = classifica.normalizza(testo).split() if testo else []
    risultato = []
    for v in dati["pdf"]:
        if categoria and v["categoria"] != categoria:
            continue
        if genere and v.get("genere") != genere:
            continue
        if rudimento and v.get("rudimento") != rudimento:
            continue
        if fonte and v["fonte"] != fonte:
            continue
        if parole:
            pagliaio = classifica.normalizza(" ".join(str(x) for x in [
                v["titolo"], v.get("titolo_pagina") or "", v["file"], v["nome_fonte"], v.get("genere") or "",
                v.get("rudimento") or "", " ".join(v.get("etichette", []))]))
            if not all(p in pagliaio or p in pagliaio.replace(" ", "") for p in parole):
                continue
        risultato.append({**v, "libro": scaricati.get(v["url"])})
    risultato.sort(key=lambda v: (v["nome_fonte"], v["titolo"].lower()))
    return risultato


def da_indirizzo(url: str) -> list[dict]:
    """Un indirizzo incollato: se è un PDF lo propone, se è una pagina propone i PDF a cui rimanda."""
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    fonte = {**FONTE_INDIRIZZO, "nome": urllib.parse.urlsplit(url).netloc or "Indirizzo"}
    contenuto = None if _e_pdf(url) else _scarica(url, LIMITE_PDF)
    if contenuto is None or b"%PDF" in contenuto[:1024]:
        voci = [voce(url, "", None, "", fonte)]
    else:
        pagina = leggi_pagina(url, contenuto)
        per_link: dict[str, dict] = {}
        for link, testo in pagina["link"]:
            if _e_pdf(link):
                nuova = voce(link, testo, url, pagina["titolo"], fonte)
                if link not in per_link or nuova["qualita"] > per_link[link]["qualita"]:
                    per_link[link] = nuova
        voci = list(per_link.values())
        if not voci:
            raise Errore("In questa pagina non ho trovato link a file PDF.")
    _aggiungi_al_catalogo("indirizzo", voci, sostituisci=False, errori=[])
    scaricati = _scaricati()
    return [{**v, "libro": scaricati.get(v["url"])} for v in voci]


def scarica(url: str, categoria: str | None = None, titolo: str | None = None) -> dict:
    """Scarica un PDF del catalogo (o un indirizzo diretto) nella libreria."""
    gia = _scaricati().get(url)
    if gia:
        return libreria.libro(gia)
    dati = leggi_catalogo()
    v = next((x for x in dati["pdf"] if x["url"] == url), None)
    if v is None:
        v = voce(url, "", None, "", {**FONTE_INDIRIZZO, "nome": urllib.parse.urlsplit(url).netloc})
    contenuto = _scarica(url, LIMITE_PDF)
    if not contenuto.lstrip()[:1024].startswith(b"%PDF") and b"%PDF" not in contenuto[:1024]:
        raise Errore("Il file scaricato non è un PDF (forse il sito chiede di accedere o ha cambiato indirizzo).")
    categoria = categoria if categoria in libreria.CATEGORIE else v["categoria"]
    l = libreria.aggiungi_pdf(io.BytesIO(contenuto), v["file"] if v["file"].lower().endswith(".pdf")
                              else v["file"] + ".pdf", categoria)
    titolo = (titolo or v["titolo"] or "").strip()
    return libreria.segna_fonte(l["id"], {"url": url, "sito": v["nome_fonte"], "pagina": v.get("pagina"),
                                          "scaricato": libreria.adesso()},
                                titolo=titolo or None)


def fonti_pubbliche() -> list[dict]:
    dati = leggi_catalogo()
    return [{"id": f["id"], "nome": f["nome"], "sito": f["sito"], "descrizione": f["descrizione"],
             "categoria": f["categoria"], "indirizzo": f["inizio"][0],
             "aggiornato": dati["fonti"].get(f["id"], {}).get("aggiornato"),
             "n": dati["fonti"].get(f["id"], {}).get("n", 0),
             "errori": dati["fonti"].get(f["id"], {}).get("errori", [])} for f in FONTI]

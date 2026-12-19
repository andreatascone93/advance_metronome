"""Programmi di studio e registro delle sessioni.

Stanno nella cartella della libreria, così si spostano con lei (anche in iCloud Drive):

    Libreria/_Studio/
      programmi.json                 i programmi salvati (sequenze di blocchi)
      sessioni/AAAA-MM/<id>.json     una sessione di studio per file
"""

from __future__ import annotations

import json
import re
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import libreria

CARTELLA = "_Studio"
MODI = ("fisso", "rampa", "blocchi")
SUDDIVISIONI = (1, 2, 3, 4, 6, 8)

_blocco = threading.RLock()


def cartella() -> Path:
    c = libreria.radice() / CARTELLA
    (c / "sessioni").mkdir(parents=True, exist_ok=True)
    return c


def _intero(v, minimo: int, massimo: int, predefinito: int) -> int:
    try:
        return max(minimo, min(massimo, int(round(float(v)))))
    except (TypeError, ValueError):
        return predefinito


def _numero(v, minimo: float, massimo: float, predefinito: float) -> float:
    try:
        return max(minimo, min(massimo, float(v)))
    except (TypeError, ValueError):
        return predefinito


# ---------------------------------------------------------------- blocchi e programmi

def pulisci_blocco(b: dict) -> dict:
    """Un blocco di studio con valori sempre validi (quello che arriva dall'interfaccia può essere incompleto)."""
    b = b or {}
    es = b.get("esercizio") or None
    if es and not (isinstance(es, dict) and es.get("libro") and es.get("id")):
        es = None
    modo = b.get("modo") if b.get("modo") in MODI else "fisso"
    sudd = _intero(b.get("suddivisione"), 1, 8, 1)
    if sudd not in SUDDIVISIONI:
        sudd = 1
    pulito = {
        "esercizio": {"libro": str(es["libro"]), "id": str(es["id"])} if es else None,
        "titolo": str(b.get("titolo") or "")[:160],
        "modo": modo,
        "bpm": _intero(b.get("bpm"), 20, 400, 80),
        "battiti": _intero(b.get("battiti"), 1, 16, 4),
        "suddivisione": sudd,
        "accento": bool(b.get("accento", True)),
        "griglia": _intero(b.get("griglia"), 1, 8, 4) if _intero(b.get("griglia"), 1, 8, 4) in SUDDIVISIONI else 4,
        "attacco": _intero(b.get("attacco"), 0, 4, 1),                 # battute di click prima di iniziare
        "click_si": _intero(b.get("click_si"), 1, 64, 4),              # click alternato: battute con click…
        "click_no": _intero(b.get("click_no"), 0, 64, 0),              # …e battute senza (0 = sempre acceso)
        "durata_tipo": b.get("durata_tipo") if b.get("durata_tipo") in ("minuti", "battute") else "minuti",
        "durata": _numero(b.get("durata"), 0.1, 240, 5),
        # rampa (endurance): dal bpm al bpm_fine, +passo ogni N battute, eventualmente ritorno
        "bpm_fine": _intero(b.get("bpm_fine"), 20, 400, 120),
        "passo": _intero(b.get("passo"), 1, 50, 4),
        "ogni_battute": _intero(b.get("ogni_battute"), 1, 128, 4),
        "andata_ritorno": bool(b.get("andata_ritorno", False)),
        "tieni_battute": _intero(b.get("tieni_battute"), 0, 512, 0),
        # blocchi con pause
        "ripetizioni": _intero(b.get("ripetizioni"), 1, 50, 4),
        "suona_battute": _intero(b.get("suona_battute"), 1, 512, 16),
        "pausa_secondi": _intero(b.get("pausa_secondi"), 0, 600, 30),
        "passo_ripetizione": _intero(b.get("passo_ripetizione"), -50, 50, 0),
    }
    return pulito


def _file_programmi() -> Path:
    return cartella() / "programmi.json"


def programmi() -> list[dict]:
    try:
        return json.loads(_file_programmi().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def salva_programma(dati: dict, id_prog: str | None = None) -> dict:
    nome = re.sub(r"\s+", " ", str(dati.get("nome") or "")).strip()[:120]
    if not nome:
        raise libreria.Errore("Dai un nome al programma.")
    blocchi = [pulisci_blocco(b) for b in (dati.get("blocchi") or [])]
    if not blocchi:
        raise libreria.Errore("Il programma non ha blocchi.")
    with _blocco:
        tutti = programmi()
        esistente = next((p for p in tutti if p["id"] == id_prog), None) if id_prog else None
        if id_prog and not esistente:
            raise KeyError(id_prog)
        p = esistente or {"id": libreria.nuovo_id(), "creato": libreria.adesso()}
        p.update({"nome": nome, "blocchi": blocchi, "pausa_tra_blocchi": _intero(dati.get("pausa_tra_blocchi"), 0, 600, 20),
                  "modificato": libreria.adesso()})
        if not esistente:
            tutti.append(p)
        tutti.sort(key=lambda x: x["nome"].lower())
        libreria.scrivi_json(_file_programmi(), tutti)
        return p


def elimina_programma(id_prog: str) -> None:
    with _blocco:
        tutti = programmi()
        if not any(p["id"] == id_prog for p in tutti):
            raise KeyError(id_prog)
        libreria.scrivi_json(_file_programmi(), [p for p in tutti if p["id"] != id_prog])


# ---------------------------------------------------------------- sessioni (registro)

ID_VALIDO = re.compile(r"^[a-z0-9]{8,32}$")


def _pulisci_analisi(a) -> dict | None:
    if not isinstance(a, dict):
        return None
    pulita = {}
    for k in ("colpi", "attesi", "mancati", "extra"):
        if k in a:
            pulita[k] = _intero(a[k], 0, 10**6, 0)
    for k in ("media_ms", "dev_ms", "entro_10", "entro_20", "entro_30", "deriva_ms_min",
              "media_db", "dev_db", "contrasto_accenti_db", "griglia_ms"):
        if a.get(k) is not None:
            pulita[k] = round(_numero(a[k], -10**5, 10**5, 0), 2)
    if isinstance(a.get("per_posizione"), list):
        pulita["per_posizione"] = [
            {"pos": _intero(p.get("pos"), 0, 512, 0), "n": _intero(p.get("n"), 0, 10**6, 0),
             "media_ms": round(_numero(p.get("media_ms"), -1000, 1000, 0), 1),
             "db": round(_numero(p.get("db"), -120, 20, -60), 1)}
            for p in a["per_posizione"][:64] if isinstance(p, dict)]
    if isinstance(a.get("campioni"), list):
        pulita["campioni"] = [[_intero(c[0], 0, 10**8, 0), _intero(c[1], -10**5, 10**5, 0), _intero(c[2], -120, 20, -60)]
                              for c in a["campioni"][:4000] if isinstance(c, (list, tuple)) and len(c) == 3]
    if "suddivisione" in a:
        pulita["suddivisione"] = _intero(a["suddivisione"], 1, 8, 4)
    pulita["con_ritmo"] = bool(a.get("con_ritmo"))
    return pulita


def _pulisci_voce(v: dict) -> dict:
    es = v.get("esercizio") or None
    if es and not (isinstance(es, dict) and es.get("libro") and es.get("id")):
        es = None
    return {
        "esercizio": {"libro": str(es["libro"]), "id": str(es["id"])} if es else None,
        "titolo": str(v.get("titolo") or "")[:160],
        "modo": v.get("modo") if v.get("modo") in MODI else "fisso",
        "bpm_inizio": _intero(v.get("bpm_inizio"), 0, 400, 0),
        "bpm_fine": _intero(v.get("bpm_fine"), 0, 400, 0),
        "bpm_max": _intero(v.get("bpm_max"), 0, 400, 0),
        "battute": _intero(v.get("battute"), 0, 10**6, 0),
        "durata_s": _intero(v.get("durata_s"), 0, 86400, 0),
        "completato": bool(v.get("completato")),
        "analisi": _pulisci_analisi(v.get("analisi")),
    }


def _percorso_sessione(id_sess: str, inizio: str) -> Path:
    mese = inizio[:7] if re.match(r"^\d{4}-\d{2}", inizio or "") else datetime.now().strftime("%Y-%m")
    return cartella() / "sessioni" / mese / f"{id_sess}.json"


def _trova_file_sessione(id_sess: str) -> Path | None:
    for f in (cartella() / "sessioni").glob(f"*/{id_sess}.json"):
        return f
    return None


def salva_sessione(dati: dict) -> dict:
    """Crea o aggiorna una sessione. L'id lo sceglie l'interfaccia, così si può salvare più volte la stessa."""
    id_sess = str(dati.get("id") or "")
    if not ID_VALIDO.match(id_sess):
        raise libreria.Errore("Id della sessione non valido.")
    inizio = str(dati.get("inizio") or libreria.adesso())[:25]
    voci = [_pulisci_voce(v) for v in (dati.get("blocchi") or []) if isinstance(v, dict)]
    sessione = {
        "id": id_sess,
        "inizio": inizio,
        "fine": str(dati.get("fine") or libreria.adesso())[:25],
        "durata_s": _intero(dati.get("durata_s"), 0, 86400, sum(v["durata_s"] for v in voci)),
        "programma": ({"id": str(dati["programma"].get("id") or ""), "nome": str(dati["programma"].get("nome") or "")[:120]}
                      if isinstance(dati.get("programma"), dict) else None),
        "blocchi": voci,
        "note": str(dati.get("note") or "")[:4000],
        "conclusa": bool(dati.get("conclusa")),
    }
    with _blocco:
        vecchio = _trova_file_sessione(id_sess)
        if vecchio:
            precedente = json.loads(vecchio.read_text(encoding="utf-8"))
            sessione["inizio"] = precedente.get("inizio", inizio)
            if not dati.get("note") and precedente.get("note"):
                sessione["note"] = precedente["note"]
            file = vecchio
        else:
            file = _percorso_sessione(id_sess, sessione["inizio"])
            file.parent.mkdir(parents=True, exist_ok=True)
        libreria.scrivi_json(file, sessione)
    return sessione


def aggiorna_note(id_sess: str, note: str) -> dict:
    with _blocco:
        f = _trova_file_sessione(id_sess)
        if not f:
            raise KeyError(id_sess)
        s = json.loads(f.read_text(encoding="utf-8"))
        s["note"] = str(note or "")[:4000]
        libreria.scrivi_json(f, s)
        return s


def elimina_sessione(id_sess: str) -> None:
    with _blocco:
        f = _trova_file_sessione(id_sess)
        if not f:
            raise KeyError(id_sess)
        f.unlink()


def sessioni(esercizio: tuple[str, str] | None = None) -> list[dict]:
    """Tutte le sessioni, dalla più recente."""
    risultato = []
    for f in (cartella() / "sessioni").glob("*/*.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if esercizio:
            if not any(v.get("esercizio") and (v["esercizio"]["libro"], v["esercizio"]["id"]) == esercizio
                       for v in s.get("blocchi", [])):
                continue
        risultato.append(s)
    risultato.sort(key=lambda s: s.get("inizio", ""), reverse=True)
    return risultato


def _giorno(s: dict) -> str:
    return (s.get("inizio") or "")[:10]


def riepilogo(oggi: date | None = None) -> dict:
    """Numeri per la pagina del registro: minuti, giorni di fila, calendario delle ultime settimane."""
    oggi = oggi or date.today()
    tutte = sessioni()
    minuti_per_giorno: dict[str, float] = defaultdict(float)
    for s in tutte:
        minuti_per_giorno[_giorno(s)] += s.get("durata_s", 0) / 60
    inizio_settimana = oggi - timedelta(days=oggi.weekday())
    settimana = sum(m for g, m in minuti_per_giorno.items() if g >= inizio_settimana.isoformat())
    # giorni di fila con almeno un minuto di studio (oggi può ancora mancare)
    fila, g = 0, oggi
    if minuti_per_giorno.get(g.isoformat(), 0) < 1:
        g -= timedelta(days=1)
    while minuti_per_giorno.get(g.isoformat(), 0) >= 1:
        fila += 1
        g -= timedelta(days=1)
    # calendario: 16 settimane, da lunedì
    primo = inizio_settimana - timedelta(weeks=15)
    calendario = []
    for i in range(16 * 7):
        d = primo + timedelta(days=i)
        calendario.append({"giorno": d.isoformat(), "minuti": round(minuti_per_giorno.get(d.isoformat(), 0)),
                           "futuro": d > oggi})
    return {
        "sessioni": len(tutte),
        "minuti_totali": round(sum(minuti_per_giorno.values())),
        "minuti_settimana": round(settimana),
        "giorni_di_fila": fila,
        "calendario": calendario,
    }


def progressi(id_libro: str, id_es: str) -> list[dict]:
    """Per un esercizio: un punto per sessione, dal più vecchio, con bpm, minuti e precisione."""
    punti = []
    for s in reversed(sessioni((id_libro, id_es))):
        voci = [v for v in s["blocchi"] if v.get("esercizio") and
                (v["esercizio"]["libro"], v["esercizio"]["id"]) == (id_libro, id_es)]
        if not voci:
            continue
        analisi = [v["analisi"] for v in voci if v.get("analisi") and v["analisi"].get("colpi")]
        colpi = sum(a["colpi"] for a in analisi)
        punto = {
            "sessione": s["id"], "inizio": s["inizio"], "giorno": _giorno(s),
            "bpm_max": max(v["bpm_max"] for v in voci),
            "minuti": round(sum(v["durata_s"] for v in voci) / 60, 1),
        }
        if colpi:
            # media pesata sul numero di colpi
            for k in ("dev_ms", "media_ms", "entro_20", "dev_db"):
                vals = [(a[k], a["colpi"]) for a in analisi if a.get(k) is not None]
                if vals:
                    punto[k] = round(sum(v * n for v, n in vals) / sum(n for _, n in vals), 1)
            punto["colpi"] = colpi
        punti.append(punto)
    return punti

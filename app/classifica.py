"""Riconosce dal testo (titoli, intestazioni, titolo del libro) il rudimento, il genere e il tipo
di un esercizio. Parole chiave in inglese e in italiano, come nei libri di batteria."""

from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------- generi

GENERI = [
    "Rock", "Pop", "Funk", "Jazz", "Swing", "Shuffle", "Blues", "R&B e soul", "Hip hop", "Gospel",
    "Disco", "Fusion", "Metal", "Punk", "Reggae e ska", "Afro-cubano", "Brasiliano", "Calypso e soca",
    "Second line", "Afro", "Country", "Marcia", "Valzer", "Drum and bass",
]

_PAROLE_GENERI = {
    "Rock": ["rock", "hard rock", "rock and roll", "rock'n'roll", "rock n roll"],
    "Pop": ["pop"],
    "Funk": ["funk", "funky"],
    "Jazz": ["jazz", "bebop", "be-bop", "be bop", "comping", "ride pattern", "big band"],
    "Swing": ["swing"],
    "Shuffle": ["shuffle"],
    "Blues": ["blues"],
    "R&B e soul": ["r&b", "r & b", "rhythm and blues", "soul", "motown", "neo soul"],
    "Hip hop": ["hip hop", "hip-hop", "hiphop", "rap"],
    "Gospel": ["gospel", "chops"],
    "Disco": ["disco"],
    "Fusion": ["fusion"],
    "Metal": ["metal", "blast beat", "thrash"],
    "Punk": ["punk"],
    "Reggae e ska": ["reggae", "one drop", "one-drop", "ska", "rocksteady", "steppers"],
    "Afro-cubano": ["afro-cuban", "afro cuban", "afrocuban", "afro-cubano", "afrocubano", "mambo", "cha-cha",
                    "cha cha", "chachacha", "cha-cha-cha", "rumba", "guaguanco", "mozambique", "songo", "nanigo",
                    "bembe", "cascara", "clave", "son montuno", "bolero", "merengue", "latin", "latino", "salsa"],
    "Brasiliano": ["samba", "bossa", "bossa nova", "baiao", "partido alto", "maracatu", "frevo", "batucada",
                   "brazilian", "brasiliano", "brasil"],
    "Calypso e soca": ["calypso", "soca"],
    "Second line": ["second line", "new orleans", "street beat"],
    "Afro": ["afrobeat", "afro beat", "african", "africano", "highlife"],
    "Country": ["country", "train beat", "two-step", "two step", "bluegrass"],
    "Marcia": ["march", "marcia", "marching", "cadence"],
    "Valzer": ["waltz", "valzer"],
    "Drum and bass": ["drum and bass", "drum'n'bass", "drum n bass", "jungle", "breakbeat", "break beat"],
}

# ---------------------------------------------------------------- rudimenti (nomi PAS di rudimenti.py)

_NUMERI_RULLI = {
    5: ("five", "cinque"), 6: ("six", "sei"), 7: ("seven", "sette"), 9: ("nine", "nove"), 10: ("ten", "dieci"),
    11: ("eleven", "undici"), 13: ("thirteen", "tredici"), 15: ("fifteen", "quindici"), 17: ("seventeen", "diciassette"),
}

_PAROLE_RUDIMENTI: dict[str, list[str]] = {
    "Single Stroke Roll": ["single stroke roll", "single strokes", "single stroke", "colpi singoli",
                           "rullo a colpi singoli", "rullo di colpi singoli"],
    "Single Stroke Four": ["single stroke four"],
    "Single Stroke Seven": ["single stroke seven"],
    "Multiple Bounce Roll": ["multiple bounce", "buzz roll", "press roll", "rullo pressato", "rullo a pressione",
                             "closed roll", "orchestral roll"],
    "Triple Stroke Roll": ["triple stroke", "french roll", "colpi tripli"],
    "Double Stroke Open Roll": ["double stroke roll", "double stroke open roll", "double strokes", "double stroke",
                                "colpi doppi", "doppi colpi", "rullo a colpi doppi", "long roll", "open roll",
                                "mama dada", "mama-dada"],
    "Single Paradiddle": ["single paradiddle", "paradiddle", "paradiddles", "paradiddle singolo"],
    "Double Paradiddle": ["double paradiddle", "paradiddle doppio", "doppio paradiddle"],
    "Triple Paradiddle": ["triple paradiddle", "paradiddle triplo", "triplo paradiddle"],
    "Single Paradiddle-diddle": ["paradiddle-diddle", "paradiddle diddle", "paradiddlediddle", "paradiddle-diddles"],
    "Flam": ["flam", "flams"],
    "Flam Accent": ["flam accent", "flam accents"],
    "Flam Tap": ["flam tap", "flam taps"],
    "Flamacue": ["flamacue", "flam a cue"],
    "Flam Paradiddle": ["flam paradiddle", "flamadiddle", "flam paradiddles"],
    "Single Flammed Mill": ["flammed mill", "flam mill"],
    "Flam Paradiddle-diddle": ["flam paradiddle-diddle", "flam paradiddle diddle"],
    "Pataflafla": ["pataflafla", "pata-fla-fla", "pata fla fla"],
    "Swiss Army Triplet": ["swiss army triplet", "swiss triplet", "swiss army"],
    "Inverted Flam Tap": ["inverted flam tap"],
    "Flam Drag": ["flam drag"],
    "Drag": ["drag", "drags", "ruff", "ruffs", "three-stroke ruff", "three stroke ruff", "3-stroke ruff", "acciaccatura doppia"],
    "Single Drag Tap": ["single drag tap", "single drag"],
    "Double Drag Tap": ["double drag tap", "double drag"],
    "Lesson 25": ["lesson 25", "lesson twenty-five", "lesson twenty five"],
    "Single Dragadiddle": ["dragadiddle", "drag-a-diddle"],
    "Drag Paradiddle #1": ["drag paradiddle #1", "drag paradiddle no. 1", "drag paradiddle 1", "drag paradiddle number 1"],
    "Drag Paradiddle #2": ["drag paradiddle #2", "drag paradiddle no. 2", "drag paradiddle 2", "drag paradiddle number 2"],
    "Single Ratamacue": ["single ratamacue", "ratamacue", "ratamacues"],
    "Double Ratamacue": ["double ratamacue"],
    "Triple Ratamacue": ["triple ratamacue"],
}
for _n, (_en, _it) in _NUMERI_RULLI.items():
    _nome = f"{_en.capitalize()} Stroke Roll"
    _PAROLE_RUDIMENTI[_nome] = [f"{_en} stroke roll", f"{_en}-stroke roll", f"{_n} stroke roll", f"{_n}-stroke roll",
                                f"rullo a {_n} colpi", f"rullo di {_n} colpi", f"rullo a {_it} colpi", f"rullo di {_it}"]

# ---------------------------------------------------------------- tipo di esercizio (etichette)

_PAROLE_ETICHETTE = {
    "groove": ["groove", "grooves", "beat", "beats", "time pattern", "ritmo", "ritmi", "pattern di batteria"],
    "fill": ["fill", "fills", "fill-in", "fill in", "break", "breaks", "stacco", "stacchi"],
    "solo": ["solo", "soli", "solos", "soloing"],
    "coordinazione": ["coordination", "coordinazione", "independence", "indipendenza", "ostinato", "ostinati"],
    "lettura": ["reading", "lettura", "solfeggio", "syncopation", "sincopi", "sincopato", "sincope"],
    "accenti": ["accent", "accents", "accenti", "accentato", "accentati"],
    "sticking": ["sticking", "stickings", "diteggiatura", "diteggiature"],
    "dinamica": ["dynamics", "dinamica", "sound-level", "sound level", "two sound", "ghost", "ghost note", "ghost notes"],
    "terzine": ["triplet", "triplets", "terzina", "terzine"],
    "sedicesimi": ["sixteenth", "sixteenths", "16th", "16ths", "semicrome", "sedicesimi"],
    "ottavi": ["eighth note", "eighth notes", "eighths", "8th notes", "crome", "ottavi"],
    "spazzole": ["brush", "brushes", "spazzole"],
    "doppia cassa": ["double bass", "double pedal", "doppia cassa", "doppio pedale"],
    "rullo": ["roll", "rolls", "rullo", "rulli"],
    "lineare": ["linear", "lineare"],
    "tempi dispari": ["odd time", "odd meter", "odd meters", "tempi dispari", "5/4", "7/4", "7/8", "5/8", "9/8"],
    "tecnica": ["technique", "tecnica", "moeller", "free stroke", "full stroke", "downstroke", "upstroke"],
}


def normalizza(testo: str) -> str:
    t = unicodedata.normalize("NFKD", testo)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = t.replace("’", "'").replace("–", " ").replace("—", " ").replace("-", " ").replace("_", " ")
    # errori di lettura frequenti nelle scansioni: «roil», «ro1l» → «roll»
    t = re.sub(r"(?<=stroke)\s*ro[il1|]{2}\b|\bro[i1|]l\b|\brol[1|]\b", lambda m: m.group(0)[:-4] + "roll" if len(m.group(0)) > 4 else "roll", t)
    return re.sub(r"\s+", " ", t).strip()


def _regex(parole: list[str]) -> re.Pattern:
    alternative = sorted({re.escape(normalizza(p)) for p in parole}, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(" + "|".join(alternative) + r")(?![a-z0-9])")


def _regex_compatta(parole: list[str]) -> re.Pattern | None:
    """Per testo letto senza spazi («SingleDrag»): solo le parole chiave lunghe, per non trovare
    «rap» dentro «paragraph»."""
    lunghe = sorted({re.escape(normalizza(p).replace(" ", "")) for p in parole if len(normalizza(p).replace(" ", "")) >= 6},
                    key=len, reverse=True)
    return re.compile("(" + "|".join(lunghe) + ")") if lunghe else None


def _cerca(rx: re.Pattern, rxc: re.Pattern | None, t: str):
    """Restituisce (posizione, lunghezza) della corrispondenza migliore o None."""
    m = rx.search(t)
    if m:
        return m.start(), len(m.group(1))
    if rxc:
        m = rxc.search(t.replace(" ", ""))
        if m:
            return 10_000 + m.start(), len(m.group(1))
    return None


_RE_GENERI = {g: (_regex(p), _regex_compatta(p)) for g, p in _PAROLE_GENERI.items()}
_RE_RUDIMENTI = {r: (_regex(p), _regex_compatta(p)) for r, p in _PAROLE_RUDIMENTI.items()}
_RE_ETICHETTE = {e: (_regex(p), _regex_compatta(p)) for e, p in _PAROLE_ETICHETTE.items()}


def rudimento(*testi: str) -> str | None:
    """Il rudimento più specifico nominato nei testi (il primo testo pesa di più)."""
    for testo in testi:
        if not testo:
            continue
        t = normalizza(testo)
        migliore, lunghezza = None, 0
        for nome, (rx, rxc) in _RE_RUDIMENTI.items():
            lung = max([len(m.group(1)) for m in rx.finditer(t)], default=0)
            if not lung and rxc:
                m = rxc.search(t.replace(" ", ""))
                lung = len(m.group(1)) if m else 0
            if lung > lunghezza:
                migliore, lunghezza = nome, lung
        if migliore:
            return migliore
    return None


def genere(*testi: str) -> str | None:
    for testo in testi:
        if not testo:
            continue
        t = normalizza(testo)
        trovati = []
        for nome, (rx, rxc) in _RE_GENERI.items():
            c = _cerca(rx, rxc, t)
            if c:
                trovati.append((c[0], -c[1], nome))
        if trovati:
            return min(trovati)[2]
    return None


def etichette(*testi: str) -> list[str]:
    t = normalizza(" ".join(x for x in testi if x))
    return [nome for nome, (rx, rxc) in _RE_ETICHETTE.items() if _cerca(rx, rxc, t)]

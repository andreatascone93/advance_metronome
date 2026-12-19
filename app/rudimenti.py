"""I 40 rudimenti internazionali della Percussive Arts Society (PAS), divisi per famiglia.

Servono come riferimento per collegare gli esercizi dei libri a un rudimento.
"""

FAMIGLIE = [
    ("Rulli", [
        "Single Stroke Roll", "Single Stroke Four", "Single Stroke Seven",
        "Multiple Bounce Roll", "Triple Stroke Roll",
        "Double Stroke Open Roll", "Five Stroke Roll", "Six Stroke Roll", "Seven Stroke Roll",
        "Nine Stroke Roll", "Ten Stroke Roll", "Eleven Stroke Roll", "Thirteen Stroke Roll",
        "Fifteen Stroke Roll", "Seventeen Stroke Roll",
    ]),
    ("Paradiddle", [
        "Single Paradiddle", "Double Paradiddle", "Triple Paradiddle", "Single Paradiddle-diddle",
    ]),
    ("Flam", [
        "Flam", "Flam Accent", "Flam Tap", "Flamacue", "Flam Paradiddle", "Single Flammed Mill",
        "Flam Paradiddle-diddle", "Pataflafla", "Swiss Army Triplet", "Inverted Flam Tap", "Flam Drag",
    ]),
    ("Drag", [
        "Drag", "Single Drag Tap", "Double Drag Tap", "Lesson 25", "Single Dragadiddle",
        "Drag Paradiddle #1", "Drag Paradiddle #2", "Single Ratamacue", "Double Ratamacue",
        "Triple Ratamacue",
    ]),
]


def elenco() -> list[dict]:
    """Tutti i rudimenti, numerati da 1 a 40 come nella tabella PAS."""
    righe, n = [], 0
    for famiglia, nomi in FAMIGLIE:
        for nome in nomi:
            n += 1
            righe.append({"numero": n, "nome": nome, "famiglia": famiglia})
    return righe


NOMI = {r["nome"] for r in elenco()}
assert len(NOMI) == 40

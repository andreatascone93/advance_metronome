# Advanced Metronome

App per studiare la batteria: una libreria dei PDF di esercizi (pad, set, rudimenti), un metronomo
programmabile con modalità di studio, il registro delle sessioni e, più avanti, la misura della
precisione dei colpi al pad. Gira sul Mac in una sua finestra e si apre anche dall'iPad sulla
stessa Wi-Fi. La veste grafica è quella di Postilla.

## Cosa c'è già (passo 1)

- **Libreria**: i PDF divisi in Pad, Set e Rudimenti. Si aggiungono trascinandoli nella finestra
  o copiandoli in `Libreria/Pad`, `Libreria/Set`, `Libreria/Rudimenti`.
- **Lettore**: sfogli il PDF e con **Segna esercizio** trascini un riquadro attorno a un esercizio.
  Gli dai un titolo, una categoria (se diversa da quella del libro), un rudimento e delle etichette.
- **Esercizi**: tutti gli esercizi segnati, con il ritaglio della pagina, filtrabili per categoria,
  etichetta, rudimento e testo.
- **Rudimenti**: i 40 rudimenti PAS, ognuno con gli esercizi che gli hai collegato.

In arrivo: metronomo e modalità di studio (passo 2), registro e progressi (passo 3),
precisione al pad dal microfono (passo 4). Le variazioni degli esercizi (diteggiature,
combinazioni di righe, cambi di figurazione) si progettano a parte.

## Installarla sul Mac

1. Scarica il repository in una cartella, per esempio `~/Advanced Metronome`.
2. Doppio clic su **Installa.command** (la prima volta: clic destro → Apri).
   Prepara Python con `uv`, crea **Advanced Metronome.app** nella cartella e un collegamento sulla Scrivania.
3. Se il Mac chiede se accettare connessioni in entrata, rispondi **Consenti**: serve per l'iPad.

Avvio di riserva: **Avvia nel browser.command** apre la stessa interfaccia nel browser.

## Dall'iPad

Con il Mac acceso e l'app aperta, apri in Safari l'indirizzo scritto in basso nel menu laterale
(per esempio `http://MacBook-Pro-di-Andrea.local:8520`). Da Condividi → Aggiungi alla schermata Home
diventa un'icona come un'app.

## Dove stanno i dati

```
Libreria/
  Pad/<Titolo>/<Titolo>.pdf     il PDF
              libro.json        id, titolo, pagine, esercizi segnati (pagina, riquadro, etichette…)
              copertina.jpg     creata dall'app
              esercizi/<id>.png il ritaglio di ogni esercizio
  Set/ …   Rudimenti/ …
  _Rimossi/                     i libri tolti dalla libreria (non vengono mai cancellati)
impostazioni.json               cartella della libreria, accesso dall'iPad
```

Le cartelle sono la fonte di verità: si possono spostare libri tra Pad, Set e Rudimenti anche dal Finder.
`Libreria/`, `impostazioni.json` e i log non vanno nel repository, che è pubblico.

## Il codice

| File | Cosa fa |
|---|---|
| `app/server.py` | pagine e API (FastAPI), porta 8520 |
| `app/finestra.py` | finestra nativa del Mac (pywebview) |
| `app/libreria.py` | cartelle, libri, esercizi segnati |
| `app/rudimenti.py` | i 40 rudimenti PAS |
| `app/impostazioni.py` | `impostazioni.json` |
| `app/templates/` | le pagine (Jinja) |
| `app/static/tema.css` | il tema di Postilla |
| `app/static/comune.js`, `lettore.js` | disegno dei PDF con pdf.js, lettore e riquadri |
| `app/static/pdfjs/` | pdf.js 6.5 (Apache-2.0) |

Sviluppo: `uv run python app/server.py` e apri http://localhost:8520. Test: `uv run pytest`.

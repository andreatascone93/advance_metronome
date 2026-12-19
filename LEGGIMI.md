# Advanced Metronome

App per studiare la batteria: una libreria dei PDF di esercizi (pad, set, rudimenti), un metronomo
programmabile con modalità di studio, il registro delle sessioni con i progressi per esercizio e la misura
della precisione dei colpi al pad dal microfono. Gira sul Mac in una sua finestra e si apre anche
dall'iPad sulla stessa Wi-Fi. La veste grafica è quella di Postilla.

## Cosa fa

- **Libreria**: i PDF divisi in Pad, Set e Rudimenti. Si aggiungono trascinandoli nella finestra
  o copiandoli in `Libreria/Pad`, `Libreria/Set`, `Libreria/Rudimenti`.
- **Lettore**: sfogli il PDF e con **Segna esercizio** trascini un riquadro attorno a un esercizio.
  Gli dai un titolo, una categoria (se diversa da quella del libro), un rudimento e delle etichette.
- **Esercizi trovati in automatico**: dal libro, *Trova gli esercizi in automatico* analizza le pagine
  (anche scansioni storte o sbiadite): trova i righi, i numeri e i titoli degli esercizi, li divide
  (anche due esercizi affiancati sulla stessa riga) e propone per ognuno titolo, rudimento, genere ed
  etichette. Nella pagina di revisione scegli quali tenere, correggi, unisci quelli divisi troppo e
  scarti il resto; quelli scelti entrano nella libreria con il loro ritaglio. Il testo lo legge Apple
  Vision, già nel Mac (niente da installare).
- **Generi**: gli esercizi per stile (rock, funk, jazz, swing, latin, afro-cubano, brasiliano…).
- **PDF dal web**: lezioni gratuite dei siti ufficiali (PAS, Vic Firth, Zildjian). L'app visita le loro
  pagine didattiche, raccoglie i PDF in un catalogo che si cerca per parola, rudimento e genere, e li
  scarica nella libreria con un tocco. Si può anche incollare l'indirizzo di un PDF o di una pagina.
  Rispetta robots.txt, fa una richiesta al secondo e non manda dati personali.
- **Esercizi**: tutti gli esercizi segnati, filtrabili. Ogni esercizio ha una **scheda** con i grafici
  dei progressi (BPM più alto e regolarità dei colpi), le sessioni fatte, un BPM obiettivo e il
  **ritmo scritto** (griglia di colpi, accenti e pause) che l'analisi usa al posto della griglia semplice.
- **Rudimenti**: i 40 rudimenti PAS, ognuno con gli esercizi che gli hai collegato.
- **Studio**: componi un programma di blocchi (esercizi o solo metronomo) e lo salvi. Per ogni blocco:
  - *Tempo fisso* per minuti o battute;
  - *Endurance (rampa)*: il metronomo sale (e se vuoi riscende) di tot BPM ogni tot battute;
  - *Blocchi con pause*: N ripetizioni di tot battute, pausa tra l'una e l'altra, BPM che può salire a ogni giro;
  - in tutti i modi il *click alternato* (tot battute con click, tot senza) e le battute di attacco.
- **Sessione**: l'esercizio a tutto schermo, il metronomo, pausa e ripresa (la battuta interrotta si
  ripete da capo), salto al blocco dopo, BPM ± al volo. Scorciatoie: spazio, frecce su/giù, T per il tap.
- **Metronomo libero**: lo stesso metronomo senza programma, con tap e click alternato.
- **Analisi dei colpi al pad**: con il microfono acceso l'app ascolta il pad (non registra niente)
  e confronta ogni colpo con il click. Alla fine di ogni blocco: anticipo/ritardo medio, dispersione,
  % di colpi entro 20 ms, deriva nel tempo, suddivisioni più storte, dinamica e contrasto degli accenti,
  colpi mancati e in più. Durante l'esercizio non si vede niente, a meno di accendere
  "mostra la precisione mentre suono".
- **Registro**: ogni sessione si salva da sola (anche se chiudi a metà), con calendario delle ultime
  16 settimane, minuti della settimana, giorni di fila e note.
- **Impostazioni**: sensibilità del microfono con prova dal vivo, calibrazione della latenza,
  accesso dall'iPad e indirizzo sicuro con Tailscale.

Le variazioni degli esercizi (diteggiature, combinazioni di righe, cambi di figurazione) si
progettano a parte.

## Per misure giuste

1. **Cuffie**: il microfono deve sentire il pad, non il click. Meglio con il filo: il Bluetooth
   aggiunge ritardo.
2. **Calibra la latenza** una volta per dispositivo (Impostazioni → Calibra, senza cuffie e con il
   volume un po' alto): l'app misura il ritardo tra il suono e il microfono e lo toglie dalle misure.
3. **Sensibilità**: con la prova dal vivo ogni colpo deve contare una volta sola, anche quelli piano.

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

Per usare il **microfono dell'iPad** Safari vuole un indirizzo `https`. In Impostazioni → iPad,
con Tailscale acceso sul Mac e sull'iPad, premi **Attiva l'indirizzo sicuro**: l'app pubblica se stessa
con `tailscale serve` sulla porta 8443 (Postilla resta sulla 443) e mostra l'indirizzo
`https://<nome-del-mac>.<rete>.ts.net:8443` da aprire sull'iPad.

## Dove stanno i dati

```
Libreria/
  Pad/<Titolo>/<Titolo>.pdf     il PDF
              libro.json        id, titolo, pagine, esercizi segnati (pagina, riquadro, etichette…)
              copertina.jpg     creata dall'app
              esercizi/<id>.png il ritaglio di ogni esercizio
              proposte.json     gli esercizi trovati in automatico, da rivedere
              .anteprime/       immagini delle pagine per la revisione
  .web/catalogo.json            il catalogo dei PDF gratuiti trovati sul web
  Set/ …   Rudimenti/ …
  _Rimossi/                     i libri tolti dalla libreria (non vengono mai cancellati)
  _Studio/programmi.json        i programmi di studio salvati
  _Studio/sessioni/AAAA-MM/     una scheda JSON per sessione (blocchi, BPM, durata, analisi, note)
impostazioni.json               cartella della libreria, accesso dall'iPad
```

Le cartelle sono la fonte di verità: si possono spostare libri tra Pad, Set e Rudimenti anche dal Finder.
Sensibilità del microfono e latenza stanno nel browser di ciascun dispositivo (Mac e iPad hanno microfoni diversi).
`Libreria/`, `impostazioni.json` e i log non vanno nel repository, che è pubblico.

## Il codice

| File | Cosa fa |
|---|---|
| `app/server.py` | pagine e API (FastAPI), porta 8520 |
| `app/finestra.py` | finestra nativa del Mac (pywebview) |
| `app/libreria.py` | cartelle, libri, esercizi segnati |
| `app/rudimenti.py` | i 40 rudimenti PAS |
| `app/pentagrammi.py` | analisi delle pagine: raddrizzamento, righi (anche a una linea), zone ed etichette |
| `app/ocr.py` | lettura del testo: Apple Vision sul Mac, RapidOCR se installato altrove |
| `app/estrazione.py` | divisione in esercizi, titoli e sezioni, proposte da rivedere |
| `app/classifica.py` | rudimento, genere ed etichette dal testo (inglese e italiano) |
| `app/web.py` | fonti gratuite, catalogo dei PDF, ricerca e download |
| `app/studio.py` | programmi, sessioni, registro e progressi |
| `app/tailscale.py` | indirizzo https con `tailscale serve` per il microfono dell'iPad |
| `app/impostazioni.py` | `impostazioni.json` |
| `app/templates/` | le pagine (Jinja) |
| `app/static/tema.css` | il tema di Postilla |
| `app/static/comune.js`, `lettore.js` | disegno dei PDF con pdf.js, lettore e riquadri |
| `app/static/metronomo.js` | motore Web Audio con programmazione anticipata, piani dei blocchi, tap |
| `app/static/studio.js`, `programma.js` | composizione dei programmi |
| `app/static/sessione.js` | la sessione: blocchi, pause, registro, analisi |
| `app/static/worklet-colpi.js` | rilevatore dei colpi (AudioWorklet): filtro, inviluppo, soglia adattiva |
| `app/static/analisi.js` | abbinamento colpi/griglia, statistiche e commenti |
| `app/static/microfono.js` | microfono, preferenze e calibrazione della latenza |
| `app/static/grafici.js` | grafici SVG della scheda esercizio |
| `app/static/proposte.js` | revisione degli esercizi trovati in automatico |
| `app/static/web.js` | pagina dei PDF dal web |
| `app/static/pdfjs/` | pdf.js 6.5 (Apache-2.0) |

Sviluppo: `uv run python app/server.py` e apri http://localhost:8520.
Test: `uv run pytest` e `node tests/rilevatore.test.cjs` (colpi sintetici per il rilevatore).

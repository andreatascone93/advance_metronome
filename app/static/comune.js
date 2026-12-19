// Funzioni condivise dalle pagine: chiamate al server, avvisi, disegno dei PDF con pdf.js.
import * as pdfjs from "/static/pdfjs/pdf.min.js";

pdfjs.GlobalWorkerOptions.workerSrc = "/static/pdfjs/pdf.worker.min.js";

// ---------------------------------------------------------------- avvisi e server

let timerToast;
export function toast(testo, durata = 3200) {
  const t = document.getElementById("toast");
  t.textContent = testo;
  t.classList.add("visibile");
  clearTimeout(timerToast);
  timerToast = setTimeout(() => t.classList.remove("visibile"), durata);
}

export async function api(metodo, url, corpo) {
  const opzioni = { method: metodo, headers: {} };
  if (corpo instanceof Blob) {
    opzioni.body = corpo;
    opzioni.headers["Content-Type"] = corpo.type || "application/octet-stream";
  } else if (corpo !== undefined) {
    opzioni.body = JSON.stringify(corpo);
    opzioni.headers["Content-Type"] = "application/json";
  }
  const r = await fetch(url, opzioni);
  let dati = null;
  try { dati = await r.json(); } catch (e) { /* risposta vuota */ }
  if (!r.ok) throw new Error(dati?.errore || dati?.detail || `Errore ${r.status}`);
  return dati;
}

// Manda un PDF con la barra di avanzamento (fetch non la dà).
export function mandaFile(file, categoria, suAvanzamento) {
  return new Promise((ok, ko) => {
    const dati = new FormData();
    dati.append("file", file);
    dati.append("categoria", categoria);
    const x = new XMLHttpRequest();
    x.open("POST", "/api/libri");
    x.upload.onprogress = e => e.lengthComputable && suAvanzamento?.(e.loaded / e.total);
    x.onload = () => {
      let r = {};
      try { r = JSON.parse(x.responseText); } catch (e) { /* */ }
      x.status < 300 ? ok(r) : ko(new Error(r.errore || `Errore ${x.status}`));
    };
    x.onerror = () => ko(new Error("Connessione con il Mac interrotta"));
    x.send(dati);
  });
}

// ---------------------------------------------------------------- PDF

const documenti = new Map();

export function apriPdf(idLibro) {
  if (!documenti.has(idLibro)) {
    const compito = pdfjs.getDocument({
      url: `/libri/${idLibro}/pdf`,
      wasmUrl: "/static/pdfjs/wasm/",
      iccUrl: "/static/pdfjs/iccs/",
      standardFontDataUrl: "/static/pdfjs/standard_fonts/",
      disableAutoFetch: true,   // scarica solo le pagine che servono (i libri scansionati pesano decine di MB)
    });
    documenti.set(idLibro, compito.promise);
    compito.promise.catch(() => documenti.delete(idLibro));
  }
  return documenti.get(idLibro);
}

// Disegna una pagina intera su un canvas largo `larghezza` pixel CSS. Restituisce il compito di pdf.js.
export async function disegnaPagina(pdf, numero, canvas, larghezza) {
  const pagina = await pdf.getPage(numero);
  const base = pagina.getViewport({ scale: 1 });
  const dpr = Math.min(window.devicePixelRatio || 1, 3);
  const scala = larghezza / base.width;
  const vista = pagina.getViewport({ scale: scala * dpr });
  canvas.width = Math.round(vista.width);
  canvas.height = Math.round(vista.height);
  canvas.style.width = `${Math.round(vista.width / dpr)}px`;
  canvas.style.height = `${Math.round(vista.height / dpr)}px`;
  const compito = pagina.render({ canvasContext: canvas.getContext("2d"), viewport: vista, canvas });
  await compito.promise;
  return { larghezza: vista.width / dpr, altezza: vista.height / dpr };
}

// Ritaglia un esercizio (riquadro in frazioni 0..1 della pagina) in un canvas nuovo.
export async function ritaglio(pdf, numero, riquadro, larghezzaRitaglio = 1400) {
  const [x, y, w, h] = riquadro;
  const pagina = await pdf.getPage(numero);
  const base = pagina.getViewport({ scale: 1 });
  const scala = Math.min(larghezzaRitaglio / (base.width * w), 6);
  const vista = pagina.getViewport({ scale: scala });
  const intera = document.createElement("canvas");
  intera.width = Math.round(vista.width);
  intera.height = Math.round(vista.height);
  await pagina.render({ canvasContext: intera.getContext("2d"), viewport: vista, canvas: intera }).promise;
  const out = document.createElement("canvas");
  out.width = Math.max(1, Math.round(w * intera.width));
  out.height = Math.max(1, Math.round(h * intera.height));
  const ctx = out.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, out.width, out.height);
  ctx.drawImage(intera, Math.round(x * intera.width), Math.round(y * intera.height), out.width, out.height, 0, 0, out.width, out.height);
  return out;
}

export function inBlob(canvas, tipo = "image/png", qualita) {
  return new Promise(ok => canvas.toBlob(ok, tipo, qualita));
}

// Copertina di un libro: prima pagina, salvata sul Mac come JPEG per le volte successive.
export async function disegnaCopertina(idLibro, canvas) {
  const pdf = await apriPdf(idLibro);
  await disegnaPagina(pdf, 1, canvas, 360);
  const blob = await inBlob(canvas, "image/jpeg", 0.82);
  if (blob) api("PUT", `/api/libri/${idLibro}/copertina`, blob).catch(() => {});
}

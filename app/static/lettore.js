// Lettore di un libro: sfoglia il PDF e segna gli esercizi con un riquadro sulla pagina.
import { api, apriPdf, disegnaPagina, inBlob, ritaglio, toast } from "/static/comune.js?v=4";

const libro = JSON.parse(document.getElementById("dati-libro").textContent);
const $ = id => document.getElementById(id);
const scorri = $("scorri"), foglio = $("foglio"), sovrapposto = $("sovrapposto");
const modulo = $("modulo");
const MEMORIA = `lettore:${libro.id}`;

const stato = {
  pdf: null,
  pagina: 1,
  zoom: 1,              // moltiplica la larghezza "adatta"
  segna: false,
  selezionato: null,    // id dell'esercizio aperto nel modulo
  bozza: null,          // { pagina, riquadro } del riquadro appena disegnato
  disegno: 0,           // contatore per ignorare i disegni superati
};

try { Object.assign(stato, JSON.parse(localStorage.getItem(MEMORIA) || "{}")); } catch (e) { /* */ }
stato.segna = false; stato.selezionato = null; stato.bozza = null;
const parametri = new URLSearchParams(location.search);
if (parametri.get("p")) stato.pagina = +parametri.get("p");
const daAprire = parametri.get("es");
if (daAprire) {
  const e = libro.esercizi.find(x => x.id === daAprire);
  if (e) stato.pagina = e.pagina;
}
const ricorda = () => localStorage.setItem(MEMORIA, JSON.stringify({ pagina: stato.pagina, zoom: stato.zoom }));

// ---------------------------------------------------------------- pagina

function larghezzaAdatta() {
  return Math.max(320, scorri.clientWidth - 48);
}

async function mostraPagina() {
  if (!stato.pdf) return;
  const totale = stato.pdf.numPages;
  stato.pagina = Math.min(Math.max(1, stato.pagina), totale);
  $("pagina").value = stato.pagina;
  $("prec").disabled = stato.pagina <= 1;
  $("succ").disabled = stato.pagina >= totale;
  const mio = ++stato.disegno;
  const canvas = document.createElement("canvas");
  const misure = await disegnaPagina(stato.pdf, stato.pagina, canvas, larghezzaAdatta() * stato.zoom);
  if (mio !== stato.disegno) return;  // nel frattempo si è cambiata pagina
  foglio.querySelector("canvas")?.remove();
  foglio.prepend(canvas);
  foglio.style.width = `${misure.larghezza}px`;
  foglio.style.height = `${misure.altezza}px`;
  $("attesa").hidden = true;
  disegnaRiquadri();
  ricorda();
}

function vaiA(n) {
  if (n === stato.pagina) return;
  stato.pagina = n;
  scorri.scrollTop = 0;
  mostraPagina();
}

// ---------------------------------------------------------------- riquadri sulla pagina

function posiziona(el, [x, y, w, h]) {
  Object.assign(el.style, { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` });
}

function disegnaRiquadri() {
  sovrapposto.replaceChildren();
  for (const e of libro.esercizi.filter(x => x.pagina === stato.pagina)) {
    const box = document.createElement("button");
    box.type = "button";
    box.className = `riquadro-es cat-${e.categoria_effettiva.toLowerCase()}` + (e.id === stato.selezionato ? " selezionato" : "");
    box.title = e.titolo;
    posiziona(box, e.riquadro);
    const et = document.createElement("span");
    et.textContent = e.titolo;
    box.append(et);
    box.addEventListener("click", ev => { if (!stato.segna) { ev.stopPropagation(); apriModulo(e); } });
    sovrapposto.append(box);
  }
  if (stato.bozza && stato.bozza.pagina === stato.pagina) {
    const b = document.createElement("div");
    b.className = "riquadro-es bozza";
    posiziona(b, stato.bozza.riquadro);
    sovrapposto.append(b);
  }
}

// Disegno del riquadro con mouse, dito o Pencil
let inizio = null, rettangolo = null;
function puntoRelativo(ev) {
  const r = sovrapposto.getBoundingClientRect();
  return [Math.min(Math.max((ev.clientX - r.left) / r.width, 0), 1), Math.min(Math.max((ev.clientY - r.top) / r.height, 0), 1)];
}
sovrapposto.addEventListener("pointerdown", ev => {
  if (!stato.segna) return;
  ev.preventDefault();
  sovrapposto.setPointerCapture(ev.pointerId);
  inizio = puntoRelativo(ev);
  rettangolo = document.createElement("div");
  rettangolo.className = "riquadro-es bozza";
  sovrapposto.append(rettangolo);
});
sovrapposto.addEventListener("pointermove", ev => {
  if (!inizio) return;
  const [x2, y2] = puntoRelativo(ev);
  posiziona(rettangolo, [Math.min(inizio[0], x2), Math.min(inizio[1], y2), Math.abs(x2 - inizio[0]), Math.abs(y2 - inizio[1])]);
});
sovrapposto.addEventListener("pointerup", ev => {
  if (!inizio) return;
  const [x2, y2] = puntoRelativo(ev);
  const riquadro = [Math.min(inizio[0], x2), Math.min(inizio[1], y2), Math.abs(x2 - inizio[0]), Math.abs(y2 - inizio[1])];
  inizio = null;
  rettangolo.remove();
  if (riquadro[2] < 0.02 || riquadro[3] < 0.01) { toast("Riquadro troppo piccolo: trascina attorno a tutto l'esercizio"); return; }
  modoSegna(false);
  stato.bozza = { pagina: stato.pagina, riquadro };
  if (stato.selezionato) {
    mostraAnteprima(stato.bozza);   // sto ridisegnando un esercizio esistente
    disegnaRiquadri();
  } else {
    apriModulo(null);
  }
});
sovrapposto.addEventListener("pointercancel", () => { inizio = null; rettangolo?.remove(); });

function modoSegna(acceso) {
  stato.segna = acceso;
  $("segna").setAttribute("aria-pressed", acceso);
  foglio.classList.toggle("in-segna", acceso);
  $("suggerimento").hidden = !acceso;
}

// ---------------------------------------------------------------- elenco nel pannello

function disegnaElenco() {
  const ol = $("elenco");
  ol.replaceChildren();
  $("n-esercizi").textContent = libro.esercizi.length;
  $("aiuto-vuoto").hidden = libro.esercizi.length > 0;
  let ultimaPagina = null;
  for (const e of libro.esercizi) {
    if (e.pagina !== ultimaPagina) {
      ultimaPagina = e.pagina;
      const titolo = document.createElement("li");
      titolo.className = "pagina-titolo";
      titolo.textContent = `Pagina ${e.pagina}`;
      ol.append(titolo);
    }
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.className = "voce-es" + (e.pagina === stato.pagina ? " su-pagina" : "");
    const pallino = document.createElement("span");
    pallino.className = `pallino cat-${e.categoria_effettiva.toLowerCase()}`;
    const testo = document.createElement("span");
    testo.className = "testo";
    const t = document.createElement("b");
    t.textContent = e.titolo;
    testo.append(t);
    const dettagli = [e.rudimento, e.genere, ...e.etichette].filter(Boolean).join(" · ");
    if (dettagli) {
      const d = document.createElement("small");
      d.textContent = dettagli;
      testo.append(d);
    }
    b.append(pallino, testo);
    b.addEventListener("click", () => { vaiA(e.pagina); apriModulo(e); });
    li.append(b);
    ol.append(li);
  }
}

// ---------------------------------------------------------------- modulo dell'esercizio

async function mostraAnteprima({ pagina, riquadro }) {
  const tela = $("anteprima");
  try {
    const c = await ritaglio(stato.pdf, pagina, riquadro, 700);
    tela.width = c.width; tela.height = c.height;
    tela.getContext("2d").drawImage(c, 0, 0);
  } catch (e) { /* l'anteprima non è indispensabile */ }
}

function apriModulo(e) {
  stato.selezionato = e ? e.id : null;
  if (e) stato.bozza = null;
  $("pannello-elenco").hidden = true;
  modulo.hidden = false;
  $("modulo-titolo").textContent = e ? "Esercizio" : "Nuovo esercizio";
  $("elimina").hidden = !e;
  $("ridisegna").hidden = !e;
  $("collegamenti-es").hidden = !e;
  if (e) {
    $("vai-scheda").href = `/esercizio/${libro.id}/${e.id}`;
    $("vai-studia").href = `/studio/sessione?esercizio=${libro.id}:${e.id}`;
  }
  modulo.titolo.value = e ? e.titolo : "";
  modulo.titolo.placeholder = e ? "" : `Pag. ${stato.pagina} · es. ${libro.esercizi.filter(x => x.pagina === stato.pagina).length + 1}`;
  for (const r of modulo.querySelectorAll('input[name="categoria"]')) r.checked = r.value === ((e && e.categoria) || "");
  modulo.rudimento.value = (e && e.rudimento) || "";
  modulo.genere.value = (e && e.genere) || "";
  modulo.etichette.value = e ? e.etichette.join(", ") : "";
  modulo.note.value = e ? e.note || "" : "";
  mostraAnteprima(e || stato.bozza);
  disegnaRiquadri();
  if (!e) modulo.titolo.focus();
}

function chiudiModulo() {
  stato.selezionato = null;
  stato.bozza = null;
  modulo.hidden = true;
  $("pannello-elenco").hidden = false;
  disegnaRiquadri();
  disegnaElenco();
}

async function salvaImmagine(e) {
  try {
    const c = await ritaglio(stato.pdf, e.pagina, e.riquadro, 1400);
    await api("PUT", `/api/libri/${libro.id}/esercizi/${e.id}/immagine`, await inBlob(c));
  } catch (err) { console.warn("Immagine dell'esercizio non salvata", err); }
}

modulo.addEventListener("submit", async ev => {
  ev.preventDefault();
  const valori = {
    titolo: modulo.titolo.value,
    categoria: modulo.querySelector('input[name="categoria"]:checked')?.value || null,
    rudimento: modulo.rudimento.value || null,
    genere: modulo.genere.value || null,
    etichette: modulo.etichette.value,
    note: modulo.note.value,
  };
  try {
    let salvato;
    if (stato.selezionato) {
      if (stato.bozza) Object.assign(valori, stato.bozza);
      salvato = await api("PATCH", `/api/libri/${libro.id}/esercizi/${stato.selezionato}`, valori);
      libro.esercizi = libro.esercizi.map(x => x.id === salvato.id ? salvato : x);
    } else {
      salvato = await api("POST", `/api/libri/${libro.id}/esercizi`, { ...valori, ...stato.bozza });
      libro.esercizi.push(salvato);
      libro.esercizi.sort((a, b) => a.pagina - b.pagina || a.riquadro[1] - b.riquadro[1] || a.riquadro[0] - b.riquadro[0]);
    }
    if (valori.pagina !== undefined || !stato.selezionato || stato.bozza) salvaImmagine(salvato);
    else if (!salvato.immagine) salvaImmagine(salvato);
    toast(`Salvato: ${salvato.titolo}`);
    chiudiModulo();
  } catch (err) { toast(err.message); }
});

$("elimina").addEventListener("click", async () => {
  const e = libro.esercizi.find(x => x.id === stato.selezionato);
  if (!e) return;
  const b = $("elimina");
  if (!b.classList.contains("conferma")) {     // secondo clic per confermare, senza finestre di dialogo
    b.classList.add("conferma");
    b.lastChild.textContent = "Sicuro? Elimina";
    setTimeout(() => { b.classList.remove("conferma"); b.lastChild.textContent = "Elimina"; }, 3000);
    return;
  }
  try {
    await api("DELETE", `/api/libri/${libro.id}/esercizi/${e.id}`);
    libro.esercizi = libro.esercizi.filter(x => x.id !== e.id);
    toast("Esercizio eliminato");
    chiudiModulo();
  } catch (err) { toast(err.message); }
});

$("annulla").addEventListener("click", chiudiModulo);
$("modulo-chiudi").addEventListener("click", chiudiModulo);
$("ridisegna").addEventListener("click", () => { modoSegna(true); toast("Trascina il nuovo riquadro sulla pagina"); });
$("suggeriti")?.addEventListener("click", ev => {
  const chip = ev.target.closest(".chip");
  if (!chip) return;
  const attuali = modulo.etichette.value.split(",").map(s => s.trim()).filter(Boolean);
  if (!attuali.some(t => t.toLowerCase() === chip.textContent.toLowerCase())) attuali.push(chip.textContent);
  modulo.etichette.value = attuali.join(", ");
});

// ---------------------------------------------------------------- comandi

$("prec").addEventListener("click", () => vaiA(stato.pagina - 1));
$("succ").addEventListener("click", () => vaiA(stato.pagina + 1));
$("pagina").addEventListener("change", e => vaiA(+e.target.value || 1));
$("zoom-piu").addEventListener("click", () => { stato.zoom = Math.min(stato.zoom * 1.2, 4); mostraPagina(); });
$("zoom-meno").addEventListener("click", () => { stato.zoom = Math.max(stato.zoom / 1.2, 0.3); mostraPagina(); });
$("zoom-adatta").addEventListener("click", () => { stato.zoom = 1; mostraPagina(); });
$("segna").addEventListener("click", () => {
  const acceso = !stato.segna;
  if (acceso && !modulo.hidden && !stato.selezionato) chiudiModulo();
  modoSegna(acceso);
});

document.addEventListener("keydown", ev => {
  if (ev.target.closest("input, textarea, select")) return;
  if (ev.key === "ArrowLeft") vaiA(stato.pagina - 1);
  else if (ev.key === "ArrowRight") vaiA(stato.pagina + 1);
  else if (ev.key === "s" || ev.key === "S") $("segna").click();
  else if (ev.key === "Escape") { if (stato.segna) modoSegna(false); else if (!modulo.hidden) chiudiModulo(); }
});

let timerResize;
new ResizeObserver(() => { clearTimeout(timerResize); timerResize = setTimeout(mostraPagina, 150); }).observe(scorri);

// Titolo e categoria del libro
$("titolo-libro").addEventListener("click", async () => {
  const h1 = $("titolo-libro");
  if (h1.isContentEditable) return;
  h1.contentEditable = "true";
  h1.focus();
  document.getSelection().selectAllChildren(h1);
  const fine = async salva => {
    h1.contentEditable = "false";
    const nuovo = h1.textContent.trim();
    if (!salva || !nuovo || nuovo === libro.titolo) { h1.textContent = libro.titolo; return; }
    try {
      await api("PATCH", `/api/libri/${libro.id}`, { titolo: nuovo });
      libro.titolo = nuovo;
      document.title = document.title.replace(/^[^·]+/, nuovo + " ");
      toast("Titolo cambiato");
    } catch (e) { h1.textContent = libro.titolo; toast(e.message); }
  };
  h1.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); h1.blur(); }
    if (e.key === "Escape") { h1.textContent = libro.titolo; h1.blur(); }
  });
  h1.addEventListener("blur", () => fine(true), { once: true });
});

$("categoria-libro").addEventListener("change", async e => {
  try {
    await api("PATCH", `/api/libri/${libro.id}`, { categoria: e.target.value });
    toast(`Spostato in ${e.target.value}`);
    setTimeout(() => location.reload(), 600);
  } catch (err) { toast(err.message); e.target.value = libro.categoria; }
});

$("togli-libro").addEventListener("click", async () => {
  const b = $("togli-libro");
  if (!b.classList.contains("conferma")) {
    b.classList.add("conferma");
    b.lastChild.textContent = "Sicuro? Togli";
    setTimeout(() => { b.classList.remove("conferma"); b.lastChild.textContent = "Togli"; }, 3000);
    return;
  }
  try {
    await api("DELETE", `/api/libri/${libro.id}`);
    location.href = "/";
  } catch (err) { toast(err.message); }
});

// ---------------------------------------------------------------- avvio

disegnaElenco();
try {
  stato.pdf = await apriPdf(libro.id);
  $("totale").textContent = stato.pdf.numPages;
  $("pagina").max = stato.pdf.numPages;
  await mostraPagina();
  if (daAprire) {
    const e = libro.esercizi.find(x => x.id === daAprire);
    if (e) apriModulo(e);
  }
} catch (err) {
  $("attesa").textContent = "Non riesco ad aprire il PDF: " + err.message;
}

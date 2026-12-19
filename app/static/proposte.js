// Revisione degli esercizi trovati in automatico in un libro.
import { api, toast } from "/static/comune.js?v=4";

const $ = id => document.getElementById(id);
const libro = JSON.parse($("dati-libro").textContent);
const dati = JSON.parse($("dati-proposte").textContent);
let proposte = dati.proposte || [];
const LARGHEZZA_PAGINA = 900;
const urlPagina = n => `/libri/${libro.id}/pagine/${n}.jpg?larghezza=${LARGHEZZA_PAGINA}`;

// scelta iniziale: le proposte sicure e non già presenti nella libreria
const scelte = new Set(proposte.filter(p => p.certa && !p.gia_presente).map(p => p.id));
const modifiche = {};   // id → campi cambiati dall'utente

function valore(p, campo) {
  return modifiche[p.id] && campo in modifiche[p.id] ? modifiche[p.id][campo] : p[campo];
}
function modifica(p, campo, v) {
  (modifiche[p.id] ||= {})[campo] = v;
}

function vista() {
  return document.querySelector('input[name="vista"]:checked')?.value || "tutte";
}

function visibile(p) {
  const v = vista();
  if (v === "scelte") return scelte.has(p.id);
  if (v === "dubbie") return !p.certa || p.gia_presente;
  return true;
}

function disegna() {
  const contenitore = $("pagine-proposte");
  contenitore.replaceChildren();
  const perPagina = new Map();
  for (const p of proposte) {
    if (!visibile(p)) continue;
    if (!perPagina.has(p.pagina)) perPagina.set(p.pagina, []);
    perPagina.get(p.pagina).push(p);
  }
  for (const [n, voci] of perPagina) contenitore.append(sezionePagina(n, voci));
  aggiornaConteggi();
}

function sezionePagina(n, voci) {
  const sez = document.createElement("section");
  sez.className = "riquadro pagina-proposta";
  const testa = document.createElement("div");
  testa.className = "testa-pagina-proposta";
  const h = document.createElement("h2");
  h.textContent = `Pagina ${n}`;
  const apri = document.createElement("a");
  apri.className = "btn leggero piccolo";
  apri.href = `/libro/${libro.id}?p=${n}`;
  apri.textContent = "Apri nel lettore";
  testa.append(h, apri);

  const corpo = document.createElement("div");
  corpo.className = "corpo-pagina-proposta";
  // la pagina con i riquadri sopra
  const foglio = document.createElement("div");
  foglio.className = "foglio-proposta";
  const img = document.createElement("img");
  img.loading = "lazy";
  img.src = urlPagina(n);
  img.alt = `Pagina ${n}`;
  foglio.append(img);
  const elenco = document.createElement("ol");
  elenco.className = "carte-proposte";
  voci.forEach((p, i) => {
    const [x, y, w, hh] = p.riquadro;
    const box = document.createElement("button");
    box.type = "button";
    box.className = "box-proposta";
    box.style.cssText = `left:${x * 100}%;top:${y * 100}%;width:${w * 100}%;height:${hh * 100}%`;
    box.dataset.id = p.id;
    box.innerHTML = `<span>${i + 1}</span>`;
    box.title = valore(p, "titolo");
    box.onclick = () => { alterna(p.id); };
    foglio.append(box);
    elenco.append(carta(p, i + 1, voci[i + 1]));
  });
  corpo.append(foglio, elenco);
  sez.append(testa, corpo);
  aggiornaSelezione(sez);
  return sez;
}

function carta(p, numero, successiva) {
  const li = $("modello-carta").content.firstElementChild.cloneNode(true);
  li.dataset.id = p.id;
  li.querySelector(".num-proposta").textContent = numero;
  const scelta = li.querySelector(".scelta");
  scelta.checked = scelte.has(p.id);
  scelta.onchange = () => { scelta.checked ? scelte.add(p.id) : scelte.delete(p.id); aggiornaSelezione(li.closest("section")); aggiornaConteggi(); };
  // anteprima del ritaglio: la stessa immagine della pagina, ingrandita e spostata
  const [x, y, w, h] = p.riquadro;
  const rit = li.querySelector(".ritaglio-proposta");
  rit.style.backgroundImage = `url("${urlPagina(p.pagina)}")`;
  rit.style.backgroundSize = `${100 / w}% auto`;
  rit.style.backgroundPosition = `${w < 1 ? (x / (1 - w)) * 100 : 0}% ${h < 1 ? (y / (1 - h)) * 100 : 0}%`;
  rit.style.aspectRatio = `${w} / ${h * (p.rapporto || 1.414)}`;
  rit.setAttribute("aria-label", valore(p, "titolo"));
  const titolo = li.querySelector(".titolo-proposta");
  titolo.value = valore(p, "titolo");
  titolo.oninput = () => modifica(p, "titolo", titolo.value);
  const rud = li.querySelector(".rudimento-proposta");
  rud.value = valore(p, "rudimento") || "";
  rud.onchange = () => modifica(p, "rudimento", rud.value || null);
  const gen = li.querySelector(".genere-proposta");
  gen.value = valore(p, "genere") || "";
  gen.onchange = () => modifica(p, "genere", gen.value || null);
  const et = li.querySelector(".etichette-proposta");
  et.value = (valore(p, "etichette") || []).join(", ");
  et.oninput = () => modifica(p, "etichette", et.value.split(",").map(s => s.trim()).filter(Boolean));
  const nota = [];
  if (p.gia_presente) nota.push("Sembra già nella libreria");
  else if (!p.certa) nota.push("Senza numero né titolo: controlla");
  if (p.righi > 1) nota.push(`${p.righi} righi`);
  if (p.sezione) nota.push(p.sezione);
  li.querySelector(".nota-proposta").textContent = nota.join(" · ");
  li.classList.toggle("dubbia", !p.certa || !!p.gia_presente);
  const unisci = li.querySelector(".unisci");
  if (!successiva) unisci.hidden = true;
  else unisci.onclick = () => unisciProposte(p, successiva);
  li.querySelector(".scarta").onclick = () => scartaProposte([p.id]);
  return li;
}

function alterna(id) {
  scelte.has(id) ? scelte.delete(id) : scelte.add(id);
  const li = document.querySelector(`.carta-proposta[data-id="${id}"]`);
  if (li) {
    li.querySelector(".scelta").checked = scelte.has(id);
    li.scrollIntoView({ block: "nearest", behavior: "smooth" });
    aggiornaSelezione(li.closest("section"));
  }
  aggiornaConteggi();
}

function aggiornaSelezione(sez) {
  if (!sez) return;
  for (const b of sez.querySelectorAll(".box-proposta")) b.classList.toggle("scelta", scelte.has(b.dataset.id));
  for (const li of sez.querySelectorAll(".carta-proposta")) li.classList.toggle("scelta", scelte.has(li.dataset.id));
}

function aggiornaConteggi() {
  const n = proposte.filter(p => scelte.has(p.id)).length;
  $("n-conferma").textContent = n;
  $("accetta").disabled = !n;
  $("scarta-scelte").disabled = !n;
  if ($("n-tutte")) {
    $("n-tutte").textContent = proposte.length;
    $("n-scelte").textContent = n;
    $("n-dubbie").textContent = proposte.filter(p => !p.certa || p.gia_presente).length;
  }
  $("vuoto").hidden = proposte.length > 0;
  $("barra-conferma").hidden = proposte.length === 0;
}

async function unisciProposte(a, b) {
  try {
    const unita = await api("POST", `/api/libri/${libro.id}/proposte/unisci`, { ids: [a.id, b.id] });
    proposte = proposte.filter(p => p.id !== b.id).map(p => (p.id === a.id ? unita : p));
    scelte.delete(b.id);
    disegna();
    toast("Unite in un solo esercizio");
  } catch (err) { toast(err.message); }
}

async function scartaProposte(ids) {
  try {
    await api("POST", `/api/libri/${libro.id}/proposte/scarta`, { ids });
    const via = new Set(ids);
    proposte = proposte.filter(p => !via.has(p.id));
    ids.forEach(id => scelte.delete(id));
    disegna();
    toast(ids.length === 1 ? "Proposta scartata" : `${ids.length} proposte scartate`);
  } catch (err) { toast(err.message); }
}

$("accetta").onclick = async () => {
  const voci = proposte.filter(p => scelte.has(p.id)).map(p => ({ id: p.id, ...(modifiche[p.id] || {}) }));
  if (!voci.length) return;
  $("accetta").disabled = true;
  $("accetta").textContent = "Ritaglio gli esercizi…";
  try {
    const r = await api("POST", `/api/libri/${libro.id}/proposte/accetta`, { voci });
    const fatti = new Set(voci.map(v => v.id));
    proposte = proposte.filter(p => !fatti.has(p.id));
    scelte.clear();
    disegna();
    toast(`${r.creati} esercizi aggiunti alla libreria`, 4500);
  } catch (err) { toast(err.message); }
  $("accetta").innerHTML = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>Aggiungi alla libreria`;
  aggiornaConteggi();
};

$("scarta-scelte").onclick = () => {
  const ids = proposte.filter(p => scelte.has(p.id)).map(p => p.id);
  if (ids.length) scartaProposte(ids);
};
$("scegli-tutte")?.addEventListener("click", () => { proposte.filter(visibile).forEach(p => scelte.add(p.id)); disegna(); });
$("scegli-nessuna")?.addEventListener("click", () => { proposte.filter(visibile).forEach(p => scelte.delete(p.id)); disegna(); });
document.querySelectorAll('input[name="vista"]').forEach(r => r.addEventListener("change", disegna));

// ---------------------------------------------------------------- analisi in corso

let timer = null;
function mostraLavoro(info) {
  const inCorso = info && info.stato === "in_corso";
  $("avanzamento").hidden = !inCorso;
  $("avvia").disabled = inCorso;
  if (!info || info.stato === "nessuno") return;
  if (inCorso) {
    const perc = info.totale ? Math.round(100 * info.fatte / info.totale) : 0;
    $("barra-avanzamento").style.width = `${perc}%`;
    const resta = info.fatte > 2 ? Math.round(info.secondi / info.fatte * (info.totale - info.fatte)) : null;
    $("testo-avanzamento").textContent = `Pagina ${info.fatte} di ${info.totale} · ${info.trovati} esercizi trovati` +
      (resta != null ? ` · circa ${resta < 60 ? `${resta} s` : `${Math.round(resta / 60)} min`} alla fine` : "");
  }
}

async function controlla() {
  try {
    const info = await api("GET", `/api/libri/${libro.id}/estrazione`);
    mostraLavoro(info);
    if (info.stato === "in_corso") { timer = setTimeout(controlla, 1200); return; }
    if (info.stato === "errore") toast(`Analisi non riuscita: ${info.errore}`, 6000);
    if (["finito", "fermato"].includes(info.stato)) location.reload();
  } catch (err) { toast(err.message); }
}

$("avvia").onclick = async () => {
  try {
    const info = await api("POST", `/api/libri/${libro.id}/estrai`, { pagine: $("pagine").value });
    mostraLavoro(info);
    clearTimeout(timer);
    timer = setTimeout(controlla, 800);
  } catch (err) { toast(err.message); }
};
$("ferma").onclick = () => api("POST", `/api/libri/${libro.id}/estrazione/ferma`).catch(err => toast(err.message));

const lavoro = JSON.parse($("dati-lavoro").textContent);
if (lavoro && lavoro.stato === "in_corso") { mostraLavoro(lavoro); timer = setTimeout(controlla, 800); }
if (new URLSearchParams(location.search).get("avvia") === "1" && !(lavoro && lavoro.stato === "in_corso") && !proposte.length) {
  history.replaceState(null, "", location.pathname);
  $("avvia").click();
}
disegna();

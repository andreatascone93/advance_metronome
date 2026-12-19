// PDF gratuiti dal web: catalogo delle fonti, ricerca, download nella libreria.
import { api, toast } from "/static/comune.js?v=4";

const $ = id => document.getElementById(id);
let voci = JSON.parse($("dati-voci").textContent);

// ---------------------------------------------------------------- elenco dei PDF

function filtri() {
  return {
    q: $("q").value.trim(),
    categoria: $("f-categoria").value,
    genere: $("f-genere").value,
    rudimento: $("f-rudimento").value,
  };
}

function voce(v) {
  const li = $("modello-voce").content.firstElementChild.cloneNode(true);
  li.querySelector(".titolo-voce").textContent = v.titolo;
  const origine = li.querySelector(".origine-voce");
  origine.textContent = v.nome_fonte + (v.titolo_pagina && v.titolo_pagina !== v.titolo ? ` · ${v.titolo_pagina}` : "");
  if (v.pagina && /^https?:\/\//.test(v.pagina)) {
    const a = document.createElement("a");
    a.href = v.pagina;
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = "pagina";
    origine.append(" · ", a);
  }
  const badge = li.querySelector(".badge-voce");
  for (const [testo, classe] of [[v.rudimento, "b-limone"], [v.genere, "b-rosa"], ...(v.etichette || []).map(e => [e, "b-neutro"])]) {
    if (!testo) continue;
    const s = document.createElement("span");
    s.className = `badge ${classe}`;
    s.textContent = testo;
    badge.append(s);
  }
  const sel = li.querySelector(".categoria-voce");
  sel.value = v.categoria;
  const bottone = li.querySelector(".scarica");
  const apri = li.querySelector(".apri-libro");
  const segnaScaricato = idLibro => {
    bottone.hidden = true;
    sel.hidden = true;
    apri.hidden = false;
    apri.href = `/libro/${idLibro}`;
    li.classList.add("scaricato");
  };
  if (v.libro) segnaScaricato(v.libro);
  bottone.addEventListener("click", async () => {
    bottone.disabled = true;
    bottone.classList.add("in-corso");
    try {
      const r = await api("POST", "/api/web/scarica", { url: v.url, categoria: sel.value, titolo: v.titolo });
      v.libro = r.libro.id;
      segnaScaricato(r.libro.id);
      toast(`«${r.libro.titolo}» è nella libreria (${r.libro.categoria}). Aprilo per trovare gli esercizi.`, 5000);
    } catch (err) {
      toast(err.message, 6000);
    } finally {
      bottone.disabled = false;
      bottone.classList.remove("in-corso");
    }
  });
  return li;
}

function disegna() {
  const ul = $("voci-web");
  ul.replaceChildren(...voci.map(voce));
  const f = filtri();
  const filtrato = f.q || f.categoria || f.genere || f.rudimento;
  $("vuoto-web").hidden = voci.length > 0 || filtrato;
  $("conta-voci").textContent = voci.length
    ? `${voci.length} PDF${filtrato ? " trovati" : " nel catalogo"}`
    : (filtrato ? "Nessun PDF corrisponde alla ricerca." : "");
}

let attesa = null;
async function cerca() {
  const f = filtri();
  const qs = new URLSearchParams(Object.entries(f).filter(([, x]) => x));
  try {
    voci = (await api("GET", `/api/web/cerca?${qs}`)).voci;
    disegna();
  } catch (err) { toast(err.message); }
}
$("q").addEventListener("input", () => { clearTimeout(attesa); attesa = setTimeout(cerca, 250); });
for (const id of ["f-categoria", "f-genere", "f-rudimento"]) $(id).addEventListener("change", cerca);

// ---------------------------------------------------------------- indirizzo incollato

$("form-indirizzo").addEventListener("submit", async e => {
  e.preventDefault();
  const url = $("indirizzo").value.trim();
  if (!url) return;
  const bottone = e.submitter || $("form-indirizzo").querySelector("button");
  bottone.disabled = true;
  try {
    const r = await api("POST", "/api/web/indirizzo", { url });
    for (const id of ["q", "f-categoria", "f-genere", "f-rudimento"]) $(id).value = "";
    // i PDF appena trovati in cima
    const nuovi = new Set(r.voci.map(v => v.url));
    voci = [...r.voci, ...voci.filter(v => !nuovi.has(v.url))];
    disegna();
    toast(r.voci.length === 1 ? "Trovato un PDF: lo vedi in cima all'elenco." : `Trovati ${r.voci.length} PDF: li vedi in cima all'elenco.`);
    $("indirizzo").value = "";
  } catch (err) {
    toast(err.message, 6000);
  } finally {
    bottone.disabled = false;
  }
});

// ---------------------------------------------------------------- aggiornamento delle fonti

let timer = null;
function mostraLavoro(info) {
  const inCorso = info && info.stato === "in_corso";
  $("avanzamento").hidden = !inCorso;
  $("aggiorna").disabled = inCorso;
  if (!inCorso) return;
  const perc = info.totale ? Math.round(100 * info.fatte / info.totale) : 0;
  $("barra-avanzamento").style.width = `${Math.max(perc, 4)}%`;
  $("testo-avanzamento").textContent = `${info.fonte || "Preparo"} · fonte ${Math.min(info.fatte + 1, info.totale)} di ${info.totale}` +
    ` · ${info.trovati} PDF trovati`;
}

async function controlla() {
  try {
    const info = await api("GET", "/api/web/stato");
    mostraLavoro(info);
    if (info.stato === "in_corso") { timer = setTimeout(controlla, 1200); return; }
    if (info.stato === "errore" || (info.errori && info.errori.length && !info.trovati)) {
      toast(`Qualche sito non ha risposto: ${info.errori[0] || "errore"}`, 7000);
    }
    if (["finito", "fermato", "errore"].includes(info.stato)) setTimeout(() => location.reload(), info.errori?.length ? 2500 : 0);
  } catch (err) { toast(err.message); }
}

$("aggiorna").addEventListener("click", async () => {
  const fonti = [...document.querySelectorAll(".scelta-fonte:checked")].map(c => c.value);
  if (!fonti.length) { toast("Scegli almeno una fonte."); return; }
  try {
    const info = await api("POST", "/api/web/aggiorna", { fonti });
    mostraLavoro(info);
    clearTimeout(timer);
    timer = setTimeout(controlla, 800);
  } catch (err) { toast(err.message); }
});
$("ferma").addEventListener("click", () => api("POST", "/api/web/ferma").catch(err => toast(err.message)));

const lavoro = JSON.parse($("dati-lavoro").textContent);
if (lavoro && lavoro.stato === "in_corso") { mostraLavoro(lavoro); timer = setTimeout(controlla, 800); }
disegna();

// Pagina Studio: si compone il programma (blocchi in fila) e si avvia la sessione.
import { api, toast } from "/static/comune.js?v=2";
import { bloccoPredefinito, descriviBlocco, durataSecondi, esc, formattaDurata, NOMI_MODO } from "/static/programma.js?v=2";

// durata del programma intero, con le pause tra un blocco e l'altro
const durataProgramma = p => p.blocchi.reduce((s, b) => s + durataSecondi(b), 0) + Math.max(0, p.blocchi.length - 1) * (p.pausa_tra_blocchi || 0);

const $ = id => document.getElementById(id);
const esercizi = JSON.parse($("dati-esercizi").textContent);
let programmi = JSON.parse($("dati-programmi").textContent);
const perChiave = new Map(esercizi.map(e => [`${e.libro}:${e.id}`, e]));
const esercizioDi = b => b.esercizio ? perChiave.get(`${b.esercizio.libro}:${b.esercizio.id}`) : null;
const BOZZA = "studio:bozza";

let stato = { id: null, nome: "", blocchi: [], pausa_tra_blocchi: 20 };
let aperto = null;   // indice del blocco in modifica

try { const b = JSON.parse(localStorage.getItem(BOZZA)); if (b && Array.isArray(b.blocchi)) stato = { ...stato, ...b }; } catch (e) { /* */ }
const parametri = new URLSearchParams(location.search);
if (parametri.get("programma")) {
  const p = programmi.find(x => x.id === parametri.get("programma"));
  if (p) stato = structuredClone(p);
}
if (parametri.get("esercizio")) {
  const e = perChiave.get(parametri.get("esercizio"));
  if (e) { stato.blocchi.push(bloccoPredefinito(e)); aperto = stato.blocchi.length - 1; }
  history.replaceState(null, "", "/studio");
}

const salvaBozza = () => localStorage.setItem(BOZZA, JSON.stringify(stato));

// ---------------------------------------------------------------- disegno

function disegna() {
  const ol = $("blocchi");
  ol.replaceChildren();
  stato.blocchi.forEach((b, i) => ol.append(voceBlocco(b, i)));
  $("blocchi-vuoto").hidden = stato.blocchi.length > 0;
  $("nome-programma").value = stato.nome || "";
  $("pausa-tra").value = stato.pausa_tra_blocchi ?? 20;
  $("durata-totale").textContent = stato.blocchi.length ? `circa ${formattaDurata(durataProgramma(stato))}` : "";
  $("inizia").disabled = !stato.blocchi.length;
  disegnaProgrammi();
  salvaBozza();
}

function voceBlocco(b, i) {
  const li = $("modello-blocco").content.firstElementChild.cloneNode(true);
  const e = esercizioDi(b);
  const img = li.querySelector(".blocco-img");
  if (e && e.immagine) img.innerHTML = `<img src="/libri/${esc(e.libro)}/esercizi/${esc(e.id)}.png" alt="">`;
  else img.innerHTML = `<span class="segnaposto">${b.esercizio ? "?" : "♩"}</span>`;
  li.querySelector(".blocco-titolo").textContent = `${i + 1}. ${e ? e.titolo : b.titolo || "Solo metronomo"}`;
  li.querySelector(".blocco-modo").textContent = NOMI_MODO[b.modo];
  li.querySelector(".blocco-modo").className = `blocco-modo modo-${b.modo}`;
  li.querySelector(".blocco-descr").textContent = `${descriviBlocco(b)} · ${formattaDurata(durataSecondi(b))}` +
    (e ? ` · ${e.libro_titolo}, pag. ${e.pagina}` : b.esercizio ? " · esercizio non più nella libreria" : "");
  li.querySelector(".su").disabled = i === 0;
  li.querySelector(".giu").disabled = i === stato.blocchi.length - 1;
  li.querySelector(".su").onclick = () => { sposta(i, -1); };
  li.querySelector(".giu").onclick = () => { sposta(i, 1); };
  li.querySelector(".copia").onclick = () => { stato.blocchi.splice(i + 1, 0, structuredClone(b)); aperto = null; disegna(); };
  li.querySelector(".togli").onclick = () => { stato.blocchi.splice(i, 1); aperto = null; disegna(); };
  li.querySelector(".modifica").onclick = () => { aperto = aperto === i ? null : i; disegna(); };
  if (aperto === i) apriEditor(li, b, e);
  return li;
}

function sposta(i, d) {
  const [b] = stato.blocchi.splice(i, 1);
  stato.blocchi.splice(i + d, 0, b);
  aperto = aperto === i ? i + d : aperto;
  disegna();
}

function apriEditor(li, b, e) {
  li.classList.add("aperto");
  const f = li.querySelector(".editor-blocco");
  f.hidden = false;
  for (const el of f.elements) {
    if (!el.name) continue;
    if (el.type === "radio") el.checked = el.value === b.modo;
    else if (el.type === "checkbox") el.checked = !!b[el.name];
    else el.value = b[el.name];
  }
  f.querySelector(".nota-ritmo").hidden = !(e && e.ritmo);
  const mostra = () => {
    for (const m of ["fisso", "rampa", "blocchi"]) f.querySelector(`.solo-${m}`).hidden = b.modo !== m;
  };
  mostra();
  f.addEventListener("input", ev => {
    const el = ev.target;
    if (!el.name) return;
    if (el.type === "radio") { b.modo = el.value; mostra(); }
    else if (el.type === "checkbox") b[el.name] = el.checked;
    else if (el.tagName === "SELECT" && el.name === "durata_tipo") b[el.name] = el.value;
    else if (el.value !== "") b[el.name] = +el.value;
    li.querySelector(".blocco-modo").textContent = NOMI_MODO[b.modo];
    li.querySelector(".blocco-descr").textContent = `${descriviBlocco(b)} · ${formattaDurata(durataSecondi(b))}`;
    salvaBozza();
  });
  f.querySelector(".chiudi-editor").onclick = () => { aperto = null; disegna(); };
}

function disegnaProgrammi() {
  const ul = $("programmi");
  ul.replaceChildren();
  $("programmi-vuoto").hidden = programmi.length > 0;
  for (const p of programmi) {
    const li = document.createElement("li");
    li.className = p.id === stato.id ? "attivo" : "";
    li.innerHTML = `<button type="button" class="carica"><b>${esc(p.nome)}</b><small>${p.blocchi.length} blocchi · circa ${
      formattaDurata(durataProgramma(p))}</small></button>
      <a class="btn icona leggero" title="Inizia subito" href="#">▶</a>
      <button type="button" class="btn icona leggero elimina" title="Elimina il programma">✕</button>`;
    li.querySelector(".carica").onclick = () => { stato = structuredClone(p); aperto = null; disegna(); toast(`Caricato: ${p.nome}`); };
    li.querySelector("a").onclick = ev => { ev.preventDefault(); avvia(structuredClone(p)); };
    li.querySelector(".elimina").onclick = async ev => {
      const btn = ev.currentTarget;
      if (!btn.classList.contains("conferma")) {
        btn.classList.add("conferma"); btn.textContent = "Sicuro?";
        setTimeout(() => { btn.classList.remove("conferma"); btn.textContent = "✕"; }, 3000);
        return;
      }
      try {
        await api("DELETE", `/api/programmi/${p.id}`);
        programmi = programmi.filter(x => x.id !== p.id);
        if (stato.id === p.id) stato.id = null;
        disegna();
      } catch (err) { toast(err.message); }
    };
    ul.append(li);
  }
}

// ---------------------------------------------------------------- scelta dell'esercizio

function disegnaScelta() {
  const testo = $("scegli-cerca").value.trim().toLowerCase();
  const cat = document.querySelector('input[name="scegli-cat"]:checked').value;
  const griglia = $("scegli-griglia");
  griglia.replaceChildren();
  const lista = esercizi.filter(e => (!cat || e.categoria_effettiva === cat) &&
    (!testo || [e.titolo, e.libro_titolo, e.rudimento, ...e.etichette].join(" ").toLowerCase().includes(testo)));
  $("scegli-vuoto").hidden = esercizi.length > 0;
  for (const e of lista) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "scheda scelta-es";
    b.innerHTML = `<div class="ritaglio">${e.immagine ? `<img src="/libri/${esc(e.libro)}/esercizi/${esc(e.id)}.png" alt="" loading="lazy">` : ""}</div>
      <div class="corpo"><b>${esc(e.titolo)}</b><small>${esc(e.libro_titolo)} · pag. ${e.pagina}</small></div>`;
    b.onclick = () => {
      stato.blocchi.push(bloccoPredefinito(e));
      aperto = stato.blocchi.length - 1;
      $("scegli").close();
      disegna();
    };
    griglia.append(b);
  }
}

$("aggiungi-esercizio").onclick = () => { disegnaScelta(); $("scegli").showModal(); $("scegli-cerca").focus(); };
$("scegli-cerca").oninput = disegnaScelta;
$("scegli-cat").onchange = disegnaScelta;
$("aggiungi-metronomo").onclick = () => { stato.blocchi.push(bloccoPredefinito()); aperto = stato.blocchi.length - 1; disegna(); };
$("nome-programma").oninput = e => { stato.nome = e.target.value; salvaBozza(); };
$("pausa-tra").oninput = e => { stato.pausa_tra_blocchi = Math.max(0, +e.target.value || 0); disegna(); };
$("nuovo-programma").onclick = () => { stato = { id: null, nome: "", blocchi: [], pausa_tra_blocchi: 20 }; aperto = null; disegna(); };

$("salva-programma").onclick = async () => {
  if (!stato.blocchi.length) { toast("Aggiungi almeno un blocco"); return; }
  if (!stato.nome.trim()) { $("nome-programma").focus(); toast("Dai un nome al programma"); return; }
  try {
    const p = stato.id ? await api("PUT", `/api/programmi/${stato.id}`, stato) : await api("POST", "/api/programmi", stato);
    stato = structuredClone(p);
    programmi = [...programmi.filter(x => x.id !== p.id), p].sort((a, b) => a.nome.localeCompare(b.nome));
    disegna();
    toast("Programma salvato");
  } catch (err) { toast(err.message); }
};

function avvia(programma) {
  sessionStorage.setItem("sessione:programma", JSON.stringify(programma));
  location.href = "/studio/sessione";
}
$("inizia").onclick = () => avvia(stato);

disegna();

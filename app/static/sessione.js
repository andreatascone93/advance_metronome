// Sessione di studio: esegue il programma blocco per blocco con il metronomo, ascolta i colpi (se richiesto)
// e scrive tutto nel registro.
import { api, toast } from "/static/comune.js?v=2";
import { Motore, creaPiano, Tap } from "/static/metronomo.js?v=2";
import { Microfono, microfonoDisponibile, preferenze } from "/static/microfono.js?v=2";
import { Analizzatore, commenti } from "/static/analisi.js?v=2";
import { bloccoPredefinito, descriviBlocco, durataSecondi, esc, formattaDurata, nuovoId } from "/static/programma.js?v=2";

const $ = id => document.getElementById(id);
const esercizi = JSON.parse($("dati-esercizi").textContent);
const programmi = JSON.parse($("dati-programmi").textContent);
const perChiave = new Map(esercizi.map(e => [`${e.libro}:${e.id}`, e]));
const esercizioDi = b => b.esercizio ? perChiave.get(`${b.esercizio.libro}:${b.esercizio.id}`) : null;
const limita = v => Math.max(20, Math.min(400, Math.round(v)));

// ---------------------------------------------------------------- quale programma

const parametri = new URLSearchParams(location.search);
const libero = parametri.has("libero");
let programma = null;
if (libero) {
  const b = bloccoPredefinito();
  Object.assign(b, { titolo: "Metronomo libero", durata: 240, attacco: 0, bpm: +(localStorage.getItem("libero:bpm") || 80) });
  programma = { nome: "Metronomo libero", blocchi: [b], pausa_tra_blocchi: 0 };
} else if (parametri.get("programma")) {
  programma = programmi.find(p => p.id === parametri.get("programma")) || null;
} else if (parametri.get("esercizio")) {
  const e = perChiave.get(parametri.get("esercizio"));
  if (e) programma = { nome: e.titolo, blocchi: [bloccoPredefinito(e)], pausa_tra_blocchi: 0 };
} else {
  try { programma = JSON.parse(sessionStorage.getItem("sessione:programma")); } catch (e) { /* */ }
}
if (!programma || !programma.blocchi?.length) {
  location.replace("/studio");
  throw new Error("nessun programma");
}

// ---------------------------------------------------------------- stato

const motore = new Motore();
motore.suono = localStorage.getItem("suono") || "click";
motore.volume = +(localStorage.getItem("volume") || 0.8);
const mic = new Microfono();
let micAttivo = false;

const S = {
  stato: "pronto",          // pronto | suona | pausa | transizione | fine
  i: 0,                     // blocco corrente
  piano: null,
  daAttaccare: 0,
  correzione: 0,            // bpm aggiunti dall'utente con + e −
  analizzatore: null,
  inizioBlocco: null,
  pause: [],                // intervalli di pausa dell'utente nel blocco
};
const registro = {
  id: nuovoId(),
  inizio: null,
  programma: programma.id ? { id: programma.id, nome: programma.nome } : (programma.nome ? { id: "", nome: programma.nome } : null),
  blocchi: [],
  note: "",
};
const blocco = () => programma.blocchi[S.i];

function oraLocale(d = new Date()) {
  const p = n => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

// ---------------------------------------------------------------- il fornitore di battute per il motore

function fornitore(b) {
  return {
    prossimaBattuta() {
      const base = { battiti: b.battiti, suddivisione: b.suddivisione, accento: b.accento };
      if (S.daAttaccare > 0) {
        const nx = S.piano.anteprima();
        if (!nx) return { fine: true };
        S.daAttaccare--;
        return { ...base, tipo: "attacco", bpm: limita((nx.bpm ?? b.bpm) + S.correzione), click: true, giro: nx.giro };
      }
      const it = S.piano.prossimo();
      if (!it) return { fine: true };
      if (it.pausa) {
        S.daAttaccare = Math.max(1, b.attacco);
        return { tipo: "pausa", secondi: it.pausa, giro: it.giro };
      }
      const bpm = limita(it.bpm + S.correzione);
      S.piano.conta(b.battiti * 60 / bpm);
      return { ...base, tipo: "suona", bpm, click: it.click, k: it.k, giro: it.giro };
    },
  };
}

// ---------------------------------------------------------------- blocchi

async function avviaBlocco(i) {
  S.i = i;
  const b = blocco();
  S.piano = libero ? S.creaLibero() : creaPiano(b);
  S.daAttaccare = b.attacco;
  S.correzione = 0;
  S.pause = [];
  mostraBlocco();
  await motore.avvia(fornitore(b));
  S.inizioBlocco = motore.battute[0]?.inizio ?? motore.adesso;
  S.analizzatore = micAttivo ? nuovoAnalizzatore(b) : null;
  impostaStato("suona");
  if (!registro.inizio) registro.inizio = oraLocale();
}

function nuovoAnalizzatore(b) {
  const e = esercizioDi(b);
  const ritmo = e && e.ritmo && e.ritmo.battiti === b.battiti ? e.ritmo : null;
  const griglia = ritmo ? ritmo.suddivisione : b.griglia || 4;
  const bpmMax = Math.max(b.bpm, b.modo === "rampa" ? b.bpm_fine : 0, b.modo === "blocchi" ? b.bpm + (b.ripetizioni - 1) * b.passo_ripetizione : 0);
  mic.imposta({ refrattario: Math.min(0.045, 0.45 * 60 / bpmMax / griglia) });
  return new Analizzatore({ battute: motore.battute, suddivisione: griglia, ritmo, latenzaMs: preferenze().latenzaMs });
}

// la voce del registro per il blocco corrente, fino al tempo t
function voceBlocco(t, completato) {
  const b = blocco();
  const e = esercizioDi(b);
  const suonate = motore.battute.filter(x => x.tipo === "suona" && x.inizio < t);
  const durata = suonate.reduce((s, x) => s + Math.min(x.fine, t) - x.inizio, 0);
  return {
    esercizio: b.esercizio, titolo: e ? e.titolo : b.titolo || "Solo metronomo", modo: b.modo,
    bpm_inizio: suonate[0]?.bpm || b.bpm, bpm_fine: suonate[suonate.length - 1]?.bpm || b.bpm,
    bpm_max: Math.max(0, ...suonate.map(x => x.bpm)), battute: suonate.filter(x => !x.interrotta).length, durata_s: Math.round(durata),
    completato, analisi: S.analizzatore && suonate.length ? S.analizzatore.risultato(t) : null,
  };
}

function datiRegistro(extra = null) {
  const blocchi = extra ? [...registro.blocchi, extra] : registro.blocchi;
  return {
    ...registro, blocchi, fine: oraLocale(),
    durata_s: blocchi.reduce((s, v) => s + v.durata_s, 0),
    conclusa: S.stato === "fine",
  };
}

async function salvaRegistro() {
  const dati = datiRegistro();
  if (!dati.blocchi.length) return;
  try { await api("POST", "/api/sessioni", dati); } catch (err) { toast("Non riesco a salvare nel registro: " + err.message); }
}

// Se si chiude la pagina a metà, si salva quello che si è suonato fin lì.
window.addEventListener("pagehide", () => {
  if (S.stato !== "suona" && S.stato !== "pausa") return;
  const v = voceBlocco(motore.adesso, false);
  const dati = datiRegistro(v.durata_s >= 5 ? v : null);
  if (dati.blocchi.length) navigator.sendBeacon("/api/sessioni", new Blob([JSON.stringify(dati)], { type: "application/json" }));
});

function concludiBlocco(completato) {
  const t = completato && motore.tFine ? motore.tFine : motore.adesso;
  motore.ferma(false);
  const v = voceBlocco(t, completato);
  if (v.durata_s >= 5 || v.analisi?.colpi) registro.blocchi.push(v);
  salvaRegistro();
  return v;
}

function prossimo(completato = true) {
  const v = concludiBlocco(completato);
  if (S.i + 1 >= programma.blocchi.length) { fine(); return; }
  const pausa = programma.pausa_tra_blocchi ?? 20;
  if (pausa <= 0) { avviaBlocco(S.i + 1); return; }
  transizione(pausa, v);
}

let timerTransizione;
function transizione(secondi, ultimo) {
  impostaStato("transizione");
  const nb = programma.blocchi[S.i + 1];
  const e = esercizioDi(nb);
  $("prossimo-titolo").textContent = e ? e.titolo : nb.titolo || "Solo metronomo";
  $("prossimo-descr").textContent = descriviBlocco(nb);
  $("esito-precedente").innerHTML = ultimo.analisi ? htmlEsito(ultimo) : "";
  let resta = secondi;
  $("conto").textContent = resta;
  $("velo-transizione").hidden = false;
  clearInterval(timerTransizione);
  timerTransizione = setInterval(() => {
    resta--;
    $("conto").textContent = resta;
    if (resta <= 3 && resta > 0) motore.clickSingolo(undefined, "battito");
    if (resta <= 0) iniziaOra();
  }, 1000);
}
function iniziaOra() {
  clearInterval(timerTransizione);
  $("velo-transizione").hidden = true;
  avviaBlocco(S.i + 1);
}
$("inizia-ora").onclick = iniziaOra;

function fine() {
  impostaStato("fine");
  rilasciaSchermo();
  salvaRegistro();
  const tot = registro.blocchi.reduce((s, v) => s + v.durata_s, 0);
  $("fine-titolo").textContent = tot ? `Hai suonato ${formattaDurata(tot)}` : "Sessione finita";
  $("riepilogo-fine").innerHTML = registro.blocchi.length
    ? registro.blocchi.map(v => `<div class="voce-fine"><b>${esc(v.titolo)}</b>
        <span>${v.bpm_inizio === v.bpm_max ? v.bpm_max : `${v.bpm_inizio} → ${v.bpm_max}`} bpm · ${formattaDurata(v.durata_s)}${v.completato ? "" : " · interrotto"}</span>
        ${v.analisi ? htmlEsito(v) : ""}</div>`).join("")
    : "<p>Niente da salvare: la sessione è durata meno di 5 secondi.</p>";
  $("velo-fine").hidden = false;
}

function htmlEsito(v) {
  const a = v.analisi;
  if (!a) return "";
  const numeri = a.colpi ? `<div class="numeri-esito">
      <span><b>${a.media_ms >= 0 ? "+" : ""}${a.media_ms.toFixed(0)} ms</b>${a.media_ms >= 0 ? "ritardo medio" : "anticipo medio"}</span>
      <span><b>${a.dev_ms != null ? a.dev_ms.toFixed(1) : "–"} ms</b>dispersione</span>
      <span><b>${a.entro_20}%</b>entro 20 ms</span>
      <span><b>${a.dev_db != null ? a.dev_db.toFixed(1) : "–"} dB</b>variazione dinamica</span></div>` : "";
  return `${numeri}<ul class="commenti">${commenti(a).map(f => `<li>${esc(f)}</li>`).join("")}</ul>`;
}

$("salva-note").onclick = async () => {
  const note = $("note").value.trim();
  if (note && registro.blocchi.length) {
    try { await api("PUT", `/api/sessioni/${registro.id}/note`, { note }); } catch (err) { toast(err.message); return; }
  }
  location.href = registro.blocchi.length ? "/registro" : "/studio";
};

// ---------------------------------------------------------------- comandi

async function playPausa() {
  if (S.stato === "pronto") {
    tieniSchermo();
    await avviaBlocco(0);
  } else if (S.stato === "suona") {
    // pausa: tolgo le battute programmate ma non ancora cominciate e torno indietro nel piano
    const t = motore.adesso;
    const future = motore.nonSuonate();
    motore.ferma(false);
    motore.battute.splice(motore.battute.length - future.length, future.length);
    // la battuta interrotta a metà si chiude qui e alla ripresa si ripete da capo
    const corrente = motore.battute.find(x => x.tipo === "suona" && x.inizio <= t && t < x.fine);
    const daRifare = future.filter(x => x.tipo !== "attacco");
    if (corrente) { corrente.fine = t; corrente.interrotta = true; daRifare.unshift(corrente); }
    const contate = daRifare.filter(x => x.tipo === "suona");
    S.piano.indietro(daRifare.length, contate.reduce((s, x) => s + x.battiti * 60 / x.bpm, 0));
    if (future.some(x => x.tipo === "attacco") && !daRifare.length) S.daAttaccare = 0;
    S.analizzatore?.tronca(t);
    impostaStato("pausa");
  } else if (S.stato === "pausa") {
    S.daAttaccare = Math.max(1, S.daAttaccare);
    await motore.avvia(fornitore(blocco()), { continua: true });
    impostaStato("suona");
  }
}

$("play").onclick = playPausa;
$("salta").onclick = () => { if (S.stato === "suona" || S.stato === "pausa") prossimo(false); };
$("termina").onclick = () => {
  if (S.stato === "transizione") { clearInterval(timerTransizione); $("velo-transizione").hidden = true; fine(); return; }
  if (S.stato === "suona" || S.stato === "pausa") { concludiBlocco(false); fine(); }
};
motore.on("fine", ({ interrotto }) => { if (!interrotto && S.stato === "suona") prossimo(true); });

function cambiaBpm(d) {
  if (libero) {
    const b = blocco();
    b.bpm = limita(b.bpm + d);
    localStorage.setItem("libero:bpm", b.bpm);
    $("bpm-cursore").value = b.bpm;
  } else {
    S.correzione += d;
  }
  if (S.stato === "pronto") mostraBlocco();
}
$("bpm-meno").onclick = ev => cambiaBpm(ev.shiftKey ? -5 : -1);
$("bpm-piu").onclick = ev => cambiaBpm(ev.shiftKey ? 5 : 1);
document.addEventListener("keydown", ev => {
  if (ev.target.closest("input, textarea, select")) return;
  if (ev.code === "Space") { ev.preventDefault(); if (S.stato !== "fine" && S.stato !== "transizione") playPausa(); }
  else if (ev.key === "ArrowLeft") cambiaBpm(ev.shiftKey ? -5 : -1);
  else if (ev.key === "ArrowRight") cambiaBpm(ev.shiftKey ? 5 : 1);
  else if ((ev.key === "t" || ev.key === "T") && libero) $("tap").click();
});

// metronomo libero: le modifiche valgono dalla battuta successiva
if (libero) {
  $("pannello-libero").hidden = false;
  const b = blocco();
  $("bpm-cursore").value = b.bpm;
  $("bpm-cursore").oninput = e => { b.bpm = +e.target.value; localStorage.setItem("libero:bpm", b.bpm); };
  $("libero-battiti").oninput = e => { const v = +e.target.value; if (v >= 1 && v <= 16) { b.battiti = v; mostraBlocco(); } };
  $("libero-sudd").onchange = e => { b.suddivisione = +e.target.value; b.griglia = Math.max(b.suddivisione, 2); };
  $("libero-gap").onchange = e => {
    const [si, no] = e.target.value.split(":").map(Number);
    b.click_si = si || 4; b.click_no = no || 0;
    if (S.piano) { const pos = S.piano.pos; S.piano = S.creaLibero(); S.piano.pos = pos; }
  };
  const tap = new Tap();
  $("tap").onclick = () => { const v = tap.colpo(); if (v) { b.bpm = limita(v); $("bpm-cursore").value = b.bpm; localStorage.setItem("libero:bpm", b.bpm); } };
  // nel metronomo libero il piano rilegge bpm dal blocco a ogni battuta
  const crea = creaPiano;
  S.creaLibero = () => {
    const p = crea(b);
    const elemento = p.elemento.bind(p);
    p.elemento = i => ({ ...elemento(i), bpm: b.bpm });
    return p;
  };
}

// opzioni del suono
$("suono").value = motore.suono;
$("volume").value = motore.volume;
$("suono").onchange = e => { motore.suono = e.target.value; localStorage.setItem("suono", motore.suono); motore.clickSingolo(); };
$("volume").oninput = e => { motore.impostaVolume(+e.target.value); localStorage.setItem("volume", e.target.value); };

// ---------------------------------------------------------------- microfono

const mostraVivo = () => $("mostra-vivo").checked;
$("mostra-vivo").checked = localStorage.getItem("mostra_vivo") === "1";
$("mostra-vivo").onchange = e => { localStorage.setItem("mostra_vivo", e.target.checked ? "1" : "0"); $("ago").hidden = !e.target.checked; $("vivo-numeri").hidden = !e.target.checked; };
if (!microfonoDisponibile()) {
  $("mic-aiuto").innerHTML = location.protocol === "http:" && !["127.0.0.1", "localhost"].includes(location.hostname)
    ? 'Sull\'iPad il microfono funziona solo dall\'indirizzo sicuro: attivalo in <a href="/impostazioni">Impostazioni</a>.'
    : "Questo browser non permette di usare il microfono.";
}
let colpiSentiti = 0;
$("mic-attivo").onchange = async e => {
  if (e.target.checked) {
    try {
      await mic.avvia(await motore.prepara());
      micAttivo = true;
      $("mic-vivo").hidden = false;
      $("ago").hidden = !mostraVivo();
      $("vivo-numeri").hidden = !mostraVivo();
      if (!preferenze().calibrato) toast("Consiglio: calibra la latenza in Impostazioni per misure più giuste", 5000);
      if (S.stato === "suona" || S.stato === "pausa") S.analizzatore = nuovoAnalizzatore(blocco());
    } catch (err) {
      e.target.checked = false;
      toast(err.name === "NotAllowedError" ? "Permesso per il microfono negato" : err.message, 5000);
    }
  } else {
    mic.ferma();
    micAttivo = false;
    $("mic-vivo").hidden = true;
  }
};
mic.suLivello = l => { $("mic-livello").style.width = `${Math.min(100, Math.max(0, (20 * Math.log10(l.picco + 1e-6) + 60) / 60 * 100))}%`; };
mic.suColpo = c => {
  colpiSentiti++;
  $("mic-colpi").textContent = `${colpiSentiti} colpi`;
  const r = S.stato === "suona" ? S.analizzatore?.colpo(c) : null;
  if (!r || !mostraVivo()) return;
  if (!r.extra) {
    const x = Math.max(-50, Math.min(50, r.dev));
    $("ago-segno").style.left = `${50 + x}%`;
    $("ago-segno").className = Math.abs(r.dev) <= 10 ? "ok" : Math.abs(r.dev) <= 25 ? "medio" : "lontano";
  }
  const rec = S.analizzatore.recente();
  if (rec.n >= 4) $("vivo-numeri").textContent =
    `Ultimi ${rec.n}: ${rec.media >= 0 ? "+" : ""}${rec.media.toFixed(0)} ms · dispersione ${rec.dev?.toFixed(1) ?? "–"} ms`;
};

// ---------------------------------------------------------------- schermo acceso (iPad)

let blocco_schermo = null;
async function tieniSchermo() { try { blocco_schermo = await navigator.wakeLock?.request("screen"); } catch (e) { /* */ } }
function rilasciaSchermo() { blocco_schermo?.release().catch(() => {}); blocco_schermo = null; }
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && (S.stato === "suona" || S.stato === "pausa")) tieniSchermo(); });

// ---------------------------------------------------------------- grafica

function impostaStato(s) {
  S.stato = s;
  $("sessione").dataset.stato = s;
  const play = $("play");
  play.querySelector("span").textContent = s === "suona" ? "Pausa" : s === "pausa" ? "Riprendi" : "Inizia";
  play.querySelector("svg").outerHTML = s === "suona"
    ? '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>'
    : '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12.5-7.5Z"/></svg>';
  $("salta").disabled = !(s === "suona" || s === "pausa") || libero;
  $("termina").hidden = s === "pronto" || s === "fine";
  $("torna").hidden = s === "suona" || s === "pausa" || s === "transizione";
  if (s === "pausa") $("etichetta-stato").textContent = "In pausa";
}

function mostraBlocco() {
  const b = blocco();
  const e = esercizioDi(b);
  $("nome-sessione").textContent = programma.nome || "Sessione";
  $("indice-blocco").textContent = programma.blocchi.length > 1 ? `Blocco ${S.i + 1} di ${programma.blocchi.length}` : "";
  $("titolo-blocco").textContent = e ? e.titolo : b.titolo || "Solo metronomo";
  $("descr-blocco").textContent = (libero ? "" : descriviBlocco(b)) + (e ? ` · ${e.libro_titolo}, pag. ${e.pagina}` : "");
  const palco = $("esercizio-grande");
  palco.innerHTML = e && e.immagine
    ? `<img src="/libri/${esc(e.libro)}/esercizi/${esc(e.id)}.png" alt="${esc(e.titolo)}">`
    : `<div class="senza-esercizio"><div class="battiti battiti-grandi" id="battiti-grandi"></div></div>`;
  const lampadine = Array.from({ length: b.battiti }, (_, k) => `<i class="${k === 0 && b.accento ? "primo" : ""}"></i>`).join("");
  $("battiti").innerHTML = lampadine;
  if ($("battiti-grandi")) $("battiti-grandi").innerHTML = lampadine;
  const pa = S.piano || creaPiano(b);
  $("bpm").textContent = limita((pa.anteprima()?.bpm ?? b.bpm) + (libero ? 0 : S.correzione));
}

// ciclo di disegno
let ultimaBattuta = null;
function ciclo() {
  requestAnimationFrame(ciclo);
  if (S.stato !== "suona") return;
  const p = motore.posizione();
  if (!p) return;
  const b = p.battuta;
  const lampadine = () => [...$("battiti").children, ...($("battiti-grandi")?.children || [])];
  let lampade = lampadine();
  if (b !== ultimaBattuta) {
    ultimaBattuta = b;
    if (b.tipo !== "pausa") {
      if ($("battiti").children.length !== b.battiti) { mostraBlocco(); lampade = lampadine(); }
      $("bpm").textContent = b.bpm;
    }
    $("sessione").classList.toggle("muto", b.tipo === "suona" && !b.click);
    $("sessione").classList.toggle("in-pausa-blocco", b.tipo === "pausa");
    const bl = blocco();
    $("etichetta-stato").textContent = b.tipo === "attacco" ? "Attacco" : b.tipo === "pausa" ? "Pausa" : b.click ? "Suona" : "Click muto: tieni il tempo";
    const giro = bl.modo === "blocchi" && b.giro ? `Ripetizione ${b.giro} di ${bl.ripetizioni} · ` : "";
    const tot = S.piano.totale;
    $("contatore").textContent = b.tipo === "suona" ? `${giro}Battuta ${b.k + 1}${tot && bl.modo !== "blocchi" ? ` di ${tot}` : bl.modo === "blocchi" ? ` di ${bl.suona_battute}` : ""}` : giro;
  }
  if (b.tipo === "pausa") {
    $("contatore").textContent = `Riprendi tra ${Math.ceil(p.restano ?? 0)} s`;
    for (const l of lampade) l.classList.remove("acceso");
  } else {
    lampade.forEach((l, k) => l.classList.toggle("acceso", k % b.battiti === p.battito && p.fase < 0.35));
  }
  // avanzamento del blocco
  const t = motore.adesso;
  const fatto = motore.battute.filter(x => x.tipo !== "attacco" && x.inizio < t).reduce((s, x) => s + Math.min(x.fine, t) - x.inizio, 0);
  const totale = libero ? null : S.piano.durataStimata(S.correzione);
  $("barra-blocco").style.width = totale ? `${Math.min(100, fatto / totale * 100)}%` : "0";
  $("trascorso").textContent = formattaDurata(fatto);
  $("restante").textContent = totale ? `restano ${formattaDurata(Math.max(0, totale - fatto))}` : "";
  const suonato = registro.blocchi.reduce((s, v) => s + v.durata_s, 0) +
    motore.battute.filter(x => x.tipo === "suona" && x.inizio < t).reduce((s, x) => s + Math.min(x.fine, t) - x.inizio, 0);
  const m = Math.floor(suonato / 60), sec = Math.floor(suonato % 60);
  $("cronometro").textContent = `${m}:${String(sec).padStart(2, "0")}`;
}
requestAnimationFrame(ciclo);

impostaStato("pronto");
mostraBlocco();
if (!libero) $("etichetta-stato").textContent =
  `${programma.blocchi.length} ${programma.blocchi.length === 1 ? "blocco" : "blocchi"} · circa ${formattaDurata(
    programma.blocchi.reduce((s, b) => s + durataSecondi(b), 0) + (programma.blocchi.length - 1) * (programma.pausa_tra_blocchi ?? 20))}`;
else $("etichetta-stato").textContent = "Premi Inizia o la barra spaziatrice";

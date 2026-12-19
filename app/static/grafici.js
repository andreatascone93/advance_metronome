// Grafici semplici in SVG, nello stile del tema: una serie per grafico, linea da 2 px, punti con bordo,
// griglia leggera e riquadro con il valore al passaggio del mouse (o del dito).

const NS = "http://www.w3.org/2000/svg";
const el = (nome, attr = {}, padre) => {
  const e = document.createElementNS(NS, nome);
  for (const [k, v] of Object.entries(attr)) e.setAttribute(k, v);
  padre?.append(e);
  return e;
};

function tacche(min, max, n = 4, interi = false) {
  const span = max - min || 1;
  const grezzo = span / n;
  const mag = 10 ** Math.floor(Math.log10(grezzo));
  let passo = [1, 2, 2.5, 5, 10].map(m => m * mag).find(p => span / p <= n) || 10 * mag;
  if (interi) passo = Math.max(1, Math.ceil(passo));
  const da = Math.floor(min / passo) * passo, a = Math.ceil(max / passo) * passo;
  const v = [];
  for (let x = da; x <= a + passo / 2; x += passo) v.push(Math.round(x * 100) / 100);
  return v;
}

// punti: [{etichetta, valore, dettaglio}] in ordine di tempo
// spanMinimo: ampiezza minima dell'asse (così pochi punti vicini non sembrano grandi salti); interi: tacche intere
export function linea(contenitore, punti, { unita = "", colore = "var(--lilla)", altezza = 220, formato = v => v, spanMinimo = 2, interi = false } = {}) {
  contenitore.replaceChildren();
  contenitore.classList.add("grafico");
  if (!punti.length) { contenitore.innerHTML = '<p class="aiuto">Ancora nessun dato.</p>'; return; }
  const larghezza = Math.max(320, contenitore.clientWidth || 600);
  const m = { s: 44, d: 16, a: 14, b: 30 };
  const svg = el("svg", { viewBox: `0 0 ${larghezza} ${altezza}`, width: "100%", height: altezza, role: "img" });
  contenitore.append(svg);
  const valori = punti.map(p => p.valore);
  let min = Math.min(...valori), max = Math.max(...valori);
  if (max - min < spanMinimo) { const c = (min + max) / 2; min = c - spanMinimo / 2; max = c + spanMinimo / 2; }
  if (min < 0 && Math.min(...valori) >= 0) { max -= min; min = 0; }
  const ys = tacche(min, max, 4, interi);
  min = ys[0]; max = ys[ys.length - 1];
  const X = i => m.s + (punti.length === 1 ? (larghezza - m.s - m.d) / 2 : i * (larghezza - m.s - m.d) / (punti.length - 1));
  const Y = v => m.a + (1 - (v - min) / (max - min)) * (altezza - m.a - m.b);
  for (const v of ys) {
    el("line", { x1: m.s, x2: larghezza - m.d, y1: Y(v), y2: Y(v), class: "griglia" }, svg);
    el("text", { x: m.s - 8, y: Y(v) + 4, class: "asse", "text-anchor": "end" }, svg).textContent = formato(v);
  }
  // etichette in basso: prima, ultima e qualcuna in mezzo
  const ogni = Math.max(1, Math.ceil(punti.length / 6));
  punti.forEach((p, i) => {
    if (i % ogni === 0 || i === punti.length - 1) {
      el("text", { x: X(i), y: altezza - 8, class: "asse", "text-anchor": i === 0 && punti.length > 1 ? "start" : i === punti.length - 1 && punti.length > 1 ? "end" : "middle" }, svg).textContent = p.etichetta;
    }
  });
  if (punti.length > 1) {
    el("path", { d: punti.map((p, i) => `${i ? "L" : "M"}${X(i)},${Y(p.valore)}`).join(""), class: "linea" }, svg);
  }
  const segni = punti.map((p, i) => el("circle", { cx: X(i), cy: Y(p.valore), r: 5, class: "punto", style: `fill:${colore}` }, svg));
  // riquadro al passaggio
  const suggerimento = document.createElement("div");
  suggerimento.className = "suggerimento-grafico";
  suggerimento.hidden = true;
  contenitore.append(suggerimento);
  const guida = el("line", { y1: m.a, y2: altezza - m.b, class: "guida", visibility: "hidden" }, svg);
  const mostra = ev => {
    const r = svg.getBoundingClientRect();
    const x = (ev.clientX - r.left) * larghezza / r.width;
    let i = 0, d = Infinity;
    punti.forEach((_, k) => { const dd = Math.abs(X(k) - x); if (dd < d) { d = dd; i = k; } });
    const p = punti[i];
    guida.setAttribute("x1", X(i)); guida.setAttribute("x2", X(i)); guida.setAttribute("visibility", "visible");
    segni.forEach((s, k) => s.setAttribute("r", k === i ? 7 : 5));
    suggerimento.innerHTML = "";
    const b = document.createElement("b"); b.textContent = `${formato(p.valore)} ${unita}`;
    const s = document.createElement("small"); s.textContent = p.dettaglio || p.etichetta;
    suggerimento.append(b, s);
    suggerimento.hidden = false;
    const px = X(i) * r.width / larghezza;
    suggerimento.style.left = `${Math.min(Math.max(px, 70), r.width - 70)}px`;
    suggerimento.style.top = `${Y(p.valore) * r.height / altezza - 12}px`;
  };
  svg.addEventListener("pointermove", mostra);
  svg.addEventListener("pointerdown", mostra);
  svg.addEventListener("pointerleave", () => { suggerimento.hidden = true; guida.setAttribute("visibility", "hidden"); segni.forEach(s => s.setAttribute("r", 5)); });
}

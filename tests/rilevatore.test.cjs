// Prova del rilevatore dei colpi su colpi di pad sintetici: node tests/rilevatore.test.cjs
const assert = require("assert");
const path = require("path");
const { Rilevatore } = require(path.join(__dirname, "..", "app", "static", "worklet-colpi.js"));

const fs = 48000;
let seme = 7;
const caso = () => { seme = (seme * 16807) % 2147483647; return seme / 2147483647; };

function colpoPad(segnale, inizio, ampiezza) {
  // attacco rapido, rumore + risonanza a 380 Hz che si spegne in ~40 ms
  for (let i = 0; i < 0.08 * fs && inizio + i < segnale.length; i++) {
    const t = i / fs;
    const env = Math.min(1, i / 24) * Math.exp(-t / 0.012);
    segnale[inizio + i] += ampiezza * env * ((caso() * 2 - 1) * 0.7 + 0.5 * Math.sin(2 * Math.PI * 380 * t));
  }
}

function prova(nome, tempi, ampiezze, rumore = 0.002) {
  const durata = tempi[tempi.length - 1] + 0.5;
  const s = new Float32Array(Math.round(durata * fs));
  for (let i = 0; i < s.length; i++) s[i] = (caso() * 2 - 1) * rumore;
  tempi.forEach((t, i) => colpoPad(s, Math.round(t * fs), ampiezze[i]));
  const r = new Rilevatore(fs, { refrattario: 0.03 });
  const trovati = [];
  for (let i = 0; i < s.length; i += 128) {
    for (const c of r.elabora(s.subarray(i, i + 128), i)) trovati.push(c);
  }
  // abbina ogni colpo vero al rilevato più vicino
  const errori = [];
  let mancati = 0;
  for (const t of tempi) {
    const vicino = trovati.reduce((m, c) => Math.abs(c.campione / fs - t) < Math.abs(m - t) ? c.campione / fs : m, Infinity);
    if (Math.abs(vicino - t) < 0.015) errori.push((vicino - t) * 1000); else mancati++;
  }
  if (process.env.DETTAGLI) for (const c of trovati) {
    const t = c.campione / fs, d = Math.min(...tempi.map(x => Math.abs(x - t)));
    if (d >= 0.015) console.log("  in più a", t.toFixed(3), "distanza", (d * 1000).toFixed(1), "ms picco", c.picco.toFixed(3));
  }
  const media = errori.reduce((a, b) => a + b, 0) / errori.length;
  const dev = Math.sqrt(errori.reduce((a, b) => a + (b - media) ** 2, 0) / errori.length);
  console.log(`${nome}: veri ${tempi.length}, rilevati ${trovati.length}, mancati ${mancati}, ` +
              `errore medio ${media.toFixed(2)} ms, dispersione ${dev.toFixed(2)} ms`);
  return { trovati, mancati, media, dev };
}

// 1) sedicesimi a 120 bpm con accenti, 8 battute
const tempi1 = [], amp1 = [];
for (let i = 0; i < 128; i++) { tempi1.push(0.3 + i * 0.125); amp1.push(i % 4 === 0 ? 0.6 : 0.2); }
let r = prova("sedicesimi 120", tempi1, amp1);
assert.strictEqual(r.mancati, 0);
assert.strictEqual(r.trovati.length, 128);
assert.ok(Math.abs(r.media) < 1.5 && r.dev < 0.5);
// gli accenti risultano più forti
const accenti = r.trovati.filter((_, i) => i % 4 === 0).map(c => c.picco);
const deboli = r.trovati.filter((_, i) => i % 4 !== 0).map(c => c.picco);
assert.ok(Math.min(...accenti) > Math.max(...deboli));

// 2) colpi doppi ravvicinati (rullo aperto a 50 ms) con dinamica variabile
const tempi2 = [], amp2 = [];
for (let i = 0; i < 64; i++) { tempi2.push(0.3 + i * 0.05); amp2.push(0.15 + 0.25 * caso()); }
r = prova("rullo 50 ms", tempi2, amp2);
assert.ok(r.mancati <= 1, "colpi ravvicinati persi");
assert.ok(r.trovati.length <= 65, "colpi doppi inventati");

// 3) colpi deboli in una stanza rumorosa
const tempi3 = [], amp3 = [];
for (let i = 0; i < 40; i++) { tempi3.push(0.5 + i * 0.25 + (caso() - 0.5) * 0.02); amp3.push(0.05); }
r = prova("colpi piano con rumore", tempi3, amp3, 0.006);
assert.ok(r.mancati <= 1 && r.trovati.length <= 41);
console.log("tutto ok");

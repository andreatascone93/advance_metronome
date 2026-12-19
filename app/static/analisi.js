// Confronta i colpi sentiti dal microfono con la griglia del metronomo (o con il ritmo scritto dell'esercizio)
// e ne ricava precisione, regolarità e dinamica. Tutti i tempi sono sull'orologio dell'AudioContext.

const media = v => v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
const devStd = v => {
  if (v.length < 2) return null;
  const m = media(v);
  return Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / (v.length - 1));
};
export const inDb = picco => 20 * Math.log10(Math.max(picco, 1e-6));

export class Analizzatore {
  // battute: l'elenco (vivo) delle battute programmate dal motore
  // ritmo: {battiti, suddivisione, battute, passi} oppure null; suddivisione: griglia quando non c'è il ritmo
  constructor({ battute, suddivisione = 4, ritmo = null, latenzaMs = 0 }) {
    this.battute = battute;
    this.suddivisione = ritmo ? ritmo.suddivisione : suddivisione;
    this.ritmo = ritmo;
    this.latenza = latenzaMs / 1000;
    this.eventi = [];          // colpi attesi: {t, finestra, pos, accento, battuta, colpo}
    this.battuteViste = 0;     // quante battute del motore ho già trasformato in eventi
    this.colpi = [];           // colpi abbinati: {t, dev, db, pos, accento}
    this.extra = 0;
    this.primo = null;
  }

  // Aggiorna l'elenco dei colpi attesi con le battute nuove del motore.
  _aggiornaEventi() {
    const primoNuovo = this.eventi.length;
    while (this.battuteViste < this.battute.length) {
      const b = this.battute[this.battuteViste++];
      if (b.tipo !== "suona") continue;
      const S = this.suddivisione;
      const passo = 60 / b.bpm / S;
      const n = b.battiti * S;
      let passi = null;
      if (this.ritmo && this.ritmo.battiti === b.battiti) {
        const lung = this.ritmo.battiti * S;
        const quale = (b.k || 0) % this.ritmo.battute;
        passi = this.ritmo.passi.slice(quale * lung, quale * lung + lung);
      }
      for (let p = 0; p < n; p++) {
        const segno = passi ? passi[p] : "x";
        if (segno === ".") continue;
        this.eventi.push({ t: b.inizio + p * passo, passo, pos: p % S, battito: Math.floor(p / S),
                           accento: segno === "X", battuta: b, colpo: null });
      }
    }
    // finestra di abbinamento: metà della distanza dal colpo atteso più vicino (al massimo mezzo passo di griglia)
    for (let i = Math.max(0, primoNuovo - 1); i < this.eventi.length; i++) {
      const e = this.eventi[i];
      const prima = i > 0 ? e.t - this.eventi[i - 1].t : Infinity;
      const dopo = i < this.eventi.length - 1 ? this.eventi[i + 1].t - e.t : Infinity;
      e.finestra = Math.min(Math.min(prima, dopo) / 2, e.passo * (this.ritmo ? 2 : 0.5));
      if (!isFinite(e.finestra)) e.finestra = e.passo / 2;
    }
  }

  _vicino(t) {
    const ev = this.eventi;
    let lo = 0, hi = ev.length - 1;
    if (hi < 0) return null;
    while (lo < hi) {
      const m = (lo + hi) >> 1;
      if (ev[m].t < t) lo = m + 1; else hi = m;
    }
    let migliore = null;
    for (const i of [lo - 1, lo]) {
      if (i >= 0 && i < ev.length && (!migliore || Math.abs(ev[i].t - t) < Math.abs(migliore.t - t))) migliore = ev[i];
    }
    return migliore;
  }

  // Un colpo sentito: restituisce il riscontro immediato {dev (ms), extra, pos} oppure null se fuori dalle battute da suonare.
  colpo({ t, picco }) {
    this._aggiornaEventi();
    const tc = t - this.latenza;
    const b = this.battute.find(x => tc >= x.inizio - 0.1 && tc < x.fine + 0.1 && x.tipo === "suona");
    if (!b) return null;
    const e = this._vicino(tc);
    const db = inDb(picco);
    if (!e || Math.abs(tc - e.t) > e.finestra || e.colpo) {
      this.extra++;
      return { extra: true, db };
    }
    const dev = (tc - e.t) * 1000;
    e.colpo = { t: tc, dev, db };
    if (this.primo === null) this.primo = e.t;
    this.colpi.push({ t: e.t, dev, db, pos: e.pos, accento: e.accento });
    return { dev, db, pos: e.pos, accento: e.accento };
  }

  // Pausa dell'utente: i colpi attesi da `t` in poi non sono stati suonati e non contano come mancati.
  tronca(t) {
    this.battuteViste = Math.min(this.battuteViste, this.battute.length);
    this.eventi = this.eventi.filter(e => e.t < t || e.colpo);
  }

  // Ultimi colpi, per il riscontro durante l'esercizio.
  recente(n = 16) {
    const v = this.colpi.slice(-n).map(c => c.dev);
    return { media: media(v), dev: devStd(v), n: v.length };
  }

  // Riepilogo fino al tempo `tFine` (i colpi attesi dopo non contano come mancati).
  risultato(tFine) {
    this._aggiornaEventi();
    const attesi = this.eventi.filter(e => e.t + e.finestra <= tFine && e.battuta.inizio < tFine);
    const devs = this.colpi.map(c => c.dev);
    if (!this.colpi.length) {
      return { colpi: 0, attesi: attesi.length, mancati: attesi.length, extra: this.extra,
               suddivisione: this.suddivisione, con_ritmo: !!this.ritmo };
    }
    const assoluti = devs.map(Math.abs);
    const quota = soglia => Math.round(1000 * assoluti.filter(d => d <= soglia).length / assoluti.length) / 10;
    // deriva: retta dei minimi quadrati di scarto contro tempo (ms al minuto: positivo = rallenti, negativo = corri)
    const xs = this.colpi.map(c => (c.t - this.primo) / 60), mx = media(xs), my = media(devs);
    const den = xs.reduce((a, x) => a + (x - mx) ** 2, 0);
    const deriva = den > 0 && (xs[xs.length - 1] - xs[0]) > 0.25 ? xs.reduce((a, x, i) => a + (x - mx) * (devs[i] - my), 0) / den : null;
    const dbs = this.colpi.map(c => c.db);
    const perPos = [];
    for (let p = 0; p < this.suddivisione; p++) {
      const qui = this.colpi.filter(c => c.pos === p);
      if (qui.length) perPos.push({ pos: p, n: qui.length, media_ms: media(qui.map(c => c.dev)), db: media(qui.map(c => c.db)) });
    }
    let contrasto = null;
    if (this.ritmo) {
      const acc = this.colpi.filter(c => c.accento).map(c => c.db), norm = this.colpi.filter(c => !c.accento).map(c => c.db);
      if (acc.length && norm.length) contrasto = media(acc) - media(norm);
    }
    const passo = this.eventi.length ? this.eventi[0].passo * 1000 : null;
    return {
      colpi: this.colpi.length, attesi: attesi.length,
      mancati: attesi.filter(e => !e.colpo).length, extra: this.extra,
      media_ms: my, dev_ms: devStd(devs), entro_10: quota(10), entro_20: quota(20), entro_30: quota(30),
      deriva_ms_min: deriva, media_db: media(dbs), dev_db: devStd(dbs), contrasto_accenti_db: contrasto,
      per_posizione: perPos, suddivisione: this.suddivisione, con_ritmo: !!this.ritmo, griglia_ms: passo,
      campioni: this.colpi.slice(0, 4000).map(c => [Math.round((c.t - this.primo) * 100), Math.round(c.dev * 10), Math.round(c.db)]),
    };
  }
}

// Frasi brevi per il riscontro a fine blocco.
export const NOMI_POSIZIONE = {
  1: ["1"], 2: ["1", "&"], 3: ["1", "trip", "let"], 4: ["1", "e", "&", "a"],
  6: ["1", "2", "3", "4", "5", "6"], 8: ["1", "2", "3", "4", "5", "6", "7", "8"],
};

export function commenti(r) {
  const frasi = [];
  if (!r || !r.colpi) return ["Nessun colpo sentito: controlla il microfono e la sensibilità nelle Impostazioni."];
  const m = r.media_ms;
  if (Math.abs(m) >= 5) frasi.push(m > 0 ? `Tendi a suonare in ritardo (in media ${m.toFixed(0)} ms dopo il click).`
                                         : `Tendi ad anticipare (in media ${(-m).toFixed(0)} ms prima del click).`);
  else frasi.push("In media sei a tempo.");
  if (r.dev_ms != null) {
    const giudizio = r.dev_ms < 8 ? "molto regolare" : r.dev_ms < 15 ? "regolare" : r.dev_ms < 25 ? "abbastanza irregolare" : "irregolare";
    frasi.push(`Regolarità: ${giudizio} (dispersione ${r.dev_ms.toFixed(1)} ms, ${r.entro_20}% dei colpi entro 20 ms).`);
  }
  if (r.deriva_ms_min != null && Math.abs(r.deriva_ms_min) >= 4) {
    frasi.push(r.deriva_ms_min > 0 ? `Col passare del tempo rallenti (${r.deriva_ms_min.toFixed(0)} ms al minuto).`
                                   : `Col passare del tempo acceleri (${(-r.deriva_ms_min).toFixed(0)} ms al minuto).`);
  }
  const nomi = NOMI_POSIZIONE[r.suddivisione] || [];
  const pos = (r.per_posizione || []).filter(p => p.n >= 4);
  if (pos.length > 1) {
    const peggiore = pos.reduce((a, b) => Math.abs(b.media_ms - m) > Math.abs(a.media_ms - m) ? b : a);
    if (Math.abs(peggiore.media_ms - m) >= 6) {
      frasi.push(`La suddivisione «${nomi[peggiore.pos] || peggiore.pos + 1}» è ${peggiore.media_ms > m ? "in ritardo" : "in anticipo"} ` +
                 `di ${Math.abs(peggiore.media_ms - m).toFixed(0)} ms rispetto alle altre.`);
    }
  }
  if (r.dev_db != null) {
    frasi.push(r.dev_db < 2.5 ? "Dinamica molto uniforme." : r.dev_db < 4.5 ? "Dinamica abbastanza uniforme." :
               `Dinamica poco uniforme (variazione ${r.dev_db.toFixed(1)} dB).`);
  }
  if (r.contrasto_accenti_db != null) {
    frasi.push(r.contrasto_accenti_db >= 6 ? `Accenti ben distinti (+${r.contrasto_accenti_db.toFixed(0)} dB).`
              : `Accenti poco distinti (+${r.contrasto_accenti_db.toFixed(1)} dB): marca di più la differenza.`);
  }
  if (r.attesi && (r.mancati || r.extra)) {
    frasi.push(`${r.mancati} colpi mancati e ${r.extra} in più su ${r.attesi} attesi.`);
  }
  return frasi;
}

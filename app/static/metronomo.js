// Motore del metronomo: Web Audio con programmazione anticipata dei click ("lookahead"),
// così il tempo resta preciso anche se la pagina è impegnata. Ogni battuta la chiede a un "fornitore"
// (il programma di studio), che decide bpm, click acceso o muto, pause e fine.

const ANTICIPO = 0.15;      // secondi di click già programmati
const INTERVALLO = 25;      // ms tra un controllo e l'altro

export const SUONI = {
  click: { nome: "Click", accento: [2000, 0.9, 0.035], battito: [1500, 0.75, 0.03], sotto: [1100, 0.35, 0.02], forma: "square" },
  legno: { nome: "Legnetto", accento: [1250, 1, 0.07], battito: [950, 0.85, 0.06], sotto: [760, 0.4, 0.045], forma: "triangle", caduta: 0.55 },
  beep: { nome: "Beep", accento: [1760, 0.8, 0.09], battito: [880, 0.7, 0.08], sotto: [660, 0.3, 0.05], forma: "sine" },
};

export class Motore {
  constructor() {
    this.ctx = null;
    this.volume = 0.8;
    this.suono = "click";
    this.battute = [];       // tutte le battute programmate in questa corsa: {inizio, fine, bpm, battiti, suddivisione, tipo, click, ...}
    this.inCorso = false;
    this.ascoltatori = { battuta: [], fine: [] };
  }

  on(evento, f) { this.ascoltatori[evento].push(f); }
  _emetti(evento, dati) { for (const f of this.ascoltatori[evento]) f(dati); }

  async prepara() {
    if (!this.ctx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new Ctx({ latencyHint: "interactive" });
    }
    if (this.ctx.state !== "running") await this.ctx.resume();
    return this.ctx;
  }

  get adesso() { return this.ctx ? this.ctx.currentTime : 0; }

  // fornitore.prossimaBattuta() → {tipo: 'attacco'|'suona'|'pausa', bpm, battiti, suddivisione, accento, click, secondi, ...} oppure {fine: true}
  // continua: tiene le battute già suonate (ripresa dopo una pausa dentro lo stesso blocco)
  async avvia(fornitore, { ritardo = 0.12, continua = false } = {}) {
    await this.prepara();
    this.ferma(false);
    this.fornitore = fornitore;
    this.bus = this.ctx.createGain();
    this.bus.gain.value = this.volume;
    this.bus.connect(this.ctx.destination);
    this.tProssima = this.ctx.currentTime + ritardo;
    if (!continua) this.battute = [];
    this.tFine = null;
    this.inCorso = true;
    this._programma();
    this.timer = setInterval(() => this._programma(), INTERVALLO);
  }

  // Ferma subito: i click già programmati nel futuro vengono tolti scollegando il loro canale.
  ferma(avvisa = true) {
    clearInterval(this.timer);
    clearTimeout(this.timerFine);
    if (this.bus) {
      const bus = this.bus;
      try { bus.gain.setTargetAtTime(0, this.ctx.currentTime, 0.005); } catch (e) { /* */ }
      setTimeout(() => bus.disconnect(), 60);
      this.bus = null;
    }
    const eraInCorso = this.inCorso;
    this.inCorso = false;
    if (avvisa && eraInCorso) this._emetti("fine", { interrotto: true });
  }

  // Battute programmate ma non ancora cominciate (servono per tornare indietro quando si mette in pausa).
  nonSuonate() {
    const t = this.adesso;
    return this.battute.filter(b => b.inizio > t);
  }

  impostaVolume(v) {
    this.volume = v;
    if (this.bus) this.bus.gain.setTargetAtTime(v, this.ctx.currentTime, 0.01);
  }

  _programma() {
    if (!this.inCorso) return;
    const orizzonte = this.ctx.currentTime + ANTICIPO;
    while (this.tProssima < orizzonte) {
      const b = this.fornitore.prossimaBattuta(this.tProssima);
      if (!b || b.fine) {
        this.tFine = this.tProssima;
        clearInterval(this.timer);
        this.timerFine = setTimeout(() => {
          this.inCorso = false;
          this._emetti("fine", { interrotto: false, tempo: this.tFine });
        }, Math.max(0, (this.tFine - this.ctx.currentTime) * 1000));
        return;
      }
      const battuta = { ...b, inizio: this.tProssima };
      if (b.tipo === "pausa") {
        battuta.fine = this.tProssima + b.secondi;
      } else {
        const dBattito = 60 / b.bpm;
        const passi = b.battiti * b.suddivisione;
        const dPasso = dBattito / b.suddivisione;
        if (b.click) {
          for (let i = 0; i < passi; i++) {
            const livello = i === 0 && b.accento ? "accento" : i % b.suddivisione === 0 ? "battito" : "sotto";
            this._click(this.tProssima + i * dPasso, livello);
          }
        }
        battuta.fine = this.tProssima + b.battiti * dBattito;
      }
      this.battute.push(battuta);
      this._emetti("battuta", battuta);
      this.tProssima = battuta.fine;
    }
  }

  _click(t, livello, bus = this.bus) {
    const s = SUONI[this.suono] || SUONI.click;
    const [freq, vol, durata] = s[livello];
    const osc = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    osc.type = s.forma;
    osc.frequency.setValueAtTime(freq, t);
    if (s.caduta) osc.frequency.exponentialRampToValueAtTime(freq * s.caduta, t + durata);
    const picco = s.forma === "square" ? vol * 0.35 : vol;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(picco, t + 0.001);
    g.gain.exponentialRampToValueAtTime(0.0001, t + durata);
    osc.connect(g).connect(bus);
    osc.start(t);
    osc.stop(t + durata + 0.01);
  }

  // Un singolo click fuori dal programma (prova del suono, calibrazione).
  async clickSingolo(t, livello = "accento") {
    await this.prepara();
    const bus = this.ctx.createGain();
    bus.gain.value = this.volume;
    bus.connect(this.ctx.destination);
    this._click(t ?? this.ctx.currentTime + 0.02, livello, bus);
    setTimeout(() => bus.disconnect(), 1000 + Math.max(0, ((t ?? 0) - this.ctx.currentTime) * 1000));
  }

  // Dove siamo adesso: battuta corrente e battito (per la grafica).
  posizione() {
    const t = this.adesso;
    for (let i = this.battute.length - 1; i >= 0; i--) {
      const b = this.battute[i];
      if (b.inizio <= t) {
        if (t >= b.fine) return { battuta: b, battito: -1, finita: true };
        if (b.tipo === "pausa") return { battuta: b, battito: -1, restano: b.fine - t };
        const dBattito = 60 / b.bpm;
        return { battuta: b, battito: Math.floor((t - b.inizio) / dBattito), fase: ((t - b.inizio) % dBattito) / dBattito };
      }
    }
    return null;
  }
}

// ---------------------------------------------------------------- piani dei blocchi

// Trasforma un blocco del programma in una sequenza di battute "da suonare" e pause.
// Ogni elemento: {bpm, click, k} oppure {pausa: secondi}. Per il modo fisso a minuti la sequenza è senza fine
// e il blocco si chiude quando il tempo suonato raggiunge la durata.
export function creaPiano(b) {
  const alterna = k => b.click_no > 0 ? (k % (b.click_si + b.click_no)) < b.click_si : true;
  let elementi = null;
  if (b.modo === "rampa") {
    elementi = [];
    const su = b.bpm_fine >= b.bpm;
    const gradini = [];
    for (let v = b.bpm; su ? v < b.bpm_fine : v > b.bpm_fine; v += su ? b.passo : -b.passo) gradini.push(v);
    gradini.push(b.bpm_fine);
    let k = 0;
    const aggiungi = (bpm, n) => { for (let i = 0; i < n; i++, k++) elementi.push({ bpm, click: alterna(k), k }); };
    gradini.forEach(v => aggiungi(v, b.ogni_battute));
    if (b.tieni_battute) aggiungi(b.bpm_fine, b.tieni_battute);
    if (b.andata_ritorno) gradini.slice(0, -1).reverse().forEach(v => aggiungi(v, b.ogni_battute));
  } else if (b.modo === "blocchi") {
    elementi = [];
    for (let r = 0; r < b.ripetizioni; r++) {
      const bpm = Math.max(20, Math.min(400, b.bpm + r * b.passo_ripetizione));
      for (let k = 0; k < b.suona_battute; k++) elementi.push({ bpm, click: alterna(k), k, giro: r + 1 });
      if (r < b.ripetizioni - 1 && b.pausa_secondi > 0) elementi.push({ pausa: b.pausa_secondi, giro: r + 1 });
    }
  } else if (b.durata_tipo === "battute") {
    elementi = [];
    for (let k = 0; k < Math.round(b.durata); k++) elementi.push({ bpm: b.bpm, click: alterna(k), k });
  }
  return {
    pos: 0,
    secondiSuonati: 0,         // secondi delle battute "suona" già consegnate (per il modo a minuti)
    limiteSecondi: elementi ? null : b.durata * 60,
    totale: elementi ? elementi.length : null,
    elemento(i) {
      if (elementi) return elementi[i] || null;
      return { bpm: b.bpm, click: alterna(i), k: i };
    },
    anteprima() { return this.elemento(this.pos); },
    prossimo(durataBattuta) {
      if (this.limiteSecondi !== null && this.secondiSuonati >= this.limiteSecondi - 0.01) return null;
      const e = this.elemento(this.pos);
      if (!e) return null;
      this.pos++;
      return e;
    },
    // il motore ha consegnato una battuta "suona" lunga `s` secondi
    conta(s) { this.secondiSuonati += s; },
    // si torna indietro di `n` elementi (battute programmate ma non suonate quando si mette in pausa)
    indietro(n, secondi) { this.pos = Math.max(0, this.pos - n); this.secondiSuonati = Math.max(0, this.secondiSuonati - secondi); },
    // stima della durata totale del blocco in secondi, con l'eventuale correzione di bpm dell'utente
    durataStimata(correzione = 0) {
      if (!elementi) return this.limiteSecondi;
      return elementi.reduce((s, e) => s + (e.pausa ? e.pausa : b.battiti * 60 / Math.max(20, e.bpm + correzione)), 0);
    },
  };
}

// Tap tempo: media degli ultimi intervalli.
export class Tap {
  constructor() { this.colpi = []; }
  colpo() {
    const t = performance.now();
    if (this.colpi.length && t - this.colpi[this.colpi.length - 1] > 2000) this.colpi = [];
    this.colpi.push(t);
    this.colpi = this.colpi.slice(-6);
    if (this.colpi.length < 2) return null;
    const intervalli = this.colpi.slice(1).map((x, i) => x - this.colpi[i]);
    return Math.round(60000 / (intervalli.reduce((a, b) => a + b) / intervalli.length));
  }
}

// Rilevatore dei colpi sul pad, eseguito nel thread audio (AudioWorklet).
// Per ogni colpo manda al programma il momento esatto (stesso orologio del metronomo) e il volume di picco.
// Niente forma d'onda, niente registrazione: solo tempi e livelli.
//
// Il file è scritto senza "export" così può essere provato anche con Node (vedi tests/rilevatore.test.cjs).

class Rilevatore {
  constructor(frequenza, opzioni = {}) {
    this.fs = frequenza;
    this.imposta(opzioni);
    // filtro passa-alto (toglie rimbombi e rumori bassi)
    const rc = 1 / (2 * Math.PI * 150);
    this.aHp = rc / (rc + 1 / frequenza);
    this.xPrec = 0;
    this.yPrec = 0;
    this.inviluppo = 0;
    // inviluppo "a tenuta": segue subito i picchi, li tiene 5 ms (più di un periodo della risonanza del pad)
    // e poi scende in 10 ms; così non ondeggia a ogni oscillazione del suono
    this.tenuta = Math.round(0.005 * frequenza);
    this.restaTenuta = 0;
    this.decadimento = Math.exp(-1 / (0.010 * frequenza));
    this.fondo = 0.0005;                                      // rumore di fondo stimato
    this.salitaFondo = 1 - Math.exp(-1 / (0.6 * frequenza));
    this.discesaFondo = 1 - Math.exp(-1 / (0.15 * frequenza));
    this.ultimoColpo = -1;           // in campioni
    this.minimoDopo = 0;             // minimo dell'inviluppo dopo l'ultimo colpo (per i colpi ravvicinati)
    this.inMisura = null;            // colpo di cui sto misurando il picco
    this.n = 0;                      // campioni elaborati
  }

  imposta({ soglia, rapporto, refrattario } = {}) {
    if (soglia !== undefined) this.soglia = soglia;            // livello minimo assoluto (0..1)
    else if (this.soglia === undefined) this.soglia = 0.02;
    if (rapporto !== undefined) this.rapporto = rapporto;      // quanto sopra il fondo
    else if (this.rapporto === undefined) this.rapporto = 4;
    if (refrattario !== undefined) this.refrattario = Math.round(refrattario * this.fs);
    else if (this.refrattario === undefined) this.refrattario = Math.round(0.03 * this.fs);
  }

  // Elabora un pezzo di segnale; `inizio` è l'indice del primo campione nel tempo assoluto.
  // Restituisce i colpi finiti di misurare: [{campione, picco}]
  elabora(dati, inizio) {
    const colpi = [];
    const finestraPicco = Math.round(0.02 * this.fs);
    for (let i = 0; i < dati.length; i++) {
      const x = dati[i];
      const y = this.aHp * (this.yPrec + x - this.xPrec);
      this.xPrec = x;
      this.yPrec = y;
      const v = y < 0 ? -y : y;
      if (v >= this.inviluppo) { this.inviluppo = v; this.restaTenuta = this.tenuta; }
      else if (this.restaTenuta > 0) this.restaTenuta--;
      else this.inviluppo *= this.decadimento;
      const env = this.inviluppo;
      const campione = inizio + i;

      if (this.inMisura) {
        if (v > this.inMisura.picco) this.inMisura.picco = v;
        if (campione - this.inMisura.campione >= finestraPicco) {
          colpi.push(this.inMisura);
          this.inMisura = null;
          this.minimoDopo = this.inviluppo;    // da qui in poi cerco il punto più basso della coda del colpo
        }
      }

      const soglia = Math.max(this.soglia, this.fondo * this.rapporto);
      const lontano = this.ultimoColpo < 0 || campione - this.ultimoColpo >= this.refrattario;
      if (!this.inMisura && this.ultimoColpo >= 0 && env < this.minimoDopo) this.minimoDopo = env;
      const risalito = this.ultimoColpo < 0 || (!this.inMisura && env > this.minimoDopo * 3);
      if (env > soglia && lontano && risalito) {
        if (this.inMisura) colpi.push(this.inMisura);
        this.inMisura = { campione, picco: v };
        this.ultimoColpo = campione;
        this.minimoDopo = env;
      }

      // il fondo segue il segnale lentamente in salita e più in fretta in discesa, ma non durante i colpi
      if (!this.inMisura) {
        this.fondo += (env - this.fondo) * (env > this.fondo ? this.salitaFondo : this.discesaFondo);
        if (this.fondo < 0.0002) this.fondo = 0.0002;
      }
    }
    this.n += dati.length;
    return colpi;
  }
}

if (typeof registerProcessor === "function") {
  class ProcessoreColpi extends AudioWorkletProcessor {
    constructor() {
      super();
      this.rilevatore = new Rilevatore(sampleRate);
      this.somma = 0;
      this.picco = 0;
      this.conta = 0;
      this.port.onmessage = e => this.rilevatore.imposta(e.data || {});
    }

    process(ingressi) {
      const canali = ingressi[0];
      if (!canali || !canali.length) return true;
      const dati = canali[0];
      for (const c of this.rilevatore.elabora(dati, currentFrame)) {
        this.port.postMessage({ tipo: "colpo", t: c.campione / sampleRate, picco: c.picco });
      }
      for (let i = 0; i < dati.length; i++) {
        const v = Math.abs(dati[i]);
        this.somma += v * v;
        if (v > this.picco) this.picco = v;
      }
      this.conta += dati.length;
      if (this.conta >= 2048) {
        this.port.postMessage({ tipo: "livello", rms: Math.sqrt(this.somma / this.conta), picco: this.picco,
          fondo: this.rilevatore.fondo });
        this.somma = 0; this.picco = 0; this.conta = 0;
      }
      return true;
    }
  }
  registerProcessor("rilevatore-colpi", ProcessoreColpi);
}

if (typeof module !== "undefined") module.exports = { Rilevatore };

// Microfono: ascolta i colpi sul pad (nessuna registrazione, solo tempi e livelli dei colpi).

export const microfonoDisponibile = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.AudioWorkletNode);

export function preferenze() {
  const n = (k, d) => { const v = parseFloat(localStorage.getItem(k)); return isFinite(v) ? v : d; };
  return {
    latenzaMs: n("latenza_ms", 0),
    calibrato: localStorage.getItem("latenza_ms") !== null,
    soglia: n("soglia_colpi", 0.02),
  };
}

export class Microfono {
  constructor() {
    this.suColpo = null;
    this.suLivello = null;
  }

  async avvia(ctx, { soglia } = {}) {
    if (!microfonoDisponibile()) {
      throw new Error(location.protocol === "http:" && !["127.0.0.1", "localhost"].includes(location.hostname)
        ? "Sull'iPad il microfono funziona solo dall'indirizzo sicuro (https): attivalo in Impostazioni."
        : "Questo browser non permette di usare il microfono.");
    }
    this.ctx = ctx;
    this.flusso = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
    });
    await ctx.audioWorklet.addModule("/static/worklet-colpi.js?v=2");
    this.sorgente = ctx.createMediaStreamSource(this.flusso);
    this.nodo = new AudioWorkletNode(ctx, "rilevatore-colpi", { numberOfInputs: 1, numberOfOutputs: 1 });
    this.muto = ctx.createGain();
    this.muto.gain.value = 0;            // il nodo deve essere collegato all'uscita per lavorare, ma senza suonare
    this.sorgente.connect(this.nodo).connect(this.muto).connect(ctx.destination);
    this.nodo.port.onmessage = e => {
      if (e.data.tipo === "colpo") this.suColpo?.(e.data);
      else if (e.data.tipo === "livello") this.suLivello?.(e.data);
    };
    this.imposta({ soglia: soglia ?? preferenze().soglia });
    this.attivo = true;
  }

  // soglia: livello minimo (0..1); refrattario: secondi minimi tra due colpi
  imposta(valori) { this.nodo?.port.postMessage(valori); }

  ferma() {
    this.attivo = false;
    try { this.sorgente?.disconnect(); this.nodo?.disconnect(); this.muto?.disconnect(); } catch (e) { /* */ }
    this.flusso?.getTracks().forEach(t => t.stop());
    this.flusso = null;
  }
}

// Misura il ritardo tra il click programmato e il suono che torna dal microfono (altoparlanti → microfono).
// Va fatta senza cuffie. Restituisce la mediana in millisecondi.
export async function calibra(motore, { colpi = 10, intervallo = 0.5, suAvanzamento } = {}) {
  const ctx = await motore.prepara();
  const mic = new Microfono();
  const sentiti = [];
  mic.suColpo = c => sentiti.push(c.t);
  await mic.avvia(ctx, { soglia: 0.004 });
  mic.imposta({ refrattario: 0.1 });
  await new Promise(r => setTimeout(r, 400));
  const inizio = ctx.currentTime + 0.3;
  const tempi = [];
  for (let i = 0; i < colpi; i++) {
    tempi.push(inizio + i * intervallo);
    motore.clickSingolo(inizio + i * intervallo, "accento");
  }
  for (let i = 0; i < colpi; i++) {
    await new Promise(r => setTimeout(r, intervallo * 1000));
    suAvanzamento?.((i + 1) / colpi);
  }
  await new Promise(r => setTimeout(r, 500));
  mic.ferma();
  const ritardi = [];
  for (const t of tempi) {
    const dopo = sentiti.filter(s => s >= t - 0.005 && s < t + 0.4).sort((a, b) => a - b)[0];
    if (dopo !== undefined) ritardi.push((dopo - t) * 1000);
  }
  if (ritardi.length < colpi / 2) {
    throw new Error(`Ho sentito solo ${ritardi.length} click su ${colpi}: alza il volume o avvicina il microfono, senza cuffie.`);
  }
  ritardi.sort((a, b) => a - b);
  const mediana = ritardi[Math.floor(ritardi.length / 2)];
  const spread = ritardi[Math.floor(ritardi.length * 0.8)] - ritardi[Math.floor(ritardi.length * 0.2)];
  return { latenzaMs: Math.round(mediana * 10) / 10, dispersione: spread, sentiti: ritardi.length };
}

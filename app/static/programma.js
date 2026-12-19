// Blocchi e programmi di studio: valori predefiniti e descrizioni leggibili (usati da Studio e Sessione).
import { creaPiano } from "/static/metronomo.js?v=4";

export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export const NOMI_MODO = { fisso: "Tempo fisso", rampa: "Endurance (rampa)", blocchi: "Blocchi con pause" };
export const NOMI_SUDD = { 1: "Solo battiti", 2: "Ottavi", 3: "Terzine", 4: "Sedicesimi", 6: "Sestine", 8: "Trentaduesimi" };

export function bloccoPredefinito(esercizio = null) {
  const bpm = esercizio?.bpm_obiettivo || 80;
  const r = esercizio?.ritmo;
  return {
    esercizio: esercizio ? { libro: esercizio.libro, id: esercizio.id } : null,
    titolo: esercizio ? esercizio.titolo : "Solo metronomo",
    modo: "fisso", bpm, battiti: r ? r.battiti : 4, suddivisione: 1, accento: true, attacco: 1,
    griglia: r ? r.suddivisione : 4,
    click_si: 4, click_no: 0, durata_tipo: "minuti", durata: 5,
    bpm_fine: bpm + 40, passo: 4, ogni_battute: 8, andata_ritorno: false, tieni_battute: 0,
    ripetizioni: 4, suona_battute: 16, pausa_secondi: 30, passo_ripetizione: 0,
  };
}

export function durataSecondi(b) {
  return creaPiano(b).durataStimata() + (b.attacco || 0) * b.battiti * 60 / b.bpm;
}

export function formattaDurata(s) {
  s = Math.round(s);
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60), r = s % 60;
  if (m < 60) return r ? `${m} min ${r} s` : `${m} min`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}

export function descriviBlocco(b) {
  const parti = [];
  if (b.modo === "fisso") {
    parti.push(`${b.bpm} bpm`, b.durata_tipo === "battute" ? `${Math.round(b.durata)} battute` : `${+b.durata} min`);
  } else if (b.modo === "rampa") {
    parti.push(`${b.bpm} → ${b.bpm_fine} bpm`, `${b.bpm_fine >= b.bpm ? "+" : "−"}${b.passo} ogni ${b.ogni_battute} battute`);
    if (b.tieni_battute) parti.push(`tieni ${b.tieni_battute} battute in cima`);
    if (b.andata_ritorno) parti.push("andata e ritorno");
  } else {
    parti.push(`${b.ripetizioni} × ${b.suona_battute} battute a ${b.bpm} bpm`, `pausa ${b.pausa_secondi} s`);
    if (b.passo_ripetizione) parti.push(`${b.passo_ripetizione > 0 ? "+" : ""}${b.passo_ripetizione} bpm a ripetizione`);
  }
  if (b.click_no > 0) parti.push(`click ${b.click_si} sì / ${b.click_no} no`);
  parti.push(`${b.battiti}/4`);
  if (b.suddivisione > 1) parti.push(`click in ${NOMI_SUDD[b.suddivisione].toLowerCase()}`);
  return parti.join(" · ");
}

export function nuovoId() {
  const a = new Uint8Array(8);
  crypto.getRandomValues(a);
  return [...a].map(x => x.toString(16).padStart(2, "0")).join("");
}

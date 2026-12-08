// Dalga formu seçim yardımcıları (saf fonksiyonlar).
export function clampSelection(start, end, duration) {
  const dur = Math.max(0, Number(duration) || 0);
  let s = Math.min(Math.max(0, Number(start) || 0), dur);
  let e = Math.min(Math.max(0, Number(end) || 0), dur);
  if (e < s) [s, e] = [e, s];
  if (e - s > 45) e = s + 45;
  if (e - s < 5) e = Math.min(dur, s + 5);
  if (e - s < 5 && dur >= 5) s = Math.max(0, e - 5);
  const r2 = (v) => Math.round(v * 100) / 100;
  return { start: r2(s), end: r2(e) };
}

export function formatTime(sec) {
  const t = Math.max(0, Math.floor(Number(sec) || 0));
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

export const ANALYZE_STEPS = [
  { key: "prepare", label: "Ses hazırlanıyor" },
  { key: "section", label: "Bölüm hazırlanıyor" },
  { key: "features", label: "Ton ölçülüyor" },
  { key: "listen", label: "Şarkı dinleniyor (Gemini)" },
  { key: "generate", label: "Ton üretiliyor" },
];

export function stepIndexForStage(stage) {
  return ANALYZE_STEPS.findIndex((s) => s.key === stage);
}

const r2 = (v) => Math.round(v * 100) / 100;

export function zoomAt(viewStart, viewEnd, center, factor, duration) {
  const dur = Math.max(0, Number(duration) || 0);
  const vs = Math.max(0, Number(viewStart) || 0);
  const ve = Math.min(dur, Number(viewEnd) || dur);
  const span0 = Math.max(0, ve - vs);
  if (dur === 0 || span0 === 0) return { start: 0, end: dur };
  const f = Math.max(0.1, Number(factor) || 1);
  let span = span0 / f;
  span = dur < 5 ? dur : Math.min(dur, Math.max(5, span));
  const c = Math.min(Math.max(Number(center) || 0, 0), dur);
  const ratio = Math.min(1, Math.max(0, (c - vs) / span0));
  let start = c - span * ratio;
  start = Math.min(Math.max(0, start), Math.max(0, dur - span));
  return { start: r2(start), end: r2(start + span) };
}

export function panView(viewStart, viewEnd, deltaSec, duration) {
  const dur = Math.max(0, Number(duration) || 0);
  const span = Math.max(0, (Number(viewEnd) || 0) - (Number(viewStart) || 0));
  const maxStart = Math.max(0, dur - span);
  const start = Math.min(Math.max(0, (Number(viewStart) || 0) + (Number(deltaSec) || 0)), maxStart);
  return { start: r2(start), end: r2(start + span) };
}

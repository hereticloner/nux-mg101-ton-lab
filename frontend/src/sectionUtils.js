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

// Saf önizleme yardımcıları: ton -> zincir parametreleri ve yeniden kurma anahtarı.
// DOM/AudioContext kullanmaz; TonePreview bu fonksiyonları doğrudan tüketir.
import { mapChain } from "./chainMap.js";

const clamp01 = (v) => Math.min(1, Math.max(0, v));

const STRUCTURE_BLOCKS = ["gate", "cmp", "efx", "amp", "cab", "eq", "mod", "dly", "rvb"];

function norm01(raw, def) {
  const n = Number(raw);
  if (!Number.isFinite(n)) return 0;
  const lo = Number(def?.min);
  const hi = Number(def?.max);
  const min = Number.isFinite(lo) ? lo : 0;
  const max = Number.isFinite(hi) ? hi : 100;
  if (!(max > min)) return clamp01(n / 100);
  return clamp01((n - min) / (max - min));
}

export function deriveGate(tone, catalog) {
  const gate = tone?.blocks?.gate;
  if (!gate || gate.on === false) return null;
  const block = (catalog?.blocks || []).find((b) => b.id === "gate");
  const modelName = gate.model;
  const model = block?.models?.find(
    (m) => String(m.name) === String(modelName) || String(m.id) === String(modelName),
  ) || block?.models?.[0];
  const defs = Object.fromEntries((model?.params || []).map((p) => [p.name, p]));
  return {
    on: true,
    sens01: norm01(gate.knobs?.sens ?? 50, defs.sens),
    decay01: norm01(gate.knobs?.decay ?? 30, defs.decay),
  };
}

export function chainStructureKey(tone) {
  return STRUCTURE_BLOCKS.map((id) => {
    const block = tone?.blocks?.[id] || {};
    return `${id}:${block.on === false ? 0 : 1}:${block.model ?? ""}`;
  }).join("|");
}

export function buildPreviewParams(tone, catalog) {
  return { ...mapChain(tone, catalog), gate: deriveGate(tone, catalog) };
}

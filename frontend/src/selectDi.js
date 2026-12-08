// Otomatik DI seçimi: prompt/ton adı sinyali > normalize amfi gain'i > aile sınırı.

export const PREVIEW_INPUTS = [
  { key: "clean", name: "Jazz / clean", url: "/preview/inputs/clean.di" },
  { key: "crunch", name: "Crunch ritim", url: "/preview/inputs/crunch.di" },
  { key: "metal", name: "Thrash ritim", url: "/preview/inputs/thrash.di" },
  { key: "lead", name: "Lead", url: "/preview/inputs/lead.di" },
];

const TEXT_RULES = [
  ["lead", /lead|solo|melodi|melody/],
  ["clean", /clean|jazz|ambient|ballad|balad|akustik/],
  ["metal", /metal|thrash|palm|dj|riff|hardcore/],
  ["crunch", /crunch|blues|rock|brit|country|funk/],
];

const CLEAN_FAMILY = new Set(["JAZZ CLEAN", "DELUXE RVB", "TWIN RVB", "SUPER RVB", "VIBRO KING", "TWEEDY"]);
const HIGH_GAIN_FAMILY = new Set(["SLO 100", "FIREMAN HBE", "DUAL RECT", "DIE VH4", "BRIT 2000", "UBER HIGAIN"]);

// /api/catalog payload'ı: {blocks:[{id,models:[{name,params:[{name,min,max}]}]}]}
function gainRange(model, catalog) {
  const blocks = catalog?.blocks;
  if (!Array.isArray(blocks)) return [0, 100];
  const models = blocks.find((b) => b?.id === "amp")?.models;
  if (!Array.isArray(models)) return [0, 100];
  const byName = models.find((m) => String(m?.name || "").toUpperCase() === model);
  const entry = byName || models.find((m) => (m?.params || []).some((p) => p?.name === "gain"));
  const gain = entry?.params?.find((p) => p?.name === "gain");
  if (!gain) return [0, 100];
  const min = Number(gain.min);
  const max = Number(gain.max);
  if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return [0, 100];
  return [min, max];
}

export function selectDi(tone, { promptHint = "", catalog = null } = {}) {
  const amp = tone?.blocks?.amp || {};
  const model = String(amp.model || "").trim().toUpperCase();
  // Yeni prompt, ton adındaki eski sinyalden önce gelir: aksi hâlde adı "lead"
  // içeren yeni bir metal tonu yine lead DI ile çalar (kullanıcı takılma bildirdi).
  const fromPrompt = TEXT_RULES.find(([, re]) => re.test(String(promptHint || "").toLocaleLowerCase("tr")))?.[0];
  const fromName = TEXT_RULES.find(([, re]) => re.test(String(tone?.name || "").toLocaleLowerCase("tr")))?.[0];

  let key = fromPrompt || fromName;
  let reason = fromPrompt ? `prompt: ${fromPrompt}` : fromName ? `ad: ${fromName}` : "";
  if (!key) {
    const raw = Number(amp.knobs?.gain);
    const [min, max] = gainRange(model, catalog);
    const gain = Number.isFinite(raw) ? Math.min(1, Math.max(0, (raw - min) / (max - min))) : 0.5;
    key = gain <= 0.35 ? "clean" : gain <= 0.65 ? "crunch" : "metal";
    reason = `gain: ${gain.toFixed(2)}`;
  }

  if (CLEAN_FAMILY.has(model) && key === "metal") {
    key = "crunch";
    reason = `${model} clean ailesi; metal engellendi`;
  }
  if (HIGH_GAIN_FAMILY.has(model) && key === "clean") {
    key = "metal";
    reason = `${model} high-gain ailesi; clean engellendi`;
  }
  return { key, reason };
}

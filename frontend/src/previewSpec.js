// Canonical backend PreviewSpec için saf tarayıcı yardımcıları.
export function previewMode(search = "") {
  return new URLSearchParams(search).get("preview") === "v1" ? "v1" : "v2";
}

export const previewToneKey = (tone) => JSON.stringify(tone ?? {});

export const shouldApplyPreviewSpec = (requestKey, currentKey) => requestKey === currentKey;

export function previewSelectionFromSpec(spec) {
  if (!spec?.assets?.amp || !spec?.assets?.cab) return null;
  return { amp: spec.assets.amp, ir: spec.assets.cab };
}

export function applyPreviewVolume(chain, volume) {
  if (!chain) return null;
  return { ...chain, master: (chain.master ?? 0.8) * volume };
}

export function previewWarningText(warning) {
  const model = warning?.model ? ` (${warning.model})` : "";
  const messages = {
    "unknown-amp-fallback": "Bilinmeyen amfi: yaklaşık Marshall JCM800 kullanılıyor",
    "unknown-cab-fallback": "Bilinmeyen kabin: yaklaşık Mesa 412 IR kullanılıyor",
    "unsupported-mod": "Bu modülasyon modeli önizlemede desteklenmiyor; sinyal doğrudan geçiyor",
    "unsupported-efx": "Bu EFX modeli önizlemede desteklenmiyor; sinyal doğrudan geçiyor",
  };
  return `${messages[warning?.code] || "Bu blok yaklaşık önizleme kullanıyor"}${model}.`;
}

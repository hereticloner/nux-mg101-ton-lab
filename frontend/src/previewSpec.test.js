import test from "node:test";
import assert from "node:assert/strict";
import {
  applyPreviewVolume,
  previewMode,
  previewSelectionFromSpec,
  previewToneKey,
  previewWarningText,
  shouldApplyPreviewSpec,
} from "./previewSpec.js";

test("preview v2 varsayılan, ?preview=v1 geri dönüş", () => {
  assert.equal(previewMode(""), "v2");
  assert.equal(previewMode("?foo=1"), "v2");
  assert.equal(previewMode("?preview=v1"), "v1");
  assert.equal(previewMode("?preview=v2"), "v2");
});

test("stale spec cevabı yeni tone key'e uygulanmaz", () => {
  const oldKey = previewToneKey({ blocks: { amp: { model: "BRIT 800", knobs: { gain: 40 } } } });
  const newKey = previewToneKey({ blocks: { amp: { model: "BRIT 800", knobs: { gain: 41 } } } });
  assert.equal(shouldApplyPreviewSpec(oldKey, oldKey), true);
  assert.equal(shouldApplyPreviewSpec(oldKey, newKey), false);
});

test("asset seçimi canonical spec'ten gelir, local fallback kullanılmaz", () => {
  const spec = {
    assets: {
      amp: { id: "deluxe", name: "Fender Deluxe Reverb", url: "/preview/models/deluxe-a2.nam" },
      cab: { id: "eminence", name: "Eminence Governor", url: "/preview/irs/eminence.ir" },
    },
  };
  assert.deepEqual(previewSelectionFromSpec(spec), {
    amp: spec.assets.amp,
    ir: spec.assets.cab,
  });
  assert.equal(previewSelectionFromSpec(null), null);
});

test("volume canonical master ile çarpılır, chain parametreleri mutasyona uğramaz", () => {
  const chain = { master: 0.6, amp: { inputGainDb: 2 } };
  assert.deepEqual(applyPreviewVolume(chain, 0.5), {
    master: 0.3,
    amp: { inputGainDb: 2 },
  });
  assert.equal(chain.master, 0.6);
  assert.equal(applyPreviewVolume(chain, 0).master, 0);
  assert.equal(applyPreviewVolume(null, 0.5), null);
});

test("canonical uyarılar kullanıcıya Türkçe ve model bilgisiyle gösterilir", () => {
  assert.match(previewWarningText({ code: "unsupported-mod", model: "HARMONY" }), /desteklenmiyor.*HARMONY/);
  assert.match(previewWarningText({ code: "unknown-amp-fallback", model: "UNKNOWN" }), /JCM800.*UNKNOWN/);
});

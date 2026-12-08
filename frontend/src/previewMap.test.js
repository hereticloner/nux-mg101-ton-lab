import test from "node:test";
import assert from "node:assert/strict";
import { previewSelection, buildPreviewAssets } from "./previewMap.js";

test("bilinen amfi ve kabin eşlenir", () => {
  const sel = previewSelection({ blocks: { amp: { model: "BRIT 800" }, cab: { model: "GREEN 412" } } });
  assert.equal(sel.ampKey, "jcm");
  assert.equal(sel.irKey, "celestion");
});

test("gözden geçirilmiş özel eşlemeler korunur", () => {
  const bass = previewSelection({ blocks: { amp: { model: "BASS MATE" }, cab: { model: "JAZZ 212" } } });
  assert.equal(bass.ampKey, "ampeg");
  assert.equal(bass.irKey, "ampeg");
  const jazz = previewSelection({ blocks: { amp: { model: "JAZZ CLEAN" }, cab: { model: "TWIN 212" } } });
  assert.equal(jazz.ampKey, "jc");
});

test("bilinmeyen model varsayılana düşer", () => {
  const sel = previewSelection({ blocks: { amp: { model: "YOK" }, cab: { model: "YOK" } } });
  assert.equal(sel.ampKey, "jcm");
  assert.equal(sel.irKey, "mesa");
});

test("A/B kullanıcı modelini varsayılan yapar", () => {
  const sel = previewSelection({ blocks: {} });
  const userModel = { name: "my.nam", url: "blob:model" };
  const off = buildPreviewAssets(sel, { userModel, ab: false });
  assert.equal(off.models.find((m) => m.default).url, sel.amp.url);
  const on = buildPreviewAssets(sel, { userModel, ab: true });
  assert.equal(on.models.find((m) => m.default).url, "blob:model");
});

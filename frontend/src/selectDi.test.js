import test from "node:test";
import assert from "node:assert/strict";
import { selectDi, PREVIEW_INPUTS } from "./selectDi.js";

const tone = (model, gain = 50) => ({
  name: "X",
  blocks: { amp: { model, knobs: { gain } } },
});

test("lead promptu lead DI seçer", () => {
  assert.equal(selectDi(tone("DELUXE RVB", 20), { promptHint: "Charon Air lead melodisi" }).key, "lead");
});

test("clean promptu clean DI seçer (yüksek gain'e rağmen)", () => {
  assert.equal(selectDi(tone("DELUXE RVB", 95), { promptHint: "ambient ballad" }).key, "clean");
});

test("metal promptu metal DI seçer", () => {
  assert.equal(selectDi(tone("BRIT 800", 10), { promptHint: "Thrash dj riff" }).key, "metal");
});

test("crunch promptu crunch DI seçer", () => {
  assert.equal(selectDi(tone("JAZZ CLEAN", 10), { promptHint: "blues rock" }).key, "crunch");
});

test("gain eşikleri: <=0.35 clean, <=0.65 crunch, üstü metal", () => {
  assert.equal(selectDi(tone("BRIT 800", 35)).key, "clean");
  assert.equal(selectDi(tone("BRIT 800", 36)).key, "crunch");
  assert.equal(selectDi(tone("BRIT 800", 65)).key, "crunch");
  assert.equal(selectDi(tone("BRIT 800", 80)).key, "metal");
});

// Gerçek /api/catalog payload'ı: {blocks:[{id,models:[{name,params:[{name,min,max}]}]}]}
const catalogWithGain = (min, max, name = "BRIT 800") => ({
  blocks: [{ id: "amp", models: [{ name, params: [{ name: "gain", min, max }] }] }],
});

test("katalog aralığı normalize eder (blocks payload, min=0 max=127: 44 => clean, 90 => metal)", () => {
  const catalog = catalogWithGain(0, 127);
  assert.equal(selectDi(tone("BRIT 800", 44), { catalog }).key, "clean");
  assert.equal(selectDi(tone("BRIT 800", 90), { catalog }).key, "metal");
});

test("sıfır olmayan min normalize eder (min=20 max=80: 50 => 0.5 crunch, 62 => 0.7 metal)", () => {
  // Aile guard'ını devre dışı bırakmak için ne clean ne high-gain ailesinden model
  const catalog = catalogWithGain(20, 80, "BRIT 800");
  assert.equal(selectDi(tone("BRIT 800", 50), { catalog }).key, "crunch");
  // ham/100 olsaydı 0.62 => crunch kalırdı; min kaydırması 0.7 => metal yapar
  assert.equal(selectDi(tone("BRIT 800", 62), { catalog }).key, "metal");
  // display_name eşleşmezse gain parametresi olan ilk amp modeline düşer
  assert.equal(selectDi(tone("BILINMEYEN", 62), { catalog }).key, "metal");
});

test("aile sınırları: clean aile metal olamaz, high-gain aile clean olamaz", () => {
  assert.equal(selectDi(tone("JAZZ CLEAN", 95)).key, "crunch");
  assert.equal(selectDi(tone("DELUXE RVB", 95)).key, "crunch");
  assert.equal(selectDi(tone("TWIN RVB", 95)).key, "crunch");
  assert.equal(selectDi(tone("SUPER RVB", 95)).key, "crunch");
  assert.equal(selectDi(tone("VIBRO KING", 95)).key, "crunch");
  assert.equal(selectDi(tone("TWEEDY", 95)).key, "crunch");
  assert.equal(selectDi(tone("SLO 100", 5)).key, "metal");
  assert.equal(selectDi(tone("FIREMAN HBE", 5)).key, "metal");
  assert.equal(selectDi(tone("DUAL RECT", 5)).key, "metal");
  assert.equal(selectDi(tone("DIE VH4", 5)).key, "metal");
  assert.equal(selectDi(tone("BRIT 2000", 5)).key, "metal");
  assert.equal(selectDi(tone("UBER HIGAIN", 5)).key, "metal");
});

test("bilinmeyen ton / boş girdi crunch varsayılanı", () => {
  assert.equal(selectDi({}).key, "crunch");
  assert.equal(selectDi(null).key, "crunch");
  assert.equal(selectDi(tone("BILINMEYEN", 0)).key, "clean");
});

test("yeni prompt ton adındaki eski lead sinyalini ezer", () => {
  const named = { name: "SLO LEAD", blocks: { amp: { model: "SLO 100", knobs: { gain: 80 } } } };
  assert.equal(selectDi(named, { promptHint: "thrash metal riff" }).key, "metal");
  const brit = { name: "BRIT LEAD", blocks: { amp: { model: "BRIT 800", knobs: { gain: 80 } } } };
  assert.equal(selectDi(brit, { promptHint: "clean jazz ambient" }).key, "clean");
});

test("prompt yokken ton adı sinyali çalışır", () => {
  const named = { name: "CRUNCH TIME", blocks: { amp: { model: "BRIT 800", knobs: { gain: 10 } } } };
  assert.equal(selectDi(named, { promptHint: "" }).key, "crunch");
});

test("PREVIEW_INPUTS dört key'li giriş içerir", () => {
  assert.deepEqual(PREVIEW_INPUTS.map((i) => i.key), ["clean", "crunch", "metal", "lead"]);
  assert.deepEqual(PREVIEW_INPUTS.map((i) => i.url), [
    "/preview/inputs/clean.di",
    "/preview/inputs/crunch.di",
    "/preview/inputs/thrash.di",
    "/preview/inputs/lead.di",
  ]);
  for (const i of PREVIEW_INPUTS) assert.ok(i.name && i.url);
});

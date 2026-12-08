import test from "node:test";
import assert from "node:assert/strict";
import { mapChain } from "./chainMap.js";

const catalog = { blocks: [
  { id: "eq", models: [{ name: "6-EQ", params: [
    { name: "parameter_0", label: "100 Hz" }, { name: "parameter_1", label: "220 Hz" },
    { name: "parameter_2", label: "500 Hz" }, { name: "parameter_3", label: "1.2 kHz" },
    { name: "parameter_4", label: "2.6 kHz" }, { name: "parameter_5", label: "6.4 kHz" },
  ] }] },
  { id: "mod", models: [{ name: "CE-1", params: [{ name: "inten" }, { name: "depth" }, { name: "rate" }] }] },
  { id: "amp", models: [{ name: "JAZZ CLEAN", params: [
    { name: "gain", min: 0, max: 100 }, { name: "bright", min: 0, max: 1 },
    { name: "level", min: 0, max: 100 }, { name: "bass", min: 0, max: 100 },
    { name: "middle", min: 0, max: 100 }, { name: "treb", min: 0, max: 100 },
    { name: "pres", min: 0, max: 100 }, { name: "cut", min: 0, max: 100 },
    { name: "tone", min: 0, max: 100 },
  ] }] },
  { id: "cab", models: [{ name: "JAZZ 212", params: [
    { name: "level", min: 0, max: 100 }, { name: "low_cut", min: 0, max: 100 },
    { name: "high_cut", min: 0, max: 100 },
  ] }] },
] };

const tone = { blocks: {
  cmp: { on: true, model: "RED COMP", knobs: { sensitivity: 50, output: 50 } },
  efx: { on: true, model: "T SCREAMER", knobs: { drive: 50, tone: 50, level: 50 } },
  eq: { on: true, model: "6-EQ", knobs: { parameter_0: 50, parameter_1: 75, parameter_2: 25, parameter_3: 50, parameter_4: 50, parameter_5: 50 } },
  mod: { on: true, model: "CE-1", knobs: { inten: 50, depth: 50, rate: 50 } },
  dly: { on: true, model: "ANALOG DELAY", knobs: { time: 50, repeat: 50, mix: 50, tone: 50 } },
  rvb: { on: true, model: "ROOM", knobs: { decay: 50, tone: 50, level: 50 } },
  sr: { knobs: { patch_level: 75 } },
} };

const withBlock = (id, block) => ({ blocks: { [id]: block } });

test("kompresör ve drive değerleri", () => {
  const p = mapChain(tone, catalog);
  assert.equal(p.cmp.threshold, -30);
  assert.equal(p.cmp.ratio, 5);
  assert.equal(p.cmp.makeupDb, 0);
  assert.equal(p.efx.drive, 16);
  assert.equal(p.efx.tone, 4300);
});

test("EQ frekansları kHz'i çevirir", () => {
  const p = mapChain(tone, catalog);
  assert.deepEqual(p.eq.bands.map((b) => b.freq), [100, 220, 500, 1200, 2600, 6400]);
  assert.equal(p.eq.bands[1].gain, 6);
  assert.equal(p.eq.bands[2].gain, -6);
});

test("mod, delay, reverb ve master", () => {
  const p = mapChain(tone, catalog);
  assert.equal(p.mod.type, "chorus");
  assert.equal(p.mod.rate, 4.1);
  assert.equal(p.dly.time, 0.40625);
  assert.equal(p.dly.feedback, 0.425);
  assert.equal(p.dly.mix, 0.25);
  assert.equal(p.rvb.decay, 1.1);
  assert.equal(p.rvb.mix, 0.4);
  assert.ok(Math.abs(p.master - 0.6) < 1e-9);
});

test("kapalı blok null döner", () => {
  const p = mapChain({ blocks: { cmp: { on: false }, sr: {} } }, catalog);
  assert.equal(p.cmp, null);
  assert.ok(Math.abs(p.master - 0.6) < 1e-9);
});

test("amp gain 0/50/100 -> -10/0/+10 dB; levelDb katalog aralığından", () => {
  const amp = (gain, level) => withBlock("amp", { on: true, model: "JAZZ CLEAN", knobs: { gain, level } });
  assert.equal(mapChain(amp(0, 0), catalog).amp.inputGainDb, -10);
  assert.equal(mapChain(amp(50, 50), catalog).amp.inputGainDb, 0);
  assert.equal(mapChain(amp(100, 100), catalog).amp.inputGainDb, 10);
  assert.equal(mapChain(amp(0, 0), catalog).amp.levelDb, -12);
  assert.equal(mapChain(amp(50, 50), catalog).amp.levelDb, 0);
  assert.equal(mapChain(amp(100, 100), catalog).amp.levelDb, 12);
  const noCatalog = mapChain(amp(50, 50), null);
  assert.equal(noCatalog.amp.inputGainDb, 0);
  assert.equal(noCatalog.amp.model, "JAZZ CLEAN");
  assert.equal(noCatalog.amp.on, true);
});

test("amp EQ telafisi: formüller ve eksik knob 0 dB", () => {
  const p = mapChain(withBlock("amp", { on: true, model: "JAZZ CLEAN", knobs: {
    bass: 100, middle: 0, treb: 50, pres: 100, bright: 1, cut: 100, tone: 0,
  } }), catalog);
  assert.equal(p.amp.eq.bassDb, 6);
  assert.equal(p.amp.eq.middleDb, -6);
  assert.equal(p.amp.eq.trebleDb, 0);
  assert.equal(p.amp.eq.presenceDb, 5);
  assert.equal(p.amp.eq.brightDb, 3); // bright 0-1 normalize edilir
  assert.equal(p.amp.eq.cutDb, -4);
  assert.equal(p.amp.eq.toneDb, -6);
  assert.deepEqual(mapChain(withBlock("amp", { on: true }), null).amp.eq, {
    bassDb: 0, middleDb: 0, trebleDb: 0, presenceDb: 0, brightDb: 0, cutDb: 0, toneDb: 0,
  });
  // katalog yoksa 0-100 varsayılır: bright=1 -> 1%
  assert.ok(Math.abs(mapChain(withBlock("amp", { knobs: { bright: 1 } }), null).amp.eq.brightDb - (0.01 - 0.5) * 6) < 1e-9);
});

test("kabin levelDb/cut formülleri ve eski level alanı", () => {
  const cab = (knobs) => withBlock("cab", { on: true, model: "JAZZ 212", knobs });
  const mid = mapChain(cab({ level: 50, low_cut: 50, high_cut: 50 }), catalog).cab;
  assert.equal(mid.level, 0.5);
  assert.equal(mid.levelDb, 0);
  assert.equal(Math.round(mid.lowCutHz), 141);
  assert.equal(mid.highCutHz, 10000);
  const ends = mapChain(cab({ level: 100, low_cut: 0, high_cut: 0 }), catalog).cab;
  assert.equal(ends.levelDb, 12);
  assert.equal(ends.lowCutHz, 20);
  assert.equal(ends.highCutHz, 5000);
  const top = mapChain(cab({ level: 0, low_cut: 100, high_cut: 100 }), catalog).cab;
  assert.equal(top.levelDb, -12);
  assert.equal(top.lowCutHz, 1000);
  assert.equal(top.highCutHz, 20000);
});

test("EFX profili: tubescreamer, dist, fuzz, boost ve unsupported", () => {
  const efx = (model) => mapChain(withBlock("efx", { on: true, model, knobs: { drive: 50, tone: 50, level: 50 } }), null).efx;
  const ts = efx("T SCREAMER");
  assert.equal(ts.profile, "tubescreamer");
  assert.equal(ts.curve, "soft");
  assert.equal(ts.midBoostDb, 6);
  const dist = efx("DIST+");
  assert.equal(dist.profile, "dist");
  assert.equal(dist.curve, "hard");
  assert.equal(dist.midBoostDb, 3);
  assert.deepEqual([efx("BLUES DRIVE").profile, efx("MORNING DRIVE").curve], ["blues", "soft"]);
  assert.deepEqual([efx("MUF DIST").profile, efx("RED FUZZ").curve], ["fuzz", "fuzz"]);
  assert.deepEqual([efx("RC BST").profile, efx("KATANA").curve], ["boost", "soft"]);
  assert.equal(efx("TOUCH WAH").profile, "unsupported");
  assert.equal(efx("TOUCH WAH").midBoostDb, 0);
});

test("MOD aileleri ve supported bayrağı", () => {
  const mod = (model) => mapChain(withBlock("mod", { on: true, model, knobs: { rate: 50, depth: 50, inten: 50 } }), null).mod;
  for (const m of ["CE-1", "CLASSIC CHORUS", "ST.CHORUS", "CHORUS+", "SCH-1"]) assert.equal(mod(m).type, "chorus");
  assert.equal(mod("VIBRATO").type, "vibrato");
  assert.equal(mod("DETUNE").type, "detune");
  assert.equal(mod("FLANGE").type, "flanger");
  assert.equal(mod("PH 90").type, "phaser");
  assert.equal(mod("PHASE 100").type, "phaser");
  assert.equal(mod("TREM").type, "tremolo");
  assert.equal(mod("U-VIBE").type, "rotary");
  assert.equal(mod("RTY SPK").type, "rotary");
  assert.equal(mod("HARMONY").type, "unsupported");
  assert.equal(mod("HARMONY").supported, false);
  assert.equal(mod("CE-1").supported, true);
});

test("DLY BPM'den türetilir ve clamp edilir", () => {
  const dly = (bpm) => mapChain({ bpm, blocks: { dly: { on: true, model: "ANALOG DELAY", knobs: { time: 50, repeat: 50, level: 50, tone: 50 } } } }, null).dly;
  assert.equal(dly(120).time, 0.40625);
  assert.ok(Math.abs(dly(60).time - 2 * dly(120).time) < 1e-9);
  assert.equal(dly(20).time, 1.2);
  assert.ok(Math.abs(dly(0).time - dly(120).time) < 1e-9);
});

test("RVB aileleri ve decay formülleri", () => {
  const rvb = (model) => mapChain(withBlock("rvb", { on: true, model, knobs: { decay: 50, tone: 50, level: 50 } }), null).rvb;
  assert.equal(rvb("ROOM").type, "room");
  assert.equal(rvb("ROOM").decay, 1.1);
  assert.equal(rvb("HALL").decay, 3);
  assert.equal(rvb("PLATE").decay, 2.2);
  assert.ok(Math.abs(rvb("SPRING").decay - 0.9) < 1e-9);
  assert.equal(rvb("SHIMMER").type, "hall");
  assert.equal(rvb("SHIMMER").decay, 2.75);
});

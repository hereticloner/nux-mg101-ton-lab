import test from "node:test";
import assert from "node:assert/strict";
import { deriveGate, chainStructureKey, buildPreviewParams } from "./previewParams.js";

const catalog = {
  blocks: [
    {
      id: "gate",
      models: [{
        id: 1,
        name: "NR",
        params: [
          { name: "sens", min: 0, max: 200 },
          { name: "decay", min: 10, max: 110 },
        ],
      }],
    },
    {
      id: "amp",
      models: [{ id: 1, name: "JAZZ CLEAN", params: [{ name: "gain", min: 0, max: 100 }] }],
    },
  ],
};

const gateTone = (patch = {}) => ({
  blocks: {
    gate: { on: true, model: "NR", knobs: { sens: 100, decay: 60 }, ...patch },
    amp: { on: true, model: "JAZZ CLEAN", knobs: { gain: 40 } },
  },
});

test("gate kapalıysa veya blok yoksa parametre üretilmez", () => {
  assert.equal(deriveGate(gateTone({ on: false }), catalog), null);
  assert.equal(deriveGate({ blocks: {} }, catalog), null);
});

test("gate sens/decay katalog aralığına göre normalize edilir", () => {
  const gate = deriveGate(gateTone(), catalog);
  assert.equal(gate.on, true);
  assert.equal(gate.sens01, 0.5);
  assert.ok(Math.abs(gate.decay01 - 0.5) < 1e-9);
});

test("gate değerleri 0-1 aralığına kırpılır", () => {
  const gate = deriveGate(gateTone({ knobs: { sens: -50, decay: 999 } }), catalog);
  assert.equal(gate.sens01, 0);
  assert.equal(gate.decay01, 1);
});

test("katalog yoksa ham değer /100 kabul edilir", () => {
  const gate = deriveGate(gateTone({ knobs: { sens: 65, decay: 35 } }), null);
  assert.ok(Math.abs(gate.sens01 - 0.65) < 1e-9);
  assert.ok(Math.abs(gate.decay01 - 0.35) < 1e-9);
});

test("chainStructureKey tüm blokların aç/kapa ve model değişimlerini kapsar", () => {
  const base = {
    blocks: {
      gate: { on: true, model: "NR" },
      cmp: { on: false, model: "RED COMP" },
      efx: { on: false, model: "T SCREAMER" },
      amp: { on: true, model: "JAZZ CLEAN" },
      cab: { on: true, model: "JAZZ 212" },
      eq: { on: false, model: "6-EQ" },
      mod: { on: false, model: "CE-1" },
      dly: { on: false, model: "ANALOG DELAY" },
      rvb: { on: true, model: "ROOM" },
    },
  };
  const key = chainStructureKey(base);
  for (const id of ["gate", "cmp", "efx", "amp", "cab", "eq", "mod", "dly", "rvb"]) {
    const off = { blocks: { ...base.blocks, [id]: { ...base.blocks[id], on: !base.blocks[id].on } } };
    const renamed = { blocks: { ...base.blocks, [id]: { ...base.blocks[id], model: "BASKA" } } };
    assert.notEqual(chainStructureKey(off), key, `${id} on değişimi`);
    assert.notEqual(chainStructureKey(renamed), key, `${id} model değişimi`);
  }
  const knob = { blocks: { ...base.blocks, amp: { ...base.blocks.amp, knobs: { gain: 99 } } } };
  assert.equal(chainStructureKey(knob), key, "knob değişimi zinciri yeniden kurmaz");
});

test("buildPreviewParams mapChain sonucuna gate'i ekler", () => {
  const params = buildPreviewParams(gateTone(), catalog);
  assert.equal(params.amp.on, true);
  assert.equal(params.gate.on, true);
  assert.equal(params.gate.sens01, 0.5);
  assert.equal(buildPreviewParams(gateTone({ on: false }), catalog).gate, null);
});

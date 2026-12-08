import test from "node:test";
import assert from "node:assert/strict";
import { irInBandGainDb, bufferRmsDb } from "./irGain.js";

const SR = 48000;

function buffer(channels) {
  return {
    numberOfChannels: channels.length,
    sampleRate: SR,
    getChannelData: (ch) => channels[ch],
  };
}

test("tek tap impulse band içi kazancı ~0 dB verir", () => {
  const len = 2048;
  const left = new Float32Array(len);
  left[0] = 1;
  const db = irInBandGainDb(buffer([left, new Float32Array(len)]));
  assert.ok(Number.isFinite(db), "finite olmalı");
  assert.ok(Math.abs(db) < 2, `0 dB'e yakın olmalı, geldi: ${db}`);
});

test("çok sessiz stereo buffer clamp sınırlarında patlamaz", () => {
  const len = 2048;
  const tiny = new Float32Array(len).fill(1e-20);
  const db = irInBandGainDb(buffer([tiny, tiny.slice()]));
  assert.ok(Number.isFinite(db), "finite olmalı");
  assert.ok(db >= -48, `alt clamp: ${db}`);
  assert.ok(db <= 24, `üst clamp: ${db}`);
});

test("sessiz buffer RMS -Infinity yerine güvenli alt sınır verir", () => {
  const len = 2048;
  const db = bufferRmsDb(buffer([new Float32Array(len), new Float32Array(len)]));
  assert.ok(Number.isFinite(db), `finite olmalı, geldi: ${db}`);
  assert.ok(db < -100, `çok düşük olmalı, geldi: ${db}`);
});

test("bufferRmsDb tüm kanalların karesel ortalamasıdır", () => {
  const len = 4;
  const left = Float32Array.from([1, 1, 1, 1]);
  const right = Float32Array.from([0, 0, 0, 0]);
  const db = bufferRmsDb(buffer([left, right]));
  assert.ok(Math.abs(db - 20 * Math.log10(Math.SQRT1_2)) < 1e-6, `geldi: ${db}`);
});

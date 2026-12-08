import test from "node:test";
import assert from "node:assert/strict";
import { gateTargetGain, gateThresholdDb, gateReleaseSec } from "./gateMath.js";

test("eşik üstü RMS gate'i tamamen açar", () => {
  assert.equal(gateTargetGain(-30, -35, 0.2), 1);
  assert.equal(gateTargetGain(-35, -35, 0.2), 1);
});

test("eşik altı RMS kazancı küçültür ve önceki env'den fazla açmaz", () => {
  const just = gateTargetGain(-36, -35, 1);
  const deep = gateTargetGain(-50, -35, 1);
  const silent = gateTargetGain(-Infinity, -35, 1);
  assert.ok(just < 1, `eşik altı 1 olmalı, geldi: ${just}`);
  assert.ok(deep < just, `derinlik kazancı küçültmeli: ${deep} < ${just}`);
  assert.ok(silent < 0.01, `sessizlik kapanmalı: ${silent}`);
  assert.ok(gateTargetGain(-50, -35, 0.01) <= 0.01, "kapalı env ani açılmaz");
});

test("sens ve decay 0-1 aralığını eşik/süreye çevirir", () => {
  assert.equal(gateThresholdDb(0), -55);
  assert.equal(gateThresholdDb(1), -15);
  assert.equal(gateThresholdDb(0.5), -35);
  assert.ok(Math.abs(gateReleaseSec(0) - 0.05) < 1e-9);
  assert.ok(Math.abs(gateReleaseSec(1) - 0.5) < 1e-9);
  assert.ok(Math.abs(gateReleaseSec(0.5) - 0.275) < 1e-9);
});

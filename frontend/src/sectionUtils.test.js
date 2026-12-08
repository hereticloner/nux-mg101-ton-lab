import test from "node:test";
import assert from "node:assert/strict";
import { clampSelection, formatTime } from "./sectionUtils.js";

test("clampSelection 45 saniyeyi asamaz", () => {
  const s = clampSelection(10, 120, 300);
  assert.equal(s.end - s.start, 45);
});

test("clampSelection en az 5 saniye yapar", () => {
  const s = clampSelection(10, 12, 300);
  assert.equal(s.end - s.start, 5);
});

test("clampSelection sinirlar icinde kalir", () => {
  const s = clampSelection(-5, 9999, 60);
  assert.ok(s.start >= 0);
  assert.ok(s.end <= 60);
});

test("formatTime mm:ss verir", () => {
  assert.equal(formatTime(65), "1:05");
  assert.equal(formatTime(9), "0:09");
  assert.equal(formatTime(600), "10:00");
});

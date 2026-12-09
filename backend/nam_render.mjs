// NAM offline render (Node). Kullanim: node nam_render.mjs <model.nam> <in.raw> <out.raw>
// Girdi/cikti: mono float32 little-endian, 48 kHz. Cikis kodu: 0 ok, 1 hata, 3 ornekleme orani uyumsuzlugu.
globalThis.AudioWorkletProcessor = class {};
globalThis.registerProcessor = () => {};

import { existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const pkgCandidates = [
  join(scriptDir, "nam-engine", "node_modules", "neural-amp-modeler-wasm"),
  join(scriptDir, "node_modules", "neural-amp-modeler-wasm"),
  join(scriptDir, "..", "frontend", "node_modules", "neural-amp-modeler-wasm"),
  "/app/nam-engine/node_modules/neural-amp-modeler-wasm",
];
const pkgDir = pkgCandidates.find((p) => existsSync(join(p, "dist", "engine", "nam-engine.wasm")));
if (!pkgDir) {
  console.error("nam paketi bulunamadi: " + pkgCandidates.join(", "));
  process.exit(1);
}

// Worklet dosyasi createNamEngine'i export etmez; gecici modüle export ekle.
const workletSrc = readFileSync(join(pkgDir, "dist", "engine", "nam-worklet.js"), "utf8");
const tmpDir = mkdtempSync(join(tmpdir(), "nam-engine-"));
const localModule = join(tmpDir, "nam-local.mjs");
writeFileSync(localModule, workletSrc + "\nexport default createNamEngine;\n");
const { default: createNamEngine } = await import(pathToFileURL(localModule).href);

const [modelPath, inPath, outPath] = process.argv.slice(2);
if (!modelPath || !inPath || !outPath) {
  console.error("kullanim: node nam_render.mjs <model.nam> <in.raw> <out.raw>");
  process.exit(1);
}
const wasmBytes = readFileSync(join(pkgDir, "dist", "engine", "nam-engine.wasm"));
const mod = await createNamEngine({ wasmBinary: wasmBytes });
const quantum = 128;
const inst = mod._nam_createInstance(48000, quantum);
const json = readFileSync(modelPath, "utf8");
const byteLength = mod.lengthBytesUTF8(json) + 1;
const ptr = mod._malloc(byteLength);
mod.stringToUTF8(json, ptr, byteLength);
const ok = mod._nam_loadModel(inst, ptr, -1);
mod._free(ptr);
if (!ok) {
  console.error("model yuklenemedi: " + mod.UTF8ToString(mod._nam_getLastError()));
  process.exit(1);
}
const expectedSr = mod._nam_getExpectedSampleRate(inst);
if (expectedSr && expectedSr !== 48000) {
  console.error("ornekleme orani uyumsuz: model " + expectedSr + " bekliyor");
  mod._nam_destroyInstance(inst);
  process.exit(3);
}
const input = new Float32Array(readFileSync(inPath).buffer);
const outBuf = new Float32Array(input.length);
const bufferPtr = mod._nam_getBuffer(inst);
for (let i = 0; i < input.length; i += quantum) {
  const n = Math.min(quantum, input.length - i);
  const view = mod.HEAPF32.subarray(bufferPtr >> 2, (bufferPtr >> 2) + quantum);
  view.set(input.subarray(i, i + n));
  if (n < quantum) view.fill(0, n);
  mod._nam_process(inst, n);
  outBuf.set(view.subarray(0, n), i);
}
writeFileSync(outPath, Buffer.from(outBuf.buffer, outBuf.byteOffset, outBuf.byteLength));
mod._nam_destroyInstance(inst);

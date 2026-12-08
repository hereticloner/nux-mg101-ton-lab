import test, { mock } from "node:test";
import assert from "node:assert/strict";
import { NamEngine } from "neural-amp-modeler-wasm/engine";
import { createChain, createPostRack, createPreRack, makeReverbImpulse } from "./audioChain.js";
import { dbToGain } from "./irGain.js";

function makeStubContext() {
  const created = {
    gains: [], biquads: [], delays: [], compressors: [], waveShapers: [], analysers: [], sources: [],
    oscillators: [], convolvers: [],
  };
  const param = (value = 0) => ({
    value,
    setTargetAtTime(v) {
      this.value = v;
    },
  });
  const node = (extra = {}) => ({
    connections: [],
    connect(dest) {
      this.connections.push(dest);
      return dest;
    },
    disconnect() {},
    ...extra,
  });
  return {
    sampleRate: 48000,
    currentTime: 0,
    destination: node({}),
    created,
    createGain() {
      const n = node({ gain: param(1) });
      created.gains.push(n);
      return n;
    },
    createBiquadFilter() {
      const n = node({ type: "lowpass", frequency: param(350), Q: param(1), gain: param(0) });
      created.biquads.push(n);
      return n;
    },
    createDelay() {
      const n = node({ delayTime: param(0) });
      created.delays.push(n);
      return n;
    },
    createDynamicsCompressor() {
      const n = node({
        threshold: param(-24),
        ratio: param(12),
        attack: param(0.003),
        release: param(0.25),
        knee: param(30),
      });
      created.compressors.push(n);
      return n;
    },
    createWaveShaper() {
      const n = node({ curve: null, oversample: "none" });
      created.waveShapers.push(n);
      return n;
    },
    createOscillator() {
      const n = node({ frequency: param(1), type: "sine", start() {}, stop() {} });
      created.oscillators.push(n);
      return n;
    },
    createConvolver() {
      const n = node({ buffer: null, normalize: true });
      created.convolvers.push(n);
      return n;
    },
    createAnalyser() {
      const n = node({ fftSize: 2048 });
      created.analysers.push(n);
      return n;
    },
    createBufferSource() {
      const n = node({ buffer: null, loop: false, start() {}, stop() { this.stopped = true; } });
      created.sources.push(n);
      return n;
    },
    createBuffer(channels, length) {
      const data = Array.from({ length: channels }, () => new Float32Array(length));
      return {
        numberOfChannels: channels,
        length,
        sampleRate: 48000,
        getChannelData: (ch) => data[ch],
      };
    },
    async decodeAudioData() {
      return this.createBuffer(1, 8);
    },
  };
}

test("dbToGain irGain tek kaynağından gelir", () => {
  assert.equal(dbToGain(0), 1);
  assert.ok(Math.abs(dbToGain(6) - 1.995) < 0.01);
});

test("reverb impulse uzunluğu ve sönümü", () => {
  const ctx = makeStubContext();
  const buf = makeReverbImpulse(ctx, 0.5, 3);
  assert.equal(buf.length, 24000);
  assert.equal(buf.numberOfChannels, 2);
  const ch = buf.getChannelData(0);
  const rms = (a) => Math.sqrt(a.reduce((s, v) => s + v * v, 0) / a.length);
  assert.ok(rms([...ch.slice(0, 1000)]) > rms([...ch.slice(-1000)]));
});

test("kapalı raf girişten çıkışa doğrudan bağlanır", () => {
  const ctx = makeStubContext();
  const rack = createPreRack(ctx, { cmp: null, efx: null });
  assert.ok(rack.input.connections.includes(rack.output));
});

test("pre-rack kompresör makeup kazancını uygular ve günceller", () => {
  const ctx = makeStubContext();
  const rack = createPreRack(ctx, {
    cmp: { threshold: -30, ratio: 5, attack: 0.003, release: 0.25, makeupDb: 6 },
    efx: null,
  });
  const makeup = ctx.created.gains.find((g) => Math.abs(g.gain.value - dbToGain(6)) < 1e-9);
  assert.ok(makeup, "makeup gain düğümü kurulmalı");
  assert.equal(ctx.created.compressors[0].threshold.value, -30);
  rack.update({ cmp: { threshold: -20, ratio: 8, makeupDb: 0 }, efx: null });
  assert.equal(makeup.gain.value, 1);
  assert.equal(ctx.created.compressors[0].threshold.value, -20);
});

test("EFX profilleri: TS mid peak, fuzz lowpass, unsupported bypass", () => {
  const efx = { curve: "soft", midBoostDb: 6, drive: 16, tone: 4300, level: 0.6 };
  const tsCtx = makeStubContext();
  createPreRack(tsCtx, { cmp: null, efx: { ...efx, profile: "tubescreamer" } });
  const mid = tsCtx.created.biquads.find((b) => b.type === "peaking" && b.frequency.value === 800);
  assert.ok(mid, "TS orta tepe filtresi");
  assert.equal(mid.gain.value, 6);

  const fuzzCtx = makeStubContext();
  createPreRack(fuzzCtx, { cmp: null, efx: { ...efx, curve: "fuzz", profile: "fuzz", midBoostDb: 0, tone: 8000 } });
  assert.ok(fuzzCtx.created.biquads.some((b) => b.type === "lowpass" && b.frequency.value <= 3000), "fuzz lowpass");

  const offCtx = makeStubContext();
  const off = createPreRack(offCtx, { cmp: null, efx: { ...efx, curve: null, profile: "unsupported" } });
  assert.equal(offCtx.created.waveShapers.length, 0, "unsupported curve okunmadan bypass");
  assert.ok(off.input.connections.includes(off.output));
});

test("post-rack amp EQ telafisi biquad'ları ve limiter", () => {
  const ctx = makeStubContext();
  createPostRack(ctx, {
    amp: { eq: { bassDb: 6, middleDb: -3, trebleDb: 2, presenceDb: 1, brightDb: 0, cutDb: -2, toneDb: 4 } },
    eq: null, mod: null, dly: null, rvb: null, master: 0.8,
  });
  const actual = ctx.created.biquads.slice(0, 7).map((b) => [b.type, Math.round(b.frequency.value), b.gain.value]);
  assert.deepEqual(actual, [
    ["lowshelf", 100, 6],
    ["peaking", 800, -3],
    ["highshelf", 3000, 2],
    ["peaking", 4500, 1],
    ["highshelf", 6000, 0],
    ["peaking", 700, -2],
    ["highshelf", 2000, 4],
  ]);
  const limiter = ctx.created.compressors.at(-1);
  assert.equal(limiter.threshold.value, -3);
  assert.equal(limiter.ratio.value, 20);
});

test("açık efektler beklenen düğümleri kurar", () => {
  const ctx = makeStubContext();
  const rack = createPostRack(ctx, {
    eq: { on: true, bands: [{ freq: 100, gain: 0 }, { freq: 6400, gain: 6 }] },
    mod: null,
    dly: { on: true, time: 0.375, feedback: 0.425, mix: 0.25, tone: 5000 },
    rvb: null,
    master: 0.6,
  });
  assert.deepEqual(
    ctx.created.biquads.filter((b) => b.type === "peaking").map((b) => b.frequency.value),
    [100, 6400],
  );
  assert.equal(ctx.created.delays[0].delayTime.value, 0.375);
  assert.equal(ctx.created.gains.at(-1).gain.value, 0.6);
  assert.ok(ctx.created.compressors.length >= 1);
  assert.ok(rack.input.connections.length > 0);
});

test("createChain kabin kazancı: normalize kapalı, bant içi gain ve cut filtreleri", async () => {
  const ctx = makeStubContext();
  const originalFetch = globalThis.fetch;
  const ir = ctx.createBuffer(2, 2048);
  ir.getChannelData(0)[0] = 1; // unit impulse -> ~0 dB in-band
  ctx.decodeAudioData = async () => ir;
  globalThis.fetch = async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  try {
    const chain = await createChain(ctx, {
      inputUrl: "input.di",
      irUrl: "cab.ir",
      params: {
        amp: { on: false },
        cab: { on: true, levelDb: 6, lowCutHz: 141, highCutHz: 10000 },
        master: 0.8,
      },
    });
    const conv = chain.nodes.cab;
    assert.equal(conv.normalize, false);
    assert.ok(chain.nodes.cabLow.connections.includes(conv));
    assert.equal(chain.nodes.cabLow.frequency.value, 141);
    assert.equal(chain.nodes.cabHigh.frequency.value, 10000);
    assert.ok(Math.abs(chain.nodes.cabIrGain.gain.value - 1) < 0.1, "birim impulse ~0 dB");
    assert.ok(Math.abs(chain.nodes.cabLevel.gain.value - dbToGain(6)) < 1e-9);
    // very quiet DI (-33 dB RMS) hits the +12 dB calibration ceiling
    assert.ok(Math.abs(chain.nodes.inputTrim.gain.value - dbToGain(12)) < 1e-9);
    chain.dispose();
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("amp kapalıyken amp EQ telafisi biquad üretmez", () => {
  const ctx = makeStubContext();
  const rack = createPostRack(ctx, {
    amp: { on: false, eq: { bassDb: 6, middleDb: 3, trebleDb: 2, presenceDb: 1, brightDb: 1, cutDb: -2, toneDb: 4 } },
    eq: null, mod: null, dly: null, rvb: null, master: 0.8,
  });
  assert.equal(ctx.created.biquads.length, 0, "kuru sinyali EQ boyamamalı");
  assert.ok(rack.input.connections.length > 0);
});

test("amp kapalıyken amp EQ update değerleri değiştirmez", () => {
  const ctx = makeStubContext();
  const rack = createPostRack(ctx, {
    amp: { on: true, eq: { bassDb: 6, middleDb: 0, trebleDb: 0, presenceDb: 0, brightDb: 0, cutDb: 0, toneDb: 0 } },
    eq: null, mod: null, dly: null, rvb: null, master: 0.8,
  });
  const bass = ctx.created.biquads.find((b) => b.type === "lowshelf" && b.frequency.value === 100);
  assert.equal(bass.gain.value, 6);
  rack.update({
    amp: { on: false, eq: { bassDb: -6, middleDb: 0, trebleDb: 0, presenceDb: 0, brightDb: 0, cutDb: 0, toneDb: 0 } },
    master: 0.8,
  });
  assert.equal(bass.gain.value, 6, "bypass sonrası knob değişimi uygulanmamalı");
});

test("A2 olmayan model Türkçe hata ile reddedilir, A2 kabul edilir", async () => {
  const ctx = makeStubContext();
  const loadModel = mock.fn(async () => ({ slimmable: false }));
  const attach = mock.method(NamEngine, "attach", async () => ({
    createNode: async () => ({ loadModel, dispose() {}, connect() {}, disconnect() {} }),
  }));
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    text: async () => "{}",
    arrayBuffer: async () => new ArrayBuffer(8),
  });
  const options = {
    modelUrl: "model.nam",
    inputUrl: "input.di",
    params: { amp: { on: true }, cab: { on: false }, master: 0.8 },
  };
  try {
    await assert.rejects(createChain(ctx, options), /Model yüklenemedi\. NAM dosyası A2 olmalı\./);
    assert.equal(loadModel.mock.callCount(), 1);
    loadModel.mock.mockImplementation(async () => ({ slimmable: true }));
    const chain = await createChain(makeStubContext(), options);
    assert.ok(chain.nodes.modelInfo?.slimmable, "A2 model kabul edilmeli");
    chain.dispose();
  } finally {
    attach.mock.restore();
    globalThis.fetch = originalFetch;
  }
});

test("createChain amp/cab kapalıyken kuru zincir ve metreler kurar", async () => {
  const ctx = makeStubContext();
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(8) });
  try {
    const chain = await createChain(ctx, {
      inputUrl: "input.di",
      params: { amp: { on: false }, cab: { on: false }, master: 0.8 },
    });
    assert.ok(chain.inputAnalyser && chain.outputAnalyser, "giriş/çıkış analyser");
    assert.equal(chain.nodes.gate, null, "worklet yoksa gate bypass");
    assert.equal(ctx.created.analysers.length, 2);
    chain.play();
    assert.equal(ctx.created.sources.length, 1);
    chain.pause();
    assert.equal(ctx.created.sources[0].stopped, true);
    chain.dispose();
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// --- Task 5: mod aileleri ve gerçek reverb IR'ları ---

test("vibrato tam ıslak: kuru bacak yok, gecikme birim kazanca bağlı", () => {
  const ctx = makeStubContext();
  createPostRack(ctx, {
    mod: { type: "vibrato", supported: true, rate: 5, depth: 0.5, mix: 0.5 },
    dly: null, rvb: null, master: 0.8,
  });
  const delay = ctx.created.delays[0];
  assert.ok(delay, "vibrato gecikme düğümü kurulmalı");
  const wet = delay.connections.find((n) => n.gain && n.gain.value === 1);
  assert.ok(wet, "tam ıslak: birim kazançlı ıslak düğüm");
  const dry = ctx.created.gains.find((g) => Math.abs(g.gain.value - 0.75) < 1e-9);
  assert.equal(dry, undefined, "split kuru bacağı (1 - mix/2) kurulmamalı");
  assert.ok(ctx.created.oscillators.length >= 1, "perde LFO'su var");
});

test("detune iki gecikme düğümü ve bir LFO kurar", () => {
  const ctx = makeStubContext();
  createPostRack(ctx, {
    mod: { type: "detune", supported: true, rate: 4, depth: 0.5, mix: 0.5 },
    dly: null, rvb: null, master: 0.8,
  });
  assert.equal(ctx.created.delays.length, 2, "sabit + süpürülen gecikme");
  assert.ok(ctx.created.oscillators.length >= 1, "süpürme LFO'su");
});

test("rotary gecikme ve LFO ile modüle edilen kazanç içerir", () => {
  const ctx = makeStubContext();
  createPostRack(ctx, {
    mod: { type: "rotary", supported: true, rate: 5, depth: 0.6, mix: 0.5 },
    dly: null, rvb: null, master: 0.8,
  });
  assert.ok(ctx.created.delays.length >= 1, "rotary gecikme düğümü");
  assert.ok(ctx.created.oscillators.length >= 2, "perde + genlik LFO'su");
  const modulated = ctx.created.gains.find((g) =>
    ctx.created.gains.some((src) => src.connections.includes(g.gain)),
  );
  assert.ok(modulated, "bir kazancın gain parametresi LFO'ya bağlı");
});

test("desteklenmeyen mod doğrudan bağlanır, DSP düğümü kurmaz", () => {
  const ctx = makeStubContext();
  const rack = createPostRack(ctx, {
    mod: { type: "unsupported", supported: false, rate: 5, depth: 0.5, mix: 0.5 },
    dly: null, rvb: null, master: 0.8,
  });
  assert.equal(ctx.created.delays.length, 0, "gecikme kurulmamalı");
  assert.equal(ctx.created.oscillators.length, 0, "LFO kurulmamalı");
  assert.ok(rack.input.connections.length > 0, "giriş doğrudan sonraki düğüme bağlı");
});

test("reverbBuffer verilirse convolver buffer'ı tam olarak o olur", () => {
  const ctx = makeStubContext();
  const buffer = ctx.createBuffer(2, 16);
  createPostRack(ctx, {
    rvb: { type: "hall", decay: 2, tone: 4000, mix: 0.4 },
    dly: null, mod: null, master: 0.8,
  }, { reverbBuffer: buffer });
  const conv = ctx.created.convolvers[0];
  assert.ok(conv, "convolver kurulmalı");
  assert.equal(conv.buffer, buffer, "sağlanan tampon doğrudan kullanılmalı");
});

test("createChain rvb.type için doğru IR'ı indirip convolver'a verir", async () => {
  const ctx = makeStubContext();
  const originalFetch = globalThis.fetch;
  const requested = [];
  const ir = ctx.createBuffer(2, 32);
  ctx.decodeAudioData = async () => ir;
  globalThis.fetch = async (url) => {
    requested.push(String(url));
    return { ok: true, arrayBuffer: async () => new ArrayBuffer(8) };
  };
  try {
    await createChain(ctx, {
      inputUrl: "input.di",
      params: {
        amp: { on: false }, cab: { on: false }, master: 0.8,
        rvb: { on: true, type: "room", decay: 1.2, tone: 4000, mix: 0.3 },
      },
    });
    assert.ok(
      requested.some((u) => u.includes("/preview/reverbs/room.ir")),
      "room IR URL'si istenmeli",
    );
    assert.equal(ctx.created.convolvers[0].buffer, ir, "decode edilen tampon convolver'a geçmeli");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("reverb IR indirilemezse üretilen impulse fallback'i kullanılır", async () => {
  const ctx = makeStubContext();
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    if (String(url).includes("/preview/reverbs/")) return { ok: false, status: 404 };
    return { ok: true, arrayBuffer: async () => new ArrayBuffer(8) };
  };
  try {
    await createChain(ctx, {
      inputUrl: "input.di",
      params: {
        amp: { on: false }, cab: { on: false }, master: 0.8,
        rvb: { on: true, type: "hall", decay: 3.8, tone: 4000, mix: 0.3 },
      },
    });
    const conv = ctx.created.convolvers[0];
    assert.ok(conv?.buffer, "convolver yine de bir tampona sahip olmalı");
    assert.equal(conv.buffer.numberOfChannels, 2, "fallback stereo impulse");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

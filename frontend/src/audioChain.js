// Approximate Web Audio chain for the MG-101 preview. MG-101 is not modelled exactly.
import { NamEngine } from "neural-amp-modeler-wasm/engine";
import { dbToGain, irInBandGainDb } from "./irGain.js";
import { gateThresholdDb, gateReleaseSec } from "./gateMath.js";

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Real reverb IRs served from /public/preview/reverbs/. SHIMMER maps to hall in chainMap.
export const REVERB_URLS = {
  room: "/preview/reverbs/room.ir",
  hall: "/preview/reverbs/hall.ir",
  plate: "/preview/reverbs/plate.ir",
  spring: "/preview/reverbs/spring.ir",
};

export function makeReverbImpulse(ctx, seconds, decay) {
  const len = Math.max(1, Math.floor(ctx.sampleRate * seconds));
  const buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const data = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / len) ** decay;
  }
  return buf;
}

function gain(ctx, value = 1) {
  const n = ctx.createGain();
  n.gain.value = value;
  return n;
}

function driveCurve(amount, shape = "soft") {
  const n = 1024;
  const curve = new Float32Array(n);
  const k = Math.max(1, amount);
  for (let i = 0; i < n; i++) {
    const x = (i * 2) / (n - 1) - 1;
    let y;
    if (shape === "hard") y = Math.tanh(x * k * 2) / Math.tanh(k * 2);
    else if (shape === "fuzz") {
      const a = Math.abs(x * k * 1.5);
      y = Math.sign(x) * ((1 - Math.exp(-a)) / (1 - Math.exp(-k * 1.5)));
    } else y = Math.tanh(x * k) / Math.tanh(k);
    curve[i] = clamp(y, -1, 1);
  }
  return curve;
}

function series(nodes) {
  for (let i = 0; i < nodes.length - 1; i++) nodes[i].connect(nodes[i + 1]);
}

// Wet/dry split: the dry path stays at full level, the wet path is mixed in.
function split(ctx, source, mix, all) {
  const sum = gain(ctx);
  const dry = gain(ctx, 1 - mix * 0.5);
  const wet = gain(ctx, mix);
  source.connect(dry);
  dry.connect(sum);
  all.push(sum, dry, wet);
  return { sum, wet };
}

// Blob URL keeps the gate processor in the frontend; no server-side worklet file.
const GATE_PROCESSOR_NAME = "mg101-gate";
const GATE_PROCESSOR_SOURCE = `
class Mg101Gate extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const o = options.processorOptions || {};
    this.thresholdDb = Number.isFinite(o.thresholdDb) ? o.thresholdDb : -35;
    this.release = Number.isFinite(o.release) ? o.release : 0.25;
    this.env = 1;
    this.port.onmessage = (e) => {
      if (!e.data) return;
      if (Number.isFinite(e.data.thresholdDb)) this.thresholdDb = e.data.thresholdDb;
      if (Number.isFinite(e.data.release)) this.release = e.data.release;
    };
  }
  process(inputs, outputs) {
    const input = inputs[0] || [];
    const output = outputs[0] || [];
    if (!output.length) return true;
    let sum = 0;
    let count = 0;
    for (let ch = 0; ch < input.length; ch++) {
      const d = input[ch];
      for (let i = 0; i < d.length; i++) { sum += d[i] * d[i]; count++; }
    }
    const rms = count ? Math.sqrt(sum / count) : 0;
    const rmsDb = 20 * Math.log10(Math.max(rms, 1e-9));
    let target;
    if (rmsDb >= this.thresholdDb) target = 1;
    else target = Math.min(10 ** (-Math.min(60, this.thresholdDb - rmsDb) / 20), this.env);
    const secs = Math.max(0.001, target > this.env ? 0.005 : this.release);
    this.env += (target - this.env) * (1 - Math.exp(-1 / (secs * sampleRate)));
    for (let ch = 0; ch < output.length; ch++) {
      const d = input[Math.min(ch, input.length - 1)];
      const out = output[ch];
      if (!d) { out.fill(0); continue; }
      for (let i = 0; i < out.length; i++) out[i] = d[i] * this.env;
    }
    return true;
  }
}
registerProcessor("${GATE_PROCESSOR_NAME}", Mg101Gate);
`;

async function createGate(ctx, gate) {
  if (!gate || gate.on === false || !ctx.audioWorklet) return null;
  if (typeof Blob === "undefined" || typeof URL?.createObjectURL !== "function") return null;
  let url;
  try {
    url = URL.createObjectURL(new Blob([GATE_PROCESSOR_SOURCE], { type: "application/javascript" }));
    await ctx.audioWorklet.addModule(url);
    return new AudioWorkletNode(ctx, GATE_PROCESSOR_NAME, {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [2],
      processorOptions: {
        thresholdDb: gateThresholdDb(gate.sens01 ?? 0.5),
        release: gateReleaseSec(gate.decay01 ?? 0.5),
      },
    });
  } catch {
    return null; // no worklet / blocked module: chain stays dry, no crash
  } finally {
    if (url) URL.revokeObjectURL(url);
  }
}

export function createPreRack(ctx, params, gateNode = null) {
  const input = gain(ctx);
  const output = gain(ctx);
  const all = [input, output];
  const chain = [input];
  let cmp = null;
  let cmpMakeup = null;
  let shaper = null;
  let toneFilter = null;
  let midFilter = null;
  let efxLevel = null;

  if (gateNode) {
    chain.push(gateNode);
    all.push(gateNode);
  }

  if (params.cmp) {
    cmp = ctx.createDynamicsCompressor();
    cmp.threshold.value = params.cmp.threshold;
    cmp.ratio.value = params.cmp.ratio;
    cmp.attack.value = params.cmp.attack;
    cmp.release.value = params.cmp.release;
    cmpMakeup = gain(ctx, dbToGain(params.cmp.makeupDb ?? 0));
    chain.push(cmp, cmpMakeup);
    all.push(cmp, cmpMakeup);
  }

  const profile = params.efx?.profile;
  if (params.efx && profile !== "unsupported") {
    shaper = ctx.createWaveShaper();
    shaper.curve = driveCurve(params.efx.drive, params.efx.curve || "soft");
    toneFilter = ctx.createBiquadFilter();
    toneFilter.type = "lowpass";
    toneFilter.frequency.value = profile === "fuzz" ? Math.min(params.efx.tone, 3000) : params.efx.tone;
    chain.push(shaper, toneFilter);
    all.push(shaper, toneFilter);
    if (profile === "tubescreamer") {
      midFilter = ctx.createBiquadFilter();
      midFilter.type = "peaking";
      midFilter.frequency.value = 800;
      midFilter.Q.value = 1;
      midFilter.gain.value = params.efx.midBoostDb ?? 0;
      chain.push(midFilter);
      all.push(midFilter);
    }
    efxLevel = gain(ctx, params.efx.level ?? 1);
    chain.push(efxLevel);
    all.push(efxLevel);
  }

  chain.push(output);
  series(chain);

  return {
    input,
    output,
    gate: gateNode,
    update(next) {
      const t = ctx.currentTime;
      if (cmp && next.cmp) {
        cmp.threshold.setTargetAtTime(next.cmp.threshold, t, 0.02);
        cmp.ratio.setTargetAtTime(next.cmp.ratio, t, 0.02);
        if (cmpMakeup) cmpMakeup.gain.setTargetAtTime(dbToGain(next.cmp.makeupDb ?? 0), t, 0.02);
      }
      if (shaper && next.efx && next.efx.profile !== "unsupported") {
        shaper.curve = driveCurve(next.efx.drive, next.efx.curve || "soft");
        toneFilter.frequency.setTargetAtTime(
          next.efx.profile === "fuzz" ? Math.min(next.efx.tone, 3000) : next.efx.tone, t, 0.02,
        );
        if (midFilter) midFilter.gain.setTargetAtTime(next.efx.midBoostDb ?? 0, t, 0.02);
        efxLevel.gain.setTargetAtTime(next.efx.level ?? 1, t, 0.02);
      }
      if (gateNode && next.gate && gateNode.port) {
        gateNode.port.postMessage({
          thresholdDb: gateThresholdDb(next.gate.sens01 ?? 0.5),
          release: gateReleaseSec(next.gate.decay01 ?? 0.5),
        });
      }
    },
    dispose() {
      all.forEach((n) => n.disconnect());
    },
  };
}

function createMod(ctx, mod, input, all) {
  // Unsupported families are a plain pass-through: allocate no DSP nodes.
  if (mod.supported === false || mod.type === "unsupported") {
    const passthrough = gain(ctx, 1);
    input.connect(passthrough);
    all.push(passthrough);
    return passthrough;
  }

  if (mod.type === "tremolo") {
    const node = gain(ctx, 1 - mod.depth / 2);
    const lfo = ctx.createOscillator();
    const depth = gain(ctx, mod.depth / 2);
    lfo.frequency.value = mod.rate;
    lfo.connect(depth);
    depth.connect(node.gain);
    lfo.start();
    input.connect(node);
    all.push(node, lfo, depth);
    return node;
  }

  if (mod.type === "vibrato") {
    // Pitch-only, fully wet: no dry leg at all.
    const delay = ctx.createDelay(0.1);
    delay.delayTime.value = 0.006;
    const lfo = ctx.createOscillator();
    const depth = gain(ctx, 0.003 * mod.depth);
    lfo.frequency.value = mod.rate;
    lfo.connect(depth);
    depth.connect(delay.delayTime);
    lfo.start();
    const wet = gain(ctx, 1);
    input.connect(delay);
    delay.connect(wet);
    all.push(delay, lfo, depth, wet);
    return wet;
  }

  if (mod.type === "detune") {
    // Two voices: a fixed delay and an LFO-swept delay summed into the wet leg.
    const fixed = ctx.createDelay(0.1);
    fixed.delayTime.value = 0.012;
    const swept = ctx.createDelay(0.1);
    swept.delayTime.value = 0.012;
    const lfo = ctx.createOscillator();
    const depth = gain(ctx, 0.004 * mod.depth);
    lfo.frequency.value = mod.rate;
    lfo.connect(depth);
    depth.connect(swept.delayTime);
    lfo.start();
    const { sum, wet } = split(ctx, input, mod.mix, all);
    input.connect(fixed);
    input.connect(swept);
    fixed.connect(wet);
    swept.connect(wet);
    all.push(fixed, swept, lfo, depth);
    return sum;
  }

  if (mod.type === "rotary") {
    // Slow amplitude rotation plus a pitch wobble on a short delay.
    const delay = ctx.createDelay(0.1);
    delay.delayTime.value = 0.005;
    const pitchLfo = ctx.createOscillator();
    const pitchDepth = gain(ctx, 0.002 * mod.depth);
    pitchLfo.frequency.value = mod.rate;
    pitchLfo.connect(pitchDepth);
    pitchDepth.connect(delay.delayTime);
    const amp = gain(ctx, 1 - 0.25 * mod.depth);
    const ampLfo = ctx.createOscillator();
    const ampDepth = gain(ctx, 0.25 * mod.depth);
    ampLfo.frequency.value = mod.rate / 2;
    ampLfo.connect(ampDepth);
    ampDepth.connect(amp.gain);
    pitchLfo.start();
    ampLfo.start();
    const { sum, wet } = split(ctx, input, mod.mix, all);
    input.connect(delay);
    delay.connect(amp);
    amp.connect(wet);
    all.push(delay, amp, pitchLfo, pitchDepth, ampLfo, ampDepth);
    return sum;
  }

  if (mod.type === "phaser") {
    const stages = [0, 1, 2, 3].map(() => {
      const f = ctx.createBiquadFilter();
      f.type = "allpass";
      f.frequency.value = 600;
      f.Q.value = 1;
      return f;
    });
    const lfo = ctx.createOscillator();
    const depth = gain(ctx, 300 * mod.depth);
    lfo.frequency.value = mod.rate;
    lfo.connect(depth);
    depth.connect(stages[0].frequency);
    lfo.start();
    const { sum, wet } = split(ctx, input, mod.mix, all);
    input.connect(stages[0]);
    series([stages[0], stages[1], stages[2], stages[3], wet]);
    all.push(...stages, lfo, depth);
    return sum;
  }

  // chorus / flanger: modulated delay
  const delay = ctx.createDelay(0.1);
  delay.delayTime.value = mod.type === "flanger" ? 0.005 : 0.02;
  const lfo = ctx.createOscillator();
  const depth = gain(ctx, (mod.type === "flanger" ? 0.002 : 0.005) * mod.depth);
  lfo.frequency.value = mod.rate;
  lfo.connect(depth);
  depth.connect(delay.delayTime);
  lfo.start();
  const { sum, wet } = split(ctx, input, mod.mix, all);
  input.connect(delay);
  delay.connect(wet);
  all.push(delay, lfo, depth);
  if (mod.type === "flanger") {
    const fb = gain(ctx, 0.4);
    delay.connect(fb);
    fb.connect(delay);
    all.push(fb);
  }
  return sum;
}

// [param, filter type, Hz] — amp knob compensation after the capture (spec table).
const AMP_EQ = [
  ["bassDb", "lowshelf", 100],
  ["middleDb", "peaking", 800],
  ["trebleDb", "highshelf", 3000],
  ["presenceDb", "peaking", 4500],
  ["brightDb", "highshelf", 6000],
  ["cutDb", "peaking", 700],
  ["toneDb", "highshelf", 2000],
];

function createAmpEq(ctx, params, all) {
  const eq = params?.amp?.eq;
  if (params?.amp?.on === false || !eq) return [];
  return AMP_EQ.map(([key, type, freq]) => {
    const f = ctx.createBiquadFilter();
    f.type = type;
    f.frequency.value = freq;
    f.Q.value = type === "peaking" ? 0.7 : 1;
    f.gain.value = eq[key] ?? 0;
    all.push(f);
    return { key, node: f };
  });
}

async function fetchBuffer(ctx, url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return ctx.decodeAudioData(await res.arrayBuffer());
}

const cabGainValue = (cab) =>
  cab?.levelDb !== undefined ? dbToGain(cab.levelDb) : (cab?.level ?? 1);

export async function createChain(ctx, { modelUrl, irUrl, inputUrl, params, reverbUrl }) {
  const useAmp = params.amp?.on !== false && Boolean(modelUrl);
  const useCab = params.cab?.on !== false && Boolean(irUrl);

  let engine = null;
  if (useAmp) {
    try {
      engine = await NamEngine.attach(ctx);
    } catch {
      throw new Error("Ses motoru başlatılamadı.");
    }
  }

  let amp = null;
  let modelInfo = null;
  let ampTrim = null;
  let ampLevel = null;
  if (useAmp) {
    amp = await engine.createNode();
    try {
      const res = await fetch(modelUrl);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      modelInfo = await amp.loadModel(await res.text());
      // The engine hands raw JSON to wasm; the A2 gate lives in the package's
      // AudioGraph layer, which this chain bypasses. Reject legacy models here.
      if (!modelInfo?.slimmable) throw new Error("Model yüklenemedi. NAM dosyası A2 olmalı.");
    } catch {
      throw new Error("Model yüklenemedi. NAM dosyası A2 olmalı.");
    }
    // modelInfo.hasLoudness means the engine already normalized to -18 dB;
    // keep the info for trim logging only, never apply a second loudness gain.
    ampTrim = gain(ctx, dbToGain(params.amp?.inputGainDb ?? 0));
    ampLevel = gain(ctx, dbToGain(params.amp?.levelDb ?? 0));
  }

  let cab = null;
  let cabLow = null;
  let cabHigh = null;
  let cabIrGain = null;
  let cabLevel = null;
  if (useCab) {
    let irBuffer;
    try {
      irBuffer = await fetchBuffer(ctx, irUrl);
    } catch {
      throw new Error("Kabin IR'ı okunamadı.");
    }
    cabLow = ctx.createBiquadFilter();
    cabLow.type = "highpass";
    cabLow.frequency.value = params.cab?.lowCutHz ?? 20;
    cab = ctx.createConvolver();
    cab.buffer = irBuffer;
    cab.normalize = false;
    if ("disableNormalization" in cab) cab.disableNormalization = true;
    cabIrGain = gain(ctx, dbToGain(clamp(-irInBandGainDb(irBuffer), -12, 12)));
    cabHigh = ctx.createBiquadFilter();
    cabHigh.type = "lowpass";
    cabHigh.frequency.value = params.cab?.highCutHz ?? 20000;
    cabLevel = gain(ctx, cabGainValue(params.cab));
  }

  let inputBuffer;
  try {
    inputBuffer = await fetchBuffer(ctx, inputUrl);
  } catch {
    throw new Error("Örnek gitar kaydı yüklenemedi.");
  }
  // DI dogal seviyesinde girer; seviye normalizasyonu capture karakterini bozar.
  const inputTrim = gain(ctx, 1);
  const inputAnalyser = ctx.createAnalyser();
  const outputAnalyser = ctx.createAnalyser();

  let reverbBuffer = null;
  if (params.rvb) {
    const url = reverbUrl || REVERB_URLS[params.rvb.type] || REVERB_URLS.room;
    try {
      reverbBuffer = await fetchBuffer(ctx, url);
    } catch {
      reverbBuffer = null; // generated impulse fallback lives in createPostRack
    }
  }

  const gate = await createGate(ctx, params.gate);
  const pre = createPreRack(ctx, params, gate);
  const post = createPostRack(ctx, params, { reverbBuffer });

  const chain = [pre.output];
  if (amp) chain.push(ampTrim, amp, ampLevel);
  if (cab) chain.push(cabLow, cab, cabIrGain, cabHigh, cabLevel);
  chain.push(post.input);
  series(chain);
  inputTrim.connect(pre.input);
  inputTrim.connect(inputAnalyser);
  post.output.connect(outputAnalyser);
  outputAnalyser.connect(ctx.destination);

  let source = null;
  function play() {
    if (source) return;
    source = ctx.createBufferSource();
    source.buffer = inputBuffer;
    source.loop = true;
    source.connect(inputTrim);
    source.start();
  }
  function pause() {
    if (!source) return;
    source.stop();
    source.disconnect();
    source = null;
  }
  function update(next) {
    const t = ctx.currentTime;
    pre.update(next);
    post.update(next);
    if (ampTrim && next.amp) ampTrim.gain.setTargetAtTime(dbToGain(next.amp.inputGainDb ?? 0), t, 0.02);
    if (ampLevel && next.amp) ampLevel.gain.setTargetAtTime(dbToGain(next.amp.levelDb ?? 0), t, 0.02);
    if (cabLow && next.cab) {
      cabLow.frequency.setTargetAtTime(next.cab.lowCutHz ?? 20, t, 0.02);
      cabHigh.frequency.setTargetAtTime(next.cab.highCutHz ?? 20000, t, 0.02);
      cabLevel.gain.setTargetAtTime(cabGainValue(next.cab), t, 0.02);
    }
  }
  function dispose() {
    pause();
    pre.dispose();
    post.dispose();
    if (amp) amp.dispose();
    [cab, inputTrim, inputAnalyser, outputAnalyser, ampTrim, ampLevel, cabLow, cabHigh, cabIrGain, cabLevel]
      .forEach((n) => n?.disconnect());
  }

  return {
    play,
    pause,
    update,
    dispose,
    nodes: {
      amp, cab, cabLevel, pre, post, gate, ampTrim, ampLevel,
      cabLow, cabHigh, cabIrGain, inputTrim, modelInfo,
    },
    inputAnalyser,
    outputAnalyser,
  };
}

export function createPostRack(ctx, params, options = {}) {
  const input = gain(ctx);
  const output = gain(ctx);
  const all = [input, output];
  let current = input;

  const ampEq = createAmpEq(ctx, params, all);
  const eqNodes = [];
  if (params.eq) {
    for (const band of params.eq.bands || []) {
      const f = ctx.createBiquadFilter();
      f.type = "peaking";
      f.frequency.value = band.freq;
      f.Q.value = 1;
      f.gain.value = band.gain;
      eqNodes.push(f);
      all.push(f);
    }
  }
  const filters = [...ampEq.map((e) => e.node), ...eqNodes];
  if (filters.length) {
    series([current, ...filters]);
    current = filters[filters.length - 1];
  }

  if (params.mod && params.mod.supported !== false) {
    current = createMod(ctx, params.mod, current, all);
  }

  let delay = null;
  let feedback = null;
  let delayTone = null;
  let delayWet = null;
  if (params.dly) {
    delay = ctx.createDelay(1);
    delay.delayTime.value = params.dly.time;
    feedback = gain(ctx, params.dly.feedback);
    delayTone = ctx.createBiquadFilter();
    delayTone.type = "lowpass";
    delayTone.frequency.value = params.dly.tone;
    const { sum, wet } = split(ctx, current, params.dly.mix, all);
    current.connect(delay);
    delay.connect(delayTone);
    delayTone.connect(feedback);
    feedback.connect(delay);
    delayTone.connect(wet);
    all.push(delay, feedback, delayTone);
    delayWet = wet;
    current = sum;
  }

  let reverbWet = null;
  if (params.rvb) {
    const conv = ctx.createConvolver();
    conv.buffer = options.reverbBuffer || makeReverbImpulse(ctx, params.rvb.decay, 2.5);
    const tone = ctx.createBiquadFilter();
    tone.type = "lowpass";
    tone.frequency.value = params.rvb.tone;
    const { sum, wet } = split(ctx, current, params.rvb.mix, all);
    current.connect(conv);
    conv.connect(tone);
    tone.connect(wet);
    all.push(conv, tone);
    reverbWet = wet;
    current = sum;
  }

  const limiter = ctx.createDynamicsCompressor();
  limiter.threshold.value = -3;
  limiter.ratio.value = 20;
  limiter.attack.value = 0.003;
  limiter.release.value = 0.1;
  const master = gain(ctx, params.master ?? 0.8);
  current.connect(limiter);
  limiter.connect(master);
  master.connect(output);
  all.push(limiter, master);

  return {
    input,
    output,
    update(next) {
      const t = ctx.currentTime;
      if (delay && next.dly) {
        delay.delayTime.setTargetAtTime(next.dly.time, t, 0.02);
        feedback.gain.setTargetAtTime(next.dly.feedback, t, 0.02);
        delayTone.frequency.setTargetAtTime(next.dly.tone, t, 0.02);
        if (delayWet) delayWet.gain.setTargetAtTime(next.dly.mix, t, 0.02);
      }
      if (reverbWet && next.rvb) reverbWet.gain.setTargetAtTime(next.rvb.mix, t, 0.02);
      if (next.amp?.on !== false) {
        ampEq.forEach(({ key, node }) => {
          node.gain.setTargetAtTime(next.amp?.eq?.[key] ?? 0, t, 0.02);
        });
      }
      if (next.eq) {
        next.eq.bands?.forEach((band, i) => {
          const node = eqNodes[i];
          if (node) {
            node.frequency.setTargetAtTime(band.freq, t, 0.02);
            node.gain.setTargetAtTime(band.gain, t, 0.02);
          }
        });
      }
      master.gain.setTargetAtTime(next.master ?? 0.8, t, 0.02);
    },
    dispose() {
      all.forEach((n) => {
        if (typeof n.stop === "function") n.stop();
        n.disconnect();
      });
    },
  };
}

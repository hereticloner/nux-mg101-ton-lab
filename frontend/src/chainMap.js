// Tone spec -> approximate Web Audio parameters. MG-101 is not modelled exactly.
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

function norm(raw, def) {
  const n = Number(raw);
  if (!Number.isFinite(n)) return 0;
  const lo = Number(def?.min);
  const hi = Number(def?.max);
  const min = Number.isFinite(lo) ? lo : 0;
  const max = Number.isFinite(hi) ? hi : 100;
  if (!(max > min)) return 0;
  return clamp((n - min) / (max - min), 0, 1);
}

function k(knobs, names, fallback = 50, defs = null) {
  for (const name of names) {
    const raw = knobs?.[name];
    if (raw !== undefined && raw !== null) return norm(raw, defs?.[name]);
  }
  return norm(fallback, defs?.[names[0]]);
}

const levelDb = (v) => v * 24 - 12;

function blockDef(catalog, id) {
  return (catalog?.blocks || []).find((b) => b.id === id);
}

function modelDef(catalog, id, modelName) {
  const def = blockDef(catalog, id);
  return def?.models?.find((m) => String(m.name) === String(modelName)) || def?.models?.[0];
}

function paramDefs(catalog, id, modelName) {
  const params = modelDef(catalog, id, modelName)?.params || [];
  return Object.fromEntries(params.map((p) => [p.name, p]));
}

function eqDb(knobs, names, defs, span, invert = false) {
  for (const name of names) {
    const raw = knobs?.[name];
    if (raw !== undefined && raw !== null) {
      const v = norm(raw, defs?.[name]);
      return (invert ? 0.5 - v : v - 0.5) * span;
    }
  }
  return 0;
}

function freqHz(label) {
  const text = String(label || "");
  const n = parseFloat(text);
  if (!Number.isFinite(n)) return NaN;
  return /khz/i.test(text) ? n * 1000 : n;
}

// model -> [family, curve, mid boost dB]
const EFX_PROFILES = {
  "T SCREAMER": ["tubescreamer", "soft", 6],
  "BLUES DRIVE": ["blues", "soft", 0],
  "MORNING DRIVE": ["blues", "soft", 0],
  "DIST+": ["dist", "hard", 3],
  CRUNCH: ["dist", "hard", 3],
  "DIST UNO": ["dist", "hard", 3],
  "RED DIST": ["dist", "hard", 3],
  "MODERN DIST": ["dist", "hard", 3],
  "MUF DIST": ["fuzz", "fuzz", 0],
  "RED FUZZ": ["fuzz", "fuzz", 0],
  "RC BST": ["boost", "soft", 0],
  "AC BST": ["boost", "soft", 0],
  KATANA: ["boost", "soft", 0],
  "TOUCH WAH": ["unsupported", null, 0],
};

const MOD_TYPES = {
  "CE-1": "chorus", "CLASSIC CHORUS": "chorus", "ST.CHORUS": "chorus",
  "CHORUS+": "chorus", "SCH-1": "chorus", VIBRATO: "vibrato",
  DETUNE: "detune", FLANGE: "flanger", "PH 90": "phaser",
  "PHASE 100": "phaser", TREM: "tremolo", "U-VIBE": "rotary",
  "RTY SPK": "rotary", HARMONY: "unsupported",
};

function modType(modelName) {
  const name = String(modelName || "").trim().toUpperCase();
  return MOD_TYPES[name] || "chorus";
}

// model -> [type, decay base, decay span]
const RVB_TYPES = {
  ROOM: ["room", 0.4, 1.4],
  HALL: ["hall", 1, 4],
  PLATE: ["plate", 0.8, 2.8],
  SPRING: ["spring", 0.3, 1.2],
  SHIMMER: ["hall", 1, 3.5],
};

export function mapChain(tone, catalog) {
  const blocks = tone?.blocks || {};
  const amp = blocks.amp || {};
  const cab = blocks.cab || {};
  const sr = blocks.sr || {};
  const knobs = (b) => b?.knobs || {};

  const ampDefs = paramDefs(catalog, "amp", amp.model);
  const cabDefs = paramDefs(catalog, "cab", cab.model);
  const ampKnobs = knobs(amp);
  const cabKnobs = knobs(cab);

  const ampGain01 = k(ampKnobs, ["gain"], 50, ampDefs);
  const ampLevel01 = k(ampKnobs, ["level"], 50, ampDefs);
  const cabLevel01 = k(cabKnobs, ["level"], 50, cabDefs);
  const cabLow01 = k(cabKnobs, ["low_cut"], 50, cabDefs);
  const cabHigh01 = k(cabKnobs, ["high_cut"], 50, cabDefs);

  const cmpDefs = paramDefs(catalog, "cmp", blocks.cmp?.model);
  const cmp = blocks.cmp?.on
    ? (() => {
        const kk = knobs(blocks.cmp);
        const s = k(kk, ["sensitivity", "sustain"], 50, cmpDefs);
        return {
          on: true,
          threshold: -50 + 40 * s,
          ratio: 2 + 6 * s,
          makeupDb: -6 + 12 * k(kk, ["output", "level"], 50, cmpDefs),
          attack: 0.003,
          release: 0.25,
        };
      })()
    : null;

  const efxDefs = paramDefs(catalog, "efx", blocks.efx?.model);
  const efx = blocks.efx?.on
    ? (() => {
        const kk = knobs(blocks.efx);
        const [profile, curve, midBoostDb] = EFX_PROFILES[String(blocks.efx.model || "").trim().toUpperCase()] || ["unsupported", null, 0];
        return {
          on: true,
          profile,
          curve,
          midBoostDb,
          drive: 1 + 30 * k(kk, ["distortion", "gain", "drive"], 50, efxDefs),
          tone: 600 + 7400 * k(kk, ["tone"], 50, efxDefs),
          level: 0.2 + 0.8 * k(kk, ["output", "level", "vol"], 50, efxDefs),
        };
      })()
    : null;

  const eqDef = modelDef(catalog, "eq", blocks.eq?.model);
  const eqParamDefs = Object.fromEntries((eqDef?.params || []).map((p) => [p.name, p]));
  const eq = blocks.eq?.on
    ? {
        on: true,
        bands: (eqDef?.params || [])
          .map((p) => ({ freq: freqHz(p.label), gain: (k(knobs(blocks.eq), [p.name], 50, eqParamDefs) - 0.5) * 24 }))
          .filter((b) => Number.isFinite(b.freq)),
      }
    : null;

  const modDefs = paramDefs(catalog, "mod", blocks.mod?.model);
  const mod = blocks.mod?.on
    ? (() => {
        const kk = knobs(blocks.mod);
        const type = modType(blocks.mod.model);
        return {
          on: true,
          type,
          supported: type !== "unsupported",
          rate: 0.1 + 8 * k(kk, ["rate", "speed"], 50, modDefs),
          depth: k(kk, ["depth"], 50, modDefs),
          mix: k(kk, ["inten", "mix", "balance"], 50, modDefs),
        };
      })()
    : null;

  const dlyDefs = paramDefs(catalog, "dly", blocks.dly?.model);
  const dly = blocks.dly?.on
    ? (() => {
        const kk = knobs(blocks.dly);
        const bpm = clamp(Number(tone?.bpm) || 120, 40, 300);
        const time01 = k(kk, ["time", "rate", "d_time"], 50, dlyDefs);
        return {
          on: true,
          time: clamp((60 / bpm) * (0.125 + 1.375 * time01), 0.03, 1.2),
          feedback: 0.85 * k(kk, ["repeat", "f_back", "repeats"], 50, dlyDefs),
          mix: 0.5 * k(kk, ["level", "mix", "echo", "inten", "d_level"], 50, dlyDefs),
          tone: 2000 + 6000 * k(kk, ["tone"], 50, dlyDefs),
        };
      })()
    : null;

  const rvbDefs = paramDefs(catalog, "rvb", blocks.rvb?.model);
  const rvb = blocks.rvb?.on
    ? (() => {
        const kk = knobs(blocks.rvb);
        const [type, base, span] = RVB_TYPES[String(blocks.rvb.model || "").trim().toUpperCase()] || RVB_TYPES.ROOM;
        return {
          on: true,
          type,
          decay: base + span * k(kk, ["decay"], 50, rvbDefs),
          tone: 1000 + 9000 * k(kk, ["tone"], 50, rvbDefs),
          mix: 0.8 * k(kk, ["level", "mix"], 50, rvbDefs),
        };
      })()
    : null;

  return {
    amp: {
      model: amp.model,
      on: amp.on !== false,
      inputGainDb: -10 + 20 * ampGain01,
      levelDb: levelDb(ampLevel01),
      eq: {
        bassDb: eqDb(ampKnobs, ["bass"], ampDefs, 12),
        middleDb: eqDb(ampKnobs, ["middle", "mid"], ampDefs, 12),
        trebleDb: eqDb(ampKnobs, ["treb", "treble"], ampDefs, 12),
        presenceDb: eqDb(ampKnobs, ["pres", "presence"], ampDefs, 10),
        brightDb: eqDb(ampKnobs, ["bright"], ampDefs, 6),
        cutDb: eqDb(ampKnobs, ["cut"], ampDefs, 8, true),
        toneDb: eqDb(ampKnobs, ["tone"], ampDefs, 12),
      },
    },
    cab: {
      model: cab.model,
      on: cab.on !== false,
      level: cabLevel01,
      levelDb: levelDb(cabLevel01),
      lowCutHz: 20 * 50 ** cabLow01,
      highCutHz: 5000 * 4 ** cabHigh01,
    },
    master: 0.8 * k(sr, ["patch_level"], 75),
    cmp,
    efx,
    eq,
    mod,
    dly,
    rvb,
  };
}

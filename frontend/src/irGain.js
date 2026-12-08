// Standalone level helpers. Mirrors neural-amp-modeler-wasm's irGain convention
// (100 Hz-5 kHz, 64 log-spaced DFT points, left channel, clamp [-48,+24] dB)
// without depending on the package internals.

export function dbToGain(db) {
  return 10 ** (db / 20);
}

const MIN_DB = -48;
const MAX_DB = 24;
const MIN_RMS_DB = -120;
const BAND_HZ = [100, 5000];
const DFT_POINTS = 64;

function logSpacedFrequencies(sampleRate, count) {
  const nyquist = sampleRate / 2;
  const low = Math.max(1, BAND_HZ[0]);
  const high = Math.min(nyquist, BAND_HZ[1]);
  if (high <= low) return [];
  const logLow = Math.log(low);
  const logHigh = Math.log(high);
  return Array.from({ length: count }, (_, i) =>
    Math.exp(logLow + ((logHigh - logLow) * i) / (count - 1)),
  );
}

// Goertzel magnitude at one frequency; O(n) per bin, 64 bins total.
function binMagnitude(data, sampleRate, freq) {
  const w = (2 * Math.PI * freq) / sampleRate;
  const coeff = 2 * Math.cos(w);
  let s0 = 0;
  let s1 = 0;
  let s2 = 0;
  for (let i = 0; i < data.length; i++) {
    s0 = data[i] + coeff * s1 - s2;
    s2 = s1;
    s1 = s0;
  }
  return Math.sqrt(Math.max(0, s1 * s1 + s2 * s2 - coeff * s1 * s2));
}

export function irInBandGainDb(buffer) {
  const data = buffer.getChannelData(0);
  const sampleRate = buffer.sampleRate;
  const freqs = logSpacedFrequencies(sampleRate, DFT_POINTS);
  if (!freqs.length || !data.length) return MIN_DB;

  let sumSquares = 0;
  for (const freq of freqs) {
    const mag = binMagnitude(data, sampleRate, freq);
    sumSquares += mag * mag;
  }
  // Unnormalized DFT: a unit impulse has ~unit magnitude in every bin,
  // so the 64-bin RMS average reads 0 dB.
  const rms = Math.sqrt(sumSquares / freqs.length);
  const db = 20 * Math.log10(Math.max(rms, Number.MIN_VALUE));
  return Math.max(MIN_DB, Math.min(MAX_DB, Number.isFinite(db) ? db : MIN_DB));
}

export function bufferRmsDb(buffer) {
  let sumSquares = 0;
  let count = 0;
  for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
    const data = buffer.getChannelData(ch);
    for (let i = 0; i < data.length; i++) {
      sumSquares += data[i] * data[i];
      count++;
    }
  }
  if (!count) return MIN_RMS_DB;
  const db = 10 * Math.log10(sumSquares / count);
  return Number.isFinite(db) ? Math.max(MIN_RMS_DB, db) : MIN_RMS_DB;
}

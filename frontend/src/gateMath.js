// Pure noise-gate math shared by the main thread and the Blob AudioWorklet.
// The worklet mirrors gateTargetGain verbatim; it adds only the time constants.

const clamp01 = (v) => (Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0.5);

export function gateThresholdDb(sens01) {
  return -55 + 40 * clamp01(sens01);
}

export function gateReleaseSec(decay01) {
  return 0.05 + 0.45 * clamp01(decay01);
}

// rmsDb below threshold is attenuated by the same dB amount (down to -60 dB).
// env is the previous smoothed gain: while below threshold the gate never opens
// past it, so the worklet's release ramp is the only way back up.
export function gateTargetGain(rmsDb, thresholdDb, env = 1) {
  if (!Number.isFinite(rmsDb) || !Number.isFinite(thresholdDb)) return 0;
  if (rmsDb >= thresholdDb) return 1;
  const below = Math.min(60, thresholdDb - rmsDb);
  const target = 10 ** (-below / 20);
  return Math.min(target, clamp01(env));
}

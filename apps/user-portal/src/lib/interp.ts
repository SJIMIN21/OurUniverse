/** Visualization-only interpolation between saved snapshots. No imports: also run by scripts/e2e/interp-check.mts. */

const wrap = (d: number) => d - Math.round(d);

/** True when both frames hold the same particle ids in the same order (same LOD permutation). */
export function sameIds(a: Uint32Array, b: Uint32Array) {
  if (a === b) return true;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

/**
 * Minimum-image interpolation in a periodic unit box: each particle moves along the shortest periodic displacement
 * from `from` to `to`, so a particle that crossed a face never streaks across the box. t = 0 and t = 1 are not
 * computed here; the caller shows the stored arrays unchanged at real snapshots.
 */
export function interpolate(from: Float32Array, to: Float32Array, t: number, out: Float32Array) {
  for (let i = 0; i < out.length; i++) {
    const v = from[i] + t * wrap(to[i] - from[i]);
    out[i] = v - Math.floor(v);
    if (out[i] >= 1) out[i] = 0; // 1 - ε in float64 can round to 1.0 in float32; same periodic point
  }
}

/** Interpolated scale factor between two snapshots (log-linear in a, as the engine's schedule). */
export const interpA = (a0: number, a1: number, t: number) => a0 * Math.pow(a1 / a0, t);


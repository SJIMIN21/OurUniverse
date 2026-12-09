/**
 * ILLUSTRATIVE particle distributions for UI development.
 *
 * This is NOT a cosmological simulation and NOT output of the UNIVERSE engine.
 * It builds a procedural "cosmic-web-like" point cloud (halos + filaments +
 * field) and moves particles from a near-uniform start toward it using a
 * linear-growth-factor interpolation. Every byte served from here is labeled
 * provenance = "example".
 */

export const LODS = [
  { level: 0, particle_count: 16_000 },
  { level: 1, particle_count: 48_000 },
  { level: 2, particle_count: 110_592 },
];

const N_MAX = LODS[LODS.length - 1].particle_count;

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussian(rand: () => number) {
  const u = Math.max(rand(), 1e-12);
  const v = rand();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

const wrap = (x: number) => x - Math.floor(x);
/** Minimum-image displacement in a periodic unit box. */
const mind = (d: number) => d - Math.round(d);

/** Linear growth factor, flat LCDM (Carroll, Press & Turner 1992 approximation). */
export function growth(z: number, om = 0.31, ol = 0.69) {
  const a = 1 / (1 + z);
  const e2 = om / a ** 3 + ol;
  const omA = om / a ** 3 / e2;
  const olA = ol / e2;
  const g = (2.5 * omA) / (omA ** (4 / 7) - olA + (1 + omA / 2) * (1 + olA / 70));
  return a * g;
}

interface Base {
  q: Float32Array; // initial (near-uniform) positions
  x: Float32Array; // target structured positions
  /** Fixed random order used for LOD subsets, and the particle id at each slot. */
  ids: Uint32Array;
}

let base: Base | null = null;

function buildBase(seed = 20261208): Base {
  const rand = mulberry32(seed);
  // Halos: positions and masses (power law).
  const nHalo = 70;
  const halos = Array.from({ length: nHalo }, () => ({
    p: [rand(), rand(), rand()],
    m: Math.pow(rand(), 2.2) * 0.9 + 0.1,
  }));
  // Filaments: connect each halo to its 3 nearest neighbours (periodic).
  const fil: [number, number][] = [];
  const seen = new Set<string>();
  halos.forEach((h, i) => {
    const d = halos
      .map((o, j) => ({ j, d: Math.hypot(...[0, 1, 2].map((k) => mind(o.p[k] - h.p[k]))) }))
      .filter((e) => e.j !== i)
      .sort((a, b) => a.d - b.d)
      .slice(0, 3);
    for (const e of d) {
      const key = i < e.j ? `${i}-${e.j}` : `${e.j}-${i}`;
      if (!seen.has(key) && e.d < 0.32) {
        seen.add(key);
        fil.push([i, e.j]);
      }
    }
  });
  const massSum = halos.reduce((s, h) => s + h.m, 0);

  const q = new Float32Array(N_MAX * 3);
  const x = new Float32Array(N_MAX * 3);
  for (let n = 0; n < N_MAX; n++) {
    let px: number, py: number, pz: number;
    const r = rand();
    if (r < 0.38) {
      // halo member
      let pick = rand() * massSum;
      let h = halos[0];
      for (const c of halos) {
        pick -= c.m;
        if (pick <= 0) { h = c; break; }
      }
      const R = 0.028 * Math.cbrt(h.m);
      const rr = R * Math.pow(rand(), 2.0);
      const th = Math.acos(2 * rand() - 1);
      const ph = 2 * Math.PI * rand();
      px = h.p[0] + rr * Math.sin(th) * Math.cos(ph);
      py = h.p[1] + rr * Math.sin(th) * Math.sin(ph);
      pz = h.p[2] + rr * Math.cos(th);
    } else if (r < 0.8 && fil.length) {
      // filament member
      const [i, j] = fil[Math.floor(rand() * fil.length)];
      const a = halos[i].p;
      const b = halos[j].p;
      const t = rand();
      const s = 0.006 + 0.006 * Math.sin(Math.PI * t);
      px = a[0] + t * mind(b[0] - a[0]) + s * gaussian(rand);
      py = a[1] + t * mind(b[1] - a[1]) + s * gaussian(rand);
      pz = a[2] + t * mind(b[2] - a[2]) + s * gaussian(rand);
    } else {
      // diffuse field
      px = rand(); py = rand(); pz = rand();
    }
    x[3 * n] = wrap(px); x[3 * n + 1] = wrap(py); x[3 * n + 2] = wrap(pz);
    // Initial positions: uniform with small jitter around the final position
    // so particles do not cross the whole box.
    q[3 * n] = wrap(x[3 * n] + 0.06 * gaussian(rand));
    q[3 * n + 1] = wrap(x[3 * n + 1] + 0.06 * gaussian(rand));
    q[3 * n + 2] = wrap(x[3 * n + 2] + 0.06 * gaussian(rand));
  }
  // Particle ids follow the initial (Lagrangian) position like the engine's
  // row-major lattice ids, so a contiguous id range is a slab of the early universe.
  const byQ = Array.from({ length: N_MAX }, (_, i) => i).sort((i, j) => q[3 * i] - q[3 * j]);
  const idOf = new Uint32Array(N_MAX);
  byQ.forEach((slot, rank) => { idOf[slot] = rank; });
  return { q, x, ids: idOf };
}

/** Particle ids (uint32, little-endian) matching particlesAt(z, lod) row by row. */
export function idsAt(lod: number): Buffer {
  base ??= buildBase();
  const count = LODS[Math.max(0, Math.min(lod, LODS.length - 1))].particle_count;
  return Buffer.from(base.ids.slice(0, count).buffer);
}

const cache = new Map<string, Buffer>();

/** Float32 xyz in [0,1)^3, little-endian, count = LODS[lod].particle_count. */
export function particlesAt(z: number, lod: number): Buffer {
  const key = `${z}:${lod}`;
  const hit = cache.get(key);
  if (hit) return hit;
  base ??= buildBase();
  const count = LODS[Math.max(0, Math.min(lod, LODS.length - 1))].particle_count;
  // Perceptual easing so structure is visible at moderate z (illustration only).
  const f = Math.min(1, Math.sqrt(growth(z) / growth(0)));
  const out = new Float32Array(count * 3);
  for (let i = 0; i < count * 3; i++) {
    out[i] = wrap(base.q[i] + f * mind(base.x[i] - base.q[i]));
  }
  const buf = Buffer.from(out.buffer);
  cache.set(key, buf);
  return buf;
}

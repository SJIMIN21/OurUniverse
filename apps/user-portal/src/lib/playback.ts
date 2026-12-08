/**
 * Snapshot playback for Explore: frames are loaded completely (fixed LOD, density pre-computed, images decoded)
 * before they can be shown, upcoming frames are prefetched, and a renderer applies one frame atomically together
 * with the HUD text that describes it.
 *
 * Why (docs/portal/playback-stabilization.md): the old viewer fetched each snapshot only when the slider moved,
 * drew the 8,192-particle LOD for 2–6 frames before the full cloud (with 5× larger points and a coarser density
 * colour grid), and updated the redshift before the data arrived. The density map swapped <img src> and showed
 * 1–2 frames with no decoded image.
 */
import type { Provenance, Snapshot } from "../api/types";
import { api } from "../api/client";
import { ageGyr, fmtZ, zOf } from "./format";
import { interpA } from "./interp";

// ---------------------------------------------------------------- frames

export interface ParticleFrame {
  kind: "particles";
  snapshot: Snapshot;
  index: number;
  lod: number;
  positions: Float32Array; // box units [0, 1)
  ids: Uint32Array;
  rho: Float32Array; // display density estimate per particle (localDensity)
  provenance: Provenance;
  requestMs: number;
  readyMs: number;
}

export interface MapFrame {
  kind: "map";
  snapshot: Snapshot;
  index: number;
  bitmap: ImageBitmap;
  requestMs: number;
  readyMs: number;
}

export type Frame = ParticleFrame | MapFrame;

/**
 * Local density at each particle: cloud-in-cell deposit of the shown particles on a periodic grid, interpolated back
 * with the same weights. A display estimate, not an engine diagnostic. `grid` must be the same for every frame of
 * a playback so brightness is comparable between frames.
 */
export function localDensity(pos: Float32Array, grid?: number): Float32Array {
  const n = pos.length / 3;
  const g = grid ?? densityGrid(n);
  const cells = new Float32Array(g * g * g);
  const ix = new Int32Array(8 * n);
  const wt = new Float32Array(8 * n);
  for (let i = 0; i < n; i++) {
    const ux = pos[3 * i] * g - 0.5, uy = pos[3 * i + 1] * g - 0.5, uz = pos[3 * i + 2] * g - 0.5;
    const x0 = Math.floor(ux), y0 = Math.floor(uy), z0 = Math.floor(uz);
    const fx = ux - x0, fy = uy - y0, fz = uz - z0;
    let k = 8 * i;
    for (let dx = 0; dx < 2; dx++) for (let dy = 0; dy < 2; dy++) for (let dz = 0; dz < 2; dz++) {
      const cx = (x0 + dx + g) % g, cy = (y0 + dy + g) % g, cz = (z0 + dz + g) % g;
      const c = cx + g * (cy + g * cz);
      const w = (dx ? fx : 1 - fx) * (dy ? fy : 1 - fy) * (dz ? fz : 1 - fz);
      ix[k] = c; wt[k] = w; cells[c] += w; k++;
    }
  }
  const mean = n / cells.length;
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    let v = 0;
    for (let k = 8 * i; k < 8 * i + 8; k++) v += wt[k] * cells[ix[k]];
    out[i] = v / mean;
  }
  return out;
}

export const densityGrid = (n: number) => Math.max(12, Math.min(64, Math.round(Math.cbrt(n) * 0.6)));

/** The LOD used for every frame of a simulation: the device's top level, clamped to what the server offers. */
export function playbackLod(list: Snapshot[], deviceTop: number) {
  const offered = Math.min(...list.filter((s) => s.lods.length).map((s) => s.lods.length - 1));
  return Number.isFinite(offered) ? Math.min(deviceTop, offered) : 0;
}

/** Loads complete frames once, dedupes in-flight requests and keeps a small window around the playhead. */
export class FrameStore {
  private done = new Map<string, Frame>();
  private inflight = new Map<string, Promise<Frame>>();
  constructor(private keep = 8, private grid: number | null = null) {}

  key(s: Snapshot, kind: Frame["kind"], lod: number) { return `${kind}:${s.snapshot_id}:${kind === "particles" ? lod : ""}`; }
  peek(s: Snapshot, kind: Frame["kind"], lod: number) { return this.done.get(this.key(s, kind, lod)) ?? null; }

  load(s: Snapshot, index: number, kind: Frame["kind"], lod: number): Promise<Frame> {
    const key = this.key(s, kind, lod);
    const hit = this.done.get(key);
    if (hit) return Promise.resolve(hit);
    const running = this.inflight.get(key);
    if (running) return running;
    const requestMs = performance.now();
    const p = (async (): Promise<Frame> => {
      if (kind === "map") {
        const r = await fetch(s.density_image!);
        if (!r.ok) throw new Error(`density image ${r.status}`);
        const bitmap = await createImageBitmap(await r.blob()); // decoded before it can be shown
        return { kind, snapshot: s, index, bitmap, requestMs, readyMs: performance.now() };
      }
      const d = await api.particles(s.snapshot_id, lod);
      const n = d.ids.length;
      const rho = localDensity(d.positions, this.grid ?? densityGrid(n));
      return { kind, snapshot: s, index, lod, positions: d.positions, ids: d.ids, rho, provenance: d.provenance, requestMs, readyMs: performance.now() };
    })();
    this.inflight.set(key, p);
    p.then((f) => { this.done.set(key, f); }, () => {}).finally(() => this.inflight.delete(key));
    return p;
  }

  /** Drop frames outside [lo, hi] (by playback index) to bound memory. */
  trim(lo: number, hi: number) {
    if (this.done.size <= this.keep) return;
    for (const [k, f] of this.done) {
      if (f.index < lo || f.index > hi) {
        if (f.kind === "map") f.bitmap.close();
        this.done.delete(k);
      }
    }
  }

  clear() {
    for (const f of this.done.values()) if (f.kind === "map") f.bitmap.close();
    this.done.clear();
    this.inflight.clear();
  }
}

export { interpA, interpolate, sameIds } from "./interp";

// ---------------------------------------------------------------- what is on screen

/** The state the renderer draws: a real frame, or a visualization-only blend from `from` toward `to`. */
export interface PlayState {
  from: Frame | null;
  to: Frame | null;
  t: number;
  version: number;
}

export interface HudInfo {
  z: string;
  a: string;
  step: string;
  age: string;
  label: string;
  interpolated: boolean;
  snapshotId: string | null;
}

export function hudFor(state: PlayState, totalSteps: number | null): HudInfo | null {
  const f = state.from;
  if (!f) return null;
  const interp = Boolean(state.to && state.t > 0 && state.t < 1);
  const a = interp ? interpA(f.snapshot.a, state.to!.snapshot.a, state.t) : f.snapshot.a;
  const z = zOf(a);
  return {
    z: `${interp ? "z ≈ " : "z = "}${fmtZ(z)}`,
    a: a.toFixed(4),
    step: interp ? `${f.snapshot.step}→${state.to!.snapshot.step}` : `${f.snapshot.step}${totalSteps ? `/${totalSteps}` : ""}`,
    age: ageGyr(z),
    label: interp ? `Interpolated for viewing between saved steps ${f.snapshot.step} and ${state.to!.snapshot.step}; not computed by the engine` : "",
    interpolated: interp,
    snapshotId: interp ? null : f.snapshot.snapshot_id,
  };
}

/** Writes the HUD into every [data-hud=key] element under `root`, in the same animation frame as the drawing. */
export function writeHud(root: HTMLElement | null, h: HudInfo | null) {
  if (!root || !h) return;
  root.querySelectorAll<HTMLElement>("[data-hud]").forEach((el) => {
    const v = (h as unknown as Record<string, string>)[el.dataset.hud!];
    if (v !== undefined && el.textContent !== v) el.textContent = v;
  });
  root.dataset.interpolated = h.interpolated ? "1" : "0";
}

// ---------------------------------------------------------------- verification log (read by scripts/e2e/playback-check.mjs)

export interface PlaybackLogEntry {
  snapshot_id: string | null;
  from_id: string;
  to_id: string | null;
  t: number;
  kind: "real" | "interpolated";
  view: "3d" | "map";
  lod: number | null;
  count: number | null;
  request_ms: number;
  ready_ms: number;
  commit_ms: number;
  hud: string;
}

declare global {
  interface Window { __playback?: { log: PlaybackLogEntry[]; current: (PlaybackLogEntry & { hud: string }) | null } }
}

/** Records each applied frame; only real frames and the first blended frame of each interval are logged. */
export function recordApplied(state: PlayState, view: "3d" | "map", hud: HudInfo) {
  const f = state.from!;
  const interp = hud.interpolated;
  const entry: PlaybackLogEntry = {
    snapshot_id: interp ? null : f.snapshot.snapshot_id, from_id: f.snapshot.snapshot_id, to_id: state.to?.snapshot.snapshot_id ?? null,
    t: state.t, kind: interp ? "interpolated" : "real", view,
    lod: f.kind === "particles" ? f.lod : null, count: f.kind === "particles" ? f.ids.length : null,
    request_ms: f.requestMs, ready_ms: f.readyMs, commit_ms: performance.now(), hud: hud.z,
  };
  const w = (window.__playback ??= { log: [], current: null });
  const last = w.log[w.log.length - 1];
  const repeat = last && last.kind === entry.kind && last.from_id === entry.from_id; // one entry per saved frame / per blend
  if (!repeat) w.log.push(entry);
  if (w.log.length > 5000) w.log.splice(0, w.log.length - 5000);
  w.current = entry;
}

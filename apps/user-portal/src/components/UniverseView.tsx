import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { Provenance } from "../api/types";
import { api } from "../api/client";
import { hudFor, interpolate, localDensity, recordApplied, writeHud, type ParticleFrame } from "../lib/playback";
import type { PlayerHandle } from "../lib/usePlayback";

/** Particles to highlight, by immutable particle id ranges [start, end). */
export interface Highlight {
  ranges: [number, number][];
}

function inRanges(id: number, ranges: [number, number][]) {
  let lo = 0, hi = ranges.length - 1;
  while (lo <= hi) {
    const m = (lo + hi) >> 1;
    if (id < ranges[m][0]) hi = m - 1;
    else if (id >= ranges[m][1]) lo = m + 1;
    else return true;
  }
  return false;
}

/** Particles coloured by group (e.g. which worker computed them), by id ranges [start, end). */
export interface IdGroup {
  label: string;
  ranges: [number, number][];
  /** CSS hex colour, validated as a categorical pair against the page background. */
  color: string;
}

/** Validated (CVD ΔE ≥ 25, contrast ≥ 3:1 on #05060a) categorical colours for worker groups. */
export const GROUP_COLORS = ["#338ced", "#e76624"];

const hexRgb = (h: string): [number, number, number] => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16) / 255) as [number, number, number];

interface Cloud { positions: Float32Array; ids: Uint32Array; provenance: Provenance }

function sameOrder(a: Uint32Array, b: Uint32Array) {
  if (a === b) return true;
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

/** Fewer particles get larger points so sparse real runs stay readable. */
const pointSize = (n: number) => (n ? Math.min(0.03, 0.0085 * Math.sqrt(110_592 / n)) : 0.0085);

interface Props {
  snapshotId: string | null;
  /** LOD levels to load in order (progressive refinement). */
  lods: number[];
  interactive?: boolean;
  autoRotate?: boolean;
  highlight?: Highlight | null;
  colorMode?: ColorMode;
  /** Id groups used when colorMode is "group". */
  groups?: IdGroup[] | null;
  /** Increment to return the camera to its starting view. */
  resetKey?: number;
  onProvenance?: (p: Provenance) => void;
  onLoading?: (loading: boolean) => void;
  /** Explore playback: draw the frames this player commits instead of loading `snapshotId`. */
  player?: PlayerHandle;
}

/** Pick LODs suitable for the device: phones get fewer particles. */
export function deviceLods(max = 2): number[] {
  const small = window.matchMedia("(max-width: 760px)").matches || (navigator.hardwareConcurrency ?? 4) <= 4;
  const top = Math.min(max, small ? 1 : 2);
  return Array.from({ length: top + 1 }, (_, i) => i);
}

const wrapD = (d: number) => d - Math.round(d);

export type ColorMode = "density" | "plain" | "group";

/** Fixed colour range in log10(local density / mean), shared by every snapshot so playback is comparable. */
export const DENSITY_RANGE: [number, number] = [-1, 2];

/** Colour stops (t, r, g, b): dim blue voids → violet → rose → amber → white-hot peaks. */
export const DENSITY_STOPS: [number, number, number, number][] = [
  [0, 0.16, 0.22, 0.55],
  [0.35, 0.45, 0.35, 0.88],
  [0.6, 0.95, 0.42, 0.55],
  [0.8, 1.0, 0.72, 0.35],
  [1, 1.0, 0.97, 0.85],
];

function ramp(t: number): [number, number, number] {
  const s = DENSITY_STOPS;
  if (t <= 0) return [s[0][1], s[0][2], s[0][3]];
  for (let k = 1; k < s.length; k++) {
    if (t <= s[k][0]) {
      const f = (t - s[k - 1][0]) / (s[k][0] - s[k - 1][0]);
      return [s[k - 1][1] + f * (s[k][1] - s[k - 1][1]), s[k - 1][2] + f * (s[k][2] - s[k - 1][2]), s[k - 1][3] + f * (s[k][3] - s[k - 1][3])];
    }
  }
  const l = s[s.length - 1];
  return [l[1], l[2], l[3]];
}

function colorize(pos: Float32Array, ids: Uint32Array, out: Float32Array, hl: Highlight | null | undefined, mode: ColorMode, groups?: IdGroup[] | null, density?: Float32Array) {
  const n = pos.length / 3;
  const byGroup = mode === "group" && groups?.length ? groups.map((g) => ({ ranges: g.ranges, rgb: hexRgb(g.color) })) : null;
  const rho = mode === "density" || byGroup ? density ?? localDensity(pos) : null;
  const [lo, hi] = DENSITY_RANGE;
  for (let i = 0; i < n; i++) {
    let r: number, g: number, b: number, k: number;
    if (byGroup) {
      // hue = group; brightness still follows local density so structure stays visible
      const t = Math.max(0, Math.min(1, (Math.log10(Math.max(rho![i], 1e-3)) - lo) / (hi - lo)));
      const grp = byGroup.find((x) => inRanges(ids[i], x.ranges));
      [r, g, b] = grp ? grp.rgb : [0.4, 0.4, 0.45];
      k = 0.35 + 0.75 * t;
    } else if (rho) {
      const t = Math.max(0, Math.min(1, (Math.log10(Math.max(rho[i], 1e-3)) - lo) / (hi - lo)));
      [r, g, b] = ramp(t);
      k = 0.3 + 0.7 * t;
    } else {
      r = 0.72; g = 0.8; b = 1.0; k = 0.55;
    }
    if (hl) {
      if (inRanges(ids[i], hl.ranges)) { r = 1.0; g = 0.77; b = 0.42; k = Math.max(k, 0.75); }
      else k *= 0.28;
    }
    out[3 * i] = r * k; out[3 * i + 1] = g * k; out[3 * i + 2] = b * k;
  }
}

function useDiscTexture() {
  return useMemo(() => {
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const ctx = c.getContext("2d")!;
    const grd = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    grd.addColorStop(0, "rgba(255,255,255,1)");
    grd.addColorStop(0.35, "rgba(255,255,255,0.55)");
    grd.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = grd;
    ctx.fillRect(0, 0, 64, 64);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }, []);
}

function Particles({ cloud, highlight, size, mode, groups }: { cloud: Cloud | null; highlight?: Highlight | null; size: number; mode: ColorMode; groups?: IdGroup[] | null }) {
  const geom = useMemo(() => new THREE.BufferGeometry(), []);
  const tex = useDiscTexture();
  const anim = useRef<{ from: Float32Array; to: Float32Array; t: number } | null>(null);
  const idsRef = useRef<Uint32Array | null>(null);
  const data = cloud?.positions ?? null;
  const shown = useRef<Float32Array | null>(null);

  // New particle data: animate between snapshots when counts match.
  useEffect(() => {
    if (!data) return;
    const prev = shown.current;
    const n = data.length / 3;
    const display = new Float32Array(data.length);
    const colors = new Float32Array(data.length);
    colorize(data, cloud!.ids, colors, highlight, mode, groups);
    // Animate only when both clouds hold the same particles in the same order.
    const prevIds = idsRef.current;
    idsRef.current = cloud!.ids;
    // Real engine output jumps between saved snapshots: positions in between were never computed,
    // so they are not drawn. Only illustrative example data is tweened.
    if (cloud!.provenance === "example" && prev && prevIds && prev.length === data.length && sameOrder(prevIds, cloud!.ids)) {
      display.set(prev);
      anim.current = { from: prev.slice(), to: data, t: 0 };
    } else {
      display.set(data);
      anim.current = null;
    }
    // positions are box units; centre the box on the origin in the shader-free way
    geom.setAttribute("position", new THREE.BufferAttribute(display, 3));
    geom.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    geom.setDrawRange(0, n);
    geom.computeBoundingSphere();
    shown.current = display;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  // Highlight toggles only recolor.
  useEffect(() => {
    const target = anim.current?.to ?? shown.current;
    const attr = geom.getAttribute("color") as THREE.BufferAttribute | undefined;
    if (!target || !attr || !idsRef.current) return;
    colorize(target, idsRef.current, attr.array as Float32Array, highlight, mode, groups);
    attr.needsUpdate = true;
  }, [highlight, mode, groups, geom]);

  useFrame((_, dt) => {
    const a = anim.current;
    if (!a || !shown.current) return;
    a.t = Math.min(1, a.t + dt / 0.9);
    const e = a.t < 0.5 ? 2 * a.t * a.t : 1 - (-2 * a.t + 2) ** 2 / 2;
    const p = shown.current;
    for (let i = 0; i < p.length; i++) {
      const v = a.from[i] + e * wrapD(a.to[i] - a.from[i]);
      p[i] = v - Math.floor(v);
    }
    (geom.getAttribute("position") as THREE.BufferAttribute).needsUpdate = true;
    if (a.t >= 1) anim.current = null;
  });

  return (
    <points geometry={geom} position={[-0.5, -0.5, -0.5]} frustumCulled={false}>
      <pointsMaterial
        size={size}
        sizeAttenuation
        vertexColors
        map={tex}
        transparent
        depthWrite={false}
        blending={THREE.AdditiveBlending}
      />
    </points>
  );
}

/**
 * Draws whatever the player committed, in the animation frame it reads it, and writes the HUD in that same frame,
 * so the redshift on screen always describes the particles on screen. Point size and the density grid depend only
 * on the playback LOD, which is fixed for the whole playback.
 */
function PlayerParticles({ player, highlight, mode, groups }: { player: PlayerHandle; highlight?: Highlight | null; mode: ColorMode; groups?: IdGroup[] | null }) {
  const geom = useMemo(() => new THREE.BufferGeometry(), []);
  const tex = useDiscTexture();
  const mat = useRef<THREE.PointsMaterial>(null);
  const seen = useRef({ version: -1, colors: -1 });
  const colorVersion = useRef(0);
  const cache = useRef(new WeakMap<ParticleFrame, { v: number; c: Float32Array }>());
  useEffect(() => { colorVersion.current++; }, [highlight, mode, groups]);
  const colorsOf = (f: ParticleFrame) => {
    const hit = cache.current.get(f);
    if (hit && hit.v === colorVersion.current) return hit.c;
    const c = new Float32Array(f.positions.length);
    colorize(f.positions, f.ids, c, highlight, mode, groups, f.rho);
    cache.current.set(f, { v: colorVersion.current, c });
    return c;
  };

  useFrame(() => {
    const st = player.stateRef.current;
    const f = st.from;
    if (st.version === seen.current.version && colorVersion.current === seen.current.colors) return;
    if (!f) {
      // Cleared (another simulation, or a step without particles): draw nothing rather than stale data.
      seen.current = { version: st.version, colors: colorVersion.current };
      geom.setDrawRange(0, 0);
      return;
    }
    if (f.kind !== "particles") return;
    seen.current = { version: st.version, colors: colorVersion.current };
    geom.setDrawRange(0, f.ids.length);
    const to = st.to && st.to.kind === "particles" && st.t > 0 && st.t < 1 ? st.to : null;
    const n = f.ids.length;
    let pa = geom.getAttribute("position") as THREE.BufferAttribute | undefined;
    let ca = geom.getAttribute("color") as THREE.BufferAttribute | undefined;
    if (!pa || pa.array.length !== 3 * n) {
      pa = new THREE.BufferAttribute(new Float32Array(3 * n), 3);
      ca = new THREE.BufferAttribute(new Float32Array(3 * n), 3);
      geom.setAttribute("position", pa);
      geom.setAttribute("color", ca);
      geom.setDrawRange(0, n);
      if (mat.current) mat.current.size = pointSize(n);
    }
    const p = pa.array as Float32Array, c = ca!.array as Float32Array;
    const c0 = colorsOf(f);
    if (to) {
      // Visualization interpolation: minimum-image path between two saved snapshots, colours blended.
      interpolate(f.positions, to.positions, st.t, p);
      const c1 = colorsOf(to);
      for (let i = 0; i < c.length; i++) c[i] = c0[i] + st.t * (c1[i] - c0[i]);
    } else {
      p.set(f.positions); // saved snapshot: the engine's coordinates, unchanged
      c.set(c0);
    }
    pa.needsUpdate = true;
    ca!.needsUpdate = true;
    const h = hudFor(st, player.totalSteps);
    if (h) {
      writeHud(player.hudRoot.current, h);
      recordApplied(st, "3d", h);
    }
  });

  return (
    <points geometry={geom} position={[-0.5, -0.5, -0.5]} frustumCulled={false}>
      <pointsMaterial ref={mat} size={0.0085} sizeAttenuation vertexColors map={tex} transparent depthWrite={false} blending={THREE.AdditiveBlending} />
    </points>
  );
}

function BoxOutline() {
  const edges = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)), []);
  return (
    <lineSegments geometry={edges}>
      <lineBasicMaterial color="#ffffff" transparent opacity={0.06} />
    </lineSegments>
  );
}

function Spin({ speed = 0.035 }: { speed?: number }) {
  useFrame(({ scene }, dt) => { scene.rotation.y += dt * speed; });
  return null;
}

export default function UniverseView({ snapshotId, lods, interactive, autoRotate, highlight, colorMode = "density", groups, resetKey = 0, onProvenance, onLoading, player }: Props) {
  const [data, setData] = useState<Cloud | null>(null);
  const [failed, setFailed] = useState(false);
  const cache = useRef(new Map<string, Cloud>());
  const lodKey = lods.join(",");

  useEffect(() => {
    if (!snapshotId || player) return;
    let cancelled = false;
    setFailed(false);
    onLoading?.(true);
    (async () => {
      // Use the best cached level immediately, then refine.
      const best = [...lods].reverse().find((l) => cache.current.has(`${snapshotId}:${l}`));
      if (best !== undefined) setData(cache.current.get(`${snapshotId}:${best}`)!);
      for (const l of lods) {
        if (best !== undefined && l <= best) continue;
        const key = `${snapshotId}:${l}`;
        try {
          const r = await api.particles(snapshotId, l);
          if (cancelled) return;
          const c = { positions: r.positions, ids: r.ids, provenance: r.provenance };
          cache.current.set(key, c);
          onProvenance?.(r.provenance);
          setData(c);
        } catch {
          if (!cancelled) setFailed(true);
          break;
        }
      }
      if (!cancelled) onLoading?.(false);
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshotId, lodKey]);

  return (
    <>
      <Canvas
        key={resetKey}
        camera={{ position: [0, 0.4, interactive ? 2.0 : 1.55], fov: 50, near: 0.01, far: 20 }}
        dpr={[1, 2]}
        gl={{ antialias: false, powerPreference: "high-performance" }}
      >
        <color attach="background" args={["#05060a"]} />
        {player ? (
          <PlayerParticles player={player} groups={groups} highlight={highlight} mode={colorMode} />
        ) : (
          <Particles cloud={data} groups={groups} highlight={highlight} mode={colorMode} size={pointSize(data?.ids.length ?? 0)} />
        )}
        {interactive && <BoxOutline />}
        {interactive ? (
          <OrbitControls key={resetKey} enableDamping dampingFactor={0.08} autoRotate={autoRotate} autoRotateSpeed={0.25} minDistance={0.15} maxDistance={4} />
        ) : (
          autoRotate && <Spin />
        )}
      </Canvas>
      {failed && (
        <div style={{ position: "absolute", left: 0, right: 0, top: "50%", textAlign: "center" }} className="muted">
          Couldn't load the visualization data.
        </div>
      )}
    </>
  );
}

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { Provenance } from "../api/types";
import { api } from "../api/client";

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

interface Cloud { positions: Float32Array; ids: Uint32Array }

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
  onProvenance?: (p: Provenance) => void;
  onLoading?: (loading: boolean) => void;
}

/** Pick LODs suitable for the device: phones get fewer particles. */
export function deviceLods(max = 2): number[] {
  const small = window.matchMedia("(max-width: 760px)").matches || (navigator.hardwareConcurrency ?? 4) <= 4;
  const top = Math.min(max, small ? 1 : 2);
  return Array.from({ length: top + 1 }, (_, i) => i);
}

const DENSITY_GRID = 48;
const wrapD = (d: number) => d - Math.round(d);

function colorize(pos: Float32Array, ids: Uint32Array, out: Float32Array, hl: Highlight | null | undefined) {
  const n = pos.length / 3;
  const g = DENSITY_GRID;
  const counts = new Uint16Array(g * g * g);
  const cell = (i: number) => {
    const x = Math.min(g - 1, Math.floor(pos[3 * i] * g));
    const y = Math.min(g - 1, Math.floor(pos[3 * i + 1] * g));
    const z = Math.min(g - 1, Math.floor(pos[3 * i + 2] * g));
    return x + g * (y + g * z);
  };
  let max = 1;
  for (let i = 0; i < n; i++) { const c = cell(i); const v = ++counts[c]; if (v > max) max = v; }
  const lmax = Math.log1p(max);
  for (let i = 0; i < n; i++) {
    const d = Math.log1p(counts[cell(i)]) / lmax; // 0..1
    let r = 0.22 + 0.78 * d ** 1.6, gg = 0.3 + 0.66 * d ** 1.4, b = 0.62 + 0.38 * d;
    let k = 0.35 + 0.65 * d;
    if (hl) {
      const mine = inRanges(ids[i], hl.ranges);
      if (mine) { r = 1.0; gg = 0.72 + 0.2 * d; b = 0.36 + 0.3 * d; k = 0.55 + 0.45 * d; }
      else k *= 0.32;
    }
    out[3 * i] = r * k; out[3 * i + 1] = gg * k; out[3 * i + 2] = b * k;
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

function Particles({ cloud, highlight, size }: { cloud: Cloud | null; highlight?: Highlight | null; size: number }) {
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
    colorize(data, cloud!.ids, colors, highlight);
    // Animate only when both clouds hold the same particles in the same order.
    const prevIds = idsRef.current;
    idsRef.current = cloud!.ids;
    if (prev && prevIds && prev.length === data.length && sameOrder(prevIds, cloud!.ids)) {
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
    colorize(target, idsRef.current, attr.array as Float32Array, highlight);
    attr.needsUpdate = true;
  }, [highlight, geom]);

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

export default function UniverseView({ snapshotId, lods, interactive, autoRotate, highlight, onProvenance, onLoading }: Props) {
  const [data, setData] = useState<Cloud | null>(null);
  const [failed, setFailed] = useState(false);
  const cache = useRef(new Map<string, Cloud>());
  const lodKey = lods.join(",");

  useEffect(() => {
    if (!snapshotId) return;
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
          const c = { positions: r.positions, ids: r.ids };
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
        camera={{ position: [0, 0.4, interactive ? 2.0 : 1.55], fov: 50, near: 0.01, far: 20 }}
        dpr={[1, 2]}
        gl={{ antialias: false, powerPreference: "high-performance" }}
      >
        <color attach="background" args={["#05060a"]} />
        <Particles cloud={data} highlight={highlight} size={pointSize(data?.ids.length ?? 0)} />
        {interactive && <BoxOutline />}
        {interactive ? (
          <OrbitControls enableDamping dampingFactor={0.08} autoRotate={autoRotate} autoRotateSpeed={0.25} minDistance={0.15} maxDistance={4} />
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

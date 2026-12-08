// Checks the portal's visualization interpolation (apps/user-portal/src/lib/interp.ts, the code the viewer runs)
// on every pair of consecutive saved snapshots of a real run, using the particle arrays the dev server serves.
//
//   npx tsx scripts/e2e/interp-check.mts [--sim sim_ref_visual-reference-64-run] [--lod 1] [--out <file.json>]
//
// Per pair: identical id order, exact reproduction at t = 0 and t = 1, outputs inside [0, 1), how many particles
// crossed a periodic face, and the largest per-sub-step jump with minimum-image interpolation vs naive linear
// interpolation (which would streak crossers across the box).
import fs from "node:fs";
import { interpolate, sameIds } from "../../apps/user-portal/src/lib/interp.ts";

const arg = (k: string, d: string) => (process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d);
const API = arg("--api", "http://localhost:8000");
const SIM = arg("--sim", "sim_ref_visual-reference-64-run");
const LOD = Number(arg("--lod", "1"));
const OUT = arg("--out", "");
const SUB = 30; // sub-steps per interval (the viewer draws about 60 per interval at 60 fps)

const md = (a: Float32Array, b: Float32Array) => {
  // largest minimum-image distance between corresponding particles (box units)
  let m = 0;
  for (let i = 0; i < a.length; i += 3) {
    let s = 0;
    for (let k = 0; k < 3; k++) { let d = a[i + k] - b[i + k]; d -= Math.round(d); s += d * d; }
    if (s > m) m = s;
  }
  return Math.sqrt(m);
};
const raw = (a: Float32Array, b: Float32Array) => {
  let m = 0;
  for (let i = 0; i < a.length; i += 3) {
    let s = 0;
    for (let k = 0; k < 3; k++) { const d = a[i + k] - b[i + k]; s += d * d; }
    if (s > m) m = s;
  }
  return Math.sqrt(m);
};

async function load(id: string) {
  const u = (f: string) => `${API}/v1/snapshots/${id}/particles?lod=${LOD}&field=${f}`;
  const [p, i] = await Promise.all([fetch(u("positions")), fetch(u("ids"))]);
  if (!p.ok || !i.ok) throw new Error(`${id}: ${p.status}/${i.status}`);
  return { pos: new Float32Array(await p.arrayBuffer()), ids: new Uint32Array(await i.arrayBuffer()) };
}

const snaps: { snapshot_id: string; step: number; a: number }[] = (await (await fetch(`${API}/v1/simulations/${SIM}/snapshots`)).json()).items;
const rows = [];
let prev = await load(snaps[0].snapshot_id);
for (let k = 1; k < snaps.length; k++) {
  const cur = await load(snaps[k].snapshot_id);
  const n = prev.pos.length;
  const out = new Float32Array(n), last = new Float32Array(n);
  interpolate(prev.pos, cur.pos, 0, out);
  const exact0 = out.every((v, i) => v === prev.pos[i]);
  interpolate(prev.pos, cur.pos, 1, out);
  const exact1 = out.every((v, i) => v === cur.pos[i]);
  let inBox = true, maxStep = 0, naiveStep = 0;
  last.set(prev.pos);
  const naive = new Float32Array(n), naiveLast = prev.pos.slice();
  for (let s = 1; s <= SUB; s++) {
    const t = s / SUB;
    interpolate(prev.pos, cur.pos, t, out);
    for (let i = 0; i < n; i++) { if (!(out[i] >= 0 && out[i] < 1)) inBox = false; naive[i] = prev.pos[i] + t * (cur.pos[i] - prev.pos[i]); }
    maxStep = Math.max(maxStep, md(out, last)); // re-entering through the opposite face is the same periodic point
    naiveStep = Math.max(naiveStep, raw(naive, naiveLast));
    last.set(out); naiveLast.set(naive);
  }
  let crossers = 0;
  for (let i = 0; i < n; i += 3) for (let c = 0; c < 3; c++) if (Math.abs(cur.pos[i + c] - prev.pos[i + c]) > 0.5) { crossers++; break; }
  const disp = md(prev.pos, cur.pos);
  rows.push({
    from: snaps[k - 1].snapshot_id, to: snaps[k].snapshot_id, particles: n / 3,
    same_ids: sameIds(prev.ids, cur.ids), exact_at_t0: exact0, exact_at_t1: exact1, inside_box: inBox,
    face_crossers: crossers, max_displacement_min_image: disp,
    max_substep_jump_min_image: maxStep, max_substep_jump_naive: naiveStep,
    no_long_jump: maxStep <= disp / SUB + 1e-6,
  });
  prev = cur;
}
const ok = rows.every((r) => r.same_ids && r.exact_at_t0 && r.exact_at_t1 && r.inside_box && r.no_long_jump);
const summary = {
  sim: SIM, lod: LOD, pairs: rows.length, all_ok: ok,
  total_face_crossings: rows.reduce((s, r) => s + r.face_crossers, 0),
  worst_substep_jump_min_image: Math.max(...rows.map((r) => r.max_substep_jump_min_image)),
  worst_substep_jump_naive: Math.max(...rows.map((r) => r.max_substep_jump_naive)),
  rows,
};
if (OUT) fs.writeFileSync(OUT, JSON.stringify(summary, null, 1));
const { rows: _r, ...head } = summary;
console.log(JSON.stringify(head, null, 1));
process.exit(ok ? 0 : 1);

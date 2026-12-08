/**
 * UNIVERSE portal fixture server (development only).
 *
 * Serves the User Portal's slice of Portal API v1 (DESIGN.md) with in-memory
 * state until server/ exists. It is NOT the backend and never will be:
 *
 *  - Accounts, workers, work units and credits are fixtures:   provenance "mock".
 *  - The procedural point cloud is an illustration:            provenance "example".
 *  - Engine results read from ../../../results/ (Codex runs):  provenance "live".
 *
 * Restarting resets all fixture state. Run: pnpm --filter user-portal fixtures
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHash, randomBytes, randomUUID, scryptSync, timingSafeEqual } from "node:crypto";
import type {
  AuthSession, ComputeSettings, Contribution, DesiredState, EngineStatus, Envelope, LedgerEntry, NetworkStats,
  PairingCode, Provenance, Simulation, SimulationProgress, Snapshot, User, Worker, WorkerHardware, WorkerHeartbeatRequest,
  WorkerHeartbeatResponse, WorkerSettingsState, WorkKind, WorkUnit,
} from "../src/api/types.js";
import { DEFAULT_SETTINGS, PRESETS } from "../src/api/types.js";
import { LODS, idsAt, particlesAt } from "./example-universe.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "../../..");
const RESULTS = path.join(REPO, "results");
const VIS_OUT = path.join(REPO, "visualization", "out");
const PORT = Number(process.env.PORT ?? 8787);
const OFFLINE_AFTER_MS = 10_000;
const VERIFY_DELAY_MS = 8_000;

// ---------------------------------------------------------------- helpers

const CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
function ulid() {
  let t = Date.now(), time = "";
  for (let i = 0; i < 10; i++) { time = CROCKFORD[t % 32] + time; t = Math.floor(t / 32); }
  return time + Array.from(randomBytes(16), (b) => CROCKFORD[b % 32]).join("");
}
const id = (p: string) => `${p}_${ulid()}`;
const now = () => new Date().toISOString();
const sha = (v: unknown) => createHash("sha256").update(JSON.stringify(v)).digest("hex");
const clamp = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));
const hashPw = (pw: string) => { const s = randomBytes(16); return `${s.toString("hex")}:${scryptSync(pw, s, 32).toString("hex")}`; };
const checkPw = (pw: string, stored: string) => {
  const [s, h] = stored.split(":");
  if (!s || !h) return false;
  return timingSafeEqual(scryptSync(pw, Buffer.from(s, "hex"), 32), Buffer.from(h, "hex"));
};

// ---------------------------------------------------------------- fixture state

interface UserRow extends User { password: string; fixture: boolean }
interface WorkerRow {
  worker_id: string; owner_id: string; name: string; hardware: WorkerHardware | null; token: string;
  last_seen_ms: number; last_heartbeat: string | null; consent: { granted: boolean; granted_at: string | null };
  desired_state: DesiredState; activity: Worker["activity"]; activity_reason: string | null; usage: Worker["usage"];
  current_work_id: string | null; settings: ComputeSettings; settings_version: number; applied_settings_version: number | null;
  commands: Map<string, string>; // request_id -> command_id (idempotency)
}
interface WorkRow extends WorkUnit { owner_id: string; worker_id: string; submitted_ms: number | null }
interface LedgerRow extends LedgerEntry { owner_id: string; work_kind: WorkKind | null }

const users = new Map<string, UserRow>();
const sessions = new Map<string, string>();
const pairing = new Map<string, { user_id: string; expires: number }>();
const workers = new Map<string, WorkerRow>();
const work = new Map<string, WorkRow>();
const ledger: LedgerRow[] = [];

/** Fixed normalized cost per verified work kind (DESIGN: credits = approved work × fixed cost). */
const COST: Record<WorkKind, number> = { mass_assignment: 4, kick_drift: 10, validation: 6, field_solve: 0 };

// The fixture "distributed" simulation (ROADMAP stage 2 shape: particle chunks).
const SIDE = 48; // matches example-universe LOD 2 (48³ = 110,592)
const N = SIDE ** 3;
const CHUNK = 8192;
const CHUNKS = Math.ceil(N / CHUNK);
const A0 = 0.02;
const STEPS = 100;
const aOf = (step: number) => A0 * (1 / A0) ** (step / STEPS); // log-spaced like run.py
const fx = {
  simulation_id: id("sim"), name: "Shared universe (fixture)", step: 0,
  status: "running" as Simulation["status"],
};
const EXAMPLE_Z = [49, 20, 10, 6, 4, 3, 2, 1.5, 1, 0.5, 0.25, 0];

function seed() {
  fx.step = 63;
  const demo: UserRow = {
    user_id: id("usr"), display_name: "Demo Contributor", email: "demo@universe.local",
    created_at: new Date(Date.now() - 40 * 864e5).toISOString(), password: "", fixture: true,
  };
  users.set(demo.user_id, demo);
  for (let i = 0; i < 6; i++) {
    const u: UserRow = { user_id: id("usr"), display_name: `Participant ${i + 1}`, email: `p${i}@fixture.local`, created_at: now(), password: "", fixture: true };
    users.set(u.user_id, u);
  }
  const w: WorkerRow = {
    worker_id: id("wkr"), owner_id: demo.user_id, name: "Studio desktop",
    hardware: { os: "macos", os_version: "15.2", arch: "arm64", cpu_model: "Apple M2", cpu_cores: 8, memory_gb: 16, gpu: null },
    token: randomUUID(), last_seen_ms: 0, last_heartbeat: new Date(Date.now() - 3 * 3600e3).toISOString(),
    consent: { granted: true, granted_at: demo.created_at }, desired_state: "stopped", activity: null, activity_reason: null,
    usage: null, current_work_id: null, settings: { ...PRESETS.balanced }, settings_version: 1, applied_settings_version: 1,
    commands: new Map(),
  };
  workers.set(w.worker_id, w);
  let n = 0;
  const myChunks = [1, 2, 5, 9, 10];
  for (let d = 36; d >= 1; d--) {
    const per = d % 7 === 0 ? 0 : 2 + ((d * 7) % 7);
    for (let k = 0; k < per; k++) {
      const kind: WorkKind = n % 5 === 4 ? "validation" : n % 2 ? "kick_drift" : "mass_assignment";
      const step = Math.min(fx.step - 1, Math.floor((n / 150) * fx.step));
      const chunk = myChunks[n % myChunks.length];
      const t = Date.now() - d * 864e5 + k * 1800e3;
      const row: WorkRow = {
        work_id: id("wu"), simulation_id: fx.simulation_id, kind, step, a_start: aOf(step), a_end: aOf(step + 1),
        particle_range: [chunk * CHUNK, Math.min(N, (chunk + 1) * CHUNK)], domain_id: null, engine_build: "fixture",
        input_hash: sha(["in", kind, step, chunk]), output_hash: sha(["out", kind, step, chunk]),
        status: "verified", progress: 1, started_at: new Date(t).toISOString(), completed_at: new Date(t + 900e3).toISOString(),
        owner_id: demo.user_id, worker_id: w.worker_id, submitted_ms: t,
      };
      work.set(row.work_id, row);
      ledger.push({
        entry_id: id("cle"), kind: kind === "validation" ? "verification" : "compute", work_id: row.work_id,
        simulation_id: fx.simulation_id, amount: COST[kind], created_at: new Date(t + 1200e3).toISOString(), note: null,
        owner_id: demo.user_id, work_kind: kind,
      });
      n++;
    }
  }
  return demo;
}
const demoUser = seed();

setInterval(() => {
  const t = Date.now();
  for (const w of work.values()) {
    if (!w.submitted_ms) continue;
    if (w.status === "submitted" && t - w.submitted_ms > VERIFY_DELAY_MS / 2) w.status = "verifying";
    else if (w.status === "verifying" && t - w.submitted_ms > VERIFY_DELAY_MS) {
      w.status = "verified";
      ledger.push({
        entry_id: id("cle"), kind: w.kind === "validation" ? "verification" : "compute", work_id: w.work_id,
        simulation_id: w.simulation_id, amount: COST[w.kind], created_at: now(), note: null, owner_id: w.owner_id, work_kind: w.kind,
      });
      const kd = [...work.values()].filter((x) => x.status === "verified" && x.kind === "kick_drift").length;
      if (kd % 3 === 0 && fx.step < STEPS) fx.step++;
      if (fx.step >= STEPS) fx.status = "completed";
    }
  }
}, 1000);

const isOnline = (w: WorkerRow) => Date.now() - w.last_seen_ms < OFFLINE_AFTER_MS;
const strip = (w: WorkRow): WorkUnit => { const { owner_id, worker_id, submitted_ms, ...r } = w; void owner_id; void worker_id; void submitted_ms; return r; };

function toWorker(w: WorkerRow): Worker {
  const online = isOnline(w);
  const cur = online && w.current_work_id ? work.get(w.current_work_id) ?? null : null;
  return {
    worker_id: w.worker_id,
    connected: online,
    computing: online && w.activity === "computing",
    current_work_id: cur?.work_id ?? null,
    name: w.name, hardware: w.hardware, last_heartbeat: w.last_heartbeat, consent: w.consent,
    desired_state: w.desired_state,
    activity: online ? w.activity : null,
    activity_reason: online ? w.activity_reason : null,
    usage: online ? w.usage : null,
    current_work: cur ? strip(cur) : null,
    settings_version: w.settings_version, applied_settings_version: w.applied_settings_version,
  };
}

// ---------------------------------------------------------------- engine results (live, read-only)

/** visualization/export_snapshot.py output, format universe-viewer/2. */
interface ExportedRun {
  format: string; run: string; box_mpc_h: number; particles_per_side: number; mesh: number; omega_m: number; particle_count: number;
  snapshots: {
    id: string; step: number; a: number; schema: number; engine: string | null; state_hash: string | null; source: string;
    lods: { level: number; particle_count: number; positions: string; ids: string }[];
  }[];
}

/** results/<run>/ directories that look like run.py output. */
function engineRuns() {
  if (!fs.existsSync(RESULTS)) return [];
  return fs.readdirSync(RESULTS).filter((d) => fs.existsSync(path.join(RESULTS, d, "state.h5")) || fs.existsSync(path.join(RESULTS, d, "density-000.png")))
    .map((run) => {
      const dir = path.join(RESULTS, run);
      const frames = fs.readdirSync(dir).map((f) => /^density-(\d{3})\.png$/.exec(f)).filter(Boolean).map((m) => Number(m![1])).sort((a, b) => a - b);
      let exported: ExportedRun | null = null;
      try {
        const m = JSON.parse(fs.readFileSync(path.join(VIS_OUT, run, "manifest.json"), "utf8"));
        if (m.format === "universe-viewer/2") exported = m;
      } catch { /* not exported */ }
      return { run, dir, frames, exported };
    });
}
type Run = ReturnType<typeof engineRuns>[number];
const runSimId = (r: Run) => `sim_ref_${r.run}`;
// run.py: grid = geomspace(0.02, 1, 101); outputs every 5 steps
const runA = (step: number) => 0.02 * 50 ** (step / 100);

function runSteps(r: Run) {
  return [...new Set([...r.frames, ...(r.exported?.snapshots.map((s) => s.step) ?? [])])].sort((a, b) => a - b);
}

function runSim(r: Run): Simulation {
  const steps = runSteps(r);
  const last = steps[steps.length - 1] ?? 0;
  return {
    simulation_id: runSimId(r), status: last >= 100 ? "completed" : "running", step: last, a: runA(last), target_a: 1,
    accepted_snapshot_id: null, // no snapshot has been accepted through the validator yet
    name: `Reference run · results/${r.run}`,
    description: "Real output of the single-computer PM engine (ROADMAP 1B), computed on one machine.",
    total_steps: 100, box_mpc_h: r.exported?.box_mpc_h ?? 64, particles_per_side: r.exported?.particles_per_side ?? 32,
    mesh: r.exported?.mesh ?? 64, mode: "reference", provenance: "live",
  };
}

function runSnapshots(r: Run): Snapshot[] {
  return runSteps(r).map((step) => {
    const ex = r.exported?.snapshots.find((s) => s.step === step) ?? null;
    const hasMap = r.frames.includes(step);
    const meta = r.exported;
    return {
      snapshot_id: `ref.${r.run}.${String(step).padStart(3, "0")}`,
      simulation_id: runSimId(r), step, a: ex?.a ?? runA(step),
      fields: [
        ...(ex && meta ? [{ name: "positions", units: "Mpc/h", shape: [meta.particle_count, 3], hash: ex.state_hash ? `sha256:${ex.state_hash}` : null, download: `/results/${r.run}/${path.basename(ex.source)}` }] : []),
        ...(hasMap ? [{ name: "density_projection", units: "log10(projected density / mean)", shape: [meta?.mesh ?? 64, meta?.mesh ?? 64], hash: null, download: `/results/${r.run}/density-${String(step).padStart(3, "0")}.png` }] : []),
      ],
      work_refs: [],
      provenance: "live",
      validation: "unvalidated",
      source_note: `Engine output from results/${r.run}, step ${step} of 100${ex ? ` (checkpoint schema v${ex.schema}${ex.state_hash ? ", hash verified" : ""})` : ""}. Computed on one machine; not verified as distributed work.`,
      lods: ex ? ex.lods.map(({ level, particle_count }) => ({ level, particle_count })) : [],
      density_image: hasMap ? `/results/${r.run}/density-${String(step).padStart(3, "0")}.png` : null,
    };
  });
}

function fixtureSim(): Simulation {
  return {
    simulation_id: fx.simulation_id, status: fx.status, step: fx.step, a: aOf(fx.step), target_a: 1, accepted_snapshot_id: null,
    name: fx.name, description: "Fixture for portal development: accounts, computers and credits are not real.",
    total_steps: STEPS, box_mpc_h: 64, particles_per_side: SIDE, mesh: 96, mode: "distributed", provenance: "mock",
  };
}
function fixtureSnapshots(): Snapshot[] {
  const zNow = 1 / aOf(fx.step) - 1;
  return EXAMPLE_Z.filter((z) => z >= zNow - 1e-9).map((z) => ({
    snapshot_id: `ex.${String(z).replace(".", "p")}`, simulation_id: fx.simulation_id,
    step: Math.round((Math.log((1 / (1 + z)) / A0) / Math.log(1 / A0)) * STEPS), a: 1 / (1 + z),
    fields: [{ name: "positions", units: "box units", shape: [N, 3], hash: null, download: null }],
    work_refs: [], provenance: "example", validation: "not_applicable",
    source_note: "Illustrative procedural distribution standing in for future distributed output. Not engine output.",
    lods: LODS, density_image: null,
  }));
}

// ---------------------------------------------------------------- http plumbing

type Req = http.IncomingMessage & { body?: any; params: Record<string, string>; query: URLSearchParams };
type Handler = (req: Req, res: http.ServerResponse) => unknown;
const routes: { method: string; re: RegExp; keys: string[]; h: Handler }[] = [];
const route = (method: string, p: string, h: Handler) => {
  const keys: string[] = [];
  routes.push({ method, keys, h, re: new RegExp("^" + p.replace(/:(\w+)/g, (_, k) => { keys.push(k); return "([^/]+)"; }) + "$") });
};
class HttpError extends Error { constructor(public status: number, public code: string, msg: string) { super(msg); } }

function send<T>(res: http.ServerResponse, data: T, status = 200, provenance: Provenance = "mock") {
  const body: Envelope<T> = { data, provenance, generated_at: now() };
  res.writeHead(status, { "content-type": "application/json", "x-provenance": provenance });
  res.end(JSON.stringify(body));
}
function sendBinary(res: http.ServerResponse, buf: Buffer, provenance: Provenance) {
  res.writeHead(200, { "content-type": "application/octet-stream", "x-provenance": provenance, "cache-control": "max-age=600" });
  res.end(buf);
}
const bearer = (req: Req) => (req.headers.authorization ?? "").replace(/^Bearer /, "");
function authUser(req: Req): UserRow {
  const u = users.get(sessions.get(bearer(req)) ?? "");
  if (!u) throw new HttpError(401, "unauthorized", "Sign in required.");
  return u;
}
function ownWorker(req: Req, u: UserRow) {
  const w = workers.get(req.params.id);
  if (!w || w.owner_id !== u.user_id) throw new HttpError(404, "not_found", "Computer not found.");
  return w;
}
function authWorker(req: Req) {
  const w = [...workers.values()].find((x) => x.token === bearer(req));
  if (!w) throw new HttpError(401, "unauthorized", "Unknown worker token.");
  return w;
}
function session(u: UserRow): AuthSession {
  const token = randomBytes(24).toString("hex");
  sessions.set(token, u.user_id);
  return { token, user: { user_id: u.user_id, display_name: u.display_name, email: u.email, created_at: u.created_at } };
}

// ---------------------------------------------------------------- public

route("GET", "/v1/network/stats", (_q, res) => {
  const verified = [...work.values()].filter((w) => w.status === "verified");
  const s = fixtureSim();
  const out: NetworkStats = {
    participants: users.size,
    active_workers: [...workers.values()].filter(isOnline).length,
    verified_work: verified.reduce((t, w) => t + COST[w.kind], 0),
    verified_work_units: verified.length,
    simulation: { simulation_id: s.simulation_id, name: s.name, status: s.status, step: s.step, a: s.a, target_a: s.target_a },
  };
  send(res, out);
});

route("GET", "/v1/engine/status", (_q, res) => {
  const f = path.join(HERE, "fixtures", "engine-status.json");
  // Transcribed from results/*.txt at a specific commit; see "source". Values are real, the file is a fixture.
  send(res, JSON.parse(fs.readFileSync(f, "utf8")) as EngineStatus, 200, "live");
});

route("GET", "/v1/simulations", (_q, res) => send(res, [...engineRuns().map(runSim), fixtureSim()]));
route("GET", "/v1/simulations/:id", (req, res) => {
  const r = engineRuns().find((x) => runSimId(x) === req.params.id);
  if (r) return send(res, runSim(r), 200, "live");
  if (req.params.id !== fx.simulation_id) throw new HttpError(404, "not_found", "Simulation not found.");
  send(res, fixtureSim());
});
route("GET", "/v1/simulations/:id/progress", (req, res) => {
  if (req.params.id !== fx.simulation_id) throw new HttpError(404, "not_found", "Progress is only tracked for distributed simulations.");
  const cur = [...work.values()].filter((w) => w.simulation_id === fx.simulation_id && w.step === fx.step);
  const count = (st: string[]) => cur.filter((w) => st.includes(w.status)).length;
  const verified = count(["verified"]);
  const out: SimulationProgress = {
    simulation_id: fx.simulation_id, step: fx.step, total_steps: STEPS, a: aOf(fx.step), target_a: 1,
    phase: fx.status !== "running" ? "idle" : cur.some((w) => w.kind === "kick_drift") ? "kick_drift" : cur.length ? "deposit" : "idle",
    chunks_total: CHUNKS, chunks_leased: count(["leased"]), chunks_submitted: count(["submitted", "verifying"]),
    chunks_verified: Math.min(CHUNKS, verified), active_workers: [...workers.values()].filter(isOnline).length,
    last_committed_at: null,
  };
  send(res, out);
});
route("GET", "/v1/simulations/:id/snapshots", (req, res) => {
  const r = engineRuns().find((x) => runSimId(x) === req.params.id);
  if (r) return send(res, runSnapshots(r), 200, "live");
  if (req.params.id !== fx.simulation_id) throw new HttpError(404, "not_found", "Simulation not found.");
  send(res, fixtureSnapshots(), 200, "example");
});
route("GET", "/v1/snapshots/:id", (req, res) => {
  const all = [...engineRuns().flatMap(runSnapshots), ...fixtureSnapshots()];
  const s = all.find((x) => x.snapshot_id === req.params.id);
  if (!s) throw new HttpError(404, "not_found", "Snapshot not found.");
  send(res, s, 200, s.provenance);
});

/** Float32 xyz in box units [0,1) (field=positions) or uint32 particle ids (field=ids). */
route("GET", "/v1/snapshots/:id/particles", (req, res) => {
  const lod = Number(req.query.get("lod") ?? 0);
  const field = req.query.get("field") === "ids" ? "ids" : "positions";
  const sid = req.params.id;
  if (sid.startsWith("ref.")) {
    const [, run, step] = sid.split(".");
    const r = engineRuns().find((x) => x.run === run);
    const ex = r?.exported?.snapshots.find((x) => x.step === Number(step));
    if (!ex) throw new HttpError(404, "not_exported", "No particle data for this step. Run visualization/export_snapshot.py.");
    const l = ex.lods.find((x) => x.level === lod) ?? ex.lods[ex.lods.length - 1];
    const rel = field === "ids" ? l.ids : l.positions;
    if (!/^step-\d{4}\/lod\d\.(pos\.f32|ids\.u32)$/.test(rel)) throw new HttpError(500, "bad_manifest", "Unexpected file name in manifest.");
    return sendBinary(res, fs.readFileSync(path.join(VIS_OUT, run, rel)), "live");
  }
  const m = /^ex\.(\d+(?:p\d+)?)$/.exec(sid);
  if (!m) throw new HttpError(404, "not_found", "Snapshot not found.");
  const z = Number(m[1].replace("p", "."));
  sendBinary(res, field === "ids" ? idsAt(lod) : particlesAt(z, lod), "example");
});

// ---------------------------------------------------------------- auth

route("POST", "/v1/auth/signup", (req, res) => {
  const { display_name, email, password } = req.body ?? {};
  if (!email || !/^\S+@\S+\.\S+$/.test(email)) throw new HttpError(400, "invalid_email", "Enter a valid email address.");
  if (!password || String(password).length < 8) throw new HttpError(400, "weak_password", "Use at least 8 characters.");
  if ([...users.values()].some((u) => u.email.toLowerCase() === String(email).toLowerCase())) throw new HttpError(409, "email_taken", "An account with this email already exists.");
  const u: UserRow = { user_id: id("usr"), display_name: String(display_name || email.split("@")[0]).slice(0, 40), email, created_at: now(), password: hashPw(password), fixture: false };
  users.set(u.user_id, u);
  send(res, session(u), 201);
});
route("POST", "/v1/auth/signin", (req, res) => {
  const { email, password } = req.body ?? {};
  const u = [...users.values()].find((x) => x.email.toLowerCase() === String(email ?? "").toLowerCase());
  if (!u || u.fixture || !checkPw(String(password ?? ""), u.password)) throw new HttpError(401, "bad_credentials", "Email or password is incorrect.");
  send(res, session(u));
});
route("POST", "/v1/auth/demo", (_q, res) => send(res, session(demoUser)));
route("POST", "/v1/auth/signout", (req, res) => { sessions.delete(bearer(req)); send(res, { ok: true }); });
route("GET", "/v1/me", (req, res) => { const u = authUser(req); send(res, { user_id: u.user_id, display_name: u.display_name, email: u.email, created_at: u.created_at }); });

// ---------------------------------------------------------------- my computers

route("GET", "/v1/me/workers", (req, res) => {
  const u = authUser(req);
  send(res, [...workers.values()].filter((w) => w.owner_id === u.user_id).map(toWorker));
});
route("POST", "/v1/me/pairing-codes", (req, res) => {
  const u = authUser(req);
  const raw = Array.from(randomBytes(6), (b) => "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[b % 32]).join("");
  const code = `${raw.slice(0, 3)}-${raw.slice(3)}`;
  const expires = Date.now() + 10 * 60e3;
  pairing.set(code, { user_id: u.user_id, expires });
  send(res, { code, expires_at: new Date(expires).toISOString() } satisfies PairingCode, 201);
});
route("POST", "/v1/me/workers/:id/consent", (req, res) => {
  const w = ownWorker(req, authUser(req));
  const granted = Boolean(req.body?.granted);
  w.consent = { granted, granted_at: granted ? now() : null };
  if (!granted) w.desired_state = "stopped";
  send(res, toWorker(w));
});
/** DESIGN: start|stop + request_id → command_id. Actual state changes only when the worker confirms. */
route("POST", "/v1/me/workers/:id/commands", (req, res) => {
  const w = ownWorker(req, authUser(req));
  const { command, request_id } = req.body ?? {};
  if (command !== "start" && command !== "stop") throw new HttpError(400, "invalid_command", "command must be start or stop.");
  if (!request_id || typeof request_id !== "string") throw new HttpError(400, "request_id_required", "request_id is required.");
  const prior = w.commands.get(request_id);
  if (prior) return send(res, { command_id: prior });
  if (command === "start" && !w.consent.granted) throw new HttpError(409, "consent_required", "Allow this computer to be used before starting.");
  w.desired_state = command === "start" ? "computing" : "stopped";
  const command_id = id("cmd");
  w.commands.set(request_id, command_id);
  send(res, { command_id }, 202);
});
route("PATCH", "/v1/me/workers/:id", (req, res) => {
  const w = ownWorker(req, authUser(req));
  if (typeof req.body?.name === "string" && req.body.name.trim()) w.name = req.body.name.trim().slice(0, 40);
  send(res, toWorker(w));
});
route("DELETE", "/v1/me/workers/:id", (req, res) => { const w = ownWorker(req, authUser(req)); workers.delete(w.worker_id); send(res, { ok: true }); });

const settingsState = (w: WorkerRow): WorkerSettingsState => ({ worker_id: w.worker_id, settings: w.settings, version: w.settings_version, applied_version: w.applied_settings_version, connected: isOnline(w) });
route("GET", "/v1/me/workers/:id/settings", (req, res) => send(res, settingsState(ownWorker(req, authUser(req)))));
route("PUT", "/v1/me/workers/:id/settings", (req, res) => {
  const w = ownWorker(req, authUser(req));
  w.settings = validateSettings(req.body);
  w.settings_version++;
  send(res, settingsState(w));
});
function validateSettings(b: any): ComputeSettings {
  if (!b || typeof b !== "object") throw new HttpError(400, "invalid_settings", "Settings body required.");
  if (b.preset && b.preset !== "custom" && !(b.preset in PRESETS)) throw new HttpError(400, "invalid_preset", "Unknown preset.");
  const base = b.preset && b.preset !== "custom" ? PRESETS[b.preset as keyof typeof PRESETS] : undefined;
  const s = { ...DEFAULT_SETTINGS, ...(base ? { ...base, schedule: b.schedule ?? base.schedule } : b) } as ComputeSettings;
  const hhmm = (v: unknown, d: string) => (typeof v === "string" && /^\d{2}:\d{2}$/.test(v) ? v : d);
  return {
    preset: base ? base.preset : "custom",
    cpu_limit_pct: clamp(Number(s.cpu_limit_pct), 5, 100), gpu_enabled: Boolean(s.gpu_enabled),
    gpu_limit_pct: clamp(Number(s.gpu_limit_pct), 0, 100), memory_limit_gb: clamp(Number(s.memory_limit_gb), 0.5, 256),
    disk_limit_gb: clamp(Number(s.disk_limit_gb), 1, 2000), network_limit_mbps: clamp(Number(s.network_limit_mbps), 1, 1000),
    idle_only: Boolean(s.idle_only), battery_protection: Boolean(s.battery_protection), thermal_protection: Boolean(s.thermal_protection),
    schedule: {
      enabled: Boolean(s.schedule?.enabled), start: hhmm(s.schedule?.start, "22:00"), end: hhmm(s.schedule?.end, "07:00"),
      days: Array.isArray(s.schedule?.days) ? s.schedule.days.filter((d: number) => Number.isInteger(d) && d >= 0 && d <= 6) : [0, 1, 2, 3, 4, 5, 6],
    },
  };
}

// ---------------------------------------------------------------- my contribution

route("GET", "/v1/me/contribution", (req, res) => {
  const u = authUser(req);
  const mine = [...work.values()].filter((w) => w.owner_id === u.user_id);
  const verified = mine.filter((w) => w.status === "verified");
  const entries = ledger.filter((e) => e.owner_id === u.user_id);
  const total = entries.reduce((s, e) => s + e.amount, 0);
  const byKind = new Map<WorkKind, { credits: number; work_units: number }>();
  for (const e of entries) {
    if (!e.work_kind) continue;
    const k = byKind.get(e.work_kind) ?? { credits: 0, work_units: 0 };
    k.credits += e.amount; k.work_units++;
    byKind.set(e.work_kind, k);
  }
  const days = new Map<string, number>();
  for (let d = 59; d >= 0; d--) days.set(new Date(Date.now() - d * 864e5).toISOString().slice(0, 10), 0);
  for (const e of entries) { const k = e.created_at.slice(0, 10); if (days.has(k)) days.set(k, days.get(k)! + e.amount); }
  const sorted = [...verified].sort((a, b) => (a.completed_at ?? "").localeCompare(b.completed_at ?? ""));
  const ach: Contribution["achievements"] = [];
  if (sorted[0]) ach.push({ id: "first", title: "First verified task", description: "Your first result passed independent verification.", earned_at: sorted[0].completed_at! });
  const v = sorted.find((w) => w.kind === "validation");
  if (v) ach.push({ id: "verifier", title: "Independent verifier", description: "You recomputed another participant's work to keep results honest.", earned_at: v.completed_at! });
  if (sorted[99]) ach.push({ id: "hundred", title: "100 verified tasks", description: "One hundred of your results are part of the shared universe.", earned_at: sorted[99].completed_at! });
  const out: Contribution = {
    verified_credits: total,
    pending_credits: mine.filter((w) => w.status === "submitted" || w.status === "verifying").reduce((s, w) => s + COST[w.kind], 0),
    lifetime_work: verified.reduce((s, w) => s + COST[w.kind], 0),
    completed_work_units: verified.length,
    by_kind: [...byKind].map(([kind, x]) => ({ kind, ...x })),
    by_simulation: verified.length ? [{ simulation_id: fx.simulation_id, name: fx.name, credits: total, work_units: verified.length }] : [],
    timeline: [...days].map(([date, credits]) => ({ date, credits })),
    achievements: ach,
    acknowledgements: [],
    token: { enabled: false, balance: null },
  };
  send(res, out);
});
route("GET", "/v1/me/ledger", (req, res) => {
  const u = authUser(req);
  const limit = clamp(Number(req.query.get("limit") ?? 20), 1, 200);
  send(res, ledger.filter((e) => e.owner_id === u.user_id).slice(-limit).reverse().map(({ owner_id, work_kind, ...e }) => { void owner_id; void work_kind; return e; }));
});
route("GET", "/v1/me/work-units", (req, res) => {
  const u = authUser(req);
  const limit = clamp(Number(req.query.get("limit") ?? 10), 1, 200);
  send(res, [...work.values()].filter((w) => w.owner_id === u.user_id).sort((a, b) => (b.started_at ?? "").localeCompare(a.started_at ?? "")).slice(0, limit).map(strip));
});
/** Which particles (by immutable ID) the user's verified work touched in a simulation. */
route("GET", "/v1/me/simulations/:id/my-work", (req, res) => {
  const u = authUser(req);
  const ranges = new Map<string, [number, number]>();
  for (const w of work.values()) {
    if (w.owner_id !== u.user_id || w.simulation_id !== req.params.id || w.status !== "verified" || !w.particle_range) continue;
    ranges.set(w.particle_range.join(":"), w.particle_range);
  }
  send(res, { simulation_id: req.params.id, particle_ranges: [...ranges.values()].sort((a, b) => a[0] - b[0]), domain_ids: [] });
});

// ---------------------------------------------------------------- worker protocol (mock worker only)

route("POST", "/v1/worker/pair", (req, res) => {
  const b = req.body ?? {};
  const code = String(b.code ?? "").toUpperCase().trim();
  const p = pairing.get(code);
  if (!p || p.expires < Date.now()) throw new HttpError(404, "invalid_code", "Pairing code is invalid or expired.");
  pairing.delete(code);
  const w: WorkerRow = {
    worker_id: id("wkr"), owner_id: p.user_id, name: String(b.name || "My computer").slice(0, 40), hardware: b.hardware ?? null,
    token: randomBytes(24).toString("hex"), last_seen_ms: Date.now(), last_heartbeat: now(),
    consent: { granted: false, granted_at: null }, // pairing never implies consent
    desired_state: "stopped", activity: "idle", activity_reason: null, usage: null, current_work_id: null,
    settings: { ...DEFAULT_SETTINGS }, settings_version: 1, applied_settings_version: null, commands: new Map(),
  };
  workers.set(w.worker_id, w);
  send(res, { worker_id: w.worker_id, worker_token: w.token }, 201);
});
route("POST", "/v1/worker/heartbeat", (req, res) => {
  const w = authWorker(req);
  const b = req.body as WorkerHeartbeatRequest;
  w.last_seen_ms = Date.now(); w.last_heartbeat = now();
  w.activity = b.activity; w.activity_reason = b.activity_reason; w.usage = b.usage;
  w.applied_settings_version = b.applied_settings_version;
  const cur = w.current_work_id ? work.get(w.current_work_id) : undefined;
  if (cur && b.work?.work_id === cur.work_id) {
    cur.progress = clamp(b.work.progress, 0, 1);
    if (cur.progress >= 1 && cur.status === "leased") {
      cur.status = "submitted"; cur.completed_at = now(); cur.output_hash = sha(["out", cur.work_id]); cur.submitted_ms = Date.now(); w.current_work_id = null;
    }
  } else if (cur && !b.work) {
    work.delete(cur.work_id); // lease released (stopped); unverified partial work earns nothing
    w.current_work_id = null;
  }
  let assignment: WorkUnit | null = null;
  const allowed = w.consent.granted && w.desired_state === "computing" && fx.status === "running";
  if (allowed && !w.current_work_id && b.activity !== "paused_by_rule") {
    const n = [...work.values()].filter((x) => x.worker_id === w.worker_id).length;
    const kind: WorkKind = n % 5 === 4 ? "validation" : n % 2 ? "kick_drift" : "mass_assignment";
    const chunk = Math.floor(Math.random() * CHUNKS);
    const row: WorkRow = {
      work_id: id("wu"), simulation_id: fx.simulation_id, kind, step: fx.step, a_start: aOf(fx.step), a_end: aOf(fx.step + 1),
      particle_range: [chunk * CHUNK, Math.min(N, (chunk + 1) * CHUNK)], domain_id: null, engine_build: "fixture",
      input_hash: sha(["in", kind, fx.step, chunk]), output_hash: null,
      status: "leased", progress: 0, started_at: now(), completed_at: null, owner_id: w.owner_id, worker_id: w.worker_id, submitted_ms: null,
    };
    work.set(row.work_id, row);
    w.current_work_id = row.work_id;
    assignment = strip(row);
  }
  send(res, { desired_state: w.desired_state, consent_granted: w.consent.granted, settings: w.settings, settings_version: w.settings_version, assignment } satisfies WorkerHeartbeatResponse);
});

// ---------------------------------------------------------------- static engine results (read-only)

function serveResult(urlPath: string, res: http.ServerResponse): boolean {
  const m = /^\/results\/([\w-]+)\/((?:density|pk)-\d{3}\.(?:png|txt)|power\.png|evolution\.gif|state\.h5)$/.exec(urlPath);
  if (!m) return false;
  const f = path.join(RESULTS, m[1], m[2]);
  if (!fs.existsSync(f)) return false;
  const type = f.endsWith(".png") ? "image/png" : f.endsWith(".gif") ? "image/gif" : "text/plain";
  res.writeHead(200, { "content-type": type, "x-provenance": "live", "cache-control": "max-age=600" });
  fs.createReadStream(f).pipe(res);
  return true;
}

http.createServer(async (raw, res) => {
  const req = raw as Req;
  const url = new URL(req.url ?? "/", "http://localhost");
  req.query = url.searchParams;
  try {
    if (req.method === "GET" && serveResult(url.pathname, res)) return;
    for (const r of routes) {
      if (r.method !== req.method) continue;
      const m = r.re.exec(url.pathname);
      if (!m) continue;
      req.params = Object.fromEntries(r.keys.map((k, i) => [k, decodeURIComponent(m[i + 1])]));
      if (req.method !== "GET") {
        const chunks: Buffer[] = [];
        for await (const c of req) chunks.push(c as Buffer);
        const s = Buffer.concat(chunks).toString("utf8");
        try { req.body = s ? JSON.parse(s) : {}; } catch { throw new HttpError(400, "invalid_json", "Body is not valid JSON."); }
      }
      await r.h(req, res);
      return;
    }
    throw new HttpError(404, "not_found", `No route for ${req.method} ${url.pathname}`);
  } catch (e) {
    const err = e instanceof HttpError ? e : new HttpError(500, "internal", (e as Error).message);
    if (!(e instanceof HttpError)) console.error(e);
    res.writeHead(err.status, { "content-type": "application/json" });
    res.end(JSON.stringify({ error: { code: err.code, message: err.message } }));
  }
}).listen(PORT, () => {
  const runs = engineRuns();
  console.log(`UNIVERSE portal FIXTURE server on http://localhost:${PORT}`);
  console.log(`  fixture accounts/workers/credits: mock · engine runs from results/: ${runs.map((r) => r.run + (r.exported ? " (3D exported)" : "")).join(", ") || "none"}`);
});

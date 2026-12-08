/**
 * UNIVERSE mock Worker Client (development only).
 *
 * Speaks the fixture server's worker protocol (/v1/worker/*) so the portal's connection,
 * consent, start/stop and settings flows can be tested end to end. It does NOT
 * run any physics and does not load the CPU: progress and usage are simulated.
 *
 *   pnpm --filter user-portal mock-worker --code ABC-DEF   pair with a code from the portal
 *   pnpm --filter user-portal mock-worker                  reconnect using saved token
 *   options: --api http://localhost:8787  --name "My laptop"
 *            --busy        pretend the user is active (tests idle-only rule)
 *            --on-battery  pretend the laptop is on battery
 */
import os from "node:os";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type {
  ComputeSettings,
  Envelope,
  WorkerActivity,
  WorkerHardware,
  WorkerHeartbeatRequest,
  WorkerHeartbeatResponse,
  WorkerPairResponse,
  WorkUnit,
} from "../src/api/types.js";

const args = process.argv.slice(2);
const flag = (n: string) => args.includes(`--${n}`);
const opt = (n: string) => { const i = args.indexOf(`--${n}`); return i >= 0 ? args[i + 1] : undefined; };

const API = opt("api") ?? "http://localhost:8787";
const STATE_FILE = path.join(path.dirname(fileURLToPath(import.meta.url)), ".mock-worker.json");
const TICK_MS = 2000;
/** Simulated seconds for one work unit at 100% CPU. */
const WU_SECONDS_AT_FULL = 20;

function hardware(): WorkerHardware {
  const p = os.platform();
  const a = os.arch();
  return {
    os: p === "win32" ? "windows" : p === "darwin" ? "macos" : p === "linux" ? "linux" : "other",
    os_version: os.release(),
    arch: a === "x64" ? "x86_64" : a === "arm64" ? "arm64" : "other",
    cpu_model: os.cpus()[0]?.model?.trim() ?? "unknown",
    cpu_cores: os.cpus().length,
    memory_gb: Math.round(os.totalmem() / 1024 ** 3),
    gpu: null, // GPU detection belongs to the real client
  };
}

async function call<T>(p: string, body: unknown, token?: string): Promise<T> {
  const r = await fetch(API + p, {
    method: "POST",
    headers: { "content-type": "application/json", ...(token ? { authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(body),
  });
  const j = await r.json();
  if (!r.ok) throw Object.assign(new Error(j?.error?.message ?? r.statusText), { status: r.status });
  return (j as Envelope<T>).data;
}

function load(): { api: string; token: string; worker_id: string } | null {
  try { const s = JSON.parse(fs.readFileSync(STATE_FILE, "utf8")); return s.api === API ? s : null; } catch { return null; }
}

async function main() {
  console.log("UNIVERSE mock worker — simulated progress, no physics is computed.\n");
  let state = load();
  const code = opt("code");
  if (code) {
    const r = await call<WorkerPairResponse>("/v1/worker/pair", {
      code, name: opt("name") ?? os.hostname().split(".")[0], client_version: "0.1.0-mock", hardware: hardware(),
    });
    state = { api: API, token: r.worker_token, worker_id: r.worker_id };
    fs.writeFileSync(STATE_FILE, JSON.stringify(state));
    console.log(`Paired as ${r.worker_id}. Return to the portal to allow computing.`);
  }
  if (!state) {
    console.error("Not paired. Get a code in the portal (Connect your computer) and run:\n  pnpm --filter user-portal mock-worker --code ABC-DEF");
    process.exit(1);
  }

  let settings: ComputeSettings | null = null;
  let appliedVersion: number | null = null;
  let wu: WorkUnit | null = null;
  let progress = 0;
  let lastActivity = "";

  for (;;) {
    let activity: WorkerActivity = "idle";
    let reason: string | null = null;
    const desiredComputing = lastDesired === "computing";
    if (wu && settings) {
      if (settings.idle_only && flag("busy")) { activity = "paused_by_rule"; reason = "You are using this computer"; }
      else if (settings.battery_protection && flag("on-battery")) { activity = "paused_by_rule"; reason = "On battery power"; }
      else {
        activity = "computing";
        progress = Math.min(1, progress + (TICK_MS / 1000) * (settings.cpu_limit_pct / 100) / WU_SECONDS_AT_FULL * 2);
      }
    } else if (!desiredComputing) activity = "stopped";

    const cpuLimit = settings?.cpu_limit_pct ?? 0;
    const hb: WorkerHeartbeatRequest = {
      activity,
      activity_reason: reason,
      usage: {
        cpu_pct: activity === "computing" ? Math.round(cpuLimit * (0.85 + Math.random() * 0.1)) : Math.round(Math.random() * 2),
        gpu_pct: null,
        memory_gb: activity === "computing" ? Math.round(Math.min(settings!.memory_limit_gb, 1.2 + Math.random() * 0.3) * 10) / 10 : 0.1,
      },
      applied_settings_version: appliedVersion,
      work: wu ? { work_id: wu.work_id, progress } : null,
    };
    try {
      const r = await call<WorkerHeartbeatResponse>("/v1/worker/heartbeat", hb, state.token);
      lastDesired = r.desired_state;
      if (r.settings_version !== appliedVersion) {
        settings = r.settings;
        appliedVersion = r.settings_version;
        console.log(`Applied settings v${appliedVersion}: ${settings.preset}, CPU ≤ ${settings.cpu_limit_pct}%`);
      }
      if (wu && progress >= 1) { console.log(`Submitted ${wu.kind} ${wu.work_id} (particles ${wu.particle_range?.join("–")})`); wu = null; progress = 0; }
      if (r.desired_state === "stopped" || !r.consent_granted) { if (wu) console.log("Stopped by user; task released."); wu = null; progress = 0; }
      if (r.assignment) { wu = r.assignment; progress = 0; console.log(`Assigned ${wu.kind} ${wu.work_id}: step ${wu.step}, a ${wu.a_start.toFixed(4)}→${wu.a_end.toFixed(4)}, particles ${wu.particle_range?.join("–")}`); }
      const line = `${r.consent_granted ? "" : "waiting for consent · "}${activity}${reason ? ` (${reason})` : ""}`;
      if (line !== lastActivity) { console.log(`[state] ${line}`); lastActivity = line; }
    } catch (e) {
      const status = (e as { status?: number }).status;
      if (status === 401) { console.error("Server does not know this worker (server restarted?). Pair again with --code."); fs.rmSync(STATE_FILE, { force: true }); process.exit(1); }
      console.error(`Heartbeat failed: ${(e as Error).message}`);
    }
    await new Promise((r) => setTimeout(r, TICK_MS));
  }
}

let lastDesired: "computing" | "stopped" = "stopped";
main();

import type {
  AuthSession, RemoteValidation, ComputeSettings, Contribution, DistributedReport, EngineStatus, Envelope, LedgerEntry, NetworkStats, PairingCode,
  Provenance, Simulation, SimulationProgress, Snapshot, User, Worker, WorkerCommandResponse, WorkerSettingsState, WorkUnit,
} from "./types";

/**
 * Thin typed client for Portal API v1 (DESIGN.md). The base URL is proxied
 * by Vite to the dev fixture server today and to server/ later; nothing in the UI
 * depends on which one answers. Provenance of every response is recorded so
 * the UI can label non-live data.
 */

const TOKEN_KEY = "universe.token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

type Listener = (p: Provenance) => void;
const listeners = new Set<Listener>();
let lastProvenance: Provenance | null = null;
export function onProvenance(l: Listener) { listeners.add(l); if (lastProvenance) l(lastProvenance); return () => { listeners.delete(l); }; }
function note(p: Provenance) { lastProvenance = p; listeners.forEach((l) => l(p)); }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

async function req<T>(method: string, path: string, body?: unknown): Promise<{ data: T; provenance: Provenance }> {
  const token = getToken();
  let r: Response;
  try {
    r = await fetch(`/v1${path}`, {
      method,
      headers: { ...(body ? { "content-type": "application/json" } : {}), ...(token ? { authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "network", "Can't reach the UNIVERSE server.");
  }
  const json = await r.json().catch(() => null);
  if (!r.ok) {
    if (r.status === 401 && token) setToken(null);
    // Shared server: {code, message}. UI fixture server: {error: {code, message}}.
    const e = json?.error ?? json;
    throw new ApiError(r.status, e?.code ?? "error", e?.message ?? `Request failed (${r.status})`);
  }
  return unwrap<T>(json);
}
/**
 * Two response shapes are accepted (docs/portal/api-contract.md):
 *  - shared FastAPI dev server: a resource is flat with `provenance`; a list is {items, provenance};
 *  - UI fixture server (dev/fixture-server.ts): envelope {data, provenance, generated_at}.
 */
function unwrap<T>(json: any): { data: T; provenance: Provenance } {
  let data: T, provenance: Provenance;
  if (json && typeof json === "object" && "data" in json && "generated_at" in json) {
    ({ data, provenance } = json as Envelope<T>);
  } else if (json && Array.isArray(json.items)) {
    data = json.items as T;
    provenance = json.provenance ?? "live";
  } else {
    data = json as T;
    provenance = json?.provenance ?? "live";
  }
  note(provenance);
  return { data, provenance };
}
const get = <T,>(p: string) => req<T>("GET", p);

export const api = {
  networkStats: () => get<NetworkStats>("/network/stats"),
  engineStatus: () => get<EngineStatus>("/engine/status"),
  simulations: () => get<Simulation[]>("/simulations"),
  simulation: (id: string) => get<Simulation>(`/simulations/${id}`),
  progress: (simId: string) => get<SimulationProgress>(`/simulations/${simId}/progress`),
  snapshots: (simId: string) => get<Snapshot[]>(`/simulations/${simId}/snapshots`),
  /** Split-vs-serial validation and performance of a local distributed run (engine output). */
  distributedReport: (simId: string) => get<DistributedReport>(`/simulations/${simId}/distributed-report`),
  /** Phase 2B remote PM loopback validation (engine output from results/phase-2b). */
  remoteValidation: () => get<RemoteValidation>("/engine/remote-validation"),
  async particles(snapshotId: string, lod: number): Promise<{ positions: Float32Array; ids: Uint32Array; provenance: Provenance }> {
    const url = (field: string) => `/v1/snapshots/${snapshotId}/particles?lod=${lod}&field=${field}`;
    const [p, i] = await Promise.all([fetch(url("positions")), fetch(url("ids"))]);
    if (!p.ok || !i.ok) throw new ApiError(p.status, "particles", "Could not load particle data.");
    const provenance = (p.headers.get("x-provenance") as Provenance | null) ?? "example";
    return { positions: new Float32Array(await p.arrayBuffer()), ids: new Uint32Array(await i.arrayBuffer()), provenance };
  },

  signUp: (b: { display_name: string; email: string; password: string }) => req<AuthSession>("POST", "/auth/signup", b),
  signIn: (b: { email: string; password: string }) => req<AuthSession>("POST", "/auth/signin", b),
  signInDemo: () => req<AuthSession>("POST", "/auth/demo"),
  signOut: () => req<{ ok: true }>("POST", "/auth/signout"),
  me: () => get<User>("/me"),

  workers: () => get<Worker[]>("/me/workers"),
  pairingCode: () => req<PairingCode>("POST", "/me/pairing-codes"),
  setConsent: (id: string, granted: boolean) => req<Worker>("POST", `/me/workers/${id}/consent`, { granted }),
  /** DESIGN: start/stop returns a command id; the worker's own report changes the status. */
  command: (id: string, command: "start" | "stop") =>
    req<WorkerCommandResponse>("POST", `/me/workers/${id}/commands`, { command, request_id: crypto.randomUUID() }),
  renameWorker: (id: string, name: string) => req<Worker>("PATCH", `/me/workers/${id}`, { name }),
  removeWorker: (id: string) => req<{ ok: true }>("DELETE", `/me/workers/${id}`),
  settings: (id: string) => get<WorkerSettingsState>(`/me/workers/${id}/settings`),
  saveSettings: (id: string, s: ComputeSettings) => req<WorkerSettingsState>("PUT", `/me/workers/${id}/settings`, s),

  contribution: () => get<Contribution>("/me/contribution"),
  ledger: (limit = 20) => get<LedgerEntry[]>(`/me/ledger?limit=${limit}`),
  workUnits: (limit = 10) => get<WorkUnit[]>(`/me/work-units?limit=${limit}`),
  myWork: (simId: string) =>
    get<{ simulation_id: string; particle_ranges: [number, number][]; domain_ids: number[] }>(`/me/simulations/${simId}/my-work`),
};

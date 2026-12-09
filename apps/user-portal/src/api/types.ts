/**
 * Portal API v1 types used by the User Portal.
 *
 * Fields marked [DESIGN] are the minimum contract in DESIGN.md "포털 공통 API v1".
 * Other fields are proposed extensions, shared with the admin portal thread, and
 * will be replaced by types generated from server/'s OpenAPI schema once it
 * exists. Missing values are null. Errors are { error: { code, message } } with
 * 401 (auth), 403 (permission), 409 (state conflict).
 *
 * Integrity rule: every response says where its data came from. The UI badges
 * anything that is not "live".
 */

/**
 * live    = real backend state, or real engine output read from results/
 * mock    = development fixture (fake accounts, workers, credits)
 * example = illustrative visualization, NOT output of the UNIVERSE engine
 */
/** mixed = a summary combining live and mock rows (e.g. live workers doing mock compute). */
export type Provenance = "live" | "mock" | "example" | "mixed";

export interface Envelope<T> {
  data: T;
  provenance: Provenance;
  generated_at: string;
}

export interface ApiErrorBody {
  error: { code: string; message: string };
}

// ---------------------------------------------------------------- accounts

export interface User {
  user_id: string;
  display_name: string;
  email: string;
  created_at: string;
}

export interface AuthSession {
  token: string;
  user: User;
}

// ---------------------------------------------------------------- engine work

/** Work kinds of the distributed PM step (DESIGN "한 우주의 한 스텝"). */
export type WorkKind =
  | "mass_assignment" // CIC mass assignment for a particle chunk (worker)
  | "kick_drift" // interpolate field, kick + drift a particle chunk (worker)
  | "validation" // independent recomputation (validator)
  | "field_solve"; // FFT Poisson solve (server)

export type WorkStatus = "blocked" | "ready" | "leased" | "submitted" | "verifying" | "verified" | "rejected";

export interface WorkUnit {
  work_id: string;
  simulation_id: string;
  kind: WorkKind;
  step: number;
  a_start: number;
  a_end: number;
  /** Particle ID range [start, end) of the chunk; null for server work. */
  particle_range: [number, number] | null;
  /** Spatial region, when domain decomposition exists (ROADMAP stage 3+). */
  domain_id: number | null;
  engine_build: string | null;
  /** SHA-256 of the canonical work spec and input arrays (DESIGN: work ID from input hash). */
  input_hash: string | null;
  /** SHA-256 of the submitted output arrays; null until submitted. */
  output_hash: string | null;
  status: WorkStatus;
  progress: number | null; // 0..1 while leased, reported by the worker
  started_at: string | null;
  completed_at: string | null;
}

// ---------------------------------------------------------------- workers

export type WorkerActivity = "idle" | "computing" | "paused_by_rule" | "stopped";
/** The owner's switch. Same values in the admin API. */
export type DesiredState = "started" | "stopped";

export interface WorkerHardware {
  os: "windows" | "macos" | "linux" | "other";
  os_version: string;
  arch: "x86_64" | "arm64" | "other";
  cpu_model: string;
  cpu_cores: number;
  memory_gb: number;
  gpu: { name: string; memory_gb: number } | null;
}

export interface WorkerUsage {
  cpu_pct: number;
  gpu_pct: number | null;
  memory_gb: number;
}

export interface Worker {
  worker_id: string; // [DESIGN]
  connected: boolean; // [DESIGN]
  /** True only when the worker itself reports it is computing. [DESIGN] */
  computing: boolean;
  current_work_id: string | null; // [DESIGN]
  name: string;
  hardware: WorkerHardware | null;
  last_heartbeat: string | null;
  consent: { granted: boolean; granted_at: string | null };
  desired_state: DesiredState;
  activity: WorkerActivity | null;
  activity_reason: string | null;
  usage: WorkerUsage | null;
  current_work: WorkUnit | null;
  settings_version: number;
  applied_settings_version: number | null;
}

export interface WorkerCommandRequest {
  command: "start" | "stop"; // [DESIGN]
  request_id: string; // [DESIGN] idempotency key
}
export interface WorkerCommandResponse {
  command_id: string; // [DESIGN]
}

export interface PairingCode {
  code: string;
  expires_at: string;
}

// ---------------------------------------------------------------- settings

export type SettingsPreset = "light" | "balanced" | "maximum" | "custom";

export interface ComputeSettings {
  preset: SettingsPreset;
  cpu_limit_pct: number;
  gpu_enabled: boolean;
  gpu_limit_pct: number;
  memory_limit_gb: number;
  disk_limit_gb: number;
  network_limit_mbps: number;
  idle_only: boolean;
  battery_protection: boolean;
  thermal_protection: boolean;
  schedule: { enabled: boolean; start: string; end: string; days: number[] };
}

export interface WorkerSettingsState {
  worker_id: string;
  settings: ComputeSettings;
  version: number;
  applied_version: number | null;
  connected: boolean;
}

// ---------------------------------------------------------------- contribution

export type LedgerKind = "compute" | "verification" | "correction";

/** Append-only. Exists only for verified work or an audited correction (reversal). */
export interface LedgerEntry {
  entry_id: string;
  kind: LedgerKind;
  work_id: string | null;
  simulation_id: string;
  amount: number;
  created_at: string;
  note: string | null;
}

export interface Contribution {
  verified_credits: number; // [DESIGN]
  /** Work submitted but not yet verified, at its fixed cost. Not issued. [DESIGN] */
  pending_credits: number;
  /** Sum of fixed normalized cost of verified work. [DESIGN] */
  lifetime_work: number;
  completed_work_units: number;
  by_kind: { kind: WorkKind; credits: number; work_units: number }[];
  by_simulation: { simulation_id: string; name: string; credits: number; work_units: number }[];
  timeline: { date: string; credits: number }[];
  achievements: { id: string; title: string; description: string; earned_at: string }[];
  acknowledgements: { title: string; url: string | null }[];
  token: { enabled: boolean; balance: number | null };
}

// ---------------------------------------------------------------- simulations

export type SimulationStatus = "draft" | "queued" | "running" | "paused" | "completed" | "cancelled" | "failed";

export interface Simulation {
  simulation_id: string;
  status: SimulationStatus; // [DESIGN]
  step: number; // [DESIGN] completed steps
  a: number; // [DESIGN]
  target_a: number; // [DESIGN]
  accepted_snapshot_id: string | null; // [DESIGN]
  name: string;
  description: string;
  total_steps: number | null;
  box_mpc_h: number;
  particles_per_side: number;
  mesh: number;
  /**
   * "distributed" = computed by volunteers (not live yet; fixture only);
   * "reference" = one-machine engine run;
   * "local_distributed" = one machine split into local worker processes (ROADMAP 2A), not remote participants.
   */
  mode: "distributed" | "reference" | "local_distributed";
  /** How particles were divided among workers, when the run was split. */
  partition: Partition | null;
  provenance: Provenance;
}

/** Contiguous global-ID ranges, one per worker: [start, end). */
export interface Partition {
  scheme: string; // e.g. "contiguous_id_ranges"
  /** Where the split is defined, e.g. "distributed/local.py: np.array_split(ids, 2)". */
  source: string;
  /** "engine" = read from engine output; "portal" = reconstructed by the portal from the engine code. */
  declared_by: "engine" | "portal";
  workers: { worker: string; id_start: number; id_end: number }[];
}

/** Results of a split-vs-serial validation run (e.g. results/phase-2a). Engine output; read-only. */
export interface DistributedReport {
  simulation_id: string;
  phase: string;
  verdict: "pass" | "fail" | null;
  source: string;
  config: string;
  workers: number;
  transport: string;
  checks: { name: string; description: string; measured: number | string; unit: string; tolerance: string | null; passed: boolean | null }[];
  runs: {
    name: string; description: string; accepted: number; retries: number; duplicate_rejections: number;
    max_mass_error: number; max_errors: { position: number; momentum: number; power: number };
    seconds_including_checkpoint: number | null;
  }[];
  performance: {
    source: string;
    wall_seconds: number | null;
    serial_compute_seconds: number | null;
    reduce_fft_seconds: number | null;
    dispatch_seconds: number | null;
    coordinator_peak_mib: number | null;
    worker_peak_mib: number | null;
    bytes_sent: number | null;
    bytes_received: number | null;
    caveats: string[];
  } | null;
}

/** Where the shared universe is inside its current step (DESIGN "한 우주의 한 스텝"). */
export type StepPhase = "deposit" | "field_solve" | "kick_drift" | "validate" | "commit" | "idle";

export interface SimulationProgress {
  simulation_id: string;
  step: number;
  total_steps: number | null;
  a: number;
  target_a: number;
  phase: StepPhase;
  chunks_total: number;
  chunks_leased: number;
  chunks_submitted: number;
  chunks_verified: number;
  active_workers: number;
  last_committed_at: string | null;
}

export interface SnapshotField {
  name: "positions" | "density_projection" | string; // [DESIGN]
  units: string; // [DESIGN]
  shape: number[]; // [DESIGN]
  hash: string | null; // [DESIGN]
  download: string | null; // [DESIGN]
}

export type ValidationState = "unvalidated" | "failed" | "passed" | "not_applicable";

export interface Snapshot {
  snapshot_id: string;
  simulation_id: string;
  step: number;
  a: number;
  fields: SnapshotField[]; // [DESIGN]
  work_refs: string[]; // [DESIGN] contributing work ids
  provenance: Provenance;
  validation: ValidationState;
  source_note: string;
  /** Particle LODs available for the 3D viewer (float32 xyz in box units). */
  lods: { level: number; particle_count: number }[];
  /** URL of a projected density image, if the engine produced one. */
  density_image: string | null;
}

/** Physical quantities that exist only in later ROADMAP stages. Never faked. */
export interface FutureLayer {
  id: string;
  label: string;
  stage: string; // ROADMAP stage that introduces it
}

// ---------------------------------------------------------------- network & engine

export interface NetworkStats {
  participants: number;
  active_workers: number;
  verified_work: number;
  verified_work_units: number;
  simulation: Pick<Simulation, "simulation_id" | "name" | "status" | "step" | "a" | "target_a"> | null;
}

export type MilestoneState = "done" | "in_progress" | "planned";

export interface EngineMilestone {
  stage: string; // "1A", "1B", "2", ...
  title: string;
  state: MilestoneState;
}

export interface EngineCheck {
  test: string;
  name: string;
  description: string;
  config: string;
  metric: string;
  measured: number | null;
  unit: string; // unit of measured, e.g. "%" or ""
  /** Human-readable acceptance condition from ROADMAP.md, null if none fixed yet. */
  tolerance: string | null;
  passed: boolean | null; // null = reported only / not run
  required: boolean;
}

export interface EngineBuild {
  engine_version: string;
  build_id: string; // git commit
  validation: EngineCheck[];
  scientific_status: "accepted" | "not_accepted";
  ic_spectrum: "illustrative" | "lcdm_calibrated";
  notes: string[];
  source: string;
}

export interface EngineStatus {
  phase: string;
  phase_title: string;
  summary: string;
  milestones: EngineMilestone[];
  current_build: EngineBuild | null;
  units: { length: string; time: string };
  /** Research steps on engine branches that are not (yet) part of the accepted engine. */
  research?: EngineResearch[];
  updated_at: string;
}

export interface EngineResearch {
  phase: string;
  title: string;
  finding: string;
  decision: string;
  source: string; // branch @ commit, report path
}

// ---------------------------------------------------------------- worker protocol (dev mock only)

export interface WorkerHeartbeatRequest {
  activity: WorkerActivity;
  activity_reason: string | null;
  usage: WorkerUsage;
  applied_settings_version: number | null;
  work: { work_id: string; progress: number } | null;
}
export interface WorkerHeartbeatResponse {
  desired_state: DesiredState;
  consent_granted: boolean;
  settings: ComputeSettings;
  settings_version: number;
  assignment: WorkUnit | null;
}

// ---------------------------------------------------------------- presets

const SCHEDULE = { enabled: false, start: "22:00", end: "07:00", days: [0, 1, 2, 3, 4, 5, 6] };
export const PRESETS: Record<Exclude<SettingsPreset, "custom">, ComputeSettings> = {
  light: { preset: "light", cpu_limit_pct: 25, gpu_enabled: false, gpu_limit_pct: 0, memory_limit_gb: 2, disk_limit_gb: 5, network_limit_mbps: 5, idle_only: true, battery_protection: true, thermal_protection: true, schedule: SCHEDULE },
  balanced: { preset: "balanced", cpu_limit_pct: 50, gpu_enabled: false, gpu_limit_pct: 0, memory_limit_gb: 4, disk_limit_gb: 10, network_limit_mbps: 10, idle_only: true, battery_protection: true, thermal_protection: true, schedule: SCHEDULE },
  maximum: { preset: "maximum", cpu_limit_pct: 90, gpu_enabled: true, gpu_limit_pct: 80, memory_limit_gb: 8, disk_limit_gb: 20, network_limit_mbps: 50, idle_only: false, battery_protection: true, thermal_protection: true, schedule: SCHEDULE },
};
/** Conservative default for a newly connected computer. */
export const DEFAULT_SETTINGS: ComputeSettings = PRESETS.light;

export const FUTURE_LAYERS: FutureLayer[] = [
  { id: "halos", label: "Halos", stage: "7" },
  { id: "gas_density", label: "Gas density", stage: "7" },
  { id: "temperature", label: "Temperature", stage: "7" },
  { id: "stars", label: "Stars", stage: "7" },
  { id: "metallicity", label: "Metallicity", stage: "7" },
];

export interface WorkerPairResponse {
  worker_id: string;
  worker_token: string;
}

/** Phase 2B remote distributed PM validation (GET /v1/engine/remote-validation). Proposed extension; read from
 *  Codex's results/phase-2b. A loopback test on one host, not a live network: nothing in it is credited. */
export interface RemoteValidationCase {
  case: string; name: string; description: string | null; steps: number;
  bytes_sent: number | null; bytes_received: number | null; reassignments: number | null; heartbeats: number | null;
  compute_worker_seconds: number | null; transport_and_wait_worker_seconds: number | null; reduce_fft_seconds: number | null;
  max_errors: { position: number | null; momentum: number | null; power: number | null }; max_mass_error: number | null; passed: boolean;
}
export interface RemoteValidation {
  phase: "2B"; title: string; verdict: "pass" | "fail";
  source: { branch: string | null; commit: string | null; location: string; files: string[] };
  scope: { host: string; not_measured: string[] }; reference: string; transport: string;
  checks: { name: string; tolerance: string; measured: number | string | null; passed: boolean | null }[];
  cases: RemoteValidationCase[];
  caveats: string[];
  live_coordinator: { connected: boolean; note: string };
  provenance: Provenance;
}

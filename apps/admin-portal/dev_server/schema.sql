-- UNIVERSE shared server schema (SQLite). Shared by the admin portal and the user portal.
-- Every row that could be non-real carries provenance: live | mock | example.
-- Ledger and audit tables are append-only and hash-chained; triggers below enforce it.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('user', 'admin')),
  email TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  provenance TEXT NOT NULL DEFAULT 'live' CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_grants (
  account_id TEXT NOT NULL REFERENCES accounts(id),
  role TEXT NOT NULL CHECK (role IN ('viewer', 'operator', 'worker_admin', 'verifier', 'ledger_auditor', 'security_admin')),
  granted_by TEXT,
  granted_at TEXT NOT NULL,
  PRIMARY KEY (account_id, role)
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  account_id TEXT NOT NULL REFERENCES accounts(id),
  kind TEXT NOT NULL CHECK (kind IN ('user', 'admin')),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS engine_builds (
  id TEXT PRIMARY KEY,                 -- build id (git commit of engine/)
  engine_version TEXT NOT NULL,
  scientific_status TEXT NOT NULL CHECK (scientific_status IN ('accepted', 'not_accepted', 'unknown')),
  ic_spectrum TEXT NOT NULL,
  validation_json TEXT NOT NULL,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  registered_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS simulations (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('draft', 'queued', 'running', 'paused', 'completed', 'cancelled', 'failed')),
  status_note TEXT,
  current_version_id TEXT,
  step INTEGER,
  a REAL,
  target_a REAL,
  accepted_snapshot_id TEXT,
  created_by TEXT,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

-- A version's config is frozen: no UPDATE allowed (trigger below). Changes create a new version.
CREATE TABLE IF NOT EXISTS simulation_versions (
  id TEXT PRIMARY KEY,
  simulation_id TEXT NOT NULL REFERENCES simulations(id),
  number INTEGER NOT NULL,
  config_json TEXT NOT NULL,
  config_hash TEXT NOT NULL,
  engine_build_id TEXT,
  parent_version_id TEXT,
  from_checkpoint_id TEXT,
  reason TEXT,
  created_by TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (simulation_id, number)
);

CREATE TABLE IF NOT EXISTS checkpoints (
  id TEXT PRIMARY KEY,
  simulation_id TEXT NOT NULL REFERENCES simulations(id),
  version_id TEXT NOT NULL REFERENCES simulation_versions(id),
  step INTEGER NOT NULL,
  a REAL NOT NULL,
  state_hash TEXT NOT NULL,
  uri TEXT,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS domains (
  id TEXT PRIMARY KEY,
  version_id TEXT NOT NULL REFERENCES simulation_versions(id),
  i INTEGER NOT NULL, j INTEGER NOT NULL, k INTEGER NOT NULL,
  bounds_json TEXT NOT NULL,
  buffer REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS workers (
  id TEXT PRIMARY KEY,
  owner_id TEXT REFERENCES accounts(id),
  name TEXT,
  os TEXT, os_version TEXT, arch TEXT, cpu_model TEXT, cpu_cores INTEGER, memory_gb REAL, gpu TEXT,
  worker_version TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending_pairing', 'active', 'suspended', 'quarantined', 'retired')),
  desired_state TEXT NOT NULL DEFAULT 'stopped' CHECK (desired_state IN ('started', 'stopped')),
  activity TEXT NOT NULL DEFAULT 'stopped' CHECK (activity IN ('idle', 'computing', 'paused_by_rule', 'stopped')),
  activity_reason TEXT,
  usage_json TEXT,                     -- last usage the worker reported in its heartbeat
  last_heartbeat TEXT,
  token_hash TEXT,
  theoretical_gflops REAL,
  measured_gflops REAL,
  reliability REAL,
  environment TEXT NOT NULL DEFAULT 'prod',
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL
);

-- Consent and resource limits belong to the worker's owner. No admin endpoint writes this table.
CREATE TABLE IF NOT EXISTS worker_settings (
  worker_id TEXT NOT NULL REFERENCES workers(id),
  version INTEGER NOT NULL,
  consent_granted INTEGER NOT NULL,
  consent_granted_at TEXT,
  settings_json TEXT NOT NULL,
  set_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (worker_id, version)
);

CREATE TABLE IF NOT EXISTS worker_acks (
  worker_id TEXT PRIMARY KEY REFERENCES workers(id),
  applied_version INTEGER NOT NULL,
  acked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pairing_codes (
  code TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL REFERENCES accounts(id),
  expires_at TEXT NOT NULL,
  claimed_worker_id TEXT
);

CREATE TABLE IF NOT EXISTS worker_commands (
  id TEXT PRIMARY KEY,
  worker_id TEXT NOT NULL REFERENCES workers(id),
  command TEXT NOT NULL CHECK (command IN ('start', 'stop')),
  request_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending', 'acknowledged')),
  created_at TEXT NOT NULL,
  UNIQUE (worker_id, request_id)
);

CREATE TABLE IF NOT EXISTS worker_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  worker_id TEXT NOT NULL REFERENCES workers(id),
  kind TEXT NOT NULL,            -- error | validation | registration | diagnostic
  detail TEXT,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL
);

-- Work Units follow DESIGN.md: id = hash of the sorted immutable spec; retries are assignments.
CREATE TABLE IF NOT EXISTS work_units (
  id TEXT PRIMARY KEY,
  simulation_id TEXT NOT NULL REFERENCES simulations(id),
  version_id TEXT NOT NULL REFERENCES simulation_versions(id),
  kind TEXT NOT NULL CHECK (kind IN ('mass_assignment', 'field_solve', 'kick_drift', 'diagnostic')),
  step INTEGER NOT NULL,
  a_start REAL, a_end REAL,
  domain_id TEXT,
  particle_range TEXT,
  input_hash TEXT,
  spec_json TEXT NOT NULL,
  cost_units REAL NOT NULL,
  priority INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL CHECK (status IN ('blocked', 'ready', 'leased', 'submitted', 'verifying', 'verified', 'rejected')),
  runs_on TEXT NOT NULL DEFAULT 'worker' CHECK (runs_on IN ('worker', 'server')),
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_unit_deps (
  work_unit_id TEXT NOT NULL REFERENCES work_units(id),
  depends_on TEXT NOT NULL REFERENCES work_units(id),
  PRIMARY KEY (work_unit_id, depends_on)
);

CREATE TABLE IF NOT EXISTS assignments (
  id TEXT PRIMARY KEY,
  work_unit_id TEXT NOT NULL REFERENCES work_units(id),
  worker_id TEXT REFERENCES workers(id),
  role TEXT NOT NULL CHECK (role IN ('compute', 'verification')),
  attempt INTEGER NOT NULL,
  lease_expires_at TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending', 'leased', 'submitted', 'expired', 'reassigned', 'cancelled')),
  end_reason TEXT,
  output_hash TEXT,
  engine_build_id TEXT,
  wall_seconds REAL,
  bytes_in INTEGER, bytes_out INTEGER,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verifications (
  id TEXT PRIMARY KEY,
  work_unit_id TEXT NOT NULL REFERENCES work_units(id),
  original_assignment_id TEXT NOT NULL REFERENCES assignments(id),
  verifier_assignment_id TEXT REFERENCES assignments(id),
  method TEXT NOT NULL CHECK (method IN ('bitwise', 'tolerance')),
  input_hash TEXT, original_output_hash TEXT, reference_output_hash TEXT,
  engine_build_id TEXT,
  numerical_config_json TEXT,
  max_abs_error REAL, max_rel_error REAL, tolerance REAL,
  checks_json TEXT NOT NULL,
  verdict TEXT NOT NULL CHECK (verdict IN ('pending', 'passed', 'failed', 'rejected')),
  decided_by TEXT NOT NULL CHECK (decided_by IN ('system', 'admin')),
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL,
  decided_at TEXT
);

CREATE TABLE IF NOT EXISTS investigations (
  id TEXT PRIMARY KEY,
  verification_id TEXT REFERENCES verifications(id),
  worker_id TEXT REFERENCES workers(id),
  opened_by TEXT NOT NULL,
  reason TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('open', 'closed')),
  conclusion TEXT,
  created_at TEXT NOT NULL,
  closed_at TEXT
);

-- Credit ledger: append-only, hash-chained. Credits exist only for passed, system-decided verifications.
CREATE TABLE IF NOT EXISTS ledger_entries (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  id TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL CHECK (kind IN ('compute', 'verification', 'correction')),
  account_id TEXT REFERENCES accounts(id),
  worker_id TEXT REFERENCES workers(id),
  work_unit_id TEXT NOT NULL REFERENCES work_units(id),
  verification_id TEXT REFERENCES verifications(id),
  assignment_id TEXT REFERENCES assignments(id),
  reward_role TEXT NOT NULL CHECK (reward_role IN ('compute', 'verification')),
  amount REAL NOT NULL,
  policy_version TEXT NOT NULL,
  physics_module TEXT NOT NULL,
  reverses_entry_id TEXT UNIQUE REFERENCES ledger_entries(id),
  correction_request_id TEXT,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  created_at TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  entry_hash TEXT NOT NULL UNIQUE,
  CHECK (kind = 'correction' OR (verification_id IS NOT NULL AND assignment_id IS NOT NULL AND amount > 0)),
  CHECK (kind != 'correction' OR (reverses_entry_id IS NOT NULL AND correction_request_id IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS ledger_one_award ON ledger_entries (work_unit_id, reward_role, assignment_id) WHERE kind != 'correction';

CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON ledger_entries
BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only'); END;
CREATE TRIGGER IF NOT EXISTS ledger_no_delete BEFORE DELETE ON ledger_entries
BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only'); END;
CREATE TRIGGER IF NOT EXISTS ledger_requires_passed BEFORE INSERT ON ledger_entries
WHEN NEW.kind != 'correction' AND NOT EXISTS (
  SELECT 1 FROM verifications v WHERE v.id = NEW.verification_id
    AND v.verdict = 'passed' AND v.decided_by = 'system' AND v.provenance = NEW.provenance)
BEGIN SELECT RAISE(ABORT, 'credit requires a passed, system-decided verification of the same provenance'); END;
-- DESIGN.md: unique (work id, reward role). A second award for the same work unit and role is refused unless the
-- earlier award was reversed by an approved correction (retries, duplicate submissions and re-verification earn once).
CREATE TRIGGER IF NOT EXISTS ledger_one_award_per_work_role BEFORE INSERT ON ledger_entries
WHEN NEW.kind != 'correction' AND EXISTS (
  SELECT 1 FROM ledger_entries e WHERE e.work_unit_id = NEW.work_unit_id AND e.reward_role = NEW.reward_role
    AND e.kind != 'correction' AND NOT EXISTS (SELECT 1 FROM ledger_entries r WHERE r.reverses_entry_id = e.id))
BEGIN SELECT RAISE(ABORT, 'work unit already credited for this reward role'); END;
CREATE TRIGGER IF NOT EXISTS ledger_correction_approved BEFORE INSERT ON ledger_entries
WHEN NEW.kind = 'correction' AND NOT EXISTS (
  SELECT 1 FROM correction_requests c WHERE c.id = NEW.correction_request_id
    AND c.status = 'approved' AND c.approved_by IS NOT NULL AND c.approved_by != c.requested_by)
BEGIN SELECT RAISE(ABORT, 'correction requires approval by a second admin'); END;

CREATE TABLE IF NOT EXISTS correction_requests (
  id TEXT PRIMARY KEY,
  entry_id TEXT NOT NULL REFERENCES ledger_entries(id),
  reason TEXT NOT NULL,
  evidence_ref TEXT NOT NULL,
  requested_by TEXT NOT NULL,
  approved_by TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
  created_at TEXT NOT NULL,
  decided_at TEXT,
  CHECK (approved_by IS NULL OR approved_by != requested_by)
);

-- Audit trail: append-only, hash-chained, written in the same transaction as the change.
CREATE TABLE IF NOT EXISTS audit_events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id TEXT NOT NULL,          -- account id or 'system'
  actor_roles TEXT,
  action TEXT NOT NULL,
  target_type TEXT NOT NULL,
  target_id TEXT,
  before_json TEXT,
  after_json TEXT,
  reason TEXT,
  request_id TEXT,
  ip TEXT,
  created_at TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  entry_hash TEXT NOT NULL UNIQUE
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END;

CREATE TRIGGER IF NOT EXISTS version_frozen BEFORE UPDATE ON simulation_versions
BEGIN SELECT RAISE(ABORT, 'simulation_versions are frozen; create a new version'); END;

CREATE TABLE IF NOT EXISTS metrics (
  name TEXT NOT NULL,
  ts TEXT NOT NULL,
  value REAL NOT NULL,
  provenance TEXT NOT NULL CHECK (provenance IN ('live', 'mock', 'example')),
  PRIMARY KEY (name, ts, provenance)
);

CREATE TABLE IF NOT EXISTS api_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  method TEXT NOT NULL,
  path TEXT NOT NULL,
  status INTEGER NOT NULL,
  account_id TEXT,
  bytes_out INTEGER,
  ms REAL
);

CREATE TABLE IF NOT EXISTS idempotency (
  key TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  response_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

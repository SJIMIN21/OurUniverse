# Admin Portal: data and API requirements for the Coordinator

The admin portal consumes the server API that Codex provides. This document lists what the portal needs, so the
Coordinator's API and data contract can cover it. Shapes below are what `dev_server/` serves today; field names can follow
Codex's contract instead, and the portal will adapt. Conventions from DESIGN.md apply: missing values are `null`, errors are
`{code, message}`, 401/403/409 are distinct.

## Cross-cutting

| Need | Why |
|---|---|
| `provenance: live \| mock \| example` on every record and response | Screens badge non-real data; live and fixture totals are never summed |
| Admin authentication separate from participant accounts, roles checked on the server | DESIGN.md: 관리자 API는 서버에서 역할을 검사 |
| Audit event for every admin change, written in the same transaction, append-only, hash-chained | Audit Trail page |
| Reason (and, for destructive actions, the target's name) required by the server | Confirmation is enforced server-side, not only in the UI |
| Stable ids: simulation, version, Work Unit (spec hash), assignment (retry), verification, ledger entry | Pages link between objects |

## Engine status

`GET /v1/engine/status` (public) and the admin view need: phase, milestones, build id (commit), the engine's own validation
results `[{test, config, measured, tolerance, passed, source}]`, phase gates `{checks: {name: bool}}`, scientific status,
initial-condition spectrum label. The portal currently parses `results/validation.txt`, `results/energy.txt` and
`results/<phase>/measurements.json`; a machine-readable file per run (JSON) from the engine would remove the text parsing.

## Simulations

- Capabilities manifest: supported / planned values for gravity solver, hydro solver, initial conditions, time integration,
  domain decomposition, execution; module list with dependency rules; parameter schema (type, range, unit, default).
  The form enables only `supported` values.
- Create (draft, frozen version), validate, start, pause, resume, cancel, restart from checkpoint (new version), branch
  (new simulation linked to the parent version), duplicate, list checkpoints for export.
- Per simulation: status, step, a, target_a, current version config, versions with parent/checkpoint links, checkpoints
  (step, a, state hash per checkpoint schema v2, download), domains (bounds, buffer), per-step progress.

## Distributed monitor and scheduler (Phase 2A and later)

- Work Units: id, kind (`mass_assignment`, `field_solve`, `kick_drift`, …), step, a interval, particle id range or domain,
  input hash, fixed cost, priority, status, runs_on (worker/server), dependencies (DAG edges).
- Assignments (leases): worker, role (compute/verification), attempt, lease deadline, status, end reason, output hash,
  engine build, wall time, bytes in/out.
- Admin actions: set priority, reassign a Work Unit, release all of a worker's leases.
- Per sync step: totals by status so the global synchronization barrier can be shown.
- Communication cost and Coordinator time per step (Phase 2A measures these).

## Workers

- Hardware and version reported at pairing; heartbeat time; owner's switch (started/stopped); activity; current assignment.
- Owner consent and limits are read-only for admins. Admin actions: suspend/re-enable assignment, quarantine (releases leases),
  lift quarantine (security role), request a diagnostic task (refused without consent or while the owner has stopped the worker).
- Theoretical performance (reported) and measured performance (from verified work) as separate fields.

## Verification

- Per verification: Work Unit, original and verifier assignments, method (bitwise same build / tolerance), input hash,
  output hashes, reference hash, engine build, numerical configuration, max abs/rel error, tolerance, per-check results
  (mass, momentum, energy, Layzer–Irvine, finiteness, id set, boundary), verdict, decided_by.
- Only the system validator sets `passed`. Admin actions: request independent recomputation, reject (refused if credited),
  open/close an investigation.

## Credit ledger

- Append-only entries: kind (compute/verification/correction), account, worker, Work Unit, verification, assignment, amount,
  policy version, physics module, reverses_entry_id, hash chain fields.
- Issued in the same transaction as the passing verification; unique per (Work Unit, reward role, assignment).
- Corrections: request (reason + evidence) and approval by a different admin; approval appends a reversing entry.
- Summaries per provenance: verified work, issued, corrections, net, pending estimate, by worker/user/module/kind,
  chain check. Token fields stay disabled until a policy exists.

## Scientific analysis

- Read-only access to run outputs: density projections, P(k) per output step (k, P, mode count), linear spectrum table,
  snapshot files with hash and schema version, scale factor schedule. Today these come from `results/run`.
- For Phase 2A: serial-vs-distributed comparison data per step (position/momentum differences, P(k) ratio) when the engine
  publishes it. The portal does not compute physics and does not synthesize snapshots that the engine did not write.

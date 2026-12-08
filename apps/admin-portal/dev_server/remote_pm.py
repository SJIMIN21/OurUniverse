"""Phase 2B remote distributed PM validation, read from Codex's results/phase-2b (branch feature/remote-pm).

Read-only. The server never imports distributed/ or engine/. Files (written by tests/remote_pm.py and tests/remote_cli.py):

  loopback.json            per impairment case: metrics + step_errors (one [x, p, P(k)] max-error row per step)
  cli.json                 metrics of the two-client CLI integration
  phase2a-regression.txt   Phase 2A normal / recovery rerun: "<case> [x p P] <retries>"
  report.md                scope, method and caveats (prose)
  SOURCE.json              branch and commit, written by apps/user-portal/dev/fetch-results.sh

Found under <repo>/results/phase-2b or the fetched copy ($UNIVERSE_EXTRA_RESULTS/phase-2b). Thresholds are the ones
report.md states (1e-10 for x/p, 1e-9 relative shell power, 1e-12 relative mass); the portal only compares, it never
relaxes them. This is a loopback validation on one host, not a live Coordinator: nothing here is credited.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .checkpoints import EXTRA
from .engine_info import RESULTS

TOL = {'position': 1e-10, 'momentum': 1e-10, 'power': 1e-9, 'mass': 1e-12}

# Wording from results/phase-2b/report.md; the case keys are the ones in loopback.json.
CASES = {
    'normal': ('Normal run', 'Phase 2A reference: 32³ particles, 64³ mesh, 20 steps, two TLS workers, compared with the serial integrator every step.'),
    'limited': ('Limited bandwidth', '15 ms added per outbound message; one worker paced in 16 KiB blocks at 4 MiB/s (8³ particles, 16³ mesh, 2 steps).'),
    'disconnect': ('Disconnect', 'A worker connection is closed mid-lease; the task gets a fresh nonce on the surviving worker.'),
    'stall': ('Stall', 'Transmission stalls for 2 s against a 0.5 s inactivity lease; the lease expires and the task is reassigned.'),
    'duplicate': ('Duplicate reply', 'An accepted reply is resent during the next lease and rejected by task identity and nonce.'),
    'heartbeat': ('Long task with heartbeat', 'A task is delayed long enough that the worker must send heartbeats to keep its lease.'),
}

# One PM step of the Phase 2B protocol (docs/remote-pm.md, "task stages"). 'global' marks the global gravity field.
PIPELINE = [
    {'stage': 'deposit-start', 'by': 'workers', 'global': False,
     'what': 'Each worker deposits its particle chunk (CIC) on the two interlaced meshes and returns two mesh³ arrays.'},
    {'stage': 'reduce + FFT solve', 'by': 'coordinator', 'global': True,
     'what': 'The coordinator sums the deposits in a fixed order and solves Poisson by FFT: the global gravity field.'},
    {'stage': 'drift', 'by': 'workers', 'global': False,
     'what': 'Workers receive the two force fields [3, mesh³], kick and drift their particles, and return x, p, ids, mass.'},
    {'stage': 'deposit-end', 'by': 'workers', 'global': False,
     'what': 'Deposit again at the drifted positions.'},
    {'stage': 'reduce + FFT solve', 'by': 'coordinator', 'global': True,
     'what': 'Second global field of the step (field reuse would skip the next step\'s first solve; off by default).'},
    {'stage': 'finish', 'by': 'workers', 'global': False,
     'what': 'Final kick with the new field; workers return x, p, ids, mass.'},
    {'stage': 'commit', 'by': 'coordinator', 'global': False,
     'what': 'Accepted task id, worker name, lease and result frame are committed to SQLite; the checkpoint is saved atomically.'},
]


def _dir() -> Path | None:
    for base in (RESULTS, EXTRA):
        d = base / 'phase-2b'
        if (d / 'loopback.json').exists():
            return d
    return None


def _source(d: Path) -> dict:
    try:
        s = json.loads((d / 'SOURCE.json').read_text())
    except (OSError, ValueError):
        s = {}
    where = 'fetched copy' if d.is_relative_to(EXTRA) else 'this branch'
    return {'branch': s.get('branch') or ('feature/remote-pm' if where == 'fetched copy' else None),
            'commit': s.get('commit'), 'location': where,
            'files': ['results/phase-2b/' + f for f in ('loopback.json', 'cli.json', 'phase2a-regression.txt', 'report.md')
                      if (d / f).exists()]}


def _max(rows, i):
    return max((r[i] for r in rows), default=None)


def _case(key, c):
    m = c.get('metrics') or {}
    rows = c.get('step_errors') or []
    err = {'position': _max(rows, 0), 'momentum': _max(rows, 1), 'power': _max(rows, 2)}
    label, desc = CASES.get(key, (key, None))
    ok = [err[k] is not None and err[k] < TOL[k] for k in ('position', 'momentum', 'power')]
    mass = m.get('max_mass_error')
    ok.append(mass is not None and mass < TOL['mass'])
    return {
        'case': key, 'name': label, 'description': desc, 'steps': len(rows),
        'bytes_sent': m.get('bytes_sent'), 'bytes_received': m.get('bytes_received'),
        'failed_bytes_sent': m.get('failed_bytes_sent'), 'failed_bytes_received': m.get('failed_bytes_received'),
        'compute_worker_seconds': m.get('compute_worker_seconds'),
        'transport_and_wait_worker_seconds': m.get('transport_and_wait_worker_seconds'),
        'reduce_fft_seconds': m.get('reduce_fft_seconds'), 'failed_lease_seconds': m.get('failed_lease_seconds'),
        'reassignments': m.get('reassignments'), 'heartbeats': m.get('heartbeats'), 'cached': m.get('cached'),
        'max_errors': err, 'max_mass_error': mass, 'field_reuse_max_p': c.get('reuse_max_p'),
        'passed': all(ok),
    }


def _regression(d: Path):
    p = d / 'phase2a-regression.txt'
    if not p.exists():
        return []
    out = []
    for line in p.read_text().splitlines():
        m = re.match(r'(\w+)\s*\[\s*([^\]]+)\]\s*(\d+)', line)
        if not m:
            continue
        e = [float(v) for v in m[2].split()]
        out.append({'case': m[1], 'max_errors': dict(zip(('position', 'momentum', 'power'), e)), 'retries': int(m[3]),
                    'passed': len(e) == 3 and e[0] < TOL['position'] and e[1] < TOL['momentum'] and e[2] < TOL['power']})
    return out


def report():
    """None when results/phase-2b is absent (fetch it with scripts/dev-portals.sh --fetch)."""
    d = _dir()
    if d is None:
        return None
    lb = json.loads((d / 'loopback.json').read_text())
    cases = [_case(k, v) for k, v in lb.items() if isinstance(v, dict)]
    cli = None
    if (d / 'cli.json').exists():
        try:
            cli = json.loads((d / 'cli.json').read_text())
        except ValueError:
            cli = None
    text = (d / 'report.md').read_text() if (d / 'report.md').exists() else ''
    saved = re.search(r'saves (\d+) of (\d+)', text)
    normal = next((c for c in cases if c['case'] == 'normal'), None)
    reg = _regression(d)
    faults = [c for c in cases if c['case'] in ('disconnect', 'stall', 'duplicate')]
    checks = [
        {'name': 'Remote equals serial · positions and momenta', 'tolerance': '< 1e-10',
         'measured': max((max(c['max_errors']['position'] or 0, c['max_errors']['momentum'] or 0) for c in cases), default=None),
         'passed': all(c['max_errors']['position'] is not None and c['max_errors']['position'] < TOL['position']
                       and c['max_errors']['momentum'] < TOL['momentum'] for c in cases)},
        {'name': 'Remote equals serial · shell power', 'tolerance': '< 1e-9 relative',
         'measured': max((c['max_errors']['power'] or 0 for c in cases), default=None),
         'passed': all(c['max_errors']['power'] is not None and c['max_errors']['power'] < TOL['power'] for c in cases)},
        {'name': 'Deposited mass', 'tolerance': '< 1e-12 relative',
         'measured': max((c['max_mass_error'] or 0 for c in cases), default=None),
         'passed': all(c['max_mass_error'] is not None and c['max_mass_error'] < TOL['mass'] for c in cases)},
        {'name': 'Lost or stalled worker is reassigned', 'tolerance': 'reassigned and still exact',
         'measured': sum(c['reassignments'] or 0 for c in faults),
         'passed': all((c['reassignments'] or 0) >= 1 and c['passed'] for c in faults) if faults else None},
        {'name': 'Phase 2A regression rerun', 'tolerance': 'normal and recovery still exact',
         'measured': ', '.join(f'{r["case"]} retries {r["retries"]}' for r in reg) or None,
         'passed': (all(r['passed'] for r in reg) if reg else None)},
    ]
    return {
        'phase': '2B', 'title': 'Remote distributed PM · loopback network validation',
        'verdict': 'pass' if all(c['passed'] for c in checks if c['passed'] is not None) else 'fail',
        'source': _source(d),
        'scope': {
            'host': 'One macOS arm64 host, loopback TCP with mutual TLS. No second physical machine.',
            'not_measured': ['Cross-hardware floating-point reproducibility', 'WAN throughput', 'NAT traversal',
                             'Deployment across real networks'],
        },
        'reference': '32³ particles · 64³ mesh · 20 steps (Phase 2A checkpoint and schedule); impairment cases use 8³ / 16³ for 2 steps',
        'transport': 'TCP + mutual TLS ≥ 1.2, one connection per worker, length-prefixed frames (JSON header + little-endian arrays), lease = socket + nonce + immutable task id',
        'pipeline': PIPELINE,
        'cases': cases, 'checks': checks, 'phase2a_regression': reg, 'cli': cli,
        'field_reuse': None if not saved else {
            'solves_saved': int(saved[1]), 'solves_total': int(saved[2]),
            'bitwise_equal': (normal or {}).get('field_reuse_max_p') == 0,
            'enabled_by_default': False,
        },
        'caveats': [
            'Timing columns are sums across workers and can overlap in wall time.',
            'Impairments are controlled on real TLS sockets; they are not measurements of physical link bandwidth.',
            'Byte counts are protocol frames only, without TCP/TLS overhead.',
            'Telemetry is unsuitable for contribution accounting. An accepted task is a scheduler record, not a verified, credited result.',
        ],
        'live_coordinator': {'connected': False,
                             'note': 'No Coordinator API is connected to the portals. Live work units, workers and credit on this server come from the labelled DEV mock compute.'},
        'provenance': 'live',
    }

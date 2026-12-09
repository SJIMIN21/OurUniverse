"""Internal credit ledger (DESIGN.md: 검증과 기여).

Rules enforced here and again by SQLite triggers in schema.sql:
- credit is issued only from a verification whose verdict is 'passed' and decided_by 'system';
- amount = pre-fixed cost of the work unit x policy rate (never device run time);
- one award per (work unit, reward role, assignment);
- rows are never updated or deleted; a correction is a reversing entry approved by a second admin.
There is deliberately no function that creates credit from an admin request.
"""
from .chain import GENESIS, link, verify
from .db import new_id, now

POLICY = {'version': 'credit-policy-0', 'rate': {'compute': 1.0, 'verification': 1.0},
          'note': 'amount = work_units.cost_units x rate[reward_role]; run time is not used'}

FIELDS = ('id', 'kind', 'account_id', 'worker_id', 'work_unit_id', 'verification_id', 'assignment_id',
          'reward_role', 'amount', 'policy_version', 'physics_module', 'reverses_entry_id',
          'correction_request_id', 'provenance', 'created_at')


def _append(conn, entry):
    last = conn.execute('SELECT entry_hash FROM ledger_entries ORDER BY seq DESC LIMIT 1').fetchone()
    prev = last['entry_hash'] if last else GENESIS
    content = {f: entry.get(f) for f in FIELDS}
    conn.execute(f'INSERT INTO ledger_entries ({",".join(FIELDS)}, prev_hash, entry_hash) VALUES '
                 f'({",".join("?" * len(FIELDS))}, ?, ?)',
                 [content[f] for f in FIELDS] + [prev, link(prev, content)])
    return content


def _award(conn, v, wu, assignment_id, role):
    if assignment_id is None:
        return None
    a = conn.execute('SELECT a.*, w.owner_id FROM assignments a LEFT JOIN workers w ON w.id = a.worker_id '
                     'WHERE a.id = ?', (assignment_id,)).fetchone()
    if a is None or a['worker_id'] is None:
        return None  # server-run verification earns nothing
    # DESIGN.md: one award per (work id, reward role); a reversed award may be re-issued after recomputation.
    exists = conn.execute("SELECT 1 FROM ledger_entries e WHERE e.work_unit_id=? AND e.reward_role=? AND e.kind != 'correction' "
                          "AND NOT EXISTS (SELECT 1 FROM ledger_entries r WHERE r.reverses_entry_id = e.id)",
                          (wu['id'], role)).fetchone()
    if exists:
        return None
    return _append(conn, dict(
        id=new_id('cle'), kind=role, account_id=a['owner_id'], worker_id=a['worker_id'], work_unit_id=wu['id'],
        verification_id=v['id'], assignment_id=assignment_id, reward_role=role,
        amount=wu['cost_units'] * POLICY['rate'][role], policy_version=POLICY['version'],
        physics_module='dark_matter_gravity', reverses_entry_id=None, correction_request_id=None,
        provenance=v['provenance'], created_at=now()))


def issue_for_verification(conn, verification_id):
    """Called by the system after a verification passes, inside the approval transaction."""
    v = conn.execute('SELECT * FROM verifications WHERE id = ?', (verification_id,)).fetchone()
    if v is None or v['verdict'] != 'passed' or v['decided_by'] != 'system':
        raise ValueError('credit requires a passed, system-decided verification')
    wu = conn.execute('SELECT * FROM work_units WHERE id = ?', (v['work_unit_id'],)).fetchone()
    issued = [_award(conn, v, wu, v['original_assignment_id'], 'compute'),
              _award(conn, v, wu, v['verifier_assignment_id'], 'verification')]
    return [e for e in issued if e]


def request_correction(conn, entry_id, reason, evidence_ref, admin_id):
    entry = conn.execute('SELECT * FROM ledger_entries WHERE id = ?', (entry_id,)).fetchone()
    if entry is None:
        raise LookupError('entry')
    if entry['kind'] == 'correction':
        raise ValueError('a correction entry cannot itself be corrected')
    if conn.execute('SELECT 1 FROM ledger_entries WHERE reverses_entry_id = ?', (entry_id,)).fetchone():
        raise ValueError('entry already reversed')
    if conn.execute("SELECT 1 FROM correction_requests WHERE entry_id=? AND status='pending'", (entry_id,)).fetchone():
        raise ValueError('a correction for this entry is already pending')
    cid = new_id('ccr')
    conn.execute('INSERT INTO correction_requests (id, entry_id, reason, evidence_ref, requested_by, status, created_at) '
                 "VALUES (?, ?, ?, ?, ?, 'pending', ?)", (cid, entry_id, reason, evidence_ref, admin_id, now()))
    return cid


def decide_correction(conn, request_id, admin_id, approve):
    req = conn.execute('SELECT * FROM correction_requests WHERE id = ?', (request_id,)).fetchone()
    if req is None:
        raise LookupError('correction request')
    if req['status'] != 'pending':
        raise ValueError('already decided')
    if req['requested_by'] == admin_id:
        raise PermissionError('the requester cannot decide their own correction')
    status = 'approved' if approve else 'rejected'
    conn.execute('UPDATE correction_requests SET status=?, approved_by=?, decided_at=? WHERE id=?',
                 (status, admin_id if approve else None, now(), request_id))
    if not approve:
        return None
    e = conn.execute('SELECT * FROM ledger_entries WHERE id = ?', (req['entry_id'],)).fetchone()
    return _append(conn, dict(
        id=new_id('cle'), kind='correction', account_id=e['account_id'], worker_id=e['worker_id'],
        work_unit_id=e['work_unit_id'], verification_id=e['verification_id'], assignment_id=e['assignment_id'],
        reward_role=e['reward_role'], amount=-e['amount'], policy_version=e['policy_version'],
        physics_module=e['physics_module'], reverses_entry_id=e['id'], correction_request_id=request_id,
        provenance=e['provenance'], created_at=now()))


def check_chain(conn):
    recs = conn.execute('SELECT * FROM ledger_entries ORDER BY seq').fetchall()
    ok, bad = verify(recs, FIELDS)
    return {'ok': ok, 'first_bad_seq': bad, 'entries': len(recs)}


def summary(conn, provenance):
    q = lambda sql, *a: conn.execute(sql, (provenance, *a)).fetchone()[0] or 0
    issued = q("SELECT SUM(amount) FROM ledger_entries WHERE provenance=? AND kind != 'correction'")
    corrections = q("SELECT SUM(amount) FROM ledger_entries WHERE provenance=? AND kind = 'correction'")
    verification = q("SELECT SUM(amount) FROM ledger_entries WHERE provenance=? AND kind = 'verification'")
    verified_work = q("SELECT SUM(cost_units) FROM work_units WHERE provenance=? AND status='verified'")
    pending = q("SELECT SUM(w.cost_units) FROM work_units w WHERE w.provenance=? AND w.status IN ('submitted','verifying')")
    return {'provenance': provenance, 'total_issued': issued, 'total_corrections': corrections,
            'net': issued + corrections, 'verification_credits': verification,
            'total_verified_work_units_cost': verified_work, 'pending_credits_estimate': pending,
            'policy': POLICY,
            'token': {'enabled': False, 'status': 'policy_not_defined', 'supply': None, 'conversion_policy': None}}

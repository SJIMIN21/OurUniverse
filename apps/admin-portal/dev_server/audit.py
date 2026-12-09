"""Audit trail. Call `record` inside the same transaction as the change it describes."""
from .chain import GENESIS, link, verify
from .db import canonical, now

FIELDS = ('actor_id', 'actor_roles', 'action', 'target_type', 'target_id', 'before_json', 'after_json',
          'reason', 'request_id', 'ip', 'created_at')


def record(conn, actor, action, target_type, target_id, before=None, after=None, reason=None, request=None):
    last = conn.execute('SELECT entry_hash FROM audit_events ORDER BY seq DESC LIMIT 1').fetchone()
    prev = last['entry_hash'] if last else GENESIS
    content = dict(
        actor_id=actor['id'] if actor else 'system',
        actor_roles=','.join(sorted(actor.get('roles', []))) if actor else None,
        action=action, target_type=target_type, target_id=target_id,
        before_json=canonical(before) if before is not None else None,
        after_json=canonical(after) if after is not None else None,
        reason=reason,
        request_id=getattr(request, 'request_id', None) if request else None,
        ip=getattr(request, 'ip', None) if request else None,
        created_at=now())
    conn.execute(f'INSERT INTO audit_events ({",".join(FIELDS)}, prev_hash, entry_hash) VALUES '
                 f'({",".join("?" * len(FIELDS))}, ?, ?)',
                 [content[f] for f in FIELDS] + [prev, link(prev, content)])


def check(conn):
    recs = conn.execute('SELECT * FROM audit_events ORDER BY seq').fetchall()
    ok, bad = verify(recs, FIELDS)
    return {'ok': ok, 'first_bad_seq': bad, 'entries': len(recs)}

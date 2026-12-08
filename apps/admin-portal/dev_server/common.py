"""Helpers shared by the route modules."""
import json

from .errors import ApiError


def provenance_of(items):
    kinds = {i.get('provenance') for i in items if isinstance(i, dict)}
    kinds.discard(None)
    if not kinds:
        return 'live'
    return kinds.pop() if len(kinds) == 1 else 'mixed'


def listing(items, **extra):
    return {'items': items, 'provenance': provenance_of(items), **extra}


def need_reason(body):
    reason = (body or {}).get('reason')
    if not reason or not str(reason).strip():
        raise ApiError(422, 'reason_required', 'This action needs a written reason; it is stored in the audit trail.')
    return str(reason).strip()


def need_confirm(body, expected, what):
    if (body or {}).get('confirm') != expected:
        raise ApiError(422, 'confirmation_required', f'Type the {what} exactly to confirm.', {'expected_field': 'confirm'})


def get_or_404(conn, table, id_, what=None):
    r = conn.execute(f'SELECT * FROM {table} WHERE id = ?', (id_,)).fetchone()
    if r is None:
        raise ApiError(404, 'not_found', f'{what or table} {id_} not found.')
    return dict(r)


def decode(d, *fields):
    for f in fields:
        if d.get(f) is not None:
            try:
                d[f.removesuffix('_json')] = json.loads(d.pop(f))
            except (TypeError, ValueError):
                pass
    return d

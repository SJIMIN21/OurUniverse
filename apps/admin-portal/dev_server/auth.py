"""Sessions and backend RBAC. Admin and user sessions are separate kinds; neither works on the other API."""
import hashlib
import hmac
import secrets
from types import SimpleNamespace

from fastapi import Depends, Header, Request

from .db import new_id, now
from .errors import ApiError

ROLE_PERMISSIONS = {
    'viewer': {'read'},
    'operator': {'read', 'sim:control', 'sched:write'},
    'worker_admin': {'read', 'worker:control'},
    'verifier': {'read', 'verify:control'},
    'ledger_auditor': {'read', 'ledger:correct'},
    'security_admin': {'read', 'security:roles', 'worker:unquarantine', 'logs:read'},
}
SESSION_SECONDS = 12 * 3600


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f'scrypt${salt.hex()}${digest.hex()}'


def check_password(password, stored):
    try:
        _, salt, digest = stored.split('$')
    except ValueError:
        return False
    test = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(test.hex(), digest)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_account(conn, kind, email, name, password, roles=(), provenance='live'):
    aid = new_id('adm' if kind == 'admin' else 'usr')
    conn.execute('INSERT INTO accounts (id, kind, email, display_name, password_hash, provenance, created_at) '
                 'VALUES (?, ?, ?, ?, ?, ?, ?)', (aid, kind, email.lower(), name, hash_password(password), provenance, now()))
    for r in roles:
        conn.execute('INSERT INTO role_grants (account_id, role, granted_by, granted_at) VALUES (?, ?, ?, ?)',
                     (aid, r, 'bootstrap', now()))
    return aid


def sign_in(conn, kind, email, password):
    acc = conn.execute('SELECT * FROM accounts WHERE email = ? AND kind = ?', (email.lower(), kind)).fetchone()
    if acc is None or not check_password(password, acc['password_hash']):
        raise ApiError(401, 'invalid_credentials', 'Email or password is incorrect.')
    token = secrets.token_urlsafe(32)
    conn.execute('INSERT INTO sessions (token_hash, account_id, kind, created_at, expires_at) VALUES (?, ?, ?, ?, ?)',
                 (token_hash(token), acc['id'], kind, now(), now(SESSION_SECONDS)))
    return token, acc


def roles_of(conn, account_id):
    return {r['role'] for r in conn.execute('SELECT role FROM role_grants WHERE account_id = ?', (account_id,))}


def permissions(roles):
    return set().union(*(ROLE_PERMISSIONS[r] for r in roles)) if roles else set()


def get_conn(request: Request):
    """One SQLite connection per request: sync routes run in a thread pool and must not share cursors."""
    from .db import connect
    conn = connect(request.app.state.db_path)
    try:
        yield conn
    finally:
        conn.close()


def context(request: Request, x_request_id: str | None = Header(default=None)):
    return SimpleNamespace(request_id=x_request_id or new_id('req'),
                           ip=request.client.host if request.client else None)


def _session(conn, authorization, kind):
    if not authorization or not authorization.lower().startswith('bearer '):
        raise ApiError(401, 'unauthenticated', 'Sign in required.')
    s = conn.execute('SELECT * FROM sessions WHERE token_hash = ?', (token_hash(authorization[7:].strip()),)).fetchone()
    if s is None or s['expires_at'] < now():
        raise ApiError(401, 'unauthenticated', 'Session expired or unknown.')
    if s['kind'] != kind:
        raise ApiError(403, 'wrong_portal', f'A {s["kind"]} session cannot call the {kind} API.')
    acc = conn.execute('SELECT id, kind, email, display_name FROM accounts WHERE id = ?', (s['account_id'],)).fetchone()
    return dict(acc)


def admin(permission):
    """Dependency: authenticated admin holding `permission`. Every admin route must declare one."""
    def dep(authorization: str | None = Header(default=None), conn=Depends(get_conn)):
        acc = _session(conn, authorization, 'admin')
        acc['roles'] = sorted(roles_of(conn, acc['id']))
        if permission not in permissions(acc['roles']):
            raise ApiError(403, 'forbidden', f'Requires permission {permission}.')
        return acc
    dep.permission = permission
    return Depends(dep)


def user():
    def dep(authorization: str | None = Header(default=None), conn=Depends(get_conn)):
        return _session(conn, authorization, 'user')
    return Depends(dep)

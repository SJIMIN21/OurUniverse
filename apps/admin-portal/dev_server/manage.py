"""Server management.

  python -m dev_server.manage init                      create tables
  python -m dev_server.manage create-admin EMAIL ROLE[,ROLE...]   prints a generated password once
  UNIVERSE_ALLOW_MOCK=1 python -m dev_server.manage seed-fixtures  labeled mock data (provenance='mock')
  python -m dev_server.manage export-openapi PATH
  python -m dev_server.manage ensure-dev-admins          DEV ONLY: admin@dev.local (all roles) + auditor@dev.local,
                                                         passwords written once to dev_server/data/dev-admins.json
  python -m dev_server.manage ensure-dev-user            DEV ONLY: user@dev.local (participant account for the user portal),
                                                         password written once to dev_server/data/dev-user.json
"""
import json
import secrets
import sys

from . import db
from .auth import ROLE_PERMISSIONS, create_account


def main(argv):
    conn = db.connect()
    db.init(conn)
    cmd = argv[0] if argv else 'help'
    if cmd == 'init':
        print('database ready:', db.DEFAULT_DB)
    elif cmd == 'create-admin':
        email, roles = argv[1], argv[2].split(',')
        bad = [r for r in roles if r not in ROLE_PERMISSIONS]
        if bad:
            raise SystemExit(f'unknown roles {bad}; choose from {sorted(ROLE_PERMISSIONS)}')
        pw = secrets.token_urlsafe(12)
        with db.tx(conn):
            aid = create_account(conn, 'admin', email, email.split('@')[0], pw, roles)
        print(json.dumps({'account_id': aid, 'email': email, 'password': pw, 'roles': roles}))
    elif cmd == 'ensure-dev-admins':
        from pathlib import Path
        out = Path(db.DEFAULT_DB).with_name('dev-admins.json')
        creds = json.loads(out.read_text()) if out.exists() else []
        have = {c['email'] for c in creds}
        for email, roles in (('admin@dev.local', sorted(ROLE_PERMISSIONS)), ('auditor@dev.local', ['ledger_auditor', 'viewer'])):
            if email in have and conn.execute('SELECT 1 FROM accounts WHERE email=?', (email,)).fetchone():
                continue
            pw = secrets.token_urlsafe(12)
            with db.tx(conn):
                conn.execute('DELETE FROM sessions WHERE account_id IN (SELECT id FROM accounts WHERE email=?)', (email,))
                if conn.execute('SELECT 1 FROM accounts WHERE email=?', (email,)).fetchone():
                    raise SystemExit(f'{email} exists but its password is not in {out}; reset the dev database')
                aid = create_account(conn, 'admin', email, email.split('@')[0], pw, roles)
            creds = [c for c in creds if c['email'] != email] + [{'email': email, 'password': pw, 'roles': roles, 'account_id': aid}]
        out.write_text(json.dumps(creds, indent=1))
        print(f'dev admin credentials: {out}')
    elif cmd == 'ensure-dev-user':
        from pathlib import Path
        out = Path(db.DEFAULT_DB).with_name('dev-user.json')
        email = 'user@dev.local'
        cred = json.loads(out.read_text()) if out.exists() else None
        if not (cred and conn.execute("SELECT 1 FROM accounts WHERE email=? AND kind='user'", (email,)).fetchone()):
            if conn.execute('SELECT 1 FROM accounts WHERE email=?', (email,)).fetchone():
                raise SystemExit(f'{email} exists but its password is not in {out}; reset the dev database')
            pw = secrets.token_urlsafe(12)
            with db.tx(conn):
                aid = create_account(conn, 'user', email, 'Dev Participant', pw)
            out.write_text(json.dumps({'email': email, 'password': pw, 'account_id': aid, 'portal': 'http://localhost:5173/signin'}, indent=1))
        print(f'dev user credentials: {out}')
    elif cmd == 'seed-fixtures':
        from .fixtures import seed
        print(seed(conn))
    elif cmd == 'export-openapi':
        import os
        os.environ['UNIVERSE_NO_APP'] = '1'
        from .app import create_app
        spec = create_app(':memory:', background=False).openapi()
        open(argv[1], 'w').write(json.dumps(spec, indent=1, ensure_ascii=False))
        print('wrote', argv[1])
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])

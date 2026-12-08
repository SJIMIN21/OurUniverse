"""Server management.

  python -m dev_server.manage init                      create tables
  python -m dev_server.manage create-admin EMAIL ROLE[,ROLE...]   prints a generated password once
  UNIVERSE_ALLOW_MOCK=1 python -m dev_server.manage seed-fixtures  labeled mock data (provenance='mock')
  python -m dev_server.manage export-openapi PATH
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

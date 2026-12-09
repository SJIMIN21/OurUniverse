"""SQLite access. One connection per request; writes run inside `with tx(conn):`."""
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = Path(__file__).with_name('schema.sql')
DEFAULT_DB = Path(os.environ.get('UNIVERSE_DB', 'dev_server/data/universe.sqlite3'))


def now(offset_seconds=0):
    t = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return t.isoformat(timespec='seconds').replace('+00:00', 'Z')


def new_id(prefix):
    return f'{prefix}_{secrets.token_hex(8)}'


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def connect(path=None):
    path = Path(path or DEFAULT_DB)
    if str(path) != ':memory:':
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    conn.execute('PRAGMA busy_timeout = 5000')
    conn.execute('PRAGMA journal_mode = WAL') if str(path) != ':memory:' else None
    return conn


def init(conn):
    conn.executescript(SCHEMA.read_text())


@contextmanager
def tx(conn):
    """One atomic transaction. Audit and ledger rows written inside commit or roll back with the change."""
    conn.execute('BEGIN IMMEDIATE')
    try:
        yield conn
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    else:
        conn.execute('COMMIT')


def row(r):
    return None if r is None else dict(r)


def rows(rs):
    return [dict(r) for r in rs]

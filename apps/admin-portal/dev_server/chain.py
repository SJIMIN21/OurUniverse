"""Hash chain shared by the audit trail and the credit ledger."""
import hashlib
from .db import canonical

GENESIS = '0' * 64


def link(prev_hash, content):
    return hashlib.sha256((prev_hash + canonical(content)).encode()).hexdigest()


def verify(records, fields):
    """Recompute the chain over records (oldest first). Returns (ok, first_bad_seq)."""
    prev = GENESIS
    for r in records:
        content = {f: r[f] for f in fields}
        if r['prev_hash'] != prev or link(prev, content) != r['entry_hash']:
            return False, r['seq']
        prev = r['entry_hash']
    return True, None

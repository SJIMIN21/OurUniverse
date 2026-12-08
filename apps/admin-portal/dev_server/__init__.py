"""Development server for the admin portal (dev only).

Codex owns the real Coordinator, Worker protocol and server API (see the role split in the project). This package exists so
the admin portal can be built and tested before that API is published. It implements the admin contract the portal needs
(apps/admin-portal/REQUIREMENTS.md) on SQLite, with real invariants (append-only hash-chained ledger and audit trail,
server-side RBAC) and labeled fixture data (provenance='mock'). It never imports or runs engine/ code; it only reads
engine outputs under results/. Retire it, or hand it over as a reference, once the Coordinator serves these endpoints.
"""

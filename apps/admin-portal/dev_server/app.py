"""FastAPI app. Run from the repository root:  uvicorn dev_server.app:app --port 8000  (run from apps/admin-portal)"""
import asyncio
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from . import db, mock_compute
from .db import now
from .errors import ApiError, handler
from .routes_admin import _counts, router as admin_router, sweep_expired_leases
from .routes_public import router as public_router, worker_router


async def _background(conn):
    """System loop: lease expiry every 15 s, live metrics every 60 s (actor 'system' in the audit trail)."""
    tick = 0
    while True:
        await asyncio.sleep(15)
        try:
            sweep_expired_leases(conn)
            if mock_compute.enabled():
                with db.tx(conn):
                    mock_compute.ensure_work(conn)
            tick += 1
            if tick % 4 == 0:
                c = _counts(conn, 'live')
                for name, value in (('active_workers', c['active_workers']), ('wu_completed', c['work_units']['completed']),
                                    ('effective_gflops', c['effective_gflops']),
                                    ('server_load', os.getloadavg()[0] if hasattr(os, 'getloadavg') else 0)):
                    conn.execute('INSERT OR REPLACE INTO metrics (name, ts, value, provenance) VALUES (?, ?, ?, ?)',
                                 (name, now(), value or 0, 'live'))
        except Exception as e:  # keep the loop alive; the failure shows in logs
            print('background task error:', e)


def create_app(db_path=None, background=True):
    db_path = str(db_path or db.DEFAULT_DB)
    conn = db.connect(db_path)  # used by the background loop and the request logger only
    db.init(conn)

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(_background(conn)) if background else None
        yield
        if task:
            task.cancel()

    app = FastAPI(title='UNIVERSE API', version='0.1.0', lifespan=lifespan,
                  description='Shared server for the admin and user portals. Admin routes check roles on the server.')
    app.state.conn = conn
    app.state.db_path = db_path
    app.add_exception_handler(ApiError, handler)
    origins = os.environ.get('UNIVERSE_CORS', 'http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174').split(',')
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=['*'], allow_headers=['*'])

    @app.middleware('http')
    async def log_requests(request: Request, call_next):
        t = time.perf_counter()
        resp = await call_next(request)
        if request.url.path.startswith('/v1/'):
            conn.execute('INSERT INTO api_log (ts, method, path, status, bytes_out, ms) VALUES (?, ?, ?, ?, ?, ?)',
                         (now(), request.method, request.url.path, resp.status_code,
                          int(resp.headers.get('content-length', 0) or 0), (time.perf_counter() - t) * 1000))
        return resp

    app.include_router(admin_router)
    app.include_router(public_router)
    app.include_router(worker_router)
    return app


app = create_app() if os.environ.get('UNIVERSE_NO_APP') != '1' else None

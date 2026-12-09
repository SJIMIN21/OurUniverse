"""DEV worker for the shared dev server. It runs the MOCK task only (no physics):
output_hash = sha256("mock-compute-v1|" + input_hash). Use it to exercise pairing, consent, start/stop, leases,
verification and credit end to end. Codex's real Worker replaces it.

  python -m dev_server.dev_worker --code ABC-DEF [--name "Lab PC"]   pair with a code from the user portal
  python -m dev_server.dev_worker                                     reconnect with the saved token
  options: --api http://localhost:8000  --state PATH  --seconds 1.5 (per task)  --wrong (submit a bad hash)
"""
import argparse
import hashlib
import json
import os
import platform
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_STATE = Path(__file__).with_name('data') / 'dev-worker.json'


def call(api, path, body=None, token=None):
    req = urllib.request.Request(api + path, data=json.dumps(body or {}).encode(), method='POST',
                                 headers={'content-type': 'application/json', **({'authorization': f'Bearer {token}'} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def memory_gb():
    try:
        return round(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30, 1)
    except (ValueError, OSError, AttributeError):
        return None


def mock_output(input_hash):
    return hashlib.sha256(f'mock-compute-v1|{input_hash}'.encode()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--api', default=os.environ.get('UNIVERSE_API', 'http://localhost:8000'))
    ap.add_argument('--code')
    ap.add_argument('--name', default=f'{platform.node() or "dev"} (dev worker)')
    ap.add_argument('--state', type=Path, default=DEFAULT_STATE)
    ap.add_argument('--seconds', type=float, default=1.5)
    ap.add_argument('--wrong', action='store_true', help='submit wrong hashes (verification must fail, no credit)')
    ap.add_argument('--max-tasks', type=int, default=0)
    a = ap.parse_args(argv)
    print('UNIVERSE dev worker: MOCK compute only, no physics is computed.', flush=True)
    if a.code:
        st, r = call(a.api, '/v1/worker/pair', {'code': a.code, 'name': a.name, 'worker_version': 'dev-worker-0.1',
                                                'hardware': {'os': platform.system().lower(), 'os_version': platform.release(),
                                                             'arch': platform.machine(), 'cpu_model': platform.processor() or None,
                                                             'cpu_cores': os.cpu_count(), 'memory_gb': memory_gb(), 'gpu': None}})
        if st != 201:
            sys.exit(f'pairing failed: {r}')
        a.state.parent.mkdir(parents=True, exist_ok=True)
        a.state.write_text(json.dumps({'api': a.api, 'worker_id': r['worker_id'], 'token': r['token']}))
        print(f'paired as {r["worker_id"]}; allow and start it in the user portal', flush=True)
    if not a.state.exists():
        sys.exit('not paired: run with --code from the user portal')
    s = json.loads(a.state.read_text())
    tok, done, applied = s['token'], 0, None
    while True:
        st, hb = call(a.api, '/v1/worker/heartbeat', {'activity': 'computing' if applied else 'idle', 'applied_settings_version': applied,
                                                      'usage': {'cpu_pct': 0, 'gpu_pct': None, 'memory_gb': 0.1}}, tok)
        if st == 401:
            sys.exit('server does not know this token (removed or database reset); pair again')
        applied = hb.get('settings_version')
        if not hb.get('may_compute'):
            call(a.api, '/v1/worker/heartbeat', {'activity': 'stopped' if hb.get('desired_state') == 'stopped' else 'idle',
                                                 'activity_reason': hb.get('reason'), 'applied_settings_version': applied}, tok)
            time.sleep(2)
            continue
        lease = hb.get('lease')
        if not lease:
            st, r = call(a.api, '/v1/worker/claim', {}, tok)
            lease = r.get('lease') if st == 200 else None
        if not lease:
            time.sleep(2)
            continue
        print(f'leased {lease["kind"]} {lease["work_id"]} step {lease["step"]} particles {lease["spec"]["particles"]}', flush=True)
        time.sleep(a.seconds)
        out = '0' * 64 if a.wrong else mock_output(lease['input_hash'])
        st, r = call(a.api, '/v1/worker/submit', {'assignment_id': lease['assignment_id'], 'output_hash': out, 'wall_seconds': a.seconds}, tok)
        print(f'  submit -> {st} {r.get("verdict") or r.get("code")} credited {r.get("credited")}', flush=True)
        done += 1
        if a.max_tasks and done >= a.max_tasks:
            return


if __name__ == '__main__':
    main()

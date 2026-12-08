"""What the Codex engine in engine/ supports today, and its validation results.

The server never imports engine/ physics. Capabilities describe engine/model.Config and run.py as of
ROADMAP phase 1B; validation numbers are read from results/ written by tests/validate.py and tests/energy.py.
Tolerances are copied from the assertions in tests/validate.py; where the engine sets none, `tolerance` is null.
"""
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # repository root
RESULTS = ROOT / 'results'

MODULES = ['dark_matter_gravity', 'gas_self_gravity', 'hydrodynamics', 'radiative_cooling', 'uv_background',
           'star_formation', 'supernova_feedback', 'metal_enrichment', 'stellar_winds', 'radiative_feedback',
           'agn_feedback', 'radiation_transfer', 'magnetic_fields']

# Draft dependency rules; the engine design (DESIGN.md: 가스와 은하 형성) owns the final list.
MODULE_REQUIRES = {
    'gas_self_gravity': ['hydrodynamics', 'dark_matter_gravity'],
    'radiative_cooling': ['hydrodynamics'],
    'uv_background': ['radiative_cooling'],
    'star_formation': ['hydrodynamics', 'radiative_cooling'],
    'supernova_feedback': ['star_formation'],
    'metal_enrichment': ['star_formation'],
    'stellar_winds': ['star_formation'],
    'radiative_feedback': ['star_formation'],
    'agn_feedback': ['hydrodynamics', 'star_formation'],
    'radiation_transfer': ['hydrodynamics'],
    'magnetic_fields': ['hydrodynamics'],
}

CAPABILITIES = {
    'engine': 'OurUniverse engine/', 'phase': '1B', 'units': {'length': 'Mpc/h', 'time': 'H0^-1',
                                                             'momentum': 'a^2 dx/dt'},
    'options': {
        'gravity_solver': {'pm': 'supported', 'direct': 'reference_only', 'treepm': 'planned', 'global_local': 'planned:roadmap-3'},
        'hydro_solver': {'none': 'supported', 'finite_volume': 'planned:roadmap-7'},
        'initial_conditions': {'zeldovich_camb': 'supported', 'zeldovich_table_file': 'supported', '2lpt': 'planned'},
        'time_integration': {'kdk_log_a': 'supported', 'respa': 'planned:roadmap-3'},
        # 'validated:<phase>' = proven on a Codex branch (results/phase-2a, phase-2b) but not wired to portal-created
        # simulations: no Coordinator API is connected, so it stays unselectable here.
        'domain_decomposition': {'single': 'supported', 'particle_chunks': 'validated:phase-2a', 'spatial_tiles': 'planned:roadmap-3'},
        'execution': {'single_pc': 'supported', 'local_processes': 'validated:phase-2a', 'remote_tls_workers': 'validated:phase-2b-loopback',
                      'public_network': 'planned:roadmap-5'},
        'force_field_reuse': {'off': 'supported', 'on': 'validated:phase-2b (not default)'},
    },
    'modules': {m: ('supported' if m == 'dark_matter_gravity' else 'planned') for m in MODULES},
    'module_requires': MODULE_REQUIRES,
    'params': {
        'box': {'type': 'number', 'min_exclusive': 0, 'unit': 'Mpc/h', 'default': 64.0},
        'mesh': {'type': 'integer', 'even': True, 'min': 2, 'max': 256, 'default': 64},
        'particles': {'type': 'integer', 'even': True, 'min': 2, 'max_ref': 'mesh', 'default': 32,
                      'note': 'particles per side; total = particles^3'},
        'omega_m': {'type': 'number', 'min_exclusive': 0, 'max': 1, 'default': 0.315},
        'omega_b': {'type': 'number', 'default': 0.049}, 'h': {'type': 'number', 'default': 0.674},
        'A_s': {'type': 'number', 'default': 2.1e-9}, 'n_s': {'type': 'number', 'default': 0.965},
        'z_initial': {'type': 'number', 'default': 49.0}, 'z_final': {'type': 'number', 'min': 0, 'default': 0.0},
        'steps': {'type': 'integer', 'min': 1, 'default': 100, 'note': 'log-spaced in a'},
        'seed': {'type': 'integer', 'default': 42},
        'sync_interval_steps': {'type': 'integer', 'min': 1, 'default': 1},
        'checkpoint_interval_steps': {'type': 'integer', 'min': 1, 'default': 5},
        'buffer': {'type': 'number', 'min': 0, 'default': 0, 'unit': 'Mpc/h', 'enabled': False},
    },
    'diagnostics': {
        'mass_conservation': ['*'], 'momentum_conservation': ['dark_matter_gravity'],
        'energy_balance': ['dark_matter_gravity'], 'layzer_irvine': ['dark_matter_gravity'],
        'numerical_convergence': ['*'], 'density_pressure_positivity': ['hydrodynamics'],
        'boundary_consistency': ['domain:spatial_tiles'],
    },
}


def validate_config(cfg):
    """Returns a list of {field, code, message}. The same check runs on create and on branch."""
    errs = []
    p = CAPABILITIES['params']

    def err(field, code, msg):
        errs.append({'field': field, 'code': code, 'message': msg})

    for k, spec in p.items():
        if k not in cfg:
            continue
        v = cfg[k]
        if spec['type'] == 'integer' and (not isinstance(v, int) or isinstance(v, bool)):
            err(k, 'type', 'must be an integer')
        elif spec['type'] == 'number' and (not isinstance(v, (int, float)) or isinstance(v, bool)):
            err(k, 'type', 'must be a number')
    if errs:
        return errs
    c = {k: cfg.get(k, s.get('default')) for k, s in p.items()}
    if c['box'] <= 0: err('box', 'range', 'box must be positive')
    for k in ('mesh', 'particles'):
        if c[k] % 2: err(k, 'even', f'{k} must be even (engine Config)')
    if not 2 <= c['particles'] <= c['mesh']: err('particles', 'range', 'need 2 <= particles <= mesh (engine Config)')
    if c['mesh'] > p['mesh']['max']: err('mesh', 'range', f'mesh above {p["mesh"]["max"]} is not supported on a single PC yet')
    if not 0 < c['omega_m'] <= 1: err('omega_m', 'range', 'need 0 < omega_m <= 1')
    if c['z_final'] < 0 or c['z_initial'] <= c['z_final']: err('z_initial', 'range', 'need z_initial > z_final >= 0')
    if c['steps'] < 1: err('steps', 'range', 'steps must be >= 1')
    if c['buffer']: err('buffer', 'unsupported', 'buffer regions need spatial tiles (ROADMAP 3); engine does not support them yet')
    for k, v in (cfg.get('options') or {}).items():
        state = CAPABILITIES['options'].get(k, {}).get(v)
        if state != 'supported':
            err(f'options.{k}', 'unsupported', f'{k}={v} is {state or "unknown"} in the current engine')
    mods = cfg.get('modules', ['dark_matter_gravity'])
    for m in mods:
        if m not in MODULES:
            err('modules', 'unknown', f'unknown module {m}')
            continue
        for need in MODULE_REQUIRES.get(m, []):
            if need not in mods:
                err('modules', 'dependency', f'{m} requires {need}')
        if CAPABILITIES['modules'][m] != 'supported':
            err('modules', 'unsupported', f'{m} is not implemented in the current engine')
    if 'dark_matter_gravity' not in mods:
        err('modules', 'dependency', 'dark_matter_gravity is required')
    return errs


def normalized(cfg):
    p = CAPABILITIES['params']
    out = {k: cfg.get(k, s.get('default')) for k, s in p.items()}
    out['modules'] = sorted(cfg.get('modules', ['dark_matter_gravity']))
    out['options'] = {'gravity_solver': 'pm', 'initial_conditions': 'zeldovich_camb', 'time_integration': 'kdk_log_a',
                      'domain_decomposition': 'single', **(cfg.get('options') or {})}
    return out


def _git_commit():
    try:
        return subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%H', '--', 'engine'],
                              capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


GATE_FILES = ('fix-1b/measurements.json', 'phase-1b/measurements.json')  # newest first; written by tests/phase1b.py


def gates():
    """Phase acceptance gates as the engine reports them ({"checks": {name: bool}, ...}); None when absent."""
    import json
    for rel in GATE_FILES:
        p = RESULTS / rel
        if p.exists():
            try:
                m = json.loads(p.read_text())
            except ValueError:
                continue
            checks = m.get('checks') or {}
            return {'source': f'results/{rel}', 'passed': sum(bool(v) for v in checks.values()), 'total': len(checks),
                    'checks': [{'test': k, 'passed': bool(v)} for k, v in checks.items()],
                    'measurements': {k: v for k, v in m.items() if k != 'checks'}}
    return None


def validation():
    """Parse results/validation.txt and results/energy.txt as written by the engine's own tests."""
    items = []
    vt = RESULTS / 'validation.txt'
    if vt.exists():
        for line in vt.read_text().splitlines():
            m = re.match(r'orbit ([\d.]+) order ([\d.eE+-]+)', line)
            if m:
                v = float(m[2])
                items.append(dict(test=f'Kepler orbit e={m[1]} convergence order', config='256/512/1024 steps per period',
                                  measured=v, tolerance='1.8 < order < 2.2', passed=1.8 < v < 2.2, source='tests/validate.py'))
                continue
            m = re.match(r'10 orbit peak relative energy ([\d.eE+-]+)', line)
            if m:
                v = float(m[1])
                items.append(dict(test='Circular orbit energy, 10 periods', config='1024 steps/period', measured=v,
                                  tolerance='< 1e-5', passed=v < 1e-5, source='tests/validate.py'))
                continue
            m = re.match(r'(\d+)/(\d+) fundamental growth ([\d.eE+-]+)', line)
            if m:
                v = float(m[3])
                items.append(dict(test='EdS linear growth of fundamental mode', config=f'{m[1]}^3 particles / {m[2]}^3 mesh, a 0.05->0.1',
                                  measured=v, expected=2.0, tolerance='|ratio/2 - 1| < 1%', passed=abs(v / 2 - 1) < .01,
                                  source='tests/validate.py'))
                continue
            if 'restart' in line:
                items.append(dict(test='Restart 40+60 bitwise and corrupted checkpoint rejection', config='4^3 / 8^3',
                                  measured=None, tolerance='bitwise equal', passed=line.strip().endswith('PASS'),
                                  source='tests/validate.py'))
    et = RESULTS / 'energy.txt'
    if et.exists():
        for line in et.read_text().splitlines():
            m = re.match(r'(\d+) (\d+) (\d+) normalized energy balance residual ([\d.eE+-]+)', line)
            if m:
                items.append(dict(test='Layzer-Irvine energy balance residual', config=f'{m[1]}^3 / {m[2]}^3, {m[3]} steps, a 0.02->0.04',
                                  measured=float(m[4]), tolerance=None, passed=None, source='tests/energy.py',
                                  note='engine sets no threshold yet; reported, not judged'))
    return items


def status():
    items = validation()
    g = gates()
    judged = [i for i in items if i['passed'] is not None]
    if g and g['total']:
        # The engine's own phase gates decide acceptance when it publishes them.
        sci = 'accepted' if g['passed'] == g['total'] else 'not_accepted'
    elif not judged:
        sci = 'unknown'
    elif all(i['passed'] for i in judged) and all(i['passed'] is not None for i in items):
        sci = 'accepted'
    else:
        sci = 'not_accepted'
    perf = RESULTS / 'performance.json'
    run = RESULTS / 'run'
    return {
        'phase': curated().get('phase', '1B'),
        'milestones': curated().get('milestones'),
        'current_build': {
            'engine_version': '1B', 'build_id': _git_commit(), 'validation': items, 'gates': g,
            'scientific_status': sci,
            'scientific_status_reason': None if sci == 'accepted' else (
                f'{g["passed"]}/{g["total"]} phase gates passed ({g["source"]})' if g else
                'no phase gate file found; every engine test must be judged and passed, and tests without a threshold keep it not_accepted'),
            'ic_spectrum': 'camb_linear_lcdm', 'performance': (perf.read_text() if perf.exists() else None),
        },
        'reference_run': {'path': 'results/run', 'present': run.exists()},
        'provenance': 'live',
    }


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


# The user portal's engine summary is transcribed by hand from results/ at a recorded commit (see its "source").
# Both portals read milestones from this one file until the engine publishes a machine-readable status
# (docs/portal/coordinator-requirements.md).
CURATED = ROOT / 'apps' / 'user-portal' / 'dev' / 'fixtures' / 'engine-status.json'


def curated():
    import json
    try:
        return json.loads(CURATED.read_text())
    except (OSError, ValueError):
        return {}


def public_status():
    out = curated() or {'phase': None, 'milestones': [], 'current_build': None}
    out['gates'] = gates()
    out['provenance'] = 'live'
    out['source_note'] = ('Engine checks transcribed from results/ at the commit named in current_build.source; '
                          'phase gates read live from results/ on this branch.')
    return out

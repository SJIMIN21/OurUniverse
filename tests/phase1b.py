"""Independent acceptance measurements; run with python -m tests.phase1b."""
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import json
import tempfile
import h5py
import dataclasses

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.integrate import quad

from engine import step
from engine.initial import initial_state
from engine.mesh import density, force
from engine.model import Config, State, grid_positions, growth
from engine.storage import load, save
from tests.energy import energies

OUT = Path("results/fix-1b")


def reference_growth(a, om):
    def expansion(x):
        return np.sqrt(om / x**3 + 1 - om)

    return expansion(a) * quad(lambda x: 1 / (x * expansion(x))**3, 0, a)[0]


def evolve(state, config, final, steps, cutoff=None):
    # Mesh force uses particles only to calculate its cutoff, never for CIC.
    force_config = config if cutoff is None else replace(config, particles=cutoff)
    history = [state]
    with patch.object(step, "force", lambda x, _: force(x, force_config)):
        for a in np.geomspace(state.a, final, steps + 1)[1:]:
            state = step.advance(state, a, config)
            history.append(state)
    return history


def modes(values):
    return np.array([values[1, 0, 0], values[0, 1, 0], values[0, 0, 1]])


def power(state, c):
    rho = density(state.x, c)
    return c.box**3 * abs(modes(np.fft.fftn(rho / rho.mean() - 1) / rho.size))**2


def displacement(c, omega, steps, cutoff):
    c = replace(c, omega_m=omega)
    q = grid_positions(c.particles, c.box)
    shape = np.zeros_like(q)
    shape[:, 0] = 1e-4 * c.box * np.sin(2*np.pi*q[:, 0]/c.box)
    a0, a1 = .05, .1
    D, dD = growth(a0, c)
    state = State((q + D*shape) % c.box,
                  a0**3 * np.sqrt(omega/a0**3 + 1-omega)*dD*shape, a0)
    final = evolve(state, c, a1, steps, cutoff)[-1]
    delta = (final.x - q + c.box/2) % c.box - c.box/2
    return float(np.sum(delta*shape) / np.sum(shape**2) / D)


def main():
    baseline = Config(1, 32, .315, 16)
    rows = {}
    cases = [
        ("baseline", baseline, 16, 20),
        ("particles", replace(baseline, particles=24), 16, 20),
        ("mesh", replace(baseline, mesh=48), 16, 20),
        ("time_half", baseline, 16, 40),
        ("time_quarter", baseline, 16, 80),
        ("cutoff", baseline, 24, 20),
    ]
    exact = reference_growth(.1, .315) / reference_growth(.05, .315)
    for name, c, cutoff, steps in cases:
        rows[name] = displacement(c, .315, steps, cutoff)
    order = np.log2(abs(rows["baseline"]-rows["time_half"]) /
                    abs(rows["time_half"]-rows["time_quarter"]))
    eds = displacement(baseline, 1, 40, 16)
    growth_error = max(abs(growth(a, baseline)[0] /
                           (reference_growth(a, .315)/reference_growth(1, .315))-1)
                       for a in (.02, .05, .1, .5, 1.))
    # Recover the initial linear density directly from lattice displacements.
    c = Config(64, 8, .315, 4)
    q = grid_positions(c.particles, c.box)
    D = reference_growth(.02, .315)/reference_growth(1, .315)
    k = 2*np.pi/c.box
    samples = []
    for seed in range(1024):
        state = initial_state(c, .02, seed, np.array([[.04, 100.], [.4, 100.]]))
        dx = (state.x-q+c.box/2)%c.box-c.box/2
        field = dx.reshape((4,4,4,3))
        coefficients = np.fft.fftn(field, axes=(0,1,2)) / 4**3
        samples.append(c.box**3*k*k*np.abs([coefficients[1,0,0,0], coefficients[0,1,0,1],
                                        coefficients[0,0,1,2]])**2 / (100*D**2))
    normalization = np.mean(samples, axis=0)
    table = np.loadtxt("results/run/linear-z0.txt")
    c = Config()
    initial = initial_state(c, .02, 42, table * np.array([1., .01]))
    history = evolve(initial, c, .04, 20)
    grid = np.array([s.a for s in history])
    theory = np.array([(reference_growth(a,.315)/reference_growth(.02,.315))**2 for a in grid])
    measured = np.array([power(s,c)/power(initial,c) for s in history])
    T,U = np.array([energies(s,c) for s in history]).T
    work = 2*T+U
    energy = abs(T[-1]+U[-1]-T[0]-U[0]+np.trapezoid(work,np.log(grid))) / np.trapezoid(abs(work),np.log(grid))
    q = grid_positions(16,1)
    x = (q+np.random.default_rng(3).normal(0,.01,q.shape))%1
    shift = np.max(abs(force(x+1,baseline)-force(x,baseline)))
    mass = abs(density(x,baseline).sum()/len(x)-1)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"checkpoint.h5"
        # Construct the original inconsistent v1 fixture independently of the writer.
        with h5py.File(path, "w") as f:
            f.attrs.update(schema=1, config=json.dumps(dataclasses.asdict(c)), step=1, a=initial.a)
            f["x"], f["p"], f["schedule"] = initial.x, initial.p, grid
        try:
            load(path)
        except (ValueError, OSError):
            rejected = True
        else:
            rejected = False
    checks = {
        "growth_ode": growth_error < 1e-6,
        "eds_growth": abs(eds/2-1) < .01,
        "lcdm_growth": abs(rows["time_half"]/exact-1) < .01,
        "initial_power": bool(np.all(abs(normalization-1)<.10)),
        "power_growth": bool(np.max(abs(measured/theory[:,None]-1)) < .02),
        "energy": bool(energy < .01),
        "periodicity_mass": bool(shift < 1e-12 and mass < 1e-12),
        "time_order": bool(1.8 < order < 2.2),
        "checkpoint_semantics": rejected,
    }
    data = dict(checks={name: bool(value) for name, value in checks.items()}, cases=rows, expected_growth=exact, eds=eds,
                growth_ode_error=growth_error, time_order=float(order),
                initial_power_ratio=normalization.tolist(),
                max_power_error=float(np.max(abs(measured/theory[:,None]-1))),
                energy_residual=float(energy), periodic_error=float(shift), mass_error=float(mass))
    (OUT/"measurements.json").write_text(json.dumps(data,indent=2)+"\n")
    fig, axes = plt.subplots(1,2,figsize=(12,4),layout="constrained")
    axes[0].barh(list(rows),[100*(v/exact-1) for v in rows.values()])
    axes[0].set(xlabel="ΛCDM displacement growth error (%)")
    axes[1].plot(grid,measured/theory[:,None]-1)
    axes[1].axhline(0,color="black",linewidth=.7)
    axes[1].set(xlabel="Scale factor",ylabel="Relative CIC power-growth error",
                title="Three fundamental modes")
    fig.savefig(OUT/"comparison.png",dpi=160)
    print(json.dumps(data,indent=2))
    return all(checks.values())


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

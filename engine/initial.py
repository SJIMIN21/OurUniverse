import numpy as np
import camb
from .mesh import wavevectors
from .model import Config, State, H, growth, grid_positions


def linear_table(c, h=.674, omega_b=.049, amplitude=2.1e-9, tilt=.965):
    pars = camb.CAMBparams()
    pars.set_cosmology(H0=100*h, ombh2=omega_b*h*h,
                       omch2=(c.omega_m-omega_b)*h*h, mnu=0, omk=0)
    pars.InitPower.set_params(As=amplitude, ns=tilt)
    limit = 2*np.pi*c.particles/c.box
    pars.set_matter_power(redshifts=[0.0], kmax=limit*h*1.2)
    pars.NonLinear = camb.model.NonLinear_none
    k, _, power = camb.get_results(pars).get_matter_power_spectrum(
        minkh=2*np.pi/c.box/2, maxkh=limit, npoints=512)
    return np.column_stack((k, power[0]))


def initial_state(c, a, seed, table):
    n = c.particles
    k2, axes = wavevectors(Config(c.box, n, c.omega_m, n))
    k = np.sqrt(k2)
    active = (k > 0) & (k < np.pi*n/c.box)
    if (table.ndim != 2 or table.shape[1] != 2 or not np.isfinite(table).all()
            or np.any(table <= 0) or np.any(np.diff(table[:,0]) <= 0)
            or table[0,0] > k[active].min() or table[-1,0] < k[active].max()):
        raise ValueError("expected positive ordered z=0 linear P(k) covering active modes")
    white = np.random.default_rng(seed).normal(size=k.shape)
    delta = np.zeros(k.shape, complex)
    power = np.exp(np.interp(np.log(k[active]), np.log(table[:,0]), np.log(table[:,1])))
    delta[active] = np.fft.fftn(white)[active]*np.sqrt(power/(c.box/n)**3)
    k2[0,0,0] = 1
    disp = np.stack([np.fft.ifftn(1j*axis*delta/k2).real for axis in axes], axis=-1).reshape(-1,3)
    D, derivative = growth(a,c)
    return State((grid_positions(n,c.box)+D*disp)%c.box, a**3*H(a,c)*derivative*disp, a)

"""Small periodic cosmological PM reference; units L=h^-1 Mpc, time=H0^-1."""
from dataclasses import dataclass
from itertools import product
import numpy as np
from scipy.integrate import solve_ivp
from numpy.polynomial.legendre import leggauss

OFFSETS = np.array(list(product(range(2), repeat=3)))
NODES, WEIGHTS = leggauss(12)

@dataclass(frozen=True)
class Config:
    box: float = 64.0
    mesh: int = 64
    omega_m: float = 0.315
    particles: int = 32

    def __post_init__(self):
        if self.mesh % 2 or self.particles % 2 or not 2 <= self.particles <= self.mesh or self.box <= 0 or not 0 < self.omega_m <= 1:
            raise ValueError("expected even mesh >= even particle side and positive box, matter fraction")

@dataclass(frozen=True)
class State:
    x: np.ndarray
    p: np.ndarray
    a: float

def H(a, c):
    return np.sqrt(c.omega_m / a**3 + 1.0 - c.omega_m)

def coefficient(a, b, power, c):
    u = (b+a)/2 + (b-a)/2*NODES
    return (b-a)/2*np.dot(WEIGHTS, 1/(u**power*H(u,c)))

def grid_positions(n, box):
    q = np.arange(n)*box/n
    return np.stack(np.meshgrid(q,q,q,indexing='ij'),axis=-1).reshape(-1,3)

def growth(a,c):
    # D'' + (3/a+H'/H)D' - 3 Om/(2 a^5 H^2) D=0; matter-era IC.
    def rhs(t,y):
        e2=H(t,c)**2
        dlnH=-1.5*c.omega_m/(t**4*e2)
        return (y[1],-(3/t+dlnH)*y[1]+1.5*c.omega_m*y[0]/(t**5*e2))
    sol=solve_ivp(rhs,(1e-4,1.),(1e-4,1.),rtol=1e-10,atol=1e-12,dense_output=True)
    return sol.sol(a)/sol.y[0,-1]


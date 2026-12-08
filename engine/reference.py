import numpy as np


def acceleration(x, mass, epsilon=0.0):
    """Isolated Newtonian force per unit mass in G=1 units."""
    x = np.asarray(x, dtype=np.float64)
    result = np.empty_like(x, dtype=float)
    for i, position in enumerate(x):
        separation = x - position
        r2 = np.sum(separation**2, axis=1) + epsilon**2
        r2[i] = np.inf
        result[i] = (separation * (mass / r2**1.5)[:, None]).sum(axis=0)
    return result


def step(x, v, mass, dt, epsilon=0.0):
    half = v + 0.5 * dt * acceleration(x, mass, epsilon)
    x = x + dt * half
    return x, half + 0.5 * dt * acceleration(x, mass, epsilon)

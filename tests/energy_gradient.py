"""Check whether the energy diagnostic differentiates to the executed PM force."""
import numpy as np
from engine.initial import initial_state
from engine.mesh import force
from engine.model import Config, State
from tests.energy import energies


def main():
    table = np.loadtxt("results/run/linear-z0.txt")
    for n, mesh in ((16, 32), (32, 64), (32, 96)):
        c = Config(particles=n, mesh=mesh)
        s = initial_state(c, .03, 42, table * [1., .01])
        direction = s.p / np.sqrt(np.mean(np.sum(s.p**2, axis=1)))
        executed = -np.mean(np.sum(force(s.x, c)*direction, axis=1))/s.a
        for epsilon in (1e-4, 1e-5):
            shifted = [energies(State((s.x + sign*epsilon*direction) % c.box, s.p, s.a),c)[1]
                       for sign in (-1, 1)]
            derivative = (shifted[1]-shifted[0])/(2*epsilon)
            print(n, mesh, epsilon, "relative signed work mismatch", derivative/executed-1)


if __name__ == "__main__":
    main()

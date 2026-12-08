"""Evolve an existing checkpoint's remaining schedule as an isolated research run."""
import argparse
import json
from pathlib import Path
import numpy as np
from .conservative import Candidate
from .model import State,coefficient
from .storage import load


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('checkpoint',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('--order',choices=[2,3,4],type=int,required=True)
    cli.add_argument('--force',choices=['spectral','variational'],required=True)
    args=cli.parse_args()
    state,c,start,grid=load(args.checkpoint)
    if start==len(grid)-1:
        cli.error('input schedule is complete')
    solver=Candidate(c,args.order,args.force=='variational')
    g,_=solver.evaluate(state.x)
    args.output.mkdir(parents=True,exist_ok=False)
    for end in grid[start+1:]:
        mid=(state.a+end)/2
        p=state.p+coefficient(state.a,mid,2,c)*g
        x=(state.x+coefficient(state.a,end,3,c)*p)%c.box
        x[x==c.box]=0
        g,_=solver.evaluate(x)
        state=State(x,p+coefficient(mid,end,2,c)*g,end,state.ids,state.mass,state.step+1)
    np.savez(args.output/'snapshot.npz',x=state.x,p=state.p,ids=state.ids,mass=state.mass,a=state.a,step=state.step)
    (args.output/'manifest.json').write_text(json.dumps(dict(source=str(args.checkpoint),order=args.order,
        force=args.force,smoothing_mpc_h=2.,band_limit_per_mpc_h=np.pi*c.particles/c.box,
        units='Mpc/h, H0^-1',box=c.box,mesh=c.mesh,omega_m=c.omega_m),indent=2)+'\n')


if __name__=='__main__':
    main()

"""Run independent slab updates between synchronized long kicks on one machine."""
import argparse
from pathlib import Path
from engine.global_local import Counts, Split, outer_step
from engine.storage import load
import json
import numpy as np


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--kernel', choices=('A','B','C','D'), default=None)
    parser.add_argument('--split-scale',type=float,required=True)
    parser.add_argument('--cutoff',type=float,required=True)
    parser.add_argument('--buffer',type=float,required=True)
    parser.add_argument('--inner-steps',type=int,required=True)
    parser.add_argument('--local-domains', type=int, help='use padded local D integrator with this many slabs')
    args=parser.parse_args()
    if not (args.split_scale>0 and args.cutoff>0 and args.buffer>=0 and args.inner_steps>0):
        parser.error('invalid length or step count')
    state,c,start,grid=load(args.input)
    if args.kernel is None:
        kernel=Split(c,args.split_scale,args.cutoff)
    else:
        from engine.locality import Kernel
        kernel=Kernel(c,args.kernel,args.split_scale,args.cutoff)
    regional=None
    if args.local_domains is not None:
        from engine.regional import Regional
        if args.kernel!='D' or args.local_domains<1:
            parser.error('--local-domains requires D and a positive domain count')
        regional=Regional(kernel,args.local_domains,args.buffer)
    counts=Counts()
    field=None
    args.output.mkdir(parents=True,exist_ok=False)
    # Experimental products carry their algorithm/config separately from ordinary PM checkpoints.
    (args.output/'algorithm.json').write_text(json.dumps(dict(engine='global-local-prototype-1',
        kernel=args.kernel or 'phase3a',split_scale=args.split_scale,cutoff=args.cutoff,buffer=args.buffer,
        local_domains=args.local_domains,inner_steps=args.inner_steps,source=str(args.input)),indent=2))
    for i in range(start,len(grid)-1,args.inner_steps):
        end=min(i+args.inner_steps,len(grid)-1)
        if regional is None:
            state,field=outer_step(state,grid[i:end+1],kernel,args.buffer,counts,field)
        else:
            state,field=regional.step(state,grid[i:end+1],field)
    np.savez(args.output/'snapshot.npz',ids=state.ids,mass=state.mass,x=state.x,p=state.p,
             a=state.a,step=state.step)
    print(counts if regional is None else dict(bytes=regional.bytes,ghosts=regional.ghosts,migrations=regional.migrations,long_solves=regional.solves))


if __name__=='__main__':
    main()

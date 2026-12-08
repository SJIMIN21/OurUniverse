"""Resume a serial or distributed checkpoint using two local workers."""
import argparse
import json
from time import perf_counter
from pathlib import Path
from engine.storage import load,save
from .local import Coordinator, peak_mib


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--reuse-fields',action='store_true')
    args=parser.parse_args()
    state,c,start,grid=load(args.input)
    if start+1 >= len(grid):
        parser.error('checkpoint schedule has no remaining steps')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    start_time = perf_counter()
    coordinator=Coordinator(c)
    if args.reuse_fields:
        from .reuse import EndpointFields
        coordinator.fields=EndpointFields(coordinator.fields)
    try:
        for i in range(start+1,len(grid)):
            state=coordinator.advance(state,grid[i])
            save(args.output,state,c,i,grid)
    finally:
        coordinator.close()
    print(json.dumps(dict(**coordinator.metrics, coordinator_peak_mib=peak_mib(),
                          wall_seconds=perf_counter()-start_time),indent=2))


if __name__=='__main__':
    main()

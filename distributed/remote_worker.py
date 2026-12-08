import argparse
from concurrent.futures import ThreadPoolExecutor, TimeoutError
import socket
from time import perf_counter
from . import wire
from .local import calculate
from engine.model import Config, State
from engine.storage import ENGINE


def execute(meta,arrays):
    start=perf_counter()
    stage=meta['stage']
    if meta.get('engine')!=ENGINE:
        raise ValueError('incompatible physics engine')
    if stage not in ('deposit-start','deposit-end','drift','finish'):
        raise ValueError('unknown stage')
    c=Config(**meta['config'])
    if c.mesh>96 or len(arrays) != (4 if stage.startswith('deposit') else 6):
        raise ValueError('unsupported workload')
    x,p,ids,mass,*fields=arrays
    part=State(x,p,meta['a'],ids,mass,meta['step'])
    if any(f.shape!=(3,c.mesh**3) for f in fields):
        raise ValueError('invalid mesh')
    result=calculate(stage,c,part,fields,meta['kick'],meta['drift'],meta['end'])
    if stage == "drift":
        # IEEE remainder can round a tiny negative wrapped coordinate to exactly L.
        result.x[result.x == c.box] = 0.0
    output=(result.x,result.p,result.ids,result.mass) if isinstance(result,State) else result
    return output,perf_counter()-start


def serve(sock):
    wire.send(sock,wire.encode(dict(type='register')))
    with ThreadPoolExecutor(1) as pool:
        while True:
            control,_=wire.decode(wire.receive(sock))
            if control['type']=='done':
                return
            packet=wire.receive(sock)
            if control['type']!='lease' or wire.digest(packet)!=control['id']:
                raise ValueError('invalid assignment')
            meta,arrays=wire.decode(packet)
            job=pool.submit(execute,meta,arrays)
            while True:
                try:
                    output,seconds=job.result(timeout=1)
                    break
                except TimeoutError:
                    wire.send(sock,wire.encode(dict(control,type='heartbeat')))
            wire.send(sock,wire.encode(dict(control,type='result',compute_seconds=seconds),output))


def main():
    ap=argparse.ArgumentParser()
    for name in ('host','cert','key','ca'):
        ap.add_argument('--'+name,required=True)
    ap.add_argument('--port',type=int,default=7443)
    args=ap.parse_args()
    ctx=wire.context(args.cert,args.key,args.ca,False)
    with socket.create_connection((args.host,args.port),timeout=30) as raw:
        with ctx.wrap_socket(raw,server_hostname=args.host) as sock:
            sock.settimeout(None)
            serve(sock)


if __name__=='__main__':
    main()

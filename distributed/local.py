"""Two trusted local child processes on private pipes. No network listener."""
import hashlib
import multiprocessing as mp
import pickle
import resource
import sys
from time import perf_counter

import numpy as np
from engine.mesh import density, interpolate, mesh_force_from_delta
from engine.model import State, coefficient, merge


def peak_mib():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == 'darwin' else 1024)


def calculate(stage, c, part, fields, kick, drift, end):
    offset = .5*c.box/c.mesh
    if stage.startswith('deposit'):
        return density(part.x,c), density(part.x-offset,c)
    g = .5*(interpolate(part.x,fields[0],c)+interpolate(part.x-offset,fields[1],c))
    p = part.p + kick*g
    if stage == 'drift':
        return State((part.x+drift*p)%c.box,p,part.a,part.ids,part.mass,part.step)
    if stage == 'finish':
        return State(part.x,p,end,part.ids,part.mass,part.step+1)
    raise ValueError('unknown task')


def worker(pipe):
    try:
        while True:
            envelope = pipe.recv_bytes()
            if not envelope:
                return
            task_id, payload = pickle.loads(envelope)
            if hashlib.sha256(payload).hexdigest() != task_id:
                raise ValueError('input digest mismatch')
            result = calculate(*pickle.loads(payload))
            pipe.send_bytes(pickle.dumps((task_id,result,peak_mib()),protocol=5))
    except EOFError:
        return
    finally:
        pipe.close()


class Coordinator:
    def __init__(self, config):
        self.config = config
        self.slots = [self.spawn(),self.spawn()]
        self.accepted = set()
        self.metrics = dict(bytes_sent=0, bytes_received=0, retries=0, duplicate_rejections=0,
                            reduce_fft_seconds=0., dispatch_seconds=0., worker_peak_mib=0.,
                            max_mass_error=0.)

    @staticmethod
    def spawn():
        ctx = mp.get_context('spawn')
        pipe, child = ctx.Pipe()
        process = ctx.Process(target=worker,args=(child,))
        process.start()
        child.close()
        return process, pipe

    def close(self):
        for process,pipe in self.slots:
            pipe.close()
            process.join(3)
            if process.is_alive():
                process.kill()
                process.join()

    def accept(self, expected, returned):
        if expected != returned:
            raise ValueError('unexpected result identity')
        if returned in self.accepted:
            self.metrics['duplicate_rejections'] += 1
            return False
        self.accepted.add(returned)
        return True

    def batch(self, stage, parts, fields=None, kick=0., drift=0., end=0.):
        start = perf_counter()
        pending = []
        results = []
        for i,part in enumerate(parts):
            payload = pickle.dumps((stage,self.config,part,fields,kick,drift,end),protocol=5)
            task_id = hashlib.sha256(payload).hexdigest()
            packet = pickle.dumps((task_id,payload),protocol=5)
            pending.append((task_id,packet))
            process,pipe = self.slots[i]
            try:
                pipe.send_bytes(packet)
                self.metrics['bytes_sent'] += len(packet)
            except (OSError, EOFError):
                pass  # receive below reassigns the same immutable packet
        for i,(task_id,packet) in enumerate(pending):
            process,pipe = self.slots[i]
            try:
                response = pipe.recv_bytes()
            except (EOFError, OSError):
                pipe.close()
                process.join()
                process,pipe = self.slots[i] = self.spawn()
                pipe.send_bytes(packet)
                self.metrics['bytes_sent'] += len(packet)
                self.metrics['retries'] += 1
                response = pipe.recv_bytes()
            self.metrics['bytes_received'] += len(response)
            returned,result,rss = pickle.loads(response)
            if not self.accept(task_id,returned):
                raise ValueError('replayed task')
            self.metrics['worker_peak_mib'] = max(self.metrics['worker_peak_mib'],rss)
            results.append(result)
        self.metrics['dispatch_seconds'] += perf_counter()-start
        return results

    def fields(self,parts,stage):
        partials = self.batch(stage,parts)
        start = perf_counter()
        grids = []
        for first,second in zip(*partials):
            rho = first+second
            error = abs(rho.sum()/self.config.particles**3-1)
            self.metrics['max_mass_error'] = max(self.metrics['max_mass_error'],float(error))
            if error > 1e-12:
                raise ValueError('global mass mismatch')
            grids.append(mesh_force_from_delta(rho/rho.mean()-1,self.config).reshape(3,-1))
        self.metrics['reduce_fft_seconds'] += perf_counter()-start
        return grids

    def advance(self,state,end):
        c = self.config
        mid = (state.a+end)/2
        halves = np.array_split(np.arange(len(state.ids)),2)
        parts = [state.subset(indices) for indices in halves]
        fields = self.fields(parts,'deposit-start')
        parts = self.batch('drift',parts,fields,coefficient(state.a,mid,2,c),
                           coefficient(state.a,end,3,c),end)
        fields = self.fields(parts,'deposit-end')
        parts = self.batch('finish',parts,fields,coefficient(mid,end,2,c),end=end)
        return merge(parts,state.ids)

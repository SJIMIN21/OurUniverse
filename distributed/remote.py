"""Single-run, two-peer coordinator; immutable tasks committed in SQLite."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
import logging
from pathlib import Path
import secrets
import socket
import sqlite3
from threading import Lock
from time import perf_counter, monotonic

import numpy as np
from . import wire
from .local import Coordinator
from engine.model import State
from engine.storage import ENGINE,load,save


class MeteredSocket:
    """Application bytes observed before connection failure (excludes TLS overhead)."""
    def __init__(self, sock):
        self.sock = sock
        self.sent = self.received = 0

    def sendall(self, data):
        view = memoryview(data)
        while view:
            count = self.sock.send(view)
            if not count:
                raise EOFError("socket closed during send")
            self.sent += count
            view = view[count:]

    def recv_into(self, view):
        count = self.sock.recv_into(view)
        self.received += count
        return count

    def settimeout(self, seconds):
        self.sock.settimeout(seconds)


class NetworkPM(Coordinator):
    def __init__(self,c,peers,db,timeout):
        self.config=c
        self.peers=peers
        self.db=sqlite3.connect(db)
        self.db.execute('CREATE TABLE IF NOT EXISTS accepted(id TEXT PRIMARY KEY, worker TEXT, lease TEXT, result BLOB)')
        self.timeout=timeout
        self.metrics=dict(bytes_sent=0,bytes_received=0,compute_worker_seconds=0.,transport_and_wait_worker_seconds=0.,
                          reduce_fft_seconds=0.,max_mass_error=0.,reassignments=0,heartbeats=0,cached=0)
        self.metrics.update(failed_lease_seconds=0.,failed_bytes_sent=0,failed_bytes_received=0)
        self.metric_lock=Lock()
        self.pool=ThreadPoolExecutor(2)

    def close(self):
        self.pool.shutdown()
        for _,sock in self.peers:
            try:
                wire.send(sock,wire.encode(dict(type='done')))
            except OSError:
                pass
            sock.close()
        self.db.close()

    def exchange(self,peer,task,packet):
        name,raw=peer
        sock=MeteredSocket(raw)
        started=perf_counter()
        try:
            return self.leased_exchange(name,sock,task,packet)
        except (EOFError,OSError,ValueError):
            with self.metric_lock:
                self.metrics['failed_lease_seconds']+=perf_counter()-started
                self.metrics['failed_bytes_sent']+=sock.sent
                self.metrics['failed_bytes_received']+=sock.received
            raise

    def leased_exchange(self,name,sock,task,packet):
        token=secrets.token_hex(16)
        started=perf_counter()
        deadline=monotonic()+4*self.timeout
        sock.settimeout(self.timeout)
        sent=wire.send(sock,wire.encode(dict(type='lease',id=task,lease=token)))
        sent+=wire.send(sock,packet)
        received=beats=0
        while True:
            reply=wire.receive(sock,min(deadline,monotonic()+self.timeout))
            received+=4+len(reply)
            meta,arrays=wire.decode(reply)
            if meta.get('id')!=task or meta.get('lease')!=token or monotonic()>deadline:
                raise ValueError('stale or unexpected result')
            if meta['type']=='heartbeat' and not arrays:
                beats+=1
                continue
            if meta['type']!='result':
                raise ValueError('invalid reply')
            elapsed=perf_counter()-started
            compute=float(meta['compute_seconds'])
            if not 0<=compute<=elapsed+.01:
                raise ValueError('invalid timing')
            return name,token,reply,sent,received,beats,compute,elapsed

    def unpack(self,stage,part,end,reply):
        _,arrays=wire.decode(reply)
        if stage.startswith('deposit'):
            if len(arrays)!=2 or any(a.dtype!=np.float64 or a.shape!=(self.config.mesh,)*3 or
                    not np.isfinite(a).all() or np.min(a)<0 or abs(a.sum()/len(part.ids)-1)>1e-12 for a in arrays):
                raise ValueError('invalid partial density')
            return arrays
        x,p,ids,mass=arrays
        if not np.array_equal(ids,part.ids) or np.any(x<0) or np.any(x>=self.config.box):
            raise ValueError('invalid returned particle range')
        final=stage=='finish'
        return State(x,p,end if final else part.a,ids,mass,part.step+int(final))

    def batch(self,stage,parts,fields=None,kick=0.,drift=0.,end=0.):
        pending=[]
        output=[None]*len(parts)
        for i,part in enumerate(parts):
            meta=dict(engine=ENGINE,stage=stage,config=asdict(self.config),a=part.a,step=part.step,kick=kick,drift=drift,end=end)
            packet=wire.encode(meta,[part.x,part.p,part.ids,part.mass,*(fields or [])])
            task=wire.digest(packet)
            row=self.db.execute('SELECT result FROM accepted WHERE id=?',(task,)).fetchone()
            if row:
                output[i]=self.unpack(stage,part,end,row[0])
                self.metrics['cached']+=1
                continue
            peer=self.peers[i%len(self.peers)]
            # Only one outstanding request per socket.
            future=self.pool.submit(self.exchange,peer,task,packet) if len(self.peers)>1 else None
            pending.append((i,task,packet,peer,future))
        retry=[]
        def commit(i,task,response):
            name,token,reply,sent,received,beats,compute,elapsed=response
            result=self.unpack(stage,parts[i],end,reply)
            with self.db:
                self.db.execute('INSERT INTO accepted VALUES(?,?,?,?)',(task,name,token,reply))
            output[i]=result
            for key,value in [('bytes_sent',sent),('bytes_received',received),('heartbeats',beats),
                              ('compute_worker_seconds',compute),('transport_and_wait_worker_seconds',elapsed-compute)]:
                self.metrics[key]+=value
        for i,task,packet,peer,future in pending:
            try:
                commit(i,task,future.result() if future else self.exchange(peer,task,packet))
            except (EOFError,OSError,ValueError) as exc:
                logging.warning("lease revoked for %s (%s): %s", peer[0], stage, exc)
                if peer in self.peers:
                    self.peers.remove(peer)
                peer[1].close()
                retry.append((i,task,packet))
        for i,task,packet in retry:
            if not self.peers:
                raise RuntimeError('all workers unavailable; restart from last checkpoint')
            self.metrics['reassignments']+=1
            commit(i,task,self.exchange(self.peers[0],task,packet))
        return output


def main():
    ap=argparse.ArgumentParser()
    for name in ('input','output','db','cert','key','ca'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--workers',nargs=2,required=True)
    ap.add_argument('--bind',default='127.0.0.1')
    ap.add_argument('--port',type=int,default=7443)
    ap.add_argument('--timeout',type=float,default=30)
    ap.add_argument('--reuse-fields',action='store_true')
    a=ap.parse_args()
    state,c,start,grid=load(a.input)
    if len(set(a.workers))!=2 or not 0<a.timeout or c.mesh>96:
        ap.error('require distinct certificate names, positive timeout and mesh <=96')
    ctx=wire.context(a.cert,a.key,a.ca,True)
    peers=[]
    with socket.create_server((a.bind,a.port)) as listener:
        while len(peers)<2:
            raw,_=listener.accept()
            raw.settimeout(a.timeout)
            try:
                sock=ctx.wrap_socket(raw,server_side=True)
                name=dict(item for rdn in sock.getpeercert()['subject'] for item in rdn)['commonName']
                meta,arrays=wire.decode(wire.receive(sock))
                if name not in set(a.workers)-{n for n,_ in peers} or meta!={'type':'register'} or arrays:
                    sock.close()
                    raise ValueError('registration rejected')
                peers.append((name,sock))
            except (OSError,EOFError,ValueError,KeyError):
                raw.close()
                continue
    a.output.parent.mkdir(parents=True,exist_ok=True)
    pm=NetworkPM(c,peers,a.db,a.timeout)
    if a.reuse_fields:
        from .reuse import EndpointFields
        pm.fields=EndpointFields(pm.fields)
    try:
        for i in range(start+1,len(grid)):
            state=pm.advance(state,grid[i])
            save(a.output,state,c,i,grid)
        print(json.dumps(pm.metrics))
    finally:
        pm.close()


if __name__=='__main__':
    main()

"""Loopback TLS workers, local link impairment, serial comparison and replay."""
import json
import multiprocessing as mp
from pathlib import Path
import socket
import subprocess
import tempfile
import time

import numpy as np
from distributed import wire
from distributed.remote import NetworkPM
from distributed.remote_worker import serve
from engine.model import Config,State,grid_positions
from engine.storage import load
from engine.step import advance
from tests.distributed_pm import shells


def certificates(folder):
    def openssl(*args):
        subprocess.run(['openssl',*args],cwd=folder,check=True,capture_output=True)
    openssl('req','-x509','-newkey','rsa:2048','-nodes','-keyout','ca.key','-out','ca.pem',
            '-days','1','-subj','/CN=local-test')
    for name in ('localhost','one','two'):
        openssl('req','-newkey','rsa:2048','-nodes','-keyout',name+'.key','-out',name+'.csr','-subj','/CN='+name)
        ext=folder/'extensions'
        ext.write_text('subjectAltName=DNS:'+name+'\nextendedKeyUsage='+('serverAuth' if name=='localhost' else 'clientAuth'))
        openssl('x509','-req','-in',name+'.csr','-CA','ca.pem','-CAkey','ca.key','-CAcreateserial',
                '-out',name+'.pem','-days','1','-extfile','extensions')


class Impaired:
    def __init__(self,sock,mode):
        self.sock,self.mode=sock,mode
        self.sends=0

    def recv_into(self,view):
        return self.sock.recv_into(view)

    def sendall(self,data):
        self.sends+=1
        if self.sends==3 and self.mode=='duplicate':
            self.sock.sendall(data)
        if self.sends==3:
            if self.mode=='disconnect':
                self.sock.close()
                raise EOFError()
            if self.mode=='stall':
                time.sleep(2)
        if self.mode=='limited':
            time.sleep(.015)
            for i in range(0,len(data),16384):
                chunk=data[i:i+16384]
                time.sleep(len(chunk)/(4*1024**2))
                self.sock.sendall(chunk)
        else:
            self.sock.sendall(data)


def child(folder,name,port,mode):
    if mode=='heartbeat':
        import distributed.remote_worker as module
        original=module.execute
        def delayed(meta,arrays):
            if meta['stage']=='deposit-start':
                time.sleep(1.2)
            return original(meta,arrays)
        module.execute=delayed
    ctx=wire.context(folder/(name+'.pem'),folder/(name+'.key'),folder/'ca.pem',False)
    with socket.create_connection(('localhost',port)) as raw, ctx.wrap_socket(raw,server_hostname='localhost') as sock:
        try:
            serve(Impaired(sock,mode))
        except (EOFError,OSError):
            if mode not in ('disconnect','stall','duplicate'):
                raise


def run(folder,mode):
    if mode=='normal':
        state,c,_,grid=load(Path('results/phase-2a/run/initial.h5'))
    else:
        c=Config(1,16,.315,8)
        q=grid_positions(8,1)
        rng=np.random.default_rng(42)
        state=State((q+rng.normal(0,.0001,q.shape))%1,rng.normal(0,.0001,q.shape),.02)
        grid=np.geomspace(.02,.021,3)
    ctx=wire.context(folder/'localhost.pem',folder/'localhost.key',folder/'ca.pem',True)
    peers=[]
    children=[]
    with socket.create_server(('127.0.0.1',0)) as server:
        for name in ('one','two'):
            proc=mp.get_context('spawn').Process(target=child,args=(folder,name,server.getsockname()[1],mode if name=='one' else 'normal'))
            proc.start()
            children.append(proc)
            sock=ctx.wrap_socket(server.accept()[0],server_side=True)
            assert dict(item for row in sock.getpeercert()['subject'] for item in row)['commonName']==name
            assert wire.decode(wire.receive(sock))[0]['type']=='register'
            peers.append((name,sock))
    db=folder/(mode+'.sqlite')
    pm=NetworkPM(c,peers,db,.5 if mode=='stall' else 30)
    ref=state
    errors=[]
    reuse=0.
    try:
        for a in grid[1:]:
            ref=advance(ref,a,c)
            state=pm.advance(state,a)
            dx=state.x-ref.x
            dx-=c.box*np.rint(dx/c.box)
            power=abs(shells(state,c)-shells(ref,c))
            denominator=shells(ref,c)
            ratios=np.divide(power,denominator,out=power.copy(),where=denominator!=0)
            err=[float(abs(dx).max()),float(abs(state.p-ref.p).max()),float(ratios.max())]
            assert np.all(np.array(err)<[1e-10,1e-10,1e-9]) and state.step==ref.step and state.a==ref.a
            assert np.array_equal(state.ids,ref.ids) and np.array_equal(state.mass,ref.mass)
            errors.append(err)
        metrics=dict(pm.metrics)
        if mode=='heartbeat':
            assert metrics['heartbeats']>=1
        assert metrics['reassignments']==int(mode in ('disconnect','stall','duplicate'))
    finally:
        pm.close()
        for proc in children:
            proc.join(10)
            assert proc.exitcode==0
    if mode=='normal':
        initial,_,_,_=load(Path('results/phase-2a/run/initial.h5'))
        replay=NetworkPM(c,[],db,30)
        try:
            out=replay.advance(initial,grid[1])
            assert replay.metrics['cached']==8
        finally:
            replay.close()
        # Last kick only changes p. Reuse both endpoint fields for the next start.
        from distributed.local import Coordinator
        local=Coordinator(c)
        try:
            original=local.fields
            saved=[]
            def reuse_fields(parts,stage):
                if stage=='deposit-start' and saved:
                    return saved.pop()
                fields=original(parts,stage)
                if stage=='deposit-end':
                    saved.append(fields)
                return fields
            local.fields=reuse_fields
            cached=initial
            for a in grid[1:]:
                cached=local.advance(cached,a)
            reuse=float(np.max(abs(cached.p-state.p)))
            assert reuse==0 and np.array_equal(cached.x,state.x)
        finally:
            local.close()
    return dict(metrics=metrics,step_errors=errors,reuse_max_p=reuse if mode=='normal' else None)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        certificates(folder)
        report={mode:run(folder,mode) for mode in ('normal','limited','disconnect','stall','duplicate','heartbeat')}
    Path('results/phase-2b/loopback.json').write_text(json.dumps(report,indent=2)+'\n')

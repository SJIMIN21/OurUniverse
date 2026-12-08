"""Run the two real command-line entry points using disposable test identities."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import sqlite3
import ssl
import numpy as np
from distributed import wire
from engine.model import Config,State,grid_positions
from engine.storage import load,save
from engine.step import advance
from tests.remote_pm import certificates


def main():
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        certificates(folder)
        c=Config(1,16,1,8)
        q=grid_positions(8,1)
        state=State(q,np.sin(q)*.001,.02)
        grid=np.geomspace(.02,.021,3)
        save(folder/'initial.h5',state,c,0,grid)
        with socket.create_server(('127.0.0.1',0)) as probe:
            port=probe.getsockname()[1]
        common=['--ca',str(folder/'ca.pem'),'--port',str(port)]
        def identity(name):
            return ['--cert',str(folder/(name+'.pem')),'--key',str(folder/(name+'.key'))]
        processes=[]
        try:
            coord=subprocess.Popen([sys.executable,'-m','distributed.remote','--input',str(folder/'initial.h5'),
                '--output',str(folder/'state.h5'),'--db',str(folder/'state.sqlite'),'--workers','one','two',
                *common,*identity('localhost')],stdout=subprocess.PIPE,text=True)
            processes.append(coord)
            for _ in range(100):
                try:
                    with socket.create_connection(('localhost',port),timeout=.2):
                        break
                except OSError:
                    time.sleep(.05)
            # TLS 1.3 can deliver the client-certificate alert on first read.
            anonymous=ssl.create_default_context(cafile=folder/'ca.pem')
            try:
                with socket.create_connection(('localhost',port)) as raw:
                    with anonymous.wrap_socket(raw,server_hostname='localhost') as denied:
                        wire.send(denied,wire.encode(dict(type='register')))
                        assert denied.recv(1)==b''
            except (ssl.SSLError, ConnectionResetError, BrokenPipeError):
                pass
            for name in ('one','two'):
                processes.append(subprocess.Popen([sys.executable,'-m','distributed.remote_worker',
                    '--host','localhost',*common,*identity(name)]))
            stats=json.loads(coord.communicate(timeout=60)[0])
            assert all(p.wait(timeout=5)==0 for p in processes)
            for a in grid[1:]:
                state=advance(state,a,c)
            result=load(folder/'state.h5')[0]
            assert np.max(abs(result.x-state.x))<1e-10 and np.max(abs(result.p-state.p))<1e-10
            with sqlite3.connect(folder/'state.sqlite') as db:
                assert db.execute('select count(*) from accepted').fetchone()[0]==16
            print(json.dumps(stats))
        finally:
            for proc in processes:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()


if __name__=='__main__':
    main()

"""Run against the supplied preview with its directory on PYTHONPATH."""
import numpy as np
from pm import Config, grid_positions, force, State, advance
for n,m,offset,steps in [(16,32,0,40),(16,32,0,80),(16,32,.5,40),(16,16,.5,40),(32,64,0,40)]:
    c=Config(1,m,1)
    q=grid_positions(n,1)+offset/m
    s=np.zeros_like(q)
    s[:,0]=1e-4*np.sin(2*np.pi*q[:,0])
    a=.05
    st=State((q+a*s)%1,a**1.5*s,a)
    norm=np.sum(s*s)
    response=np.sum(force(st.x,c)*s)/(1.5*a*norm)
    for end in np.linspace(a,2*a,steps+1)[1:]:
        st=advance(st,end,c)
    dx=(st.x-q+.5)%1-.5
    print(n,m,offset,steps,response,np.sum(dx*s)/(a*norm),flush=True)

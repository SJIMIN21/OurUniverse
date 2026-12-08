from .model import State, coefficient
from .mesh import force

def advance(s, a_next, c):
    mid=(s.a+a_next)/2
    ph=s.p+coefficient(s.a,mid,2,c)*force(s.x,c)
    x=(s.x+coefficient(s.a,a_next,3,c)*ph)%c.box
    p=ph+coefficient(mid,a_next,2,c)*force(x,c)
    return State(x,p,a_next,s.ids,s.mass,s.step+1)


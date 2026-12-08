"""UNIVERSE/1 framed little-endian arrays over authenticated TLS."""
import hashlib
import json
import math
from time import monotonic
import ssl
import struct
import numpy as np

LIMIT = 96 << 20


def encode(meta, arrays=()):
    specs, chunks = [], []
    for arr in arrays:
        dtype = arr.dtype.newbyteorder('<')
        if dtype.str not in ('<f8','<u8'):
            raise ValueError('unsupported dtype')
        specs.append([dtype.str,arr.shape])
        chunks.append(np.ascontiguousarray(arr,dtype=dtype).tobytes())
    header = json.dumps([1,meta,specs],allow_nan=False,separators=(',',':'),sort_keys=True).encode()
    packet = struct.pack('!I',len(header))+header+b''.join(chunks)
    if len(packet)>LIMIT:
        raise ValueError('frame too large')
    return packet


def decode(packet):
    if len(packet)<4:
        raise ValueError('short frame')
    size, = struct.unpack_from('!I',packet)
    if size>16384 or size+4>len(packet):
        raise ValueError('invalid header')
    version,meta,specs=json.loads(packet[4:4+size])
    if version!=1 or not isinstance(meta,dict) or len(specs)>8:
        raise ValueError('invalid envelope')
    offset=4+size
    arrays=[]
    for dtype,shape in specs:
        if dtype not in ('<f8','<u8') or not 1<=len(shape)<=4 or any(type(d)!=int or d<1 for d in shape):
            raise ValueError('invalid array descriptor')
        n=math.prod(shape)
        if offset+8*n>len(packet):
            raise ValueError('short array')
        arrays.append(np.frombuffer(packet,dtype=dtype,count=n,offset=offset).reshape(shape))
        offset+=8*n
    if offset!=len(packet):
        raise ValueError('unexpected trailing bytes')
    return meta,arrays


def send(sock,packet):
    sock.sendall(struct.pack('!I',len(packet))+packet)
    return len(packet)+4


def exact(sock,n,deadline=None):
    data=bytearray(n)
    view=memoryview(data)
    while view:
        if deadline is not None:
            remaining=deadline-monotonic()
            if remaining<=0:
                raise TimeoutError("lease expired")
            sock.settimeout(remaining)
        count=sock.recv_into(view)
        if not count:
            raise EOFError('peer closed')
        view=view[count:]
    return data


def receive(sock,deadline=None):
    size,=struct.unpack('!I',exact(sock,4,deadline))
    if not 4<=size<=LIMIT:
        raise ValueError('invalid frame size')
    return exact(sock,size,deadline)


def digest(packet):
    return hashlib.sha256(packet).hexdigest()


def context(cert,key,ca,server):
    ctx=ssl.create_default_context(ssl.Purpose.CLIENT_AUTH if server else ssl.Purpose.SERVER_AUTH,cafile=ca)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.verify_mode=ssl.CERT_REQUIRED
    ctx.load_cert_chain(cert,key)
    return ctx

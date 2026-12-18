"""Fixed and native content-defined chunking. Build the C helper explicitly."""
import ctypes as C
from pathlib import Path
import subprocess

TARGET=64*1024
MIN=16*1024
MAX=256*1024
LIB=Path(__file__).with_name('_gear.so')

def build():
    subprocess.run(['cc','-O3','-Wall','-Wextra','-shared','-fPIC',str(LIB.with_name('gear.c')),'-o',str(LIB)],check=True)

_native=None

def chunk(data, method='cdc'):
    global _native
    if method=='fixed':
        return [data[i:i+TARGET] for i in range(0,len(data),TARGET)]
    if method!='cdc': raise ValueError('invalid chunker')
    if not data:return []
    if _native is None:
        _native=C.CDLL(str(LIB));_native.gear_split.argtypes=[C.c_char_p,C.c_size_t,C.c_size_t,C.c_size_t,C.c_size_t,C.POINTER(C.c_size_t),C.c_size_t];_native.gear_split.restype=C.c_size_t
    out=(C.c_size_t*(len(data)//MIN+2))()
    n=_native.gear_split(data,len(data),MIN,TARGET,MAX,out,len(out))
    if not n or out[n-1]!=len(data):raise ValueError('native chunker failed')
    starts=[0,*out[:n-1]]
    return [data[l:r] for l,r in zip(starts,out[:n])]

if __name__=='__main__':build()

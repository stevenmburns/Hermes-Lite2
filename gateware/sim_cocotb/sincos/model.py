# Bit-exact model of rtl/nco/sincos.v for CALCTYPE 0 (fine ROM) and 1 (fine multiply).
import numpy as np, sys
import os
R=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'rtl', 'nco') + os.sep
C=np.array([int(l.split()[0],2) for l in open(R+'sincos_coarse.txt') if l.strip()],dtype=np.int64)
F=np.array([int(l.split()[0],2) for l in open(R+'sin_fine.txt') if l.strip()],dtype=np.int64)
def sincos(a,ct):
    a=np.asarray(a,dtype=np.int64)
    q=(a>>18)&3; co=(a>>10)&255; fi=a&1023
    ca=np.where(q&1,255-co,co)
    ss=(q>>1)&1; cs=((q>>1)^q)&1
    f9=(fi>>9)&1; fa=np.where(f9,fi&511,(~fi)&511); fs=1-f9
    w=C[ca]; sm=(w>>18)&0x3ffff; cm=w&0x3ffff
    if ct==0:
        fs_=F[fa]; scsf=((sm*fs_)>>17)&1023; ccsf=((cm*fs_)>>17)&1023
    else:
        fs_=0x193*(((fa>>1)<<1)|1); scsf=((sm*fs_)>>26)&1023; ccsf=((cm*fs_)>>26)&1023
    k=(cs<<2)|(ss<<1)|fs; cop=np.array([1,0,0,1,0,1,1,0])[k]
    k2=(ss<<2)|(cs<<1)|fs; sop=np.array([0,1,1,0,1,0,0,1])[k2]
    s=np.where(sop,sm-ccsf,sm+ccsf)&0x3ffff; c=np.where(cop,cm-scsf,cm+scsf)&0x3ffff
    return np.where(ss,-s,s), np.where(cs,-c,c)

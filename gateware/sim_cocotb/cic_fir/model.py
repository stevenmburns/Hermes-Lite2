"""Bit-exact model of cic_fir_shared: second CIC (N=4, R=5/10/20, pruned) and the /5 FIR.
At R=5 it gives exactly the old 28-bit R=5 design's output.

x is the cic_s1 output sequence of one stream (one value per 4.8 MHz frame), or
an array of streams (streams x frames). The RTL starts at R=5 and takes the
requested rate only when a decimation cycle ends, so the model replays that:
`req` gives the requested rsel (0 R=5, 1 R=10, 2 R=20) at each frame's strobe,
and `c0` is the frame counter before frame 0. `fir_phase` is the CIC-output
index (mod 5) of the first FIR output. The bench finds c0 and fir_phase.
"""
import os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RSEL_R = {0: 5, 1: 10, 2: 20}
RSEL_SHIFT = {0: 8, 1: 4, 2: 0}
RATE_RSEL = {0: 2, 1: 1, 2: 0, 3: 0}          # rx_rate -> rsel
M36, M31, M28 = (1 << 36) - 1, (1 << 31) - 1, (1 << 28) - 1


def load_coefs():
    with open(os.path.join(HERE, 'coefs.txt')) as fp:
        shift = int(fp.readline().split()[2])
        h = np.array([int(l) for l in fp if l.strip()], dtype=np.int64)
    return h, shift


def wrap(v, bits):
    v = np.asarray(v, dtype=np.int64) & ((1 << bits) - 1)
    return np.where(v >= 1 << (bits - 1), v - (1 << bits), v)


def schedule(n, rsel_req, c0, rsel0=0):
    """Per frame: (rsel in force, True if this frame ends a decimation cycle).
    rsel_req is an int or a length-n array of requested rsel per frame."""
    req = np.broadcast_to(np.asarray(rsel_req), (n,))
    cnt, rsel = c0, rsel0
    rs = np.empty(n, dtype=np.int64)
    dec = np.empty(n, dtype=bool)
    for t in range(n):
        if cnt == RSEL_R[rsel] - 1:
            cnt, rsel = 0, int(req[t])
        else:
            cnt += 1
        rs[t] = rsel
        dec[t] = cnt == RSEL_R[rsel] - 1
    return rs, dec


def cic2(x, c0, rsel_req=0, rsel0=0):
    """18-bit second-CIC outputs, one per decimation, for one stream or many."""
    one = np.ndim(x) == 1
    x = np.atleast_2d(np.asarray(x, dtype=np.int64))
    n = x.shape[1]
    rs, dec = schedule(n, rsel_req, c0, rsel0)
    z = np.zeros(x.shape[0], dtype=np.int64)
    i1, i2, i3, i4 = z.copy(), z.copy(), z.copy(), z.copy()
    c = []
    for t in range(n):
        xs = (x[:, t] << RSEL_SHIFT[int(rs[t])]) & M36
        # every integrator adds the old value of the one before it, less the
        # low bits it does not keep (frame bits [35:0], [35:5], [35:8], [35:8])
        i1, i2, i3, i4 = ((i1 + xs) & M36, (i2 + (i1 >> 5)) & M31,
                          (i3 + (i2 >> 3)) & M28, (i4 + i3) & M28)
        if dec[t]:
            c.append(i4.copy())
    v = np.array(c, dtype=np.int64).T            # streams x outputs
    for _ in range(4):
        v = (v - np.concatenate((np.zeros((v.shape[0], 1), dtype=np.int64), v[:, :-1]), axis=1)) & M28
    d = wrap(v, 28)
    out = (d + 512) >> 10
    return out[0] if one else out


# cic_s1's 2-bit floor leaves a -3/8 LSB mean, 17.88 LSB at the output; the
# FIR's rounding constant adds it back (cic_fir_shared.v DCFIX).
DCFIX9 = 9155


def dcfix(shift):
    return DCFIX9 << (shift - 9)


def fir(z, fir_phase, h=None, shift=None):
    if h is None:
        h, shift = load_coefs()
    z = np.asarray(z, dtype=np.int64)
    full = np.convolve(z, h)[:len(z)]           # full[p] = sum_k h[k] z[p-k]
    acc = full[fir_phase::5]
    y = (acc + (1 << (shift - 1)) + dcfix(shift)) >> shift
    return np.clip(y, -(1 << 23), (1 << 23) - 1)


def chain(x, c0, fir_phase, rsel_req=0):
    return fir(cic2(x, c0, rsel_req), fir_phase)

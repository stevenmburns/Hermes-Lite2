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


def fir(z, fir_phase, h=None, shift=None):
    if h is None:
        h, shift = load_coefs()
    z = np.asarray(z, dtype=np.int64)
    full = np.convolve(z, h)[:len(z)]           # full[p] = sum_k h[k] z[p-k]
    acc = full[fir_phase::5]
    y = (acc + (1 << (shift - 1))) >> shift
    return np.clip(y, -(1 << 23), (1 << 23) - 1)


def chain(x, c0, fir_phase, rsel_req=0):
    return fir(cic2(x, c0, rsel_req), fir_phase)


# ---------------------------------------------------------------- 384 ksps
# rx_rate 3 keeps the second CIC at R=5 and switches the FIR to x2/5 (design384.py).
# The FIR mode is taken from rx_rate when the 5th CIC output of a group is
# written (d == 4 below), where both modes start a run. In 384 mode each unit
# serves its first two streams: streams 0..2*UNITS-1 (UNITS = ceil(NS/3)), and
# the others read zero.
UNITS_S = 3


def load_coefs384():
    with open(os.path.join(HERE, 'coefs384.txt')) as fp:
        shift = int(fp.readline().split()[2])
        h = np.array([int(l) for l in fp if l.strip()], dtype=np.int64)
    return h, shift


def cic2_dec_frames(n, rsel_req, c0, rsel0=0):
    """Frame index of each second-CIC output (the frame that ends its decimation cycle)."""
    _, dec = schedule(n, rsel_req, c0, rsel0)
    return np.nonzero(dec)[0]


def fir_runs(n_cic, d0, fm_req):
    """RTL run schedule. d0: CIC outputs mod 5 before output 0. fm_req: per CIC
    output, True if rx_rate is 3 when it is written. Returns (i, fm, parity) per run:
    i the newest CIC output it reads."""
    req = np.broadcast_to(np.asarray(fm_req, dtype=bool), (n_cic,))
    runs, d, fm = [], d0, False
    for i in range(n_cic):
        if d == 4:
            fm = bool(req[i])
            runs.append((i, fm, 0))
        elif fm and d == 1:
            runs.append((i, fm, 1))
        d = 0 if d == 4 else d + 1
    return runs


def sat24(acc, shift):
    y = (acc + (1 << (shift - 1))) >> shift
    return np.clip(y, -(1 << 23), (1 << 23) - 1)


def fir_mixed(z, d0, fm_req, ns=None):
    """FIR outputs for streams z (streams x CIC outputs) under the run schedule.
    Returns (outputs streams x runs, runs)."""
    z = np.atleast_2d(np.asarray(z, dtype=np.int64))
    ns = z.shape[0] if ns is None else ns
    units = (ns + UNITS_S - 1) // UNITS_S
    h1, s1 = load_coefs()
    h4, s4 = load_coefs384()
    runs = fir_runs(z.shape[1], d0, fm_req)
    out = np.zeros((z.shape[0], len(runs)), dtype=np.int64)
    zp = np.concatenate((np.zeros((z.shape[0], 256), dtype=np.int64), z), axis=1)
    for r, (i, fm, par) in enumerate(runs):
        if fm:
            h, sh = h4[par::2], s4
        else:
            h, sh = h1, s1
        win = zp[:, i + 256 - np.arange(len(h))]        # z[i - m]
        acc = win @ h
        y = sat24(acc, sh)
        if fm:
            y[2 * units:] = 0
        out[:, r] = y
    return out, runs


# The FIR takes its mode when a CIC output is written, after the lane's comb run:
# for 12 streams a lane that ends 4 frames after the frame that closed the cycle.
FM_LAG = 4


def chain_all(X, c0, d0, rates, ns=None, fm_lag=FM_LAG):
    """Whole block for streams X (streams x frames). rates: rx_rate per frame
    (or one value), as the RTL's CIC samples it; the FIR mode is read fm_lag
    frames after each decimation frame. Returns (outputs streams x runs, runs)."""
    X = np.atleast_2d(np.asarray(X, dtype=np.int64))
    n = X.shape[1]
    rates = np.broadcast_to(np.asarray(rates), (n,))
    req = np.array([RATE_RSEL[int(r)] for r in rates])
    z = cic2(X, c0, req)
    frames = cic2_dec_frames(n, req, c0)
    return fir_mixed(z, d0, rates[np.minimum(frames + fm_lag, n - 1)] == 3, ns)

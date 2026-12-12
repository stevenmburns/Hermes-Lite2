"""Bit-exact model of cic_fir_shared: second CIC (N=4, R=5/10/20, pruned) and the /5 FIR.
At R=5 it gives exactly the old 28-bit R=5 design's output. With CIC_N=6 in the
environment it models the CIC_N6 build (6th-order second CIC, its own FIR).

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
RATE_RSEL = {0: 2, 1: 1, 2: 0, 3: 0}          # rx_rate -> rsel
N2 = int(os.environ.get('CIC_N', '4'))
# HB=1: the CIC_FIR_HB build (idea C, designC.py): x2/5 at every rate, the narrow
# set below 384k followed by hb_iir_shared (../hb_iir/model_hb.py), which
# passes 384k through.
HB = os.environ.get('HB', '0') == '1'
assert not HB or N2 == 6, 'HB=1 needs CIC_N=6' 
SUFFIX = '' if N2 == 4 else '_n6'
# Per order: input shift per rsel (R^N * 2^shift is the same at every rate), the
# integrators' kept widths (each keeps the frame's top bits) and the low bits each
# integrator drops from the one before it, the comb width, and the output
# rounding shift. See cic_r5_lane / cic_r5_lane6.
CIC = {
    4: dict(shift={0: 8, 1: 4, 2: 0}, iw=[36, 31, 28, 28], drop=[5, 3, 0], cw=28, osh=10),
    6: dict(shift={0: 12, 1: 6, 2: 0}, iw=[44, 38, 34, 31, 28, 25], drop=[6, 4, 3, 3, 3], cw=25, osh=7),
}[N2]
RSEL_SHIFT = CIC['shift']


# cic_s1's truncation leaves its output 3/8 LSB low on average, 17.88 LSB at the
# 24-bit output; the FIR's rounding constant adds back DCFIX9 / 2^9 output LSB
# (cic_fir_shared.v DCFIX).
DCFIX9 = 9155


def dcfix(shift):
    """DCFIX in units of 2^-shift output LSB."""
    return DCFIX9 << (shift - 9)


def load_coefs():
    with open(os.path.join(HERE, f'coefs{SUFFIX}.txt')) as fp:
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
    iw, drop, cw = CIC['iw'], CIC['drop'], CIC['cw']
    m = [(1 << w) - 1 for w in iw]
    i = [np.zeros(x.shape[0], dtype=np.int64) for _ in iw]
    c = []
    for t in range(n):
        xs = (x[:, t] << RSEL_SHIFT[int(rs[t])]) & m[0]
        # every integrator adds the old value of the one before it, less the
        # low bits it does not keep (N=4: frame bits [35:0], [35:5], [35:8], [35:8])
        i = [(i[0] + xs) & m[0]] + [(i[k] + (i[k - 1] >> drop[k - 1])) & m[k] for k in range(1, len(iw))]
        if dec[t]:
            c.append(i[-1].copy())
    v = np.array(c, dtype=np.int64).T            # streams x outputs
    mc = (1 << cw) - 1
    for _ in range(N2):
        v = (v - np.concatenate((np.zeros((v.shape[0], 1), dtype=np.int64), v[:, :-1]), axis=1)) & mc
    d = wrap(v, cw)
    out = (d + (1 << (CIC['osh'] - 1))) >> CIC['osh']
    return out[0] if one else out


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


# ---------------------------------------------------------------- 384 ksps
# rx_rate 3 keeps the second CIC at R=5 and switches the FIR to x2/5 (design384.py).
# The FIR mode is taken from rx_rate when the 5th CIC output of a group is
# written (d == 4 below), where both modes start a run. Every stream runs in
# both modes.
UNITS_S = 3 if N2 == 4 else 2             # streams per FIR unit (cic_fir_shared S)


def load_coefs384():
    with open(os.path.join(HERE, f'coefs384{SUFFIX}.txt')) as fp:
        shift = int(fp.readline().split()[2])
        h = np.array([int(l) for l in fp if l.strip()], dtype=np.int64)
    return h, shift


def cic2_dec_frames(n, rsel_req, c0, rsel0=0):
    """Frame index of each second-CIC output (the frame that ends its decimation cycle)."""
    _, dec = schedule(n, rsel_req, c0, rsel0)
    return np.nonzero(dec)[0]


def fir_runs(n_cic, d0, fm_req):
    """RTL run schedule. d0: CIC outputs mod 5 before output 0. fm_req: per CIC
    output, True if rx_rate is 3 when it is written. Returns (i, fm, parity, nb) per
    run: i the newest CIC output it reads, nb the narrow set (HB builds below 384k).
    HB builds run x2/5 at every rate and take nb where the others take fm."""
    req = np.broadcast_to(np.asarray(fm_req, dtype=bool), (n_cic,))
    runs, d, fm, nb = [], d0, HB, HB
    for i in range(n_cic):
        if d == 4:
            if HB:
                nb = not bool(req[i])
            else:
                fm = bool(req[i])
            runs.append((i, fm, 0, nb))
        elif fm and d == 1:
            runs.append((i, fm, 1, nb))
        d = 0 if d == 4 else d + 1
    return runs


def load_coefsC():
    with open(os.path.join(HERE, 'coefsC_n6.txt')) as fp:
        shift = int(fp.readline().split()[2])
        h = np.array([int(l) for l in fp if l.strip()], dtype=np.int64)
    return h, shift


HBF = 4                                   # fraction bits the FIR keeps for the half-band


def hb_stage(y, runs, hb0=0):
    """hb_iir_shared on FIR results y (streams x runs, HBF fraction bits): bypass runs
    (nb False) give y >> HBF; filtered runs alternate branch 0 / branch 1 starting
    with branch hb0, and each branch-0 run gives an output. Returns streams x outputs."""
    import sys
    sys.path.insert(0, os.path.join(HERE, '..', 'hb_iir'))
    import model_hb as mh
    assert mh.F == HBF
    out = []
    for row in y:
        a0, a1 = mh.Branch(mh.B0), mh.Branch(mh.B1)
        ph, o = hb0, []
        for v, run in zip(row.tolist(), runs):
            if not run[3]:
                o.append(v >> HBF)
                continue
            if ph == 0:
                r0 = a0.step(v)
                o.append(max(-(1 << 23), min((1 << 23) - 1, (r0 + a1.yd[-1] + (1 << HBF)) >> (HBF + 1))))
            else:
                a1.step(v)
            ph ^= 1
        out.append(o)
    return np.array(out, dtype=np.int64)


def sat24(acc, shift):
    y = (acc + (1 << (shift - 1)) + dcfix(shift)) >> shift
    return np.clip(y, -(1 << 23), (1 << 23) - 1)


def fir_mixed(z, d0, fm_req, ns=None):
    """FIR outputs for streams z (streams x CIC outputs) under the run schedule.
    Returns (outputs streams x runs, runs)."""
    z = np.atleast_2d(np.asarray(z, dtype=np.int64))
    ns = z.shape[0] if ns is None else ns
    h1, s1 = load_coefs()
    h4, s4 = load_coefs384()
    if HB:
        hc, sc = load_coefsC()
        assert sc == s4
    runs = fir_runs(z.shape[1], d0, fm_req)
    out = np.zeros((z.shape[0], len(runs)), dtype=np.int64)
    zp = np.concatenate((np.zeros((z.shape[0], 256), dtype=np.int64), z), axis=1)
    for r, (i, fm, par, nb) in enumerate(runs):
        if nb:
            h, sh = hc[par::2], s4
        elif fm:
            h, sh = h4[par::2], s4
        else:
            h, sh = h1, s1
        win = zp[:, i + 256 - np.arange(len(h))]        # z[i - m]
        acc = win @ h
        if HB:
            # kept at sh - HBF; narrow runs round there, 384k runs at sh
            rnd = (1 << (sh - (HBF if nb else 0) - 1)) + dcfix(sh)
            y = np.clip((acc + rnd) >> (sh - HBF), -(1 << (23 + HBF)), (1 << (23 + HBF)) - 1)
        else:
            y = sat24(acc, sh)
        out[:, r] = y
    return out, runs


# The FIR takes its mode when a CIC output is written, after the lane's comb run:
# for 12 streams a lane that ends 4 frames after the frame that closed the cycle
# (N=6: the comb run is 72 clocks, not 60, and ends in the 5th).
FM_LAG = 4 if N2 == 4 else 5


def chain_all(X, c0, d0, rates, ns=None, fm_lag=FM_LAG, hb0=0):
    """Whole block for streams X (streams x frames). rates: rx_rate per frame
    (or one value), as the RTL's CIC samples it; the FIR mode is read fm_lag
    frames after each decimation frame. Returns (outputs streams x runs, runs)."""
    X = np.atleast_2d(np.asarray(X, dtype=np.int64))
    n = X.shape[1]
    rates = np.broadcast_to(np.asarray(rates), (n,))
    req = np.array([RATE_RSEL[int(r)] for r in rates])
    z = cic2(X, c0, req)
    frames = cic2_dec_frames(n, req, c0)
    y, runs = fir_mixed(z, d0, rates[np.minimum(frames + fm_lag, n - 1)] == 3, ns)
    if HB:
        return hb_stage(y, runs, hb0), runs
    return y, runs

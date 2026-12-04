"""Sketch: 384 ksps for the shared cicfir chain by a rational 2/5 FIR (option A).

Chain (76.8 MHz ADC clock):
  mixer -> cic_s1 (N=4, R=16, 4.8 MHz) -> second CIC (N=4, R=5, 960 kHz) -> FIR x2/5 -> 384 kHz

cic_s1 and the second CIC are unchanged from 192 ksps. The FIR is a prototype
lowpass at 1.92 MHz (the 960 kHz stream with a zero between samples), kept at
every 5th point. Output n sits at virtual index 5n, so it uses prototype taps
of one parity: even taps for even n, odd taps for odd n. With NTAPS = 105 (157 in
CIC_N6 builds, 2 streams a unit: 79 or 78 multiplies, 158 clocks) that
is 53 or 52 multiplies an output (the odd phase padded to 53), and outputs come
2 or 3 CIC outputs apart (160 or 240 clocks), so one FIR unit serves its three
streams in 159 clocks. Eight units give 24 streams: all 12 receivers.

Why 105 and not more: from about 80 kHz out the second CIC's image from
960 kHz - f sets the rejection, and no FIR can remove it. 245 taps (one stream
a unit) gives the same worst image to +-160 kHz (-83/-68/-56 dBc at 80/120/160
kHz); 105 gives up only the band edge: -1 dB at 169 against 178 kHz, 0.14 dB
droop at 160 kHz, -34 against -53 dBc at 170 kHz.

  .venv/bin/python design384.py                 # FP = 160 kHz
  .venv/bin/python design384.py --fp 140e3
  .venv/bin/python design384.py --write         # also write coefs384.txt

The alias analysis sweeps every input frequency the ADC can deliver
(+-38.4 MHz around the NCO), follows it through both CICs and the FIR, and
records the worst image landing on each output frequency. The same sweep of
the 192k chain is printed for comparison.
"""
import argparse, os
import numpy as np
import scipy.signal as ss

import design as d192
import model

FS_ADC = 76.8e6
FS_CIC2 = 960e3
L, M = 2, 5
FS_V = FS_CIC2 * L          # 1.92 MHz virtual rate
FS_OUT = FS_V / M           # 384 kHz
# 105 with 3 streams a FIR unit (3 * 53 = 159 of 160 clocks); CIC_N6 builds
# have 2 a unit and use 157 (2 * 79 = 158).
NTAPS = 105 if d192.N2 == 4 else 157
CBITS = 18
FIR_GAIN = d192.FIR_GAIN    # per phase, as the 192k FIR, so the output level matches
HERE = os.path.dirname(os.path.abspath(__file__))


def cic_chain(f):
    return d192.cic_chain(f)


def design(fp, weight=1000, comp=True):
    """Least-squares prototype. With comp, the passband target is 1 / CIC droop."""
    s1, s2 = FS_OUT - fp, FS_OUT + fp
    bands = [0, fp, s1, s2, 2 * FS_OUT - fp, FS_V / 2]
    fpb = np.linspace(0, fp, 64)
    want = 1 / cic_chain(fpb) if comp else np.ones_like(fpb)
    # firls takes piecewise-linear targets: pass band as 63 short segments, then the stop bands.
    fb, des, wt = [], [], []
    for i in range(63):
        fb += [fpb[i], fpb[i + 1]]; des += [want[i], want[i + 1]]; wt.append(1.0)
    for a, b in ((s1, s2), (2 * FS_OUT - fp, FS_V / 2)):
        fb += [a, b]; des += [0, 0]; wt.append(weight)
    h = ss.firls(NTAPS, fb, des, weight=wt, fs=FS_V)
    h = h / h.sum() * L
    peak = np.max(np.abs(h)) * FIR_GAIN
    sh = int(np.floor(np.log2((2 ** (CBITS - 1) - 1) / peak)))
    hq = np.round(h * FIR_GAIN * 2 ** sh).astype(np.int64)
    assert np.all(hq == hq[::-1])
    return hq, sh


def fir_resp(hq, sh, f, fs, gain):
    n = np.arange(len(hq))
    out = np.empty(len(f))
    for i in range(0, len(f), 4096):
        fr = f[i:i + 4096]
        out[i:i + 4096] = np.abs(np.exp(-1j * np.outer(2 * np.pi * fr / fs, n)) @ hq)
    return out / 2 ** sh / gain


def fold(f, fs):
    return (f + fs / 2) % fs - fs / 2


def alias_table(paths, fo_max, fs_out, step=250.0):
    """paths: (input F, output frequency, gain) arrays. Worst unwanted gain per output bin
    (|fo| <= fo_max) relative to the wanted gain there."""
    F, fo, g = paths
    bins = np.arange(-fo_max, fo_max + step, step)
    k = np.round((fo + fo_max) / step).astype(int)
    ok = (np.abs(fo) <= fo_max + step / 2)
    worst = np.zeros(len(bins))
    other = ok & (np.abs(F - fo) >= step / 2)
    np.maximum.at(worst, k[other], g[other])
    return bins, worst


def paths_384(hq, sh, F):
    c = cic_chain(F)
    g = fold(F, FS_CIC2)                     # where F sits in the 960 kHz stream
    out = []
    for img in (0, FS_CIC2):                 # zero-stuffing puts a copy 960 kHz up
        v = g + img
        out.append((F, fold(v, FS_OUT), c * fir_resp(hq, sh, v, FS_V, FIR_GAIN * L)))
    return [np.concatenate(a) for a in zip(*out)]


def paths_192(hq, sh, F):
    c = cic_chain(F)
    g = fold(F, FS_CIC2)
    return F, fold(g, 192e3), c * fir_resp(hq, sh, g, FS_CIC2, d192.FIR_GAIN)


def report(name, bins, worst, wanted, fp, marks):
    db = 20 * np.log10(np.maximum(wanted, 1e-12))
    pb = np.abs(bins) <= fp
    rej = 20 * np.log10(np.maximum(worst, 1e-15) / np.maximum(wanted, 1e-12))
    ref = db[np.argmin(np.abs(bins))]
    print(f'{name}: passband +-{fp/1e3:.0f} kHz gain {db[pb].min() - ref:+.2f} .. {db[pb].max() - ref:+.2f} dB, '
          f'worst image in it {rej[pb].max():.1f} dBc')
    print('    kHz   gain dB   worst image dBc')
    for m in marks:
        i = int(np.argmin(np.abs(bins - m)))
        j = int(np.argmin(np.abs(bins + m)))
        print(f'  {m/1e3:5.0f}  {db[i] - ref:+8.2f}  {max(rej[i], rej[j]):9.1f}')
    for lv in (-1, -3, -6):
        pos = bins >= 0
        b, v = bins[pos], db[pos] - ref
        e = next((b[i - 1] + (b[i] - b[i - 1]) * (v[i - 1] - lv) / (v[i - 1] - v[i])
                  for i in range(1, len(b)) if v[i - 1] > lv >= v[i]), None)
        print(f'  {lv:+d} dB edge {e/1e3:.1f} kHz' if e else f'  {lv:+d} dB edge beyond table')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fp', type=float, default=160e3)
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--nocomp', action='store_true', help='no CIC droop compensation')
    ap.add_argument('--weight', type=float, default=1000)
    args = ap.parse_args()
    hq, sh = design(args.fp, args.weight, not args.nocomp)
    ev, od = hq[0::2], hq[1::2]
    print(f'{NTAPS} taps (phases {len(ev)} + {len(od)}), shift {sh} (192k FIR: '
          f'{model.load_coefs()[1]}), peak {np.max(np.abs(hq))}, phase sums {ev.sum()} {od.sum()} '
          f'(target {FIR_GAIN * 2**sh:.0f})')
    F = np.arange(-FS_ADC / 2, FS_ADC / 2, 250.0) + 125.0
    b, w = alias_table(paths_384(hq, sh, F), 190e3, FS_OUT)
    report(f'384k FP={args.fp/1e3:.0f}k', b, w, cic_chain(b) * fir_resp(hq, sh, b, FS_V, FIR_GAIN * L),
           args.fp, [0, 40e3, 80e3, 100e3, 120e3, 140e3, 150e3, 160e3, 170e3, 180e3])
    h1, s1 = model.load_coefs()
    b, w = alias_table(paths_192(h1, s1, F), 95e3, 192e3)
    report('192k (current)', b, w, cic_chain(b) * fir_resp(h1, s1, b, FS_CIC2, d192.FIR_GAIN),
           80e3, [0, 20e3, 40e3, 60e3, 70e3, 75e3, 80e3, 85e3, 90e3])
    cic_only = 20 * np.log10(cic_chain(np.array([FS_CIC2 - args.fp])) / cic_chain(np.array([args.fp])))[0]
    print(f'second-CIC image from {(FS_CIC2 - args.fp)/1e3:.0f} kHz onto the {args.fp/1e3:.0f} kHz edge: '
          f'{cic_only:.1f} dB (no FIR can remove it)')
    if args.write:
        with open(os.path.join(HERE, f'coefs384{d192.SUFFIX}.txt'), 'w') as fp:
            fp.write(f'# shift {sh}\n')
            fp.writelines(f'{int(c)}\n' for c in hq)
        write_crom(hq, sh, args.fp)
        print(f'wrote coefs384{d192.SUFFIX}.txt and', os.path.relpath(CROM))


CROM = os.path.join(HERE, '..', '..', 'rtl', 'radio_openhpsdr1', f'cic_fir_crom{d192.SUFFIX}.vh')


def write_crom(hq, sh, fp_hz):
    """One 512 x 18 coefficient ROM: the 192k FIR (coefs.txt) at 0.., this one at 256.."""
    h1, s1 = model.load_coefs()
    # 256 + len(hq) must stay zero: the RTL pads the odd phase with it (NTAPS // 2 + 1 clocks a slot).
    assert len(h1) <= 256 and len(hq) % 2 == 1 and len(hq) < 256 and s1 >= sh
    with open(CROM, 'w') as f:
        f.write('// Generated by gateware/sim_cocotb/cic_fir/design384.py. Do not edit.\n')
        f.write(f'// crom[0..{len(h1)-1}]: the /5 FIR (coefs.txt, shift {s1}).\n')
        f.write(f'// crom[256..{255+len(hq)}]: the x2/5 FIR for 384 ksps, {len(hq)} taps, '
                f'passband +-{fp_hz/1e3:.0f} kHz, CIC droop compensated, shift {sh}.\n')
        f.write(f'localparam FIR384_NTAPS = {len(hq)};\n')
        f.write(f'localparam FIR384_SHIFT = {sh};\n')
        f.write('initial begin\n')
        for k in range(512):
            c = int(h1[k]) if k < len(h1) else int(hq[k - 256]) if 256 <= k < 256 + len(hq) else 0
            f.write(f"  crom[{k}] = 18'h{c & 0x3ffff:05x};\n")
        f.write('end\n')


if __name__ == '__main__':
    main()

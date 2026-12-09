"""Bode plots, one stage at a time, for markdown/RX-DSP-builds.md: 75.23 and the two stock
builds at 192 ksps, drawn the way markdown/img/rx12/plot_bode.py draws 75.50.

  ~/sdr/hl2_bench/.venv/bin/python markdown/img/builds/plot_builds.py [path/to/coefL4.py]

The stock 4-receiver FIR's taps are read from the upstream tree's
gateware/rtl/radio_openhpsdr1/firrom/coefL4.py (default ~/sdr/Hermes-Lite2/...).
Each chain's steps are written as <build>_step<k>.png, its passband as
<build>_passband.png, and the four builds' passbands together as passbands.png.
"""
import os
import sys

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gateware", "sim_cocotb", "hb_iir"))
import design_hb

COEFL4 = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    "~/sdr/Hermes-Lite2/gateware/rtl/radio_openhpsdr1/firrom/coefL4.py")
CF = os.path.join(ROOT, "gateware", "sim_cocotb", "cic_fir")

SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, NEWC, ZONE = "#2a78d6", "#d0731f", "#f3d9cf"
RATE, BAND = 192e3, 96e3
F0, F1 = 1e3, 38.4e6
YLIM = (-200, 5)


def cic(f, fin, r, n):
    x = np.pi * f / fin
    with np.errstate(divide="ignore", invalid="ignore"):
        h = np.sin(r * x) / (r * np.sin(x))
    h = np.where(np.abs(np.sin(x)) < 1e-15, 1.0, h) ** n
    return h * np.exp(-2j * np.pi * f * n * (r - 1) / 2 / fin)   # with its linear phase


def fir(f, fs, h):
    return np.exp(-2j * np.pi * np.outer(f, np.arange(len(h))) / fs) @ h / h.sum()


def taps(path):
    return np.array([int(l) for l in open(path).read().splitlines()[1:] if l.strip()], dtype=float)


def stock_fir_taps():
    block = open(COEFL4).read().split('"""')[1]
    return np.array([float(l.split()[1]) for l in block.strip().splitlines()])


class Stage:
    """One decimating stage: response at input offsets f, constant delay, the rate it
    runs at (its response repeats there) and the rate it outputs."""
    def __init__(self, name, resp, delay, fin, fout, linear=True):
        self.name, self.resp, self.delay, self.fin, self.fout, self.linear = name, resp, delay, fin, fout, linear


def cic_stage(name, fin, r, n):
    return Stage(name, lambda f: cic(f, fin, r, n), n * (r - 1) / 2 / fin, fin, fin / r)


def fir_stage(name, fs, h, fout):
    return Stage(name, lambda f: fir(f, fs, h), (len(h) - 1) / 2 / fs, fs, fout)


def builds():
    h23, hs = taps(os.path.join(CF, "coefs.txt")), stock_fir_taps()
    hc = taps(os.path.join(CF, "coefsC_n6.txt"))
    p = np.unwrap(np.angle(design_hb.response(np.array([1e3, 1.001e3]), fs=384e3)))
    t4 = -(p[1] - p[0]) / (2 * np.pi * 1.0)
    hb = Stage("4. IIR half-band (order 21), 384 kHz in, 192 kHz out",
               lambda f: design_hb.response(f, fs=384e3), t4, 384e3, 192e3, linear=False)
    return {
        "stock4": ("Stock hl2b5up_main (4 rx, 1 tx)", [
            cic_stage("1. CIC (N=3, R=5), 76.8 MHz in, 15.36 MHz out", 76.8e6, 5, 3),
            cic_stage("2. variable CIC (N=5, R=10), 15.36 MHz in, 1.536 MHz out", 15.36e6, 10, 5),
            fir_stage(f"3. /8 FIR ({len(hs)} taps), 1.536 MHz in, 192 kHz out", 1.536e6, hs, 192e3)]),
        "stock10": ("Stock hl2b5up_cicrx (10 rx, CIC only)", [
            cic_stage("1. first CIC (N=4, R=16), 76.8 MHz in, 4.8 MHz out", 76.8e6, 16, 4),
            cic_stage("2. second CIC (N=4, R=25), 4.8 MHz in, 192 kHz out", 4.8e6, 25, 4)]),
        "7523": ("75.23 hl2b5up_cicfir12_tx (12 rx, 1 tx)", [
            cic_stage("1. first CIC (N=4, R=16), 76.8 MHz in, 4.8 MHz out", 76.8e6, 16, 4),
            cic_stage("2. second CIC (N=4, R=5), 4.8 MHz in, 960 kHz out", 4.8e6, 5, 4),
            fir_stage(f"3. /5 FIR ({len(h23)} taps), 960 kHz in, 192 kHz out", 960e3, h23, 192e3)]),
        "7550": ("75.50 hl2b5up_cicfir12_hb (12 rx)", [
            cic_stage("1. first CIC (N=4, R=16)", 76.8e6, 16, 4),
            cic_stage("2. second CIC (N=6, R=5)", 4.8e6, 5, 6),
            Stage("3. x2/5 FIR", lambda f: fir(f, 1.92e6, hc), (len(hc) - 1) / 2 / 1.92e6, 1.92e6, 384e3),
            hb]),
    }


db = lambda h: 20 * np.log10(np.maximum(np.abs(h), 1e-12))


def phase(h, f, tau, unwrap):
    if unwrap:
        return np.degrees(np.unwrap(np.angle(h)) + 2 * np.pi * f * tau)
    return np.angle(h * np.exp(2j * np.pi * f * tau), deg=True)


def axes(title):
    fig, (am, ap) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, facecolor=SURF,
                                 gridspec_kw={"height_ratios": [3, 2]})
    for ax in (am, ap):
        ax.set_facecolor(SURF)
        ax.set_xscale("log")
        ax.grid(color=GRID, lw=0.8, which="both")
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(colors=INK2, labelsize=9)
    am.set_title(title, color=INK, fontsize=11, loc="left", fontweight="bold")
    am.set_ylabel("magnitude, dB", color=INK2)
    ap.set_ylabel("phase, degrees\n(constant delay removed)", color=INK2, fontsize=9)
    return fig, am, ap


def fold_zones(fout):
    """Offsets that fold into +-96 kHz when the rate drops to fout (up to F1)."""
    if fout <= RATE * 1.01:
        return [(BAND, fout + BAND)]          # the first copy; everything above 96 kHz folds
    return [(k * fout - BAND, k * fout + BAND) for k in range(1, int(F1 / fout) + 1)][:40]


def step_plot(title, f, prev, new, fout, path):
    (ha, ta, la), (hb, tb, lb, fin) = prev, new
    fig, am, ap = axes(title)
    for ax in (am, ap):
        for z in fold_zones(fout):
            ax.axvspan(*z, color=ZONE, lw=0)
        for k in range(1, int(F1 / fin) + 1):
            ax.axvline(k * fin, color=NEWC, lw=0.6, ls=":")
        ax.axvline(BAND, color=INK2, lw=0.8, ls=":")
    bends = np.abs(phase(hb, f, tb, True))[f < 90e3].max() > 5
    for h, t, c, lab, lw in [(ha, ta, BLUE, la, 1.2), (hb, tb, NEWC, lb, 1.2),
                             (ha * hb, ta + tb, INK, "cascade (sum in dB)", 2.0)]:
        am.plot(f, db(h), color=c, lw=lw, label=lab)
        ph = phase(h, f, t, bends and c != BLUE)
        if bends and c != BLUE:
            ph = np.where(f < 192e3, ph, np.nan)
        ap.plot(f, np.where(db(h) > -60, ph, np.nan), color=c, lw=lw)
    am.set_ylim(*YLIM)
    am.set_xlim(F0, F1)
    am.legend(loc="lower left", fontsize=8.5, frameon=False, labelcolor=INK2)
    if bends:
        ap.set_ylim(-860, 120)
    else:
        ap.set_ylim(-200, 200)
        ap.set_yticks([-180, -90, 0, 90, 180])
    ap.text(0.01, 0.06, f"delays removed: {ta*1e6:.2f} + {tb*1e6:.2f} = {(ta+tb)*1e6:.2f} us",
            transform=ap.transAxes, color=INK2, fontsize=9)
    ap.set_xlabel("frequency, Hz from the tuning (log scale; shaded: folds into the band at this "
                  "stage's decimation; dotted: where the new stage repeats)", color=INK2, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


def passband_plot(title, curves, path, ylim=(-20, 1)):
    fig, am, ap = axes(title)
    fz = np.linspace(1e3, 120e3, 4000)
    for ax in (am, ap):
        ax.set_xscale("linear")
        ax.axvline(BAND, color=INK2, lw=0.8, ls=":")
    for lab, stages, col, lw in curves:
        h = np.prod([s.resp(fz) for s in stages], axis=0)
        tau = sum(s.delay for s in stages)
        am.plot(fz / 1e3, db(h), color=col, lw=lw, label=lab)
        lin = all(s.linear for s in stages)
        ap.plot(fz / 1e3, np.where(db(h) > -60, phase(h, fz, tau, not lin), np.nan), color=col, lw=lw)
    am.axhline(-3, color=INK2, lw=0.8, ls=":")
    am.set_ylim(*ylim)
    am.set_xlim(0, 120)
    am.legend(loc="lower left", fontsize=8.5, frameon=False, labelcolor=INK2)
    ap.set_ylim(-500, 60)
    ap.set_xlabel("kHz from the tuning (dotted: 96 kHz, the edge of the band at 192 ksps)",
                  color=INK2, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


def at(stages, fk):
    fk = np.asarray(fk, float)
    return [db(s.resp(fk)) for s in stages]


def edges(stages):
    """(-3 dB point, ripple over 0-80 kHz, worst level from 102 kHz up, and from 120 kHz up)."""
    resp = lambda x: db(np.prod([s.resp(x) for s in stages], axis=0))
    fz = np.linspace(1e3, 96e3, 20000)
    m = resp(fz)
    m3 = fz[np.argmax(m < -3)] if np.any(m < -3) else None
    band = m[fz <= 80e3]
    fa = np.geomspace(96e3, F1, 200000)
    ma = resp(fa)
    return m3, band.max() - band.min(), ma[fa >= 102e3].max(), ma[fa >= 120e3].max()


B = builds()
f = np.geomspace(F0, F1, 20000)
PROBE = [50e3, 80e3, 90e3, 96e3, 100e3, 110e3, 150e3, 200e3, 288e3, 384e3]
for key in ("7523", "stock4", "stock10"):
    title, stages = B[key]
    hs = [s.resp(f) for s in stages]
    for k in range(1, len(stages)):
        prev = (np.prod(hs[:k], axis=0), sum(s.delay for s in stages[:k]),
                stages[0].name if k == 1 else f"cascade(1..{k})")
        s = stages[k]
        new = (hs[k], s.delay, s.name, s.fin)
        step_plot(f"{title}: steps 1-{k + 1}", f, prev, new, s.fout,
                  os.path.join(HERE, f"{key}_step{k + 1}.png"))
    passband_plot(f"{title}: the whole chain, 0 to 120 kHz",
                  [("whole chain", stages, INK, 2.0)], os.path.join(HERE, f"{key}_passband.png"))
    print(f"\n== {title}")
    for s in stages:
        print(f"   {s.name}: delay {s.delay*1e6:.2f} us")
    cols = at(stages, PROBE)
    print("   offset  " + "  ".join(f"stage{i+1:d}" for i in range(len(stages))) + "  chain")
    for i, fk in enumerate(PROBE):
        print(f"   {fk/1e3:5.0f}k " + " ".join(f"{c[i]:8.2f}" for c in cols) + f" {sum(c[i] for c in cols):8.2f}")
    m3, rip, w102, w120 = edges(stages)
    print(f"   -3 dB at {m3/1e3:.1f} kHz, ripple 0-80 kHz {rip:.2f} dB, worst from 102 kHz {w102:.1f} dB, "
          f"from 120 kHz {w120:.1f} dB, total delay {sum(s.delay for s in stages)*1e6:.1f} us")

title, stages = B["7550"]
m3, rip, w102, w120 = edges(stages)
print(f"\n== 75.50: -3 dB at {m3/1e3:.1f} kHz, ripple 0-80 kHz {rip:.2f} dB, worst from 102 kHz {w102:.1f} dB, "
      f"from 120 kHz {w120:.1f} dB, total delay {sum(s.delay for s in stages)*1e6:.1f} us")
passband_plot("The four builds at 192 ksps: the whole chain, 0 to 120 kHz",
              [("stock hl2b5up_cicrx (10 rx)", B["stock10"][1], "#eb6834", 1.4),
               ("stock hl2b5up_main (4 rx, 1 tx)", B["stock4"][1], "#3b9b5a", 1.4),
               ("75.23 (12 rx, 1 tx)", B["7523"][1], "#8a8984", 1.6),
               ("75.50 (12 rx, half-band)", B["7550"][1], BLUE, 2.0)],
              os.path.join(HERE, "passbands.png"))
print("ok")

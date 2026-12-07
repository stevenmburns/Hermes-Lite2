"""Bode plots, stage by stage, for markdown/RX12-DSP.md (75.50 at 192 ksps).

  ~/sdr/hl2_bench/.venv/bin/python markdown/img/rx12/plot_bode.py

Magnitude in dB, and phase after removing the stage's constant delay (a linear-phase
filter shows 0 degrees there). Phase is blanked where the magnitude is below -60 dB.
"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "gateware", "sim_cocotb", "hb_iir"))
import design_hb  # noqa: E402

SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ZONE = "#2a78d6", "#f3d9cf"
BAND = 96e3


def cic(f, fin, r, n):
    z = np.exp(-2j * np.pi * f / fin)
    with np.errstate(divide="ignore", invalid="ignore"):
        h = (1 - z**r) / (r * (1 - z))
    h = np.where(np.abs(1 - z) < 1e-12, 1.0, h)
    return h**n


def fir(f, fs, path):
    lines = open(path).read().splitlines()[1:]
    h = np.array([int(l) for l in lines if l.strip()], dtype=float)
    return np.exp(-2j * np.pi * np.outer(f, np.arange(len(h))) / fs) @ h / h.sum(), len(h)


COEFS = os.path.join(ROOT, "gateware", "sim_cocotb", "cic_fir", "coefsC_n6.txt")


def gd(f, h):
    ph = np.unwrap(np.angle(h))
    return -np.gradient(ph, 2 * np.pi * f)


F0, F1 = 1e3, 38.4e6          # one frequency axis for every plot
YLIM = (-200, 5)               # and one dB axis, so the curves add by eye


def stages():
    """Each stage evaluated at the same input offsets f. A stage's response repeats at
    its own sample rate, so evaluating it above its own Nyquist is correct, and the
    cascade at any f is the product of the four (the sum in dB)."""
    f = np.geomspace(F0, F1, 20000)
    h1, h2 = cic(f, 76.8e6, 16, 4), cic(f, 4.8e6, 5, 6)
    h3, n = fir(f, 1.92e6, COEFS)
    h4 = design_hb.response(f, fs=384e3)
    t4 = gd(np.array([1e3, 1.001e3]), design_hb.response(np.array([1e3, 1.001e3]), fs=384e3))[0]
    out = [
        ("1. First CIC, per receiver (N=4, R=16): 76.8 MHz in, 4.8 MHz out",
         f, h1, 4 * 15 / 2 / 76.8e6, [k * 4.8e6 for k in range(1, 9)]),
        ("2. Second CIC, shared (N=6, R=5): 4.8 MHz in, 960 kHz out",
         f, h2, 6 * 4 / 2 / 4.8e6, [960e3, 1920e3]),
        (f"3. x2/5 FIR, shared ({n} taps): 960 kHz in, 384 kHz out",
         f, h3, (n - 1) / 2 / 1.92e6, "fir"),
        ("4. IIR half-band, shared (order 21): 384 kHz in, 192 kHz out", f, h4, t4, "hb"),
    ]
    out.append(("Cascade: the four stages added in dB", f, h1 * h2 * h3 * h4,
                sum(s[3] for s in out), "sum"))
    fz = np.geomspace(1e3, 96e3, 3000)
    hz = cic(fz, 76.8e6, 16, 4) * cic(fz, 4.8e6, 5, 6) * fir(fz, 1.92e6, COEFS)[0] * design_hb.response(fz, fs=384e3)
    out.append(("Cascade, passband zoom: 0 to 96 kHz (the band you see at 192 ksps)",
                fz, hz, out[-1][3], None))
    return out


def plot(title, f, h, tau, zones, path):
    fig, (am, ap) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, facecolor=SURF,
                                 gridspec_kw={"height_ratios": [3, 2]})
    for ax in (am, ap):
        ax.set_facecolor(SURF)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(INK2)
        ax.tick_params(colors=INK2, labelsize=9)
        ax.grid(color=GRID, lw=0.8, which="both")
        ax.set_axisbelow(True)
        ax.set_xscale("log")
        if zones == "fir":
            ax.axvspan(280e3, 480e3, color=ZONE, lw=0)
        elif zones == "hb":
            ax.axvspan(96e3, 192e3, color=ZONE, lw=0)
        elif isinstance(zones, list):
            for z in zones:
                ax.axvspan(z - BAND, z + BAND, color=ZONE, lw=0)
        if f[-1] > BAND * 1.01:
            ax.axvline(BAND, color=INK2, lw=1, ls=":")
    mag = 20 * np.log10(np.maximum(np.abs(h), 1e-12))
    if zones == "sum":
        for (_, _, hs, _, _), c in zip(parts, PARTS_C):
            am.plot(f, 20 * np.log10(np.maximum(np.abs(hs), 1e-12)), color=c, lw=0.9, alpha=0.55)
        am.plot(f, mag, color=INK, lw=2.0)
        for (t, _, _, _, _), c in zip(parts, PARTS_C):
            am.plot([], [], color=c, lw=1.1, label=t.split(",")[0].split(". ")[1])
        am.plot([], [], color=INK, lw=2.0, label="sum (the whole chain)")
        am.legend(loc="lower left", fontsize=8.5, frameon=False, labelcolor=INK2)
    else:
        am.plot(f, mag, color=BLUE, lw=1.8)
    if f[-1] <= BAND * 1.01:
        am.set_ylim(-6, 0.5)
        am.axhline(-3, color=INK2, lw=0.8, ls=":")
        am.text(1.1e3, -2.8, "-3 dB", color=INK2, fontsize=9, va="bottom")
    else:
        am.set_ylim(*YLIM)
        am.set_xlim(F0, F1)
    am.set_ylabel("magnitude, dB", color=INK2)
    am.set_title(title, color=INK, fontsize=11, loc="left", fontweight="bold")
    if zones in ("hb", "sum", None):   # not linear phase: unwrap so the bend shows in full
        ph = np.degrees(np.unwrap(np.angle(h)) + 2 * np.pi * f * tau)
    else:                       # linear phase: sign flips at the nulls are whole turns, so wrap
        ph = np.angle(h * np.exp(2j * np.pi * f * tau), deg=True)
    ph = np.where(mag > -60, ph, np.nan)
    if zones == "hb":           # it repeats at 384 kHz; the copies up there are the FIR's to remove
        ph = np.where(f < 192e3, ph, np.nan)
    ap.plot(f, ph, color=BLUE, lw=1.8)
    ap.axhline(0, color=INK2, lw=0.8)
    span = np.nanmax(np.abs(ph))
    if span < 5:
        ap.set_ylim(-10, 10)
    else:
        ap.set_ylim(-1.08 * span, 0.15 * span)
        for fk in (50e3, 70e3, 80e3, 90e3, 94e3):
            i = np.argmin(np.abs(f - fk))
            if f[0] < fk < f[-1] and not np.isnan(ph[i]):
                ap.plot(f[i], ph[i], "o", color=BLUE, ms=4)
                ap.annotate(f"{ph[i]:.0f}", (f[i], ph[i]), textcoords="offset points", xytext=(-6, -2),
                            ha="right", va="top", color=INK2, fontsize=8.5)
    ap.set_ylabel("phase, degrees\n(constant delay removed)", color=INK2, fontsize=9)
    ap.text(0.01, 0.06, f"constant delay removed: {tau*1e6:.1f} us", transform=ap.transAxes,
            color=INK2, fontsize=9, va="bottom")
    ap.set_xlabel("frequency, Hz from the tuning (log scale; dotted: 96 kHz band edge; "
                  "shaded: folds into the band at the next decimation)", color=INK2, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


PARTS_C = ["#2a78d6", "#d0731f", "#3b9b5a", "#9c4fb8"]
names = ["bode_1_cic1.png", "bode_2_cic2.png", "bode_3_fir.png", "bode_4_hb.png",
         "bode_5_cascade.png", "bode_6_passband.png"]
ALL = stages()
parts = ALL[:4]
for (title, f, h, tau, zones), name in zip(ALL, names):
    plot(title, f, h, tau, zones, os.path.join(HERE, name))
    m = 20 * np.log10(np.abs(h))
    i96 = np.argmin(np.abs(f - 96e3)) if f[-1] >= 96e3 else -1
    print(f"{name:18s} delay {tau*1e6:6.2f} us  at {f[i96]/1e3:.1f} kHz {m[i96]:7.2f} dB")


def plot_pair(title, f, prev, new, guides, zone, path):
    """Two curves and their cascade: prev = (h, delay, label), new likewise."""
    (ha, ta, la), (hb, tb, lb) = prev, new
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
        for z in (zone or []):
            ax.axvspan(*z, color=ZONE, lw=0)
        for g, c in guides:
            ax.axvline(g, color=c, lw=0.6, ls=":")
    db = lambda h: 20 * np.log10(np.maximum(np.abs(h), 1e-12))
    bends = np.abs(np.degrees(np.unwrap(np.angle(hb)) + 2 * np.pi * f * tb))[f < 90e3].max() > 5
    for h, t, c, lab, lw in [(ha, ta, BLUE, la, 1.2), (hb, tb, NEWC, lb, 1.2),
                             (ha * hb, ta + tb, INK, "cascade (sum in dB)", 2.0)]:
        am.plot(f, db(h), color=c, lw=lw, label=lab)
        unwrap = bends and c != BLUE
        if unwrap:
            ph = np.degrees(np.unwrap(np.angle(h)) + 2 * np.pi * f * t)
            ph = np.where(f < 192e3, ph, np.nan)
        else:
            ph = np.angle(h * np.exp(2j * np.pi * f * t), deg=True)
        ap.plot(f, np.where(db(h) > -60, ph, np.nan), color=c, lw=lw)
    am.set_ylim(*YLIM)
    am.set_xlim(F0, F1)
    am.legend(loc="lower left", fontsize=8.5, frameon=False, labelcolor=INK2)
    am.set_ylabel("magnitude, dB", color=INK2)
    am.set_title(title, color=INK, fontsize=11, loc="left", fontweight="bold")
    if bends:
        ap.set_ylim(-860, 120)
        hc = ha * hb
        for fk in (50e3, 70e3, 80e3, 90e3, 94e3):
            i = np.argmin(np.abs(f - fk))
            p = np.degrees(np.unwrap(np.angle(hc))[i] + 2 * np.pi * f[i] * (ta + tb))
            ap.plot(f[i], p, "o", color=INK, ms=4)
            ap.annotate(f"{p:.0f}", (f[i], p), textcoords="offset points", xytext=(-6, -2),
                        ha="right", va="top", color=INK2, fontsize=8.5)
    else:
        ap.set_ylim(-200, 200)
        ap.set_yticks([-180, -90, 0, 90, 180])
    ap.set_ylabel("phase, degrees\n(constant delay removed)", color=INK2, fontsize=9)
    ap.text(0.01, 0.06, f"delays removed: {ta*1e6:.2f} + {tb*1e6:.2f} = {(ta+tb)*1e6:.2f} us",
            transform=ap.transAxes, color=INK2, fontsize=9)
    ap.set_xlabel("frequency, Hz from the tuning (log scale; shaded: folds into the band at the "
                  "next decimation; dotted: where the new stage repeats)", color=INK2, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


NEWC = "#d0731f"
f = ALL[0][1]
(_, _, h1, t1, _), (_, _, h2, t2, _), (_, _, h3, t3, _), (_, _, h4, t4, _) = parts
ntaps = int(round(t3 * 2 * 1.92e6)) + 1
plot_pair("Steps 1-2: the first CIC, the second CIC, and the two in cascade", f,
          (h1, t1, "1. first CIC (N=4, R=16), 76.8 MHz in"),
          (h2, t2, "2. second CIC (N=6, R=5), 4.8 MHz in"),
          [(k * 4.8e6, NEWC) for k in range(1, 9)],
          [(k * 960e3 - BAND, k * 960e3 + BAND) for k in (1, 2)], os.path.join(HERE, "cascade_12.png"))
plot_pair("Steps 1-3: the two CICs, the FIR, and all three in cascade", f,
          (h1 * h2, t1 + t2, "cascade(1,2): the two CICs, 960 kHz out"),
          (h3, t3, f"3. x2/5 FIR ({ntaps} taps), 960 kHz in, 384 kHz out"),
          [(k * 1.92e6, NEWC) for k in range(1, 21)], [(288e3, 480e3)],
          os.path.join(HERE, "cascade_123.png"))
plot_pair("Steps 1-4: CICs + FIR, the half-band, and the whole chain", f,
          (h1 * h2 * h3, t1 + t2 + t3, "cascade(1,2,3)"),
          (h4, t4, "4. IIR half-band (order 21)"),
          [(k * 384e3, NEWC) for k in range(1, 6)] + [(BAND, INK2)], [(96e3, 288e3)],
          os.path.join(HERE, "cascade_1234.png"))
print("cascade_12.png cascade_123.png cascade_1234.png")

"""Charts for markdown/RX12-DSP.md (75.50, hl2b5up_cicfir12_hb).

  ~/sdr/hl2_bench/.venv/bin/python markdown/img/rx12/plot_rx12.py
"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "software", "hermeslite"))
sys.path.insert(0, os.path.join(ROOT, "gateware", "sim_cocotb", "hb_iir"))
import poke_rx                     # noqa: E402  design_response_db (full chain, with folding)
import design_hb                   # noqa: E402  half-band response

SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
BLUE, ORANGE, GREY, ZONE = "#2a78d6", "#eb6834", "#8a8984", "#f3d9cf"
RATE = 192000


def style(ax, title):
    ax.set_facecolor(SURF)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_title(title, color=INK, fontsize=11, loc="left", fontweight="bold")


def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def cic(f, fin, r, n):
    x = np.pi * f / fin
    with np.errstate(divide="ignore", invalid="ignore"):
        g = np.where(np.abs(np.sin(x)) < 1e-15, 1.0, np.sin(r * x) / (r * np.sin(x)))
    return np.abs(g) ** n


def fir(f, fs, path):
    lines = open(path).read().splitlines()[1:]
    h = np.array([int(l) for l in lines if l.strip()], dtype=float)
    k = np.arange(len(h))
    return np.abs(np.exp(-2j * np.pi * np.outer(f, k) / fs) @ h) / h.sum()


coefs = os.path.join(ROOT, "gateware", "sim_cocotb", "cic_fir", "coefsC_n6.txt")

# ---------------------------------------------------------------- stages at 192k
fig, axs = plt.subplots(3, 1, figsize=(10, 10.5), facecolor=SURF)
band = 96  # kHz, the final band edge at 192k

ax = axs[0]
f = np.linspace(0, 2400e3, 4000)
style(ax, "1. Second CIC (N=6, R=5): 4.8 MHz in, 960 kHz out")
for k in (1, 2):
    ax.axvspan(k * 960 - band, k * 960 + band, color=ZONE, lw=0)
ax.plot(f / 1e3, db(cic(f, 4.8e6, 5, 6)), color=BLUE, lw=1.8)
ax.set_ylim(-160, 5); ax.set_xlim(0, 2400)
ax.text(960, -15, "folds onto\nthe final band", ha="center", va="top", color=INK2, fontsize=9)
ax.text(1920, -15, "folds onto\nthe final band", ha="center", va="top", color=INK2, fontsize=9)
ax.text(300, -100, "flat enough at 0-96 kHz;\nthe FIR corrects the droop", color=INK2, fontsize=9)
ax.set_ylabel("dB", color=INK2)
ax.set_xlabel("frequency at the CIC input, kHz from the tuning", color=INK2, fontsize=9)

ax = axs[1]
f = np.linspace(0, 960e3, 3000)
style(ax, "2. x2/5 FIR, narrow set (157 taps): 960 kHz in, 384 kHz out")
ax.axvspan(384 - 104, 480, color=ZONE, lw=0)
ax.plot(f / 1e3, db(fir(f, 1.92e6, coefs)), color=BLUE, lw=1.8)
ax.axvline(96, color=INK2, lw=1, ls=":")
ax.text(96, -112, " 96 kHz: flat to here", color=INK2, fontsize=9)
ax.text(380, -25, "folds onto the half-band's\npassband and transition", ha="center", va="top", color=INK2, fontsize=9)
ax.text(165, -75, "96-280 kHz: don't care\n(the half-band removes it)", ha="center", color=INK2, fontsize=9)
ax.set_ylim(-130, 5); ax.set_xlim(0, 960)
ax.set_ylabel("dB", color=INK2)
ax.set_xlabel("frequency, kHz (the FIR's 1.92 MHz prototype; above 480 kHz it removes the interpolation image)", color=INK2, fontsize=9)

ax = axs[2]
f = np.linspace(0, 192e3, 3000)
style(ax, "3. IIR half-band (order 21): 384 kHz in, 192 kHz out")
ax.axvspan(96, 192, color=ZONE, lw=0)
ax.plot(f / 1e3, db(design_hb.response(f, fs=384e3)), color=BLUE, lw=1.8)
ax.axvline(96, color=INK2, lw=1, ls=":")
ax.text(96, -125, " 96 kHz = output Nyquist (-3 dB)", color=INK2, fontsize=9, va="bottom")
ax.text(150, -60, "folds onto 0-96 kHz\nwhen the rate halves", ha="center", color=INK2, fontsize=9)
ax.set_ylim(-130, 5); ax.set_xlim(0, 192)
ax.set_ylabel("dB", color=INK2)
ax.set_xlabel("frequency, kHz from the tuning", color=INK2, fontsize=9)
fig.suptitle("75.50 at 192 ksps, stage by stage. Shaded: frequencies the next decimation folds into the band",
             color=INK, fontsize=12, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0, 1, 0.97))
fig.savefig(os.path.join(HERE, "stages_192k.png"), dpi=120, facecolor=SURF)

# ------------------------------------------------------- whole chain at 192k
f = np.linspace(500, 600e3, 2400)
fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), facecolor=SURF)
curves = [("cicrx", ORANGE, "stock hl2b5up_cicrx (10 rx, CIC only)", 1.3, (0, (4, 2))),
          ("cicfir6", GREY, "75.43 (CIC + /5 FIR)", 1.6, "-"),
          ("cicfirhb", BLUE, "75.50 (CIC + x2/5 FIR + half-band)", 2.0, "-")]
for c, ax in enumerate(axs):
    style(ax, "Passband edge" if c == 0 else "Response and aliases (where the carrier lands)")
    for chain, col, lab, lw, ls in curves:
        y = [poke_rx.design_response_db(v, chain, RATE) for v in f]
        ax.plot(f / 1e3, y, color=col, lw=lw, ls=ls, label=lab)
    ax.axvline(96, color=INK2, lw=1, ls=":")
    ax.set_xlabel("carrier offset from the tuning, kHz (dotted: Nyquist)", color=INK2, fontsize=9)
    ax.set_ylabel("dB", color=INK2)
axs[0].set_xlim(40, 105); axs[0].set_ylim(-12, 1)
axs[1].set_xlim(0, 600); axs[1].set_ylim(-130, 5)
axs[0].legend(loc="lower left", frameon=False, fontsize=9)
fig.suptitle("Whole receive chain at 192 ksps (design)", color=INK, fontsize=12, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0, 1, 0.94))
fig.savefig(os.path.join(HERE, "chain_192k.png"), dpi=120, facecolor=SURF)
print("ok")

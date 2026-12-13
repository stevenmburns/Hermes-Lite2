"""Bode plots, one stage at a time, for markdown/RX384-DSP.md: 75.60's two 384 ksps
receive chains, drawn the way markdown/img/builds/plot_builds.py draws the 192k ones.

  ~/sdr/Hermes-Lite2/.venv/bin/python markdown/img/rx384/plot_384.py

- "10 rx": the usual 384k chain (any number of receivers): CIC 1 R=16, CIC 2 N=6
  R=5 to 960 kHz, then the x2/5 384k FIR (coefs384_n6.txt).
- "5 rx": RX384_DBL, 384k with 5 receivers or fewer: the 192k chain at twice the
  clock rate. CIC 1 R=8, CIC 2 N=6 R=5 to 1.92 MHz, the narrow x2/5 FIR
  (coefsC_n6.txt) to 768 kHz, then the IIR half-band to 384 kHz.

The step plots multiply stage responses, as plot_builds.py does. The alias figures
in the tables come from an exact multirate analysis instead (multirate() below):
it follows each input tone through every decimation and through the x2
interpolation inside the FIR, so it also sees folds at rates that are not
multiples of 384 kHz, which a product of responses misses. For the 10-receiver
chain those folds (at multiples of 960 kHz) are what limit the band.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PB = os.path.join(HERE, "..", "builds", "plot_builds.py")
sys.argv = sys.argv[:1]
src = open(PB).read().split("\nB = builds()")[0]
g = {"__file__": PB, "__name__": "plot_builds"}
exec(compile(src, PB, "exec"), g)
plt, np = g["plt"], g["np"]
cic, fir, taps, Stage, cic_stage = g["cic"], g["fir"], g["taps"], g["Stage"], g["cic_stage"]
axes, phase, db, design_hb, CF = g["axes"], g["phase"], g["db"], g["design_hb"], g["CF"]
SURF, INK, INK2, BLUE, NEWC, ZONE = (g[k] for k in ("SURF", "INK", "INK2", "BLUE", "NEWC", "ZONE"))

RATE, BAND = 384e3, 192e3
F0, F1 = 1e3, 38.4e6
YLIM = (-200, 5)
ADC = 76_800_000

h384 = taps(os.path.join(CF, "coefs384_n6.txt"))
hc = taps(os.path.join(CF, "coefsC_n6.txt"))


def hb_stage(name, fs):
    p = np.unwrap(np.angle(design_hb.response(np.array([1e3, 1.001e3]), fs=fs)))
    tau = -(p[1] - p[0]) / (2 * np.pi * 1.0)
    return Stage(name, lambda f: design_hb.response(f, fs=fs), tau, fs, fs / 2, linear=False)


CHAINS = {
    "10rx": ("75.60 at 384 ksps, 6 to 10 receivers (the usual chain)", [
        cic_stage("1. CIC 1 (N=4, R=16), 76.8 MHz in, 4.8 MHz out", 76.8e6, 16, 4),
        cic_stage("2. CIC 2 (N=6, R=5), 4.8 MHz in, 960 kHz out", 4.8e6, 5, 6),
        Stage(f"3. x2/5 FIR ({len(h384)} taps at 1.92 MHz), 960 kHz in, 384 kHz out",
              lambda f: fir(f, 1.92e6, h384), (len(h384) - 1) / 2 / 1.92e6, 1.92e6, 384e3)]),
    "5rx": ("75.60 at 384 ksps, 1 to 5 receivers (RX384_DBL, double rate)", [
        cic_stage("1. CIC 1 (N=4, R=8), 76.8 MHz in, 9.6 MHz out", 76.8e6, 8, 4),
        cic_stage("2. CIC 2 (N=6, R=5), 9.6 MHz in, 1.92 MHz out", 9.6e6, 5, 6),
        Stage(f"3. x2/5 FIR ({len(hc)} taps at 3.84 MHz), 1.92 MHz in, 768 kHz out",
              lambda f: fir(f, 3.84e6, hc), (len(hc) - 1) / 2 / 3.84e6, 3.84e6, 768e3),
        hb_stage("4. IIR half-band (order 21), 768 kHz in, 384 kHz out", 768e3)]),
}

# Exact multirate description of each chain, for the alias figures.
OPS = {
    "10rx": [("f", 0), ("d", 4_800_000), ("f", 1), ("d", 960_000), ("i", 2, 1_920_000), ("f", 2),
             ("d", 384_000)],
    "5rx": [("f", 0), ("d", 9_600_000), ("f", 1), ("d", 1_920_000), ("i", 2, 3_840_000), ("f", 2),
            ("d", 768_000), ("f", 3), ("d", 384_000)],
}


def wrap(f, fs):
    return (f + fs // 2) % fs - fs // 2


def lut(stage, n=1 << 18):
    fs = stage.fin
    x = np.arange(n) * (fs / n)
    t = np.concatenate([np.abs(stage.resp(x[i:i + 4096])) for i in range(0, n, 4096)])
    return lambda f: t[np.round((np.asarray(f) % fs) / fs * n).astype(np.int64) % n]


def run(ops, luts, F):
    fr = wrap(np.asarray(F, np.int64), ADC); amp = np.ones(len(fr)); src = np.arange(len(fr)); fs = ADC
    for op in ops:
        if op[0] == "f":
            amp = amp * luts[op[1]](fr)
        elif op[0] == "d":
            fs = op[1]; fr = wrap(fr, fs)
        else:
            L, fs_new = op[1], op[2]
            fr = np.concatenate([wrap(fr + m * fs, fs_new) for m in range(L)])
            amp = np.tile(amp, L); src = np.tile(src, L); fs = fs_new
    return fr, amp, src


def multirate(key, step=1000, grid=48_000):
    """Exact: passband gain and worst alias at each output offset 1..192 kHz."""
    luts = [lut(s) for s in CHAINS[key][1]]
    ops = OPS[key]
    f = np.arange(step, int(BAND) + 1, step, dtype=np.int64)
    fr, a, s = run(ops, luts, f)
    hit = fr == f[s]
    gain = np.zeros(len(f)); np.add.at(gain, s[hit], a[hit])
    ks = np.array([k for k in range(-(ADC // 2) // grid, (ADC // 2) // grid + 1) if k != 0])
    F = (f[:, None] + ks[None, :] * grid).ravel(); tgt = np.repeat(f, len(ks))
    keep = np.abs(F) <= ADC // 2; F, tgt = F[keep], tgt[keep]
    fr, a, s = run(ops, luts, F)
    hit = fr == tgt[s]
    worst = np.zeros(len(f)); np.maximum.at(worst, np.searchsorted(f, tgt[s[hit]]), a[hit])
    with np.errstate(divide="ignore"):
        return f, 20 * np.log10(gain / gain[0]), 20 * np.log10(np.maximum(worst, 1e-15) / gain)


def fold_zones(fout):
    """Offsets that fold into +-192 kHz when the rate drops to fout (up to F1)."""
    if fout <= RATE * 1.01:
        return [(BAND, fout + BAND)]
    return [(k * fout - BAND, k * fout + BAND) for k in range(1, int(F1 / fout) + 1)][:40]


def step_plot(title, f, prev, new, fout, path):
    (ha, ta, la), (hb, tb, lb, fin, linear) = prev, new
    fig, am, ap = axes(title)
    for ax in (am, ap):
        for z in fold_zones(fout):
            ax.axvspan(*z, color=ZONE, lw=0)
        for k in range(1, int(F1 / fin) + 1):
            ax.axvline(k * fin, color=NEWC, lw=0.6, ls=":")
        ax.axvline(BAND, color=INK2, lw=0.8, ls=":")
    bends = not linear
    for h, t, c, lab, lw in [(ha, ta, BLUE, la, 1.2), (hb, tb, NEWC, lb, 1.2),
                             (ha * hb, ta + tb, INK, "cascade (sum in dB)", 2.0)]:
        am.plot(f, db(h), color=c, lw=lw, label=lab)
        ph = phase(h, f, t, bends and c != BLUE)
        if bends and c != BLUE:
            ph = np.where(f < RATE, ph, np.nan)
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
    ap.set_xlabel("frequency, Hz from the tuning (log scale; shaded: folds into the +-192 kHz band at "
                  "this stage's decimation; dotted: where the new stage repeats)", color=INK2, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


def passband_plot(path):
    fig, am, ap = axes("75.60 at 384 ksps: the whole chain, 0 to 240 kHz")
    fz = np.linspace(1e3, 240e3, 6000)
    for ax in (am, ap):
        ax.set_xscale("linear")
        ax.axvline(BAND / 1e3, color=INK2, lw=0.8, ls=":")
    for key, col, lw in (("10rx", "#8a8984", 1.6), ("5rx", BLUE, 2.0)):
        title, stages = CHAINS[key]
        h = np.prod([s.resp(fz) for s in stages], axis=0)
        tau = sum(s.delay for s in stages)
        lab = "6 to 10 receivers (usual chain)" if key == "10rx" else "1 to 5 receivers (double rate)"
        am.plot(fz / 1e3, db(h), color=col, lw=lw, label=lab)
        lin = all(s.linear for s in stages)
        ap.plot(fz / 1e3, np.where(db(h) > -60, phase(h, fz, tau, not lin), np.nan), color=col, lw=lw)
    am.axhline(-3, color=INK2, lw=0.8, ls=":")
    am.set_ylim(-20, 1)
    am.set_xlim(0, 240)
    am.legend(loc="lower left", fontsize=8.5, frameon=False, labelcolor=INK2)
    ap.set_ylim(-500, 60)
    ap.set_xlabel("kHz from the tuning (dotted: 192 kHz, the edge of the band at 384 ksps)",
                  color=INK2, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


def alias_plot(path):
    fig, am = plt.subplots(figsize=(9, 3.8), facecolor=SURF)
    am.set_facecolor(SURF)
    am.grid(color=g["GRID"], lw=0.8); am.set_axisbelow(True)
    for sp in ("top", "right"):
        am.spines[sp].set_visible(False)
    am.tick_params(colors=INK2, labelsize=9)
    for key, col, lw in (("10rx", "#8a8984", 1.6), ("5rx", BLUE, 2.0)):
        f, m, al = multirate(key)
        lab = "6 to 10 receivers (usual chain)" if key == "10rx" else "1 to 5 receivers (double rate)"
        am.plot(f / 1e3, al, color=col, lw=lw, label=lab)
    am.axhline(-90, color=INK2, lw=0.8, ls=":")
    am.set_xlim(0, 192); am.set_ylim(-160, 0)
    am.set_title("75.60 at 384 ksps: the worst signal that folds onto each offset", color=INK,
                 fontsize=11, loc="left", fontweight="bold")
    am.set_ylabel("dB relative to an in-band signal", color=INK2)
    am.set_xlabel("output offset, kHz (exact multirate analysis, inputs up to 38.4 MHz; dotted: -90 dB)",
                  color=INK2, fontsize=8.5)
    am.legend(loc="upper left", fontsize=8.5, frameon=False, labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=120, facecolor=SURF)
    plt.close(fig)


if __name__ == "__main__":
    f = np.geomspace(F0, F1, 20000)
    PROBE = [50e3, 100e3, 150e3, 170e3, 182e3, 192e3, 200e3, 220e3, 576e3, 768e3, 960e3]
    for key, (title, stages) in CHAINS.items():
        hs = [s.resp(f) for s in stages]
        for k in range(1, len(stages)):
            prev = (np.prod(hs[:k], axis=0), sum(s.delay for s in stages[:k]),
                    stages[0].name if k == 1 else f"cascade(1..{k})")
            s = stages[k]
            step_plot(f"{title}: steps 1-{k + 1}", f, prev, (hs[k], s.delay, s.name, s.fin, s.linear),
                      s.fout, os.path.join(HERE, f"{key}_step{k + 1}.png"))
        print(f"\n== {title}")
        for s in stages:
            print(f"   {s.name}: delay {s.delay*1e6:.2f} us")
        cols = [db(s.resp(np.array(PROBE))) for s in stages]
        print("   offset  " + "  ".join(f"stage{i+1:d}" for i in range(len(stages))) + "  product")
        for i, fk in enumerate(PROBE):
            print(f"   {fk/1e3:5.0f}k " + " ".join(f"{c[i]:8.2f}" for c in cols) + f" {sum(c[i] for c in cols):8.2f}")
        fo, m, al = multirate(key)
        edge = lambda c: fo[np.argmax(c)] / 1e3 if c.any() else 192.0
        print(f"   exact: -0.5 dB at {edge(m < -0.5):.0f} kHz, -3 dB at {edge(m < -3):.0f} kHz; aliases below "
              f"-60 to {edge(al > -60):.0f}, -80 to {edge(al > -80):.0f}, -90 to {edge(al > -90):.0f} kHz; "
              f"worst alias at 150/170/182/191 kHz: {al[149]:.1f} / {al[169]:.1f} / {al[181]:.1f} / {al[190]:.1f} dB; "
              f"delay {sum(s.delay for s in stages)*1e6:.1f} us")
    passband_plot(os.path.join(HERE, "passbands.png"))
    alias_plot(os.path.join(HERE, "aliases.png"))
    print("ok")

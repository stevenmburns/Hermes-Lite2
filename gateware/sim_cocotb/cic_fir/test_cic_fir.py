"""cic_fir_shared against the bit-exact model (model.py), plus a tone test that
measures the response from the RTL output alone.

RATE (rx_rate: 0 48k, 1 96k, 2 192k, 3 384k) picks the rate for every test except
test_rate_switch. The second CIC is pruned, so its state from an earlier test
does not wash out bit-exactly: run each test in its own simulation from power-up
(run_all.sh does). The RTL starts at R=5 and takes the requested rate at the end
of the first decimation cycle; the model replays that.

Every test checks, for all NS streams and every output:
  * the RTL output equals the model's, once the frame-counter start, the FIR
    phase and the output offset are found (the search must find exactly one),
  * out_strobe comes every 400 x R / 5 clocks (or, across a switch, no sooner
    than 400),
  * out_data does not change in the 2*12+6 clocks after out_strobe, while
    radio.v reads it, and reports how long it actually stays put.
"""

import os

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

import model

NS = int(os.environ.get("NS", "24"))
RATE = int(os.environ.get("RATE", "2"))
# DBL=1: the double-rate 384k mode (RX384_DBL). The DUT gets rate 3 and dbl;
# sample for sample it is the 192k chain on streams 0..9, so RATE must be 2
# (the model's rate) and only those streams are compared.
DBL = os.environ.get("DBL", "0") == "1"
assert not DBL or (RATE == 2 and model.HB and NS >= 20), "DBL=1 needs RATE=2, HB=1, NS >= 20"
NA = 10 if DBL else NS                       # streams compared
DBL_LEAD = 80                                 # DBL: outputs of zero input first
RSEL = model.RATE_RSEL[RATE]
R = model.RSEL_R[RSEL]
HOLD = 2 * 12 + 6
UNITS = (NS + model.UNITS_S - 1) // model.UNITS_S
FS1 = 4.8e6
OLD_GAIN = 64 * 25**4 / 2**19


def pack(col):
    v = 0
    for s, a in enumerate(col):
        v |= (int(a) & 0x3FFFF) << (18 * s)
    return v


async def drive(dut, X, rates=None):
    """Present frame n's inputs during frame n-1, so the strobe1 edge latches them.
    rates: optional per-frame rx_rate, presented with the same timing."""
    dut.x_next.value = pack(X[:, 0])
    if rates is not None:
        dut.rate.value = int(rates[0])
    n = 1
    while n < X.shape[1]:
        await RisingEdge(dut.clk)
        await ReadOnly()
        if int(dut.strobe1.value):
            await RisingEdge(dut.clk)          # this edge latches frame n-1's value
            dut.x_next.value = pack(X[:, n])
            if rates is not None:
                dut.rate.value = int(rates[n])
            n += 1


async def collect(dut, n_out, out, gaps, holds):
    clk = 0
    last = None
    pending = []          # (clock of strobe, value at strobe)
    while len(out) < n_out or pending:
        await RisingEdge(dut.clk)
        await ReadOnly()
        clk += 1
        v = int(dut.dut_data.value)
        still = []
        for (t0, v0) in pending:
            if v != v0:
                holds.append(clk - t0)
            elif clk - t0 < 400:
                still.append((t0, v0))
            else:
                holds.append(400)
        pending = still
        if int(dut.dut_strobe.value) and len(out) < n_out:
            out.append([(v >> (24 * s)) & 0xFFFFFF for s in range(NS)])
            if last is not None:
                gaps.append(clk - last)
            last = clk
            pending.append((clk, v))


def signed24(a):
    a = np.asarray(a, dtype=np.int64)
    return np.where(a >= 1 << 23, a - (1 << 24), a)


def align(X, got, rate_options, skip):
    """Find (c0, d0, offset, schedule) with got[k] == model[k + offset] for stream 0,
    ignoring the first `skip` outputs. rate_options: candidate per-frame rx_rate schedules."""
    g0 = got[:, 0]
    hits = []
    for ri, rates in enumerate(rate_options):
        for c0 in range(5):                    # power-up is R=5
            for q in range(5):
              # the half-band's branch order starts at power-up; in DBL mode
              # the runs before the mode is in force can leave it either way
              for hb0 in ((0, 1) if DBL else (0,)):
                m = model.chain_all(X[:1], c0, q, rates, hb0=hb0)[0][0]
                for off in range(-3, 4):
                    a, b = skip + max(0, -off), skip + max(0, off)
                    n = min(len(g0) - a, len(m) - b)
                    if n > len(g0) - skip - 10 and np.array_equal(g0[a:a + n], m[b:b + n]):
                        hits.append((c0, q, off, ri, a, b, n, hb0))
    return hits


async def run(dut, X, label, rates=None, skip=0, n_out=None, gap_set=None):
    """rates: per-frame rx_rate (None: RATE throughout)."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.dbl.value = 1 if DBL else 0
    if rates is None:
        dut.rate.value = 3 if DBL else RATE
        rate_options = [RATE]
    else:
        # The bench cannot pin the frame on which the RTL sees a change, so try
        # the schedule shifted by a few frames either way.
        rates = np.asarray(rates)
        rate_options = [np.concatenate((np.full(d, rates[0]), rates[:len(rates) - d])) if d >= 0
                        else np.concatenate((rates[-d:], np.full(-d, rates[-1])))
                        for d in range(-2, 3)]
    if DBL:
        # dblm switches on when the first decimation cycle ends; until then lane
        # 1's slots 0..4 integrate streams 10..14, and a pruned CIC never washes
        # that out bit-exactly, and the half-band's first runs (before the mode
        # is in force) leave its IIR state off the model's for about 60 outputs.
        # So 80 outputs of zeros first: every state settles before the data.
        X = np.concatenate((np.zeros((X.shape[0], DBL_LEAD * 25), dtype=np.int64), X), axis=1)
        skip = max(skip, DBL_LEAD)
    if n_out is None:
        n_out = X.shape[1] // (5 * R) * (2 if RATE == 3 else 1) - 3
    out, gaps, holds = [], [], []
    cocotb.start_soon(drive(dut, X, rates))
    await collect(dut, n_out, out, gaps, holds)
    got = signed24(np.array(out))
    if os.environ.get("DUMP"):
        np.save(f"dump_{label.replace(' ', '_')}_X.npy", X)
        np.save(f"dump_{label.replace(' ', '_')}_got.npy", got)
    hits = align(X, got, rate_options, skip)
    # The RTL samples the requested rate only when a decimation cycle ends, so
    # schedule shifts that land on the same boundary give the same output; the
    # phases and offset must still be unique.
    assert len({h[:3] + h[7:] for h in hits}) == 1, f"{label}: expected one alignment, found {hits}"
    c0, q, off, ri, a, b, n, hb0 = hits[0]
    m_all = model.chain_all(X, c0, q, rate_options[ri], NS, hb0=hb0)[0]
    bad = int(np.count_nonzero(got[a:a + n, :NA] != m_all[:NA, b:b + n].T))
    nonzero = int(np.count_nonzero(got[a:a + n, :NA]))
    dut._log.info("%s: %d outputs x %d streams compared, %d mismatches, %d nonzero; "
                  "c0 %d fir phase %d offset %d schedule shift %d; strobe gaps %s; "
                  "out_data held %d..%d clocks after out_strobe",
                  label, n, NA, bad, nonzero, c0, q, off, (ri - 2) if rates is not None else 0,
                  sorted(set(gaps)),
                  min(holds), max(holds))
    assert nonzero > n * NA // 2, "output mostly zero: not exercised"
    assert bad == 0
    if gap_set is None:
        gap_set = {160, 240} if RATE == 3 else {(40 if DBL else 80) * R}
        g = set(gaps[2:])                      # the first outputs are still at R=5
    else:
        g = set(gaps)
    assert g <= gap_set, f"strobe spacing {sorted(set(gaps))}"
    assert min(gaps) >= min(gap_set), f"strobe spacing {min(gaps)} < {min(gap_set)}"
    assert min(holds) >= HOLD, f"out_data changed {min(holds)} clocks after out_strobe"
    return got[a:a + n, :NA]


@cocotb.test()
async def test_full_scale_random(dut):
    rng = np.random.default_rng(1)
    X = rng.integers(-(1 << 17), 1 << 17, size=(NS, 5 * R * 400))
    await run(dut, X, f"full-scale random, R={R}")


@cocotb.test()
async def test_quiet_random(dut):
    rng = np.random.default_rng(2)
    X = rng.integers(-(1 << 9), 1 << 9, size=(NS, 5 * R * 400))
    await run(dut, X, f"quiet random, R={R}")


def worst_case_pattern():
    """A full-scale +-1 input matched to the chain's impulse response (CIC at
    4.8 MHz, then the FIR): sum|g| is 1.7 x the DC gain, so it drives the output
    past +2^23 - 1 (its inverse past -2^23), unlike any sine or square wave."""
    if model.HB and RATE != 3:
        return worst_case_pattern_hb()
    h, _ = model.load_coefs()
    if RATE == 3:                              # the even-tap phase, the larger sum|g|
        h = model.load_coefs384()[0][::2]
    c = np.ones(R)
    for _ in range(model.N2 - 1):
        c = np.convolve(c, np.ones(R))
    up = np.zeros(len(h) * R - (R - 1))
    up[::R] = h
    g = np.convolve(c, up)
    return np.where(g[::-1] >= 0, (1 << 17) - 1, -(1 << 17))


def worst_case_pattern_hb():
    """HB builds below 384k: the chain's impulse response at 4.8 MHz, approximated as
    time-invariant on a 9.6 MHz grid (second CIC, the narrow x2/5 set at 1.92 MHz / k,
    the half-band at 384 kHz / k). sum|g| is 4.3 x the DC gain, so the matched
    pattern saturates the FIR's 28-bit result and the half-band's 24-bit output."""
    import scipy.signal as ss
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hb_iir"))
    from design_hb import B0, B1, BQ
    k = R // 5
    n = 1200
    def branch(bb):
        x = np.zeros(n // 2); x[0] = 1
        for b in bb:
            x = ss.lfilter([b / 2**BQ, 1], [1, b / 2**BQ], x)
        y = np.zeros(n); y[0::2] = x
        return y
    hb = 0.5 * (branch(B0) + np.concatenate(([0.0], branch(B1)[:-1])))
    hc = model.load_coefsC()[0].astype(float)
    c = np.ones(R)
    for _ in range(model.N2 - 1):
        c = np.convolve(c, np.ones(R))
    cu = np.zeros(2 * len(c)); cu[::2] = c
    hu = np.zeros(5 * k * len(hc)); hu[::5 * k] = hc
    bu = np.zeros(25 * k * len(hb)); bu[::25 * k] = hb
    g = np.convolve(np.convolve(cu, hu), bu)[0::2]
    return np.where(g[::-1] >= 0, (1 << 17) - 1, -(1 << 17))


@cocotb.test()
async def test_saturation(dut):
    """Worst-case inputs: the output must clip at both limits exactly as the model does.
    The pattern is rolled per stream, so it meets every decimation phase."""
    nfr = 5 * R * 400
    pat = worst_case_pattern()
    X = np.zeros((NS, nfr), dtype=np.int64)
    # DBL compares streams 0..9 only, and the model saturates only from roll 14
    # on (rolls 20..29 reach both limits), so DBL starts the rolls at 20.
    r0 = 20 if DBL else 0
    for s in range(NS):
        x = np.roll(np.tile(pat, nfr // len(pat) + 2), 37 * (s + r0))[:nfr]
        X[s] = x if s % 2 == 0 else -x - 1
    got = await run(dut, X, f"saturation, R={R}")
    hi = int(np.count_nonzero(got == (1 << 23) - 1))
    lo = int(np.count_nonzero(got == -(1 << 23)))
    dut._log.info("saturation: %d outputs at +2^23-1, %d at -2^23", hi, lo)
    assert hi > 0 and lo > 0, "the output never reached both limits: saturation not exercised"


# Tones on fout/1024 bins (187.5 Hz at 192 kHz), so a 1024-point FFT needs no
# window. Frequencies are given for 192 kHz and scaled by 5/R. The first four
# aliases are FIR images (the first at the stopband edge, fout - 80 kHz); the
# last two are the second CIC's images next to its first null (5 x fout -60 and
# +80 kHz). Those sit near one LSB of the CIC's 18-bit output, so they get
# full-scale inputs and only have to read below -80 dBc and above zero. The
# bit-exact comparison is the real check of the arithmetic; design.py covers
# the response of the whole chain.
PASS_KHZ = [9.375, 30.0, 49.875, 69.9375, 75.0, 79.875]
if model.HB:                                   # idea C: flat to 94 kHz, so test 90 kHz too
    PASS_KHZ = [9.375, 30.0, 49.875, 69.9375, 79.875, 90.0]
ALIAS_KHZ = [112.125, 151.875, 222.0, 324.0, 900.0, 1039.875]


@cocotb.test()
async def test_tones(dut):
    """Stream pair c carries a complex tone; check passband gain and image rejection."""
    if RATE == 3:
        return await tones_384(dut)
    import design
    hq, sh = model.load_coefs()
    sc = 5 / R
    fout, fin = 192e3 * sc, 960e3 * sc
    freqs = [(f * sc, f in PASS_KHZ) for f in (PASS_KHZ + ALIAS_KHZ)][:NA // 2]
    # The half-band rings after a tone starts (an impulse is still -47 dB after
    # 0.4 ms, below -114 dB by 1.6 ms), so HB builds settle for 400 outputs.
    nfr = 5 * R * (1024 + (400 if model.HB else 80))
    t = np.arange(nfr) / FS1
    X = np.zeros((NS, nfr), dtype=np.int64)
    amp = []
    for c, (fk, passband) in enumerate(freqs):
        A = (1 << 16) if passband else (1 << 17) - 1
        amp.append(A)
        ph = 2 * np.pi * fk * 1e3 * t
        X[2 * c] = np.round(A * np.cos(ph))
        X[2 * c + 1] = np.round(A * np.sin(ph))
    got = await run(dut, X, f"tones, R={R}")
    y = got[-1024:]
    assert len(y) == 1024, f"only {len(y)} outputs for the 1024-point FFT"
    failures = []
    n = np.arange(len(hq))
    for c, (fk, passband) in enumerate(freqs):
        z = (y[:, 2 * c] + 1j * y[:, 2 * c + 1]) / (amp[c] * OLD_GAIN)
        Z = np.fft.fft(z) / 1024
        fo = ((fk * 1e3 + fout / 2) % fout) - fout / 2
        k = int(round(fo / (fout / 1024))) % 1024
        lvl = 20 * np.log10(abs(Z[k]) + 1e-20)
        spur = np.abs(Z.copy()); spur[k] = 0
        worst = 20 * np.log10(spur.max() + 1e-20)
        if passband:
            f = fk * 1e3
            if model.HB:
                import designC
                pred = designC.chain_gain_bench(f, R // 5)
            else:
                pred = design.cic(f, R, model.N2, FS1) * abs(np.exp(-2j * np.pi * f / fin * n) @ hq) / 2**sh / design.FIR_GAIN
            pred_db = 20 * np.log10(pred)
            dut._log.info(f"pass  {fk:9.4f} kHz: {lvl:+8.3f} dB (design {pred_db:+.3f}), largest other bin {worst:7.1f} dB")
            if abs(lvl - pred_db) >= 0.02:
                failures.append(f"{fk} kHz gain {lvl:.3f} dB, design {pred_db:.3f}")
            if worst >= -80:
                failures.append(f"{fk} kHz: spur at {worst:.1f} dB")
        else:
            dut._log.info(f"image {fk:9.4f} kHz -> {fo/1e3:+8.3f} kHz: {lvl:7.1f} dBc")
            if lvl >= -80:
                failures.append(f"image of {fk} kHz at {lvl:.1f} dBc")
            if Z[k] == 0:
                # N=6: an image can fall below the output's LSB (about -136 dBc
                # here), and the stream reads exactly zero. Accept that only if
                # the stream was driven; a zero from an undriven stream measured nothing.
                if not np.any(X[2 * c]):
                    failures.append(f"image of {fk} kHz is exactly zero: measured nothing")
                else:
                    dut._log.info(f"image {fk:9.4f} kHz: output exactly zero, below the output LSB")
    assert not failures, "; ".join(failures)


@cocotb.test()
async def test_rate_switch(dut):
    """192k, then 48k, then 96k, then 192k, on random input: every output,
    including those across each switch, must match the model."""
    if DBL:
        return                                 # rate switching is not part of the DBL bench
    rng = np.random.default_rng(3)
    seg = [(2, 5 * 5 * 150), (0, 5 * 20 * 120), (1, 5 * 10 * 120), (2, 5 * 5 * 150)]
    rates = np.concatenate([np.full(nf, r) for r, nf in seg])
    X = rng.integers(-(1 << 17), 1 << 17, size=(NS, len(rates)))
    n_out = sum(nf // (5 * model.RSEL_R[model.RATE_RSEL[r]]) for r, nf in seg) - 6
    await run(dut, X, "rate switch 192k -> 48k -> 96k -> 192k", rates=rates,
              n_out=n_out, gap_set=set(range(400, 1601)))


# 384k: twelve receivers, so twelve tones a run (receivers 5-8 are FIR slot 1, 9-12 slot 2).
# Output bins are 375 Hz. Passband tones (two at the band edges), FIR stopband
# images, and the second CIC's images from 800 and 1040 kHz onto -160 and
# +80 kHz, which no FIR can remove (design384.py: -56 and -83 dBc).
# Each is checked against design384's prediction for that input frequency.
TONES_384 = [(20.25e3, 1 << 16), (159.75e3, 1 << 16), (249.75e3, (1 << 17) - 1),
             (800.25e3, (1 << 17) - 1),
             (-80.25e3, 1 << 16), (-159.75e3, 1 << 16), (380.25e3, (1 << 17) - 1),
             (1040.25e3, (1 << 17) - 1),
             (0.75e3, 1 << 16), (120.75e3, 1 << 16), (-140.25e3, 1 << 16),
             (-1100.25e3, (1 << 17) - 1)]


async def tones_384(dut):
    import design, design384 as d4
    hq, sh = model.load_coefs384()
    nfr = 25 * (512 + 80)
    t = np.arange(nfr) / FS1
    X = np.zeros((NS, nfr), dtype=np.int64)
    for c, (f, A) in enumerate(TONES_384[:NS // 2]):   # one tone per stream pair
        ph = 2 * np.pi * f * t
        X[2 * c] = np.round(A * np.cos(ph))
        X[2 * c + 1] = np.round(A * np.sin(ph))
    got = await run(dut, X, "tones, 384k")
    y = got[-1024:]
    assert len(y) == 1024, f"only {len(y)} outputs for the 1024-point FFT"
    failures = []
    for c, (f, A) in enumerate(TONES_384[:NS // 2]):   # one tone per stream pair
        Z = np.fft.fft((y[:, 2 * c] + 1j * y[:, 2 * c + 1]) / (A * OLD_GAIN)) / 1024
        k = int(np.argmax(np.abs(Z)))
        lvl = 20 * np.log10(abs(Z[k]) + 1e-20)
        fo = np.fft.fftfreq(1024, 1 / 384e3)[k]
        # The bench input is cic_s1's output: second CIC, then the FIR at the
        # tone's place in the 960 kHz stream and its copy 960 kHz up.
        gz = d4.fold(f, d4.FS_CIC2)
        v = np.array([gz, gz + d4.FS_CIC2])
        g = design.cic(f, 5, model.N2, FS1) * d4.fir_resp(hq, sh, v, d4.FS_V, d4.FIR_GAIN * d4.L)
        pred = 20 * np.log10(g.max())
        fo_pred = d4.fold(v[int(np.argmax(g))], 384e3)
        dut._log.info(f"tone {f/1e3:8.3f} kHz -> {fo/1e3:+8.3f} kHz {lvl:+8.2f} dB "
                      f"(design {fo_pred/1e3:+8.3f} kHz {pred:+8.2f} dB)")
        # Below about -95 dBc an image is within a few LSB of the second CIC's
        # 18-bit output (N=6 puts some there), so its level is rounding, not
        # filter: it must only stay below -90 dBc, and may read exactly zero.
        deep = pred < -95
        if deep and (lvl < -90 or not np.any(y[:, 2 * c])):
            continue
        if abs(fo - fo_pred) > 1:
            failures.append(f"{f} Hz landed at {fo} Hz, design {fo_pred}")
        if abs(lvl - pred) > (0.05 if pred > -3 else 1.5):
            failures.append(f"{f} Hz level {lvl:.2f} dB, design {pred:.2f}")
    assert not failures, "; ".join(failures)


@cocotb.test()
async def test_rate_switch_384(dut):
    """192k, 384k, 48k, 384k, 192k on random input: every output must match the model,
    with all receivers live at 384k."""
    if DBL:
        return                                 # rate switching is not part of the DBL bench
    rng = np.random.default_rng(4)
    seg = [(2, 25 * 150), (3, 25 * 150), (0, 100 * 120), (3, 25 * 150), (2, 25 * 150)]
    rates = np.concatenate([np.full(nf, r) for r, nf in seg])
    X = rng.integers(-(1 << 17), 1 << 17, size=(NS, len(rates)))
    n_out = sum(nf // (5 * model.RSEL_R[model.RATE_RSEL[r]]) * (2 if r == 3 else 1) for r, nf in seg) - 6
    await run(dut, X, "rate switch 192k -> 384k -> 48k -> 384k -> 192k", rates=rates,
              n_out=n_out, gap_set=set(range(150, 1601)))

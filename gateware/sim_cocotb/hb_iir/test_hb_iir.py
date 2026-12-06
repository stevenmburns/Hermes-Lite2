"""hb_iir_shared against the bit-exact model (model_hb.py).

Every test drives in_strobe every PERIOD clocks with new in_data for all NS
streams, held until the next strobe, and checks for every stream and output:
  * out_data equals the model's output (no search: the RTL's first input goes
    to branch 0, as the model's does),
  * out_strobe comes after every second in_strobe, and never overrun,
  * the model never needed more than W bits (no internal overflow).
"""
import os

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge

import model_hb as m
from design_hb import B0, B1, BQ

NS = int(os.environ.get("NS", "24"))
IW = 24 + m.F
FS = 384e3


def pack(col):
    v = 0
    for s, a in enumerate(col):
        v |= (int(a) & ((1 << IW) - 1)) << (IW * s)
    return v


def unpack(v):
    out = []
    for s in range(NS):
        x = (v >> (24 * s)) & 0xFFFFFF
        out.append(x - (1 << 24) if x >> 23 else x)
    return out


async def run(dut, U, period=200):
    """U: NS x n inputs. Returns NS x n/2 RTL outputs."""
    cocotb.start_soon(Clock(dut.clock, 13, unit="ns").start())
    dut.in_strobe.value = 0
    dut.bypass.value = 0
    dut.in_data.value = 0
    got = []
    strobes = 0

    async def collect():
        while True:
            await RisingEdge(dut.clock)
            await ReadOnly()
            if int(dut.out_strobe.value):
                got.append((strobes, unpack(int(dut.out_data.value))))

    cocotb.start_soon(collect())
    for _ in range(5):
        await RisingEdge(dut.clock)
    for n in range(U.shape[1]):
        dut.in_data.value = pack(U[:, n])
        dut.in_strobe.value = 1
        await RisingEdge(dut.clock)
        dut.in_strobe.value = 0
        strobes = n + 1
        for _ in range(period - 1):
            await RisingEdge(dut.clock)
    for _ in range(period):
        await RisingEdge(dut.clock)
    assert int(dut.overrun.value) == 0, "in_strobe came during a run"
    # out_strobe after each branch-0 input: strobes 1, 3, 5, ...
    assert [g[0] for g in got] == list(range(1, U.shape[1] + 1, 2)), [g[0] for g in got][:10]
    return np.array([g[1] for g in got]).T


def check(dut, U, Y):
    m.WRAPS[0] = 0
    bad = 0
    for s in range(NS):
        ref = np.array(m.run(U[s]))
        assert len(ref) == Y.shape[1]
        d = np.nonzero(ref != Y[s])[0]
        if len(d):
            bad += 1
            dut._log.error(f"stream {s}: {len(d)} mismatches, first at {d[0]}: rtl {Y[s][d[0]]} model {ref[d[0]]}")
    assert bad == 0
    assert m.WRAPS[0] == 0, f"model overflowed W={m.W} bits {m.WRAPS[0]} times"
    dut._log.info(f"{NS} streams x {Y.shape[1]} outputs bit-exact, no overflow")


FULL = (1 << (IW - 1)) - 1


@cocotb.test()
async def test_full_scale_random(dut):
    rng = np.random.default_rng(1)
    U = rng.integers(-FULL - 1, FULL + 1, (NS, 600))
    check(dut, U, await run(dut, U))


@cocotb.test()
async def test_worst_case(dut):
    """Full-scale inputs whose signs follow the time-reversed impulse response
    to each branch's largest node, the pattern that reaches the peak gain."""
    import scipy.signal as ss
    U = np.zeros((NS, 600), dtype=np.int64)
    for s in range(NS):
        bb = B0 if s % 2 == 0 else B1
        imp = np.zeros(120); imp[0] = 1; x = imp
        for b in bb:
            y = ss.lfilter([b / 2**BQ, 1], [1, b / 2**BQ], x)
            w = x - np.concatenate([[0], y[:-1]])
            x = y
        seq = np.sign(w[::-1]) * FULL * (1 if s % 4 < 2 else -1)
        br = 0 if s % 2 == 0 else 1          # feed the pattern to one branch
        U[s, br::2][:120] = seq[:len(U[s, br::2][:120])]
        U[s, br::2][150:270] = seq
    check(dut, U, await run(dut, U))


@cocotb.test()
async def test_tones(dut):
    """One tone a stream across the band and the stopband; bit-exact, and the
    level of each read from the RTL output."""
    n = 2400
    t = np.arange(n)
    freqs = np.linspace(2e3, 190e3, NS)
    A = 0.5 * FULL
    U = np.array([np.round(A * np.cos(2 * np.pi * f / FS * t + s)) for s, f in enumerate(freqs)]).astype(np.int64)
    Y = await run(dut, U, period=150)
    check(dut, U, Y)
    win = np.hanning(n // 2 - 200)
    for s, f in enumerate(freqs):
        y = Y[s, 200:].astype(float)
        fo = f if f < 96e3 else 192e3 - f          # where it lands at 192k
        ph = np.exp(-2j * np.pi * fo / 192e3 * np.arange(len(y)))
        lvl = 2 * abs(np.sum(y * win * ph)) / win.sum() / (A / 2**m.F)
        dut._log.info(f"tone {f/1e3:6.1f} kHz: {20*np.log10(max(lvl,1e-12)):8.2f} dB")


@cocotb.test()
async def test_quiet_then_zero(dut):
    """Small random input, then zeros: the output must settle to exactly zero."""
    rng = np.random.default_rng(3)
    U = np.zeros((NS, 1200), dtype=np.int64)
    U[:, :400] = rng.integers(-2000, 2000, (NS, 400))
    Y = await run(dut, U)
    check(dut, U, Y)
    tail = Y[:, 400:]
    assert not tail.any(), f"limit cycle: max |y| {np.abs(tail).max()} in the last {tail.shape[1]} outputs"

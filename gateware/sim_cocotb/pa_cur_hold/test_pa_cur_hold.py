"""pa_cur_hold: the reported PA current keeps its pre-key-down value for HOLD_MS (30) msec_pulses after
the drain supply switches on, then follows the live reading. Models the two key-down transients seen on
the bench: a full-scale burst at 2-4 ms (bias LDO, stock 74.2) and at 15-22 ms (drain inrush, bias held on)."""
import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

MS = int(os.environ.get('MS_CLKS', '20'))


async def run_ms(dut, n, cur_fn, t0, log):
    """Advance n milliseconds; cur_fn(ms) sets cur_in each clock; log (ms, cur_out) at each ms start."""
    for k in range(n):
        ms = t0 + k
        for c in range(MS):
            dut.cur_in.value = cur_fn(ms + c / MS)
            dut.msec_pulse.value = 1 if c == MS - 1 else 0
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        log.append((ms + 1, int(dut.cur_out.value)))
    return t0 + n


def bench_current(t, idle=3, steady=700):
    """Current reading t ms after key-down: bursts at 2-4 and 15-22 ms, steady after 25 ms."""
    if 2 <= t < 4 or 15 <= t < 22:
        return 4095
    if t < 6:
        return idle
    return 1500 if t < 25 else steady


@cocotb.test()
async def holds_then_tracks(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit='ns').start())
    dut.drain_on.value = 0; dut.msec_pulse.value = 0; dut.cur_in.value = 3
    log = []
    await run_ms(dut, 5, lambda t: 3, -5, log)           # receive: idle reading 3
    assert log[-1][1] == 3
    dut.drain_on.value = 1                               # key-down
    log = []
    await run_ms(dut, 60, bench_current, 0, log)
    held = [(t, v) for t, v in log if t <= 29]
    live = [(t, v) for t, v in log if t >= 32]
    assert all(v == 3 for _, v in held), f'value changed during the hold: {held}'
    assert all(v == 700 for _, v in live), f'not tracking after the hold: {live}'
    assert max(v for _, v in log) < 4095, 'a full-scale reading got through'
    # Key-up and a second key-down restart the hold from the receive value
    dut.drain_on.value = 0
    log = []
    await run_ms(dut, 10, lambda t: 2, 0, log)
    assert log[-1][1] == 2
    dut.drain_on.value = 1
    log = []
    await run_ms(dut, 40, bench_current, 0, log)
    assert all(v == 2 for t, v in log if t <= 29) and log[-1][1] == 700


@cocotb.test()
async def tracks_without_keydown(dut):
    """In receive the output follows the input one clock later, every clock."""
    cocotb.start_soon(Clock(dut.clk, 10, unit='ns').start())
    dut.drain_on.value = 0; dut.msec_pulse.value = 0
    prev = None
    for n in range(200):
        await FallingEdge(dut.clk)
        if prev is not None:
            assert int(dut.cur_out.value) == prev, (n, int(dut.cur_out.value), prev)
        prev = (n * 37) % 4096
        dut.cur_in.value = prev
        dut.msec_pulse.value = 1 if n % MS == 0 else 0

"""pa_seq: drain first, bias BIAS_DLY ticks after every key-down, drain hang DRAIN_HANG ticks after key-up."""
import os
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

TICK = int(os.environ.get('TICK_CLKS', '8'))   # clocks per 0.25 ms tick
BIAS_DLY, HANG = 11, 200


async def run(dut, ticks, log, tx=None, ok=None):
    """Advance ticks x 0.25 ms; log (clock index, envpa, envbias) every clock, sampled on the falling edge."""
    if tx is not None:
        dut.pa_tx_on.value = tx
    if ok is not None:
        dut.pa_ok.value = ok
    for t in range(ticks):
        for c in range(TICK):
            dut.tick.value = 1 if c == TICK - 1 else 0
            await RisingEdge(dut.clk)
            await FallingEdge(dut.clk)
            log.append((int(dut.pwr_envpa.value), int(dut.pwr_envbias.value)))


def first(log, idx, val, start=0):
    for i in range(start, len(log)):
        if log[i][idx] == val:
            return i
    return None


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit='ns').start())
    dut.pa_tx_on.value = 0; dut.pa_ok.value = 0; dut.tick.value = 0
    await run(dut, 1, [])                          # clear any hang left by the previous test
    log = []
    await run(dut, 4, log, ok=1)
    assert all(e == (0, 0) for e in log), 'idle: drain and bias must be off'
    return log


@cocotb.test()
async def cold_keydown_drain_first(dut):
    log = await setup(dut)
    k = len(log)
    await run(dut, 20, log, tx=1)
    d = first(log, 0, 1, k); b = first(log, 1, 1, k)
    assert d == k, f'drain must switch on with the key (clock {d} vs {k})'
    delay = (b - d) / TICK
    assert BIAS_DLY - 1 <= delay <= BIAS_DLY, f'bias delay {delay} ticks'
    assert all(e[0] == 1 for e in log[d:]), 'drain must stay on while keyed'
    dut._log.info(f'bias after {delay * 0.25:.2f} ms')


@cocotb.test()
async def keyup_hang_and_quick_rekey(dut):
    log = await setup(dut)
    await run(dut, 20, log, tx=1)
    k = len(log)
    await run(dut, 40, log, tx=0)                 # 10 ms gap, inside the hang
    assert all(e == (1, 0) for e in log[k:]), 'gap: bias off at once, drain held on'
    k = len(log)
    await run(dut, 20, log, tx=1)
    assert all(e[0] == 1 for e in log[k:]), 're-key inside the hang: no drain gap'
    delay = (first(log, 1, 1, k) - k) / TICK
    assert BIAS_DLY - 1 <= delay <= BIAS_DLY, f're-key inside the hang: bias still waits, got {delay} ticks'


@cocotb.test()
async def hang_expires_then_rekey_waits(dut):
    log = await setup(dut)
    await run(dut, 20, log, tx=1)
    k = len(log)
    await run(dut, HANG + 10, log, tx=0)
    off = first(log, 0, 0, k)
    hang = (off - k) / TICK
    assert HANG <= hang <= HANG + 1, f'hang {hang} ticks'
    assert all(e[1] == 0 for e in log[k:]), 'bias must stay off in the hang'
    k = len(log)
    await run(dut, 20, log, tx=1)
    delay = (first(log, 1, 1, k) - k) / TICK
    assert BIAS_DLY - 1 <= delay <= BIAS_DLY, f'cold again: bias delay {delay} ticks'
    dut._log.info(f'hang {hang * 0.25:.2f} ms')


@cocotb.test()
async def pa_ok_drop_cuts_hang(dut):
    log = await setup(dut)
    await run(dut, 20, log, tx=1)
    await run(dut, 4, log, tx=0)
    k = len(log)
    await run(dut, 2, log, ok=0)
    assert log[k] == (0, 0), 'pa_ok low must end the hang on the next clock'
    assert all(e == (0, 0) for e in log[k:])

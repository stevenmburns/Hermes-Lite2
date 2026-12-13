# The HL2 receive chain on PolarFire SoC

A design-exploration study, not a board build. It asks whether the
Hermes-Lite 2's receive DSP would fit a PolarFire SoC, and which one, for a
board that puts an AD9866 and a PolarFire SoC (with DDR) together. Nothing here
is tied to a board: the top has no pin constraints, and the tools place the
pins.

The design is the 75.50 release (`hl2b5up_cicfir12_hb`): 12 receivers, no
transmitter, 192 ksps, flat to 94 kHz. That is the NCO and mixer pairs at
153.6 MHz, the CICs, the shared x2/5 FIR and the IIR half-band, all from
`../rtl`. Only the network and protocol side of the HL2 is left out: the
receivers' output stream comes out on pins, where a real board would hand it to
a FIFO and the DMA to the processor.

## What is here

| Path | What it is |
|---|---|
| `rtl/pf_rx_top.v` | The top: a PolarFire PLL (76.8 MHz in; clk and clk_2x out), the ADC input register, a byte-wide command loader, `radio.v` with NR receivers, and the output stream. |
| `libero/build.tcl` | Libero: project, PLL core, synthesis, place and route, timing. |
| `libero/radio_logic.sed` | Declares `radio.v`'s untyped outputs as `logic` in the build's copy (see below). |
| `Makefile` | `make pnr` on the Libero machine, or `make remote` from another one. |
| `tools/report.py` | One build's resources and timing, as a table or a CSV line. |
| `sim/` | The `many_rx` receive tests against this top, and a bit-for-bit comparison with the HL2 bench. |

## Building

On the machine with Libero (the free licence offers MPFS025T, MPFS095T and
MPFS160T only):

    make pnr                              # MPFS095T (the Discovery Kit's die), NR=12
    make pnr NR=8
    make pnr DIE=MPFS160T PKG=FCVG484

From another machine: `make remote BUILD_HOST=skylake TARGET=pnr NR=12` copies
`gateware/rtl` and this directory there and runs the build.

The HL2 sources are used as they are, with three differences, all only in the
build directory:

- **`radio.v` is a copy whose untyped outputs are declared `logic`.** It drives
  several outputs from `always` blocks; Quartus accepts that on a net, Libero's
  parser does not.
- **The 75.50 macros are written at the top of a generated `hl2_rx.v`, which
  `include`s every source.** Libero's own parser chooses the files Synplify
  gets, and it knows no macros but those in the source, so given the files one
  by one it leaves out `cic_fir_shared` and `hb_iir_shared`.
- **`USE_ALTSYNCRAM` is not defined.** The NCO's coarse ROM is then the
  behavioral one, read from `sincos_coarse.txt` (the same 256 words as the
  Quartus build's `sincos_coarse.mif`). `sincos.v` already registers the
  address for that version, so the ROM's latency is the same.

The router repairs hold (`REPAIR_MIN_DELAY`): without it the clk to clk_2x
crossings into the NCOs miss hold by up to 0.3 ns.

## Simulation

    cd sim
    make              # the four many_rx receive tests, NR=12
    make compare      # bit for bit against sim_cocotb/many_rx

`make` runs `sim_cocotb/many_rx/test_many_rx.py`, unchanged, against
`tb_pf_rx.sv`. That testbench presents `tb_many_rx`'s interface and puts the
PolarFire top behind it: the PLL model, the byte-wide command loader and the
behavioral ROM. Its reset is delayed seven clocks to match the loader's delay,
so the last frequency command still lands before reset ends.

`make compare` takes `test_cross_build_capture`'s two captures (a tone near
every channel, plus noise) from the HL2 bench and from this one, and
`compare_builds.py` requires them to be bit-identical. For it the top is built
with `PF_RX_CMD_PORTS`, a simulation-only direct command port, and reset is not
delayed. The radio's decimation counters run from power-up and are never
reset, so a run whose reset ends seven clocks later samples the signal 91 ns
later (gain 1, a phase that grows with frequency, residual -41 dB): not the
same bits, though nothing is wrong.

## Results

Libero SoC 2026.1, speed grade -1, extended temperature range, after place and
route. Timing is SmartTime's multi-corner analysis (slow and fast corners, low
and high temperature); "met" is setup and hold at every corner.

| Die (package) | NR | 4LUT | DFF | Math (18x18) | LSRAM | uSRAM | Slack clk / clk_2x (ns) |
|---|---|---|---|---|---|---|---|
| MPFS095T (FCSG325) | 4 | 5,394 (5.8%) | 5,921 (6.3%) | 24 (8.2%) | 5 (1.6%) | 48 (5.5%) | 2.58 / 2.86, met |
| MPFS095T (FCSG325) | 8 | 9,578 (10.2%) | 10,537 (11.3%) | 38 (13.0%) | 13 (4.2%) | 65 (7.4%) | 2.69 / 2.66, met |
| MPFS095T (FCSG325) | 12 | 13,457 (14.4%) | 14,944 (16.0%) | 56 (19.2%) | 20 (6.5%) | 59 (6.7%) | 2.50 / 2.67, met |
| MPFS160T (FCVG484) | 12 | 13,457 (8.4%) | 14,944 (9.3%) | 56 (11.2%) | 20 (3.8%) | 59 (3.9%) | 2.56 / 2.81, met |

Rerun at hl2-dev 447bb62 (75.50 plus the 75.51 centre-spike fix and the
75.60 merges, whose RX384_DBL changes this build does not enable), MPFS095T,
NR=12: 13,317 4LUTs (14.2%), 14,944 DFFs, 56 math blocks, 20 LSRAM, 59 uSRAM;
worst setup slack 1.91 ns on clk and 2.74 ns on clk_2x, setup and hold met at
every corner. The simulation still passes and matches the HL2 bench bit for bit.

clk is 76.8 MHz (13.02 ns) and clk_2x 153.6 MHz (6.51 ns). The MPFS095T has
93,516 4LUTs and DFFs, 292 math blocks, 308 LSRAM and 876 uSRAM blocks.

- **The whole 75.50 receive chain takes under a fifth of the Discovery Kit's
  MPFS095T.** The scarcest resource is math blocks (19%), then DFFs (16%).
- **Each receiver costs about 1,000 4LUTs, 1,150 DFFs and 4 to 5 math blocks**
  (from the 4, 8 and 12-receiver builds). uSRAM does not grow in step: Synplify
  maps the small memories differently from build to build.
- **Timing is comfortable.** The worst setup slack is about 2.5 ns on both
  clocks, at every size and on both dies. The larger die changes nothing but
  the percentages.
- 52 of the package's 80 fabric I/Os are this test top's pins, not a real
  board's.

## Next

- The channelizer (cwskim's `fabric/channelizer`) beside the receivers, to see
  what the whole receive path takes.
- The transmit path: the 75.2x TX builds' interpolator and NCO upconverter.
- The AD9866's own pin interface, and a pin plan once a package is chosen.

# Key-down surge: bleeder, B109 at 10 nF, and drain-first sequencing

Bench notes, 28 December 2026. Steve KK7KNB, with analysis by Claude Code. Follows [Keydown-Capfix-Results.md](Keydown-Capfix-Results.md), which left a smaller spike on CW elements re-keyed soon after the last one.

Summary:

- **Two more hardware changes:** B109 from 4.7 nF to 10 nF (TI's recommended value), and a 2.2 kΩ bleeder across C88, the bias regulator's 10 µF output capacitor. The bleeder empties C88 between elements in a few tens of milliseconds instead of a few hundred.
- **With these and the B97/B105 change, stock 74.2 and 75.24 are clean unless an element is re-keyed within about 30 ms.** The first element after idle has no spike. A second element at 60 ms or more out of transmit draws only the normal bias current. Before the bleeder it peaked at 2.1 A at the same gap.
- **What's left at short gaps, 0.6–1.1 A at 9–17 ms, comes from a gate bump I hadn't accounted for.** It arrives with every key-down, even with no drain step. My best guess is the driver amplifier's supply switching on, coupled to the gate through B99; that's not yet proven. The bias regulator restarting now overshoots by only about 0.1 V, which is too little to matter.
- **A test build, 75.92, removes the rest at the gaps tested.** It brings the drain up first, enables the bias 2.5 ms after every key-down, and holds the drain on for 50 ms after key-up. From 10 to 108 ms out of transmit the gate never went above its normal bias, and the current never above the normal bias current. Pre-release: [v75.92-biasdelay](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.92-biasdelay).
- **No 4095 PA-current readings** on any build, at drive 0 or at 5 W. **The transmit spectrum is unchanged** from the 30 November baselines on all nine bands, at drive 0 and at 5 W.

![Second-element PA current peak against time out of transmit: the stock board, B109 only, B109 + B97/B105, and the board as it is now on 74.2, 75.24 and 75.92](images/keydown_surge4/bleeder_gap_sweep.png)

The dashed lines are the board's earlier states, from the earlier pages: stock, then B109 4.7 nF, then B109 + B97/B105 10 nF. The solid lines are the board as it is now, on three builds. The stock and B109-only boards sit at the current-sense amplifier's clamp near 3 A at every gap, so their true peaks are higher.

Each point is one pair of 40 ms CW elements. The x axis is how long EXTTR was high (out of transmit) before the second element. The radio holds transmit for about 44 ms after each element at the default latency and hang, so a "100 ms" keying gap is about 60 ms out of transmit. The 24 December page's "second element, 100 ms later" was in fact about 59 ms out of transmit.

## The changes

| Part | Was (24 Dec) | Now | Why |
|---|---|---|---|
| B109 | 4.7 nF (stock 0.1 µF) | 10 nF | TI's recommended value for the LP2985 (U19) bypass pin: a slower, quieter start, which reduces any restart overshoot |
| across C88 | nothing | 2.2 kΩ, 1/4 W axial | bleeds +VBIAS down between elements; time constant about 22 ms against about 150 ms before |
| B97, B105 | 10 nF C0G | unchanged | |

The bleeder draws 4.5 mA (about 45 mW) from the bias regulator, and only in transmit: the regulator is off in receive. The bias voltage itself doesn't change.

The first dit stays on time with B109 at 10 nF. +VBIAS reaches 10 V about 5 ms after the regulator is enabled, and RF starts about 20 ms after key-down.

## What +VBIAS does now

For the last session I moved one scope channel to C88 pad 1 (+VBIAS):

| Out of transmit before element 2 | +VBIAS at key-down (75.24) | Overshoot when the regulator restarts |
|---|---|---|
| 15 ms | 3.7 V | +0.06 V |
| 27 ms | 2.2 V | +0.09 V |
| 63 ms | 0.6 V | +0.10 V |
| 104 ms | 0.17 V | +0.10 V |

Without the bleeder, +VBIAS would still be at about 6 to 7 V after 60 ms. The restart overshoot is about 1 % of 10 V, which moves the gate by about 0.03 V. On 24 December I blamed part of the residual on this overshoot; with B109 at 10 nF and the bleeder, it's negligible.

## The key-down gate bump

![A re-key about 15 ms after the last element on 75.24, 75.91 and 75.92: +VBIAS, Q3 gate and PA current](images/keydown_surge4/bleeder_rekey_zoom.png)

The 75.92 column, on the right, shows the gate with no drain step and no bias yet:
- the drain is still up from the hang;
- the bias isn't enabled until 2.5 ms.

Even so, the gate rises about 0.75 V in the first 0.75 ms. It then swings about 0.35 V below where it started by 2.5 ms. The first element after idle shows the same shape on top of the drain kick: the gate reaches about 1.0 V at 1 ms, then −0.06 V at 2 ms.

My best guess, not yet proven: the driver op-amp's supply (+VOP, which switches with transmit) coming up and moving the driver's output. The driver couples to the gate through B99, 0.1 µF. That cap is ten times B97, so a small step on the driver side reaches the gate almost undivided.

How each build meets the bump:
- **74.2 and 75.24** enable the bias at key-down. On a re-key within about 30 ms, C88 still holds a few volts, so +VBIAS jumps to 9 V within 0.1 ms. The gate rides the bump up to 3.1–3.2 V, and the PA conducts for about 0.5 ms.
- **75.91** enabled the bias at once inside its drain hang, so it met the same bump. It does better than 75.24 only because there's no drain step.
- **75.92** waits 2.5 ms after every key-down. By then the bump has swung negative, and the gate climbs smoothly to 2.87 V.

## Results

Drive 0, 40 m. Gate peak / current peak on the second element (normal bias: 2.87 V, 0.20 A).

| Out of transmit | 74.2 | 75.24 | 75.91 | 75.92 |
|---|---|---|---|---|
| 9–10 ms | 3.21 V / 1.12 A | | | 2.87 V / 0.20 A |
| 13–17 ms | 3.08 V / 0.59 A | 3.11 V / 0.73 A | 3.01 V / 0.48 A, 2.96 V / 0.35 A | 2.87–2.88 V / 0.20 A |
| 22–31 ms | 2.96 V / 0.30 A | 2.98 V / 0.37 A | 2.87 V / 0.20 A | 2.88 V / 0.20 A |
| 63–108 ms | 2.88 V / 0.20 A | 2.88 V / 0.20 A | 2.87 V / 0.20 A | 2.88 V / 0.20 A |
| First element after idle | 2.88 V / 0.64 A | 2.87 V / 0.65 A | 2.87 V / 0.65 A | 2.87 V / 0.62 A |

The 0.6 A on the first element is the blip at the very start of the drain ramp: the drain-side capacitors charging through the current-sense resistor, as on 24 December.

**Telemetry** (10 key-downs, 0.3 s on / 1 s off, 40 m):

| | 74.2 | 75.91 | 75.92 |
|---|---|---|---|
| 4095 readings, drive 0 | 0 | 0 | 0 |
| 4095 readings, 5 W | | 0 | 0 |
| First key: forward power at 50 ms, drive 0 (steady ≈ 547) | 529 | 527 | 531 |
| Highest reading, drive 0 | 821 | 666 | 674 |

**5 W** (drive 15): 75.91 and 75.92 give the same pair results as at drive 0. The first element shows the 0.63–0.70 A blip; the second element at 13, 62 and 68 ms out of transmit draws 0.15–0.20 A. Steady forward power is 1655–1667 counts, about 1 % below the stock-board 1672–1680.

## Transmit spectrum

tx_test with a 3 kHz tone and traces, on all nine bands, box closed, into the tinySA through the 40 dB pad. Compared with the 30 November baselines from the same board before any hardware change: 74.2 and 75.19, which has the same TX chain as 75.24.

| | Drive 0 (iq 0.5) | 5 W (drive 15, iq 0.9) |
|---|---|---|
| Tone level, 75.24 and 75.92 vs baseline | within 0.5 dB | within 0.5 dB (4.1–6.4 W out) |
| Opposite sideband | −58 to −63 dBc (baseline −58 to −64) | −49 to −52.5 dBc (baseline −50.5 to −52) |
| Images at ±48/96 kHz | −62 to −68 dBc (baseline −62 to −68) | −62 to −67 dBc (baseline −61 to −66.5) |
| Wide-span spurs and median floor | within about 2–3 dB | within about 2–3 dB |
| Carrier | −58.5 to −62 dBc | −53.5 to −56.5 dBc; the 74.2 baseline had −38.5 to −42 on 40, 15, 12 and 10 m |

The carrier difference is DC offset in the TX path. It varies from run to run, so I'd read it as "no worse", not as an improvement. The bleeder and the new B109 add no visible noise or spurs.

## Recommendations

- **Caps plus bleeder** (B97/B105 10 nF C0G, B109 10 nF, 2.2 kΩ across C88): fixes the first dit and the surge for SSB, FT8/FT4 and CW with a break-in hang of about 30 ms or more, on stock 74.2 or 75.24.
- **For faster break-in (re-keys within about 30 ms), add 75.92.** It also works on a stock board, where it keys no worse than 74.2. It needs the caps to remove the spike, though: with stock 0.1 µF in B97/B105 the drain kick alone lifts the gates to about 3.5 V.
- **This is not yet a full-QSK result.** Everything here ran at the default 20 ms latency and 12 ms PTT hang, which hold transmit for about 44 ms after each element; the short gaps came from long keying gaps, not from QSK settings. Untested so far:
  - low latency with no hang;
  - gaps under 10 ms;
  - strings of dits at speed.

  With latency under about 8 ms, RF on a cold first element could start before the bias has settled: 75.92 waits 2.5 ms, then the bias takes about 5 ms to rise.
- **75.91** was an intermediate step and isn't released. 75.92 supersedes it.

## Open questions

- **The source of the gate bump.** Probing +VOP and the driver side of B99 at key-down should confirm or rule out the driver supply; that's planned for the next scope session.
- **QSK settings.** 75.92 at 6–10 ms latency, no hang, dits at 25–40 wpm: current spikes, first-dit clipping and RF overshoot.
- **Quiescent current up about 30 %** since 17 December (24 December page). Not re-checked this session.
- **Other boards.** All of this is one HL2.

## How it was measured

- **Board and setup:**
  - the same HL2 build 9 as before, with the changes above;
  - 40 m, drive 0 (about 0.15 W) and drive 15 (5 W) into a 40 dB pad;
  - 20 ms latency, CW keyed from software through the I/Q stream: two 40 ms elements per capture.
- **Scope:** Rigol DS1054Z, grounds at CN1 pin 2.
  - First pass: CH1 EXTTR, CH2 +VPA at DB14, CH3 INA199 output (A = V / 2), CH4 Q3 gate at R92 pad 2.
  - Second pass: CH2 moved to +VBIAS at C88 pad 1. All the gap data above comes from this pass.
- **Telemetry:** status frames at 384 ksps.
- **Builds:**
  - stock 74.2 (883a338);
  - 75.24 ([v75.24-cicfir12tx](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.24-cicfir12tx), 1142647);
  - 75.91 (7ff3d3c, not released);
  - 75.92 ([v75.92-biasdelay](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.92-biasdelay), 5c10e6b; branch `test/bias-delay-7592`, with a cocotb bench for the sequencer in `gateware/sim_cocotb/pa_seq`).

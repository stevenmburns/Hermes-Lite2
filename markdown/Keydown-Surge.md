# What the PA does at key-down

Bench notes, 15 December 2026. Steve KK7KNB, with analysis by Claude Code.

**Follow-up (16–17 December):** [Keydown-Surge-Followup.md](Keydown-Surge-Followup.md) covers the drain regulator stress from holding the bias on, a drain-on test build (75.90), the B109 and B97/B105 capacitor changes, and corrections to this page.

Every time the HL2 starts transmitting, the PA drain supply switches on. For a few milliseconds the two LDMOS transistors together conduct several amps with no RF.

- **Stock 74.2:** this lasts about 1.5 ms. It is the PA current reading of 4095 that Dalton W5EIM reported 2 to 3 ms after a transmit request, so that reading is real current, not a meter fault.
- **Builds that keep the bias on between overs** (the first-dit fix, in 75.2x and the corrected 74.4): it lasts about 18 ms and carries about five times the energy.
- **Dalton's forward/reverse jump** (3600–4045 at the same moment) is not explained here. It did not reproduce on this bench at 0.15 W or 5 W.

| Per key-down, drive 0, 40 m | Stock 74.2 (bias off between overs) | Bias held on (corrected 74.4, 75.2x) |
|---|---|---|
| Drain supply reaches 8 V | 1.2 ms | 17–18 ms |
| Time above 1 A | 1.3 ms | 10.8 ms |
| Peak current | 4.2 A | 4.5 A |
| Energy into the PA, first 20 ms | ≈ 31 mJ | ≈ 156 mJ |
| Current reading pinned at 4095 | ≈ 1 ms | ≈ 5 ms |
| Which elements | every element | every element after ≥ 20 ms out of transmit |

## The parts involved

From the HL2 build 9 schematic (pages 2, 6 and 7):

- **Drain supply:** U8, an ST1S10 switching regulator from 12 V, set to 8.0 V by R19 16.2k / R46 1.8k. The gateware enables it at key-down (`pwr_envpa`). It has 110 µF on its output (C28–C32).
- **Current sense:** R123, 0.04 Ω, between the drain supply and the PA, with about 26 µF on the PA side (C92, C144–C147). U14, an INA199 with a gain of 50, reads across it and feeds the MAX11613 ADC through a 270 Ω / 1 kΩ divider. U14 is powered from the drain supply itself.
- **PA:** T3 feeds the drains of Q3 and Q4. Each LDMOS has a feedback link from drain to gate: B97 0.1 µF + R92 270 Ω for Q3, B105 + R99 for Q4.
- **Gate bias:** the LP2985 regulator (U19) through 27k from +VBIAS and 9.1k to the MCP4662 per gate (the 10k to ground, R128/R129, and the bias-node caps B104/B107 are not fitted; corrected in the follow-up). On 74.2 it is on only in transmit; with the bias fix it is on whenever the PA is enabled (`pwr_envbias = ~vna & pa_enable & temp_enabletx`).

## One key-down, measured

Each column is one build, keyed after a long idle. The rows share a time axis that starts when the radio enters transmit (EXTTR). Current is shown two ways: from the voltage across the shunt (solid) and from the radio's own INA199 sensor (dashed). The dotted line in the current row is the radio's full-scale reading: 2.1 A gives 4095. RF starts at 20 ms with the default latency.

![Drain supply, Q3 gate and PA current for stock 74.2 and a bias-held build, 0 to 25 ms after key-down](images/keydown_surge/keydown_multiples.png)

### Stock 74.2: a short kick

1. The gateware turns on the drain supply and the bias regulator together. The gate starts at 0 V.
2. With nothing biased, the drain supply rises from 0 to 8 V in about 1.2 ms.
3. That fast rise couples through B97 and R92 onto the gate and lifts it to 3.5 V, above the LDMOS threshold. The PA conducts 3–4 A while the drain is still rising.
4. When the drain stops rising, the gate falls back. Below about 2.5–3 V the current stops, roughly 1.5 ms after key-down. The radio reads the sensor over I2C, so it reports this a millisecond or two later.
5. The bias then creeps up slowly. That slow bias is what clips the first dit on 74.2.

### Bias held on: a long struggle, then the same kick

1. Before key-down the gate already sits at bias, 2.86 V, and the drain is at 0 V. With the bias on and the drain supply off, the PA itself emptied the supply.
2. The drain supply turns on into a PA that conducts as soon as it sees any drain voltage. From 2 to 12 ms the drain creeps from 0.7 to 3 V, with about 0.7 A flowing on average.
3. At about 12.5 ms the drain passes 3 V and the supply suddenly delivers full current. The drain climbs to 8 V in about 5 ms, the same drain-to-gate kick lifts the gate to 3.5 V, and the PA draws 3–4.5 A.
4. The drain settles at about 17.5 ms, the gate returns to bias, and the current settles at its normal 0.34 A just as RF starts.

## Why the drain supply stalls below 3 V

The ST1S10 datasheet (section 5.8.4) describes a dynamic short-circuit protection that watches the feedback pin. If the output pulls the feedback pin below 0.3 V, the regulator shuts off for a few hundred microseconds, turns on briefly, and repeats. On the HL2 the 16.2k / 1.8k divider puts 0.3 V on the feedback pin when the drain supply is at 0.3 × 10 = **3.0 V**, which is exactly where the slow start ends. The regulator's own soft start is only 275 µs, and its switch current limit is 5 A.

So with a biased PA as the load, the regulator treats the start-up as a short circuit. It sends bursts of current, the PA drains them away in the pauses, and the supply climbs only slowly. Once the supply passes 3 V the protection lets go and the regulator delivers its full current.

![Drain supply and PA current from 5.5 to 7.5 ms on the bias-held build, showing bursts about every 235 µs](images/keydown_surge/shelf_bursts.png)

Each burst lifts the drain by about 1 V and pushes about 3 A through the PA. The bursts repeat about every 235 µs. The datasheet gives 130 µs on / 288 µs off as typical for this protection, so the exact mode is not confirmed.

## Not just the first dit

On 74.2 the gate is still partly biased at the next element, so the obvious question is whether the bias-held builds only suffer on the first dit. The difference is the drain supply. Pairs of 40 ms elements were keyed with gaps of 60, 100 and 200 ms, and the second element was measured.

- **Stock 74.2:** when transmit drops, the bias regulator switches off too. The gate falls below threshold within a few milliseconds, the PA stops conducting, and the drain supply keeps 4–5 V. The next element starts from there and gets the short kick.
- **Bias held on:** the gate stays at bias, so the PA keeps conducting and empties the drain supply: to 1.3 V after 22 ms out of transmit, and to 0 V after 60 ms. The next element repeats the whole slow start.

![Time for the drain supply to reach 8 V at the second element, by time out of transmit, for both builds](images/keydown_surge/second_element.png)

At 30 wpm with 20 ms latency the radio drops out of transmit for only about 2 ms between elements, so neither build empties the supply within a fast string.

## Is the current sensor telling the truth?

The INA199 is powered from the drain supply it measures, so it is unpowered between overs and starved during the slow start. Its output was compared with the current from the shunt drop in 0.1 ms steps over the first 25 ms. It never read more than 0.27 A above the real current; every anomaly makes it read low.

| Window | Real current (shunt drop) | Sensor reading | Why they differ |
|---|---|---|---|
| 74.2, 0–2 ms | mean 2.0 A, peak ≈ 4 A | mean 1.6 A, max 3.0 A | output stops near 6 V (≈ 3 A) |
| 74.2, after 2 ms | 0 | 0 | agrees |
| Bias held, 0–2 ms | mean 0.55 A | 0 | sensor has no supply yet |
| Bias held, 2–12 ms | mean 0.71 A, bursts to ≈ 3 A | mean 0.50 A, max 1.1 A | output can't rise above its own 1–3 V supply |
| Bias held, 12–18 ms | mean 3.3 A, peak 4.5 A | mean 2.4 A, max 3.0 A | output stops near 6 V (≈ 3 A) |
| Bias held, 18–25 ms | 0.61 A | 0.58 A | agrees |

The three sensor problems:

1. **No supply before key-down.** It reads 0 whatever flows, so on the bias-held build it misses the regulator's first pulses.
2. **Supply below its 2.7 V minimum during the slow start.** Its output can't swing above its own supply, so it cuts off the tops of the 3 A bursts. The average is low but roughly right.
3. **Output stuck near 6 V during the big surge.** Probably held there by the ADC's input protection through R108: 6 V on the sensor puts the ADC input well above its 3.3 V supply. On this board that overload didn't disturb the other ADC channels.

For the radio's display none of this changes the picture. The ADC reads 4095 from 2.1 A upward, so under-reading above that is invisible, and below it the radio shows less current than flows, never more. Every 4095 corresponds to at least 2.1 A of real current.

The one possible link to Dalton's forward/reverse jump is problem 3, which over-drives an ADC input in the same scan as forward and reverse. On this board reverse stayed normal (never above 8 counts), so that is only a lead.

## What this means

- **The 4095 reading is real current.** Hiding it in the display would hide a real event; it wouldn't change what the PA does.
- **RF is not affected at the default 20 ms latency.** The surge ends at 17–18 ms, just before RF starts. With 10 ms latency RF starts in the middle of the slow start, which matches the 4 dB leading-edge overshoot measured on 1 December.
- **Is it harmful?** About 156 mJ per key-down on the bias-held builds, peaking near 25 W across the two LDMOS for a few milliseconds. That is modest for these parts as a pulse, but it happens with no RF, on every element of slow CW, and it holds the drain regulator in its short-circuit mode for about 10 ms each time.

## Can the transistors take it?

The HL2 BOM uses two Mitsubishi RD15HVF1. The measured current is the total for both. They share one drain supply through T3 and get the same gate kick (B97/R92 and B105/R99), so each carries roughly half: about 1.5–2.3 A at the peak. Only Q3's gate was probed, so the even split is an assumption.

| RD15HVF1 rating (Mitsubishi datasheet) | Rev. 2, Apr 2004 | Aug 2017 | Measured here, per transistor |
|---|---|---|---|
| Drain current, absolute max | 4 A | 4 A | ≈ 1.5–2.3 A peak (half of 3–4.5 A) |
| Channel dissipation (Tc = 25 °C) | 48 W | 48 W | ≈ 12 W peak, for a few ms |
| Thermal resistance, junction to case | 2.6 °C/W | 2.6 °C/W | |
| Channel temperature, max | 150 °C | 150 °C | |
| Drain to source voltage | 30 V | 30 V | ≤ 8 V during the surge |
| Gate to source voltage | ±20 V | −5 to +10 V | 0 to 3.5 V |
| Gate threshold (Vds 12 V, Ids 1 mA) | 1.5–2.5 V | 2.8–3.8 V | bias at 2.86 V gives ≈ 0.11 A each |

- **Within the ratings, with margin.** About half the 4 A limit and a quarter of the dissipation rating, for milliseconds.
- **The gate voltages fit the 2004 curve.** Its typical transfer curve gives roughly 1.5–2 A at 3.5 V and well under 1 A near 2.9 V, close to what was measured. The 2017 datasheet's typical curve doesn't conduct until about 4 V, so parts differ a lot between lots.
- **That spread matters for 74.2, less for the bias-held builds.** On 74.2 the kick takes the gate from 0 to about 3.5 V whatever the part, so a higher-threshold transistor conducts less, or not at all. With the bias held on, each board's bias is set for its own transistors, and the kick adds about 0.6 V on top, so the current should be similar on every board.
- **The split may not be even.** If Q3 and Q4 have different thresholds, one takes more than half. At a 4.5 A total peak, a very uneven pair could briefly put one transistor near its 4 A rating. Not measured.

## Discussion

Options, not recommendations:

- **Leave it as it is** and find out whether the longer surge causes any real problem: transistor wear over many thousands of key-downs, stress on the drain regulator from repeated short-circuit cycling, or anything users can see or hear. The surge is within the transistors' ratings and doesn't touch RF at the default latency.
- **Keep the drain supply on whenever the bias is on** (gateware: drive `pwr_envpa` like `pwr_envbias`). No ramp at key-down, so no surge and no slow start. Cost: the PA idles at about 0.23 A whenever it is enabled, including receive, and the drain is up during receive (receive noise not yet checked).
- **Switch the bias with transmit again, but start it faster** (hardware: a 10 nF bypass cap on B109, the LP2985 datasheet value, instead of 0.1 µF). Keeps 74.2's short kick and should still fix the first dit. Not yet tried.
- **Power the current sensor from an always-on rail** (hardware: lift U14 pin 3 off the drain supply). Fixes only the sensor's behaviour below 2.7 V, not the surge.

## How it was measured

- One HL2 build 9 board, case open, drive 0 (about 0.15 W), 40 m, into a 40 dB pad. Keyed from software: MOX for single key-downs, CW through the I/Q stream for the pairs. Default 20 ms latency.
- Rigol DS1054Z, ×10 probes, all four grounds at the JTAG header (CN1 pin 2). Channels: EXTTR on the RCA jack (trigger), drain supply at DB14 pad 1, INA199 output at the via beside J23, and either the PA side of the shunt at B101 pad 2 or the Q3 gate at R92 pad 2.
- Drain, gate and current come from separate captures of the same event, which repeated within a few millivolts.
- Shunt current is the voltage between DB14 and B101 after removing the probe mismatch, scaled by the 52 mΩ path resistance (shunt plus traces) found at the settled 0.34 A. With both probes on DB14 the mismatch was under 10 mV (about 0.2 A) after the first quarter-millisecond. Because the scale comes from the sensor's settled reading, the two current measurements are not fully independent in scale; their timing and shape are.
- Builds: stock 74.2 (883a338) and the corrected 74.4 ([v74.4-ncofix](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v74.4-ncofix), which reports 75.0), which holds the bias on like 74.4 and 75.2x.

# Key-down surge, follow-up: bias hold, drain-on test build, and two capacitor changes

Bench notes, 16–17 December 2026. Steve KK7KNB, with analysis by Claude Code. Follows [Keydown-Surge.md](Keydown-Surge.md).

**Update, 24 December:** both capacitor changes have now been made and measured; see [Keydown-Capfix-Results.md](Keydown-Capfix-Results.md).

Summary:

- **Holding the PA bias on between overs** (74.4 and 75.2x) puts the drain regulator into its short-circuit protection at every key-down, with its inductor well past its saturation rating. I suggest not transmitting with those builds, CW especially, until this is resolved.
- **A test build with the drain supply on whenever the PA is enabled and the bias switched with transmit** ([v75.90-drainon](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.90-drainon)) removes the key-down surge completely. It costs a regulator comb in receive while the PA is enabled, and it keeps 74.2's slow first dit.
- **Two capacitor changes look like the real fix:** B109 smaller for the first dit, and B97/B105 at 10 nF to shrink the gate kick. With both, stock 74.2 sequencing should be fine with no gateware change. B97/B105 is an estimate so far, not a measurement.

![PA current for two CW elements 100 ms apart, one build per row: stock 74.2, 74.2 with 10 nF B97/B105 (estimate), bias held, 75.90; dotted: B109 4.7 nF (estimate)](images/keydown_surge2/keydown_multiples.png)

Each row is one build, with two 40 ms elements 100 ms apart on one time axis; shading is transmit. Row 2 is an estimate, not a measurement. The dotted lines in rows 2 and 4 add the B109 change (also estimated, see below).

## Why the bias hold is a problem

The first write-up found that with the bias held on, the ST1S10 drain regulator (U8) starts into a PA that conducts from the first millivolt. It spends about 10 ms in its dynamic short-circuit protection, about 40 bursts into its current limit, before the drain passes 3 V. Then it surges 3–4.5 A for about 5 ms. This happens at every key-down after 20 ms or more out of transmit.

The regulator's inductor makes it worse:

| L3, Bourns SRR4528A-3R3Y | Rating |
|---|---|
| Inductance | 3.3 µH ±30 % |
| Saturation current (35 % drop) | 1.82 A |
| Rated current (40 °C rise) | 2.93 A |
| ST1S10 switch current limit | 5.0 A typical |

The ST1S10 datasheet asks for an inductor whose saturation current is above the peak inductor current. Here the regulator's own current limit is nearly three times the inductor's saturation current. In each protection burst the inductor is deep in saturation, its inductance collapses, and the current rises very steeply. The datasheet doesn't give the current limit's response time, so the current through the internal switch can overshoot the 5 A limit by an amount I can't estimate. Stock 74.2 also saturates L3 at key-down, but for about 1 ms. The bias-held builds do it about ten times longer, at every key-down.

I haven't seen a failure, and none of this proves damage. But the protection is meant for faults, and these builds use it routinely.

## The drain-on test build (75.90)

One commit on the corrected 74.4 (b722922, branch `test/drain-on`):

```verilog
assign pwr_envbias = int_tx_on & ~vna & pa_enable;        // bias with transmit, as 74.2
assign pwr_envpa   = ~vna & pa_enable & temp_enabletx;    // drain on whenever the PA is enabled
```

The kick needs a drain step. With the drain already at 8 V at key-down, there's nothing to couple onto the gates.

![Gate and PA current for the three builds, first element and second elements at three gaps, with the 10 nF estimate dashed](images/keydown_surge2/three_builds.png)

![75.90 close-up: drain flat, gate following the bias, no current spike](images/keydown_surge2/drainon_keydown.png)

Same board, probes and pads as the first write-up: drain at DB14, Q3 gate at R92 pad 2, INA199 output, RF from the pad output. 40 m, drive 0.

| Per key-down (10 key-downs, 0.3 s on / 1 s off; telemetry) | Stock 74.2 | Bias held (74.4) | 75.90 |
|---|---|---|---|
| PA-current readings at 4095 | 2 | 7–8 | 0 |
| RF reaches 10 % / 90 % (ms after MOX) | 21–23 / 29–31 | 22–25 / 22–25 | 23–26 / 33–36 |
| Forward-power overshoot | 0–0.1 dB | +1.7 to +2.7 dB | 0 dB |

On the scope, through every 75.90 key-down:
- the drain stayed between 7.87 and 8.16 V;
- the highest current was 0.63 A, the normal key-down current with RF at drive 0;
- the gate only rose as the bias came up.

At a 60 ms gap there is one small effect. The bias LDO overshoots slightly as it restarts, lifting the gate to about 2.95 V, and the PA draws a 0.3 A blip for about 1 ms.

**Idle current:** with the PA enabled in receive, the PA-current telemetry reads 1–3 counts, the same as with the PA off. With the bias LDO off, the gate's only DC paths are R127 to a dead +VBIAS and R66 to the MCP4662, and that is enough to keep the PA off.

### The one drain step left: PA enable

![75.90 PA enable, three captures overlaid: drain, gate and current](images/keydown_surge2/drainon_pa_enable.png)

When the PA is enabled, the drain rises 0 → 8 V in 0.33 ms (to 90 %). The gate is kicked to 3.55 V with the bias off, and the PA draws 3 A or more (the INA199 clamps) for about 0.55 ms, roughly 9 mJ. Five captures agreed within 1 %. In eight telemetry tries this showed as a single reading of 265 to 4095 counts; the spike is shorter than two readings, so where the sample lands varies. Disabling the PA shows nothing.

This happens once per PA enable, and again after a temperature cutout.

### Cost 1: the drain regulator in receive

Receive spur scan, 1–30 MHz, antenna port terminated, 4 receivers at 192 ksps, PA disabled then enabled:

| Harmonic of ≈ 842 kHz | Where | Above the floor | ≈ in 2.4 kHz |
|---|---|---|---|
| 2 | 1.676–1.693 MHz | +41 dB | −108 dBm |
| 3 | 2.519–2.554 MHz | +38 dB | −111 dBm |
| 4 | 3.359–3.378 MHz | +32 dB | −117 dBm |
| 5 | 4.20–4.24 MHz | | |
| 6, 7 | 5.05, 5.89 MHz | ≈ +21 dB | |

- The ST1S10's frequency isn't synchronised. Its SYNC pin is grounded through J15, unlike the other switchers on the board, which the FPGA clocks.
- Each harmonic is smeared over ±10–17 kHz. That's consistent with pulse-skipping at the 1.5 mA idle load, but I couldn't confirm it on the scope; the probe pickup was too large.
- Nothing new appears above about 6.7 MHz.
- In 160, 80, 60 and 40 m the line counts were the same with the PA on and off.
- The ST1S10 is specified at 0.7–1.1 MHz, so on other boards the 2nd harmonic could fall in 160 m and the 4th in 80 m.
- Apps that enable the PA only for transmit avoid this.

The dBm figures use one calibration point at 18.13 MHz and are approximate.

### Cost 2: the first dit is still slow

After the radio has been idle 12 s or more, RF reaches 10 % / 50 % / 90 % at 57 / 64 / 72–74 ms after EXTTR on 75.90. Three captures agreed within 2 ms. A 40 ms first dit loses most of its RF.

On the scope this matches stock 74.2: current and RF on both builds start at about 55 ms. 74.2's kick doesn't help, because its gate falls back to the same 1.5 V level within a few milliseconds.

The second element is crisp at every gap tried (60, 100, 200 ms): RF at 20.4 / 22.2 / 23.6 ms. The bias decays slowly enough to still be up 200 ms later. With 1 s gaps, telemetry gave 90 % at 33–36 ms.

## Two capacitor changes

All three caps are 0603, on the top side.

![Where B97, B105 and B109 are](images/keydown_surge2/capswap_overview.png)

### B109: 0.1 µF → 4.7 nF (the first dit)

B109 is the LP2985's noise-bypass capacitor on BYP (U19 pin 4). TI's recommended value is 10 nF, and the datasheet notes that larger values lengthen start-up.

- With 0.1 µF, +VBIAS jumps to about 4.3 V, sits on a shelf at about 5.4 V from 15 to 45 ms, and reaches 90 % at about 63 ms.
- The gate is about 0.28 × +VBIAS, so the PA stays below threshold for most of that time.
- Scaling from that measurement, 4.7 nF should start in about 3 ms and 10 nF in about 6 ms.
- The gate itself follows +VBIAS through about 7.7 kΩ and 0.2 µF (τ ≈ 1.4 ms), so it settles a few ms after that.

**Estimate (dotted in the chart at the top).** +VBIAS is taken to reach 90 % in 3 ms (one pole), followed by the fitted 1.45 ms gate time constant. Before RF, the current comes from the fitted square law below; once RF starts, from the measured second element of the same capture, where the bias was already nearly up. The first element then starts like the second: PA current up within about 5 ms and RF on time at 20 ms, instead of waiting about 55 ms.

The datasheet lists the cap as optional, but I'd keep a small one: BYP is a high-impedance pin next to the PA, and the cap is also its RF bypass.

![B109 by U19](images/keydown_surge2/capswap_bias.png)

### B97 / B105: 0.1 µF → 10 nF C0G (the gate kick)

B97 and B105 are the DC blocks in the drain-to-gate feedback (with R92 / R99, 270 Ω). At 0.1 µF the corner with 270 Ω is about 6 kHz, so millisecond drain steps pass straight through. At 10 nF the corner moves to about 60 kHz. At 1.8 MHz, 10 nF is 8.8 Ω in series with 270 Ω, so the HF feedback is essentially unchanged.

![B97 and B105 by R92 and R99](images/keydown_surge2/capswap_pa.png)

**Estimate (not measured).** I fitted a lumped model to the 75.90 PA-enable captures, where the bias is off and the gate shows the kick alone:

```
dVk/dt = a · dVd/dt − Vk / τ,   a = C97 / (C97 + Co),   τ = R · (C97 + Co)
```

| | Value |
|---|---|
| Fit | a = 0.53, τ = 1.45 ms (0.11 V rms error) |
| Implied Co | 89 nF; B99 is 0.1 µF |
| Implied R | 7.7 kΩ; R127 27K ∥ (R66 9.1K + pot) |
| PA current against gate, same captures | I ≈ 3.39 A/V² · (Vg − 2.60 V)² |
| With C97 = 10 nF, same Co and R | a = 0.10, τ = 0.76 ms; a 0 → 8 V step kicks the gate about 0.55 V instead of 3.5 V |

The dashed lines in the charts apply this to stock 74.2. They take 75.90's measured gate as the bias-only curve, the drain stepping from the level 74.2 measured before key-down at the unloaded PA-enable ramp rate, and the extra current from the fitted transfer:

- **First element after idle:** no current spike. The gate peaks about 1.5 V.
- **Second element at 100 or 200 ms gaps:** no spike.
- **Second element at a 60 ms gap:** a blip of about 0.8 A. The bias is still near 2.3 V there, so the smaller kick still reaches threshold.

With both changes, stock 74.2 gateware (drain and bias switched together) should have neither the surge nor the slow first dit, and no regulator comb in receive. That is the option I'd most like someone to try.

## Corrections to the first write-up

- **Gate bias network.** B104/B107 (0.1 µF from the bias node to ground) and R128/R129 (10K to ground) are not fitted: the standard BOM lists them under "Do Not Include". J31/J32 and L33/L34 are 0 Ω. The gate's DC feed is only R127/R70 27K from +VBIAS and R66/R47 9.1K to the MCP4662. The bias rises slowly because +VBIAS does, not because of an RC at the bias node.
- **PA-current telemetry scale.** At drive 0 with RF, the scope reads about 0.6 A from the INA199 output (V/2). tx_test's conversion of the telemetry counts gives about 0.32 A. One of the two scale factors is off by about 2. This doesn't affect the 4095 counts or any timing above, but treat absolute amps from the telemetry with care.

## How it was measured

- **Board and setup:** one HL2 build 9, 40 m, drive 0 (about 0.15 W) into a 40 dB pad, default 20 ms latency. Keyed from software: MOX for telemetry runs, CW through the I/Q stream for the scope runs.
- **Scope:** Rigol DS1054Z, grounds at CN1 pin 2. CH1 EXTTR. CH2 +VPA at DB14. CH3 INA199 output at the via by J23. CH4 RF (pad output into 50 Ω), then the Q3 gate at R92 pad 2.
- **Telemetry:** status frames at 384 ksps, about 1,500 PA-current readings a second.
- **Builds:**
  - stock 74.2 (883a338);
  - the corrected 74.4 ([v74.4-ncofix](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v74.4-ncofix)), which holds the bias like 74.4 and 75.2x;
  - 75.90 ([v75.90-drainon](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.90-drainon), b722922).
- **Not tested:**
  - higher drive for long periods, other bands, and long-session temperature on 75.90;
  - the B109 and B97/B105 changes themselves.

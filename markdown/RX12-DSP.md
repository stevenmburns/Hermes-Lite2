# 12-receiver receive DSP (75.50, `hl2b5up_cicfir12_hb`)

This page explains how the 75.50 trial build turns the ADC's 76.8 MHz samples
into 12 receivers of I/Q at 48, 96, 192 or 384 ksps. It covers what each stage
does, why the stages are arranged this way, and what it costs in the FPGA. It
also says what was measured on the bench.

75.50 is a receive-only build (no transmitter). Its receive chain is 75.43's
with one stage added: a half-band filter after the FIR, used below 384 ksps.
"Idea C" in our notes is this arrangement.

## The short version

- Every receiver mixes the ADC signal down to baseband and runs a first CIC
  filter. These are per receiver because they run at the full 76.8 MHz rate.
- After the first CIC the rate is only 4.8 MHz, so the remaining stages are
  **shared**: one block of logic processes all 24 I/Q streams (12 receivers ×
  I and Q) in turn, and keeps each stream's state in block RAM. That sharing
  is how 12 receivers fit.
- The shared stages are a second CIC, a FIR, and (below 384k) an IIR
  half-band. Each one decimates, and each one only has to remove what the
  *next* decimation would fold into the band.
- The result below 384k is flat to about 99% of Nyquist (the −3 dB point *is*
  Nyquist), with stopband rejection of about −96 to −99 dB by design.

## Block diagram

```mermaid
flowchart LR
  ADC["AD9866 ADC<br/>12 bit, 76.8 MHz"]
  subgraph PER["Per receiver (x12)"]
    direction LR
    MIX["NCO + mixer<br/>(2 receivers per mixer,<br/>153.6 MHz)"]
    CIC1["CIC 1<br/>N=4, R=16<br/>to 4.8 MHz"]
    MIX --> CIC1
  end
  subgraph SHR["Shared by all 24 I/Q streams (state in block RAM)"]
    direction LR
    CIC2["CIC 2<br/>N=6, R=5/10/20<br/>to 5 x rate"]
    FIR["x2/5 FIR<br/>157 taps, 12 units<br/>to 2 x rate"]
    HB["IIR half-band /2<br/>order 21, 1 unit<br/>to rate"]
    CIC2 --> FIR --> HB
  end
  ADC --> MIX
  CIC1 --> CIC2
  HB --> OUT["Protocol 1<br/>UDP to the PC<br/>24-bit I/Q"]
```

"rate" is the output sample rate the program asks for (48, 96 or 192 ksps).
At 384 ksps the half-band is bypassed (see [384 ksps](#384-ksps)).

## Sample rates through the chain

| Output rate | After CIC 1 | CIC 2 ratio | After CIC 2 | After FIR | After half-band |
|---|---|---|---|---|---|
| 192 ksps | 4.8 MHz | R=5 | 960 kHz | 384 kHz | 192 kHz |
| 96 ksps | 4.8 MHz | R=10 | 480 kHz | 192 kHz | 96 kHz |
| 48 ksps | 4.8 MHz | R=20 | 240 kHz | 96 kHz | 48 kHz |
| 384 ksps | 4.8 MHz | R=5 | 960 kHz | 384 kHz | bypassed |

The same FIR coefficients and the same half-band serve 48, 96 and 192 ksps.
Their responses are defined relative to the sample rate, so everything scales:
at 96k every frequency in this page halves, at 48k it quarters.

## Why decimation needs filters: folding

When the sample rate drops from *fs* to *fs/M*, every frequency is seen modulo
the new rate. A signal at *f* outside ±*fs/(2M)* does not disappear; it
**folds** to *f − k·fs/M* and lands inside the new band. So before each
decimation, a filter must remove everything that would fold onto the
frequencies we want to keep.

The trick in this chain is that each stage only has to clean the specific
frequencies the next decimation folds into the final band. Everything else
can be left for a later stage. The chart shows those frequencies shaded for
each stage at 192 ksps:

![Stage responses at 192 ksps](img/rx12/stages_192k.png)

### 1. Mixer and first CIC (per receiver)

- **NCO and mixer.** A numerically controlled oscillator makes sine and cosine
  at the receiver's tuning frequency. Multiplying the ADC samples by them
  shifts the tuning frequency to 0 Hz, giving I and Q. One mixer instance
  serves two receivers by running at twice the ADC clock (153.6 MHz), so 12
  receivers use 6 mixers.
- **CIC 1** (N=4 stages, decimate by 16) takes 76.8 MHz down to 4.8 MHz.
- **What a CIC is.** A cascaded integrator-comb filter: N running sums
  (integrators) at the high rate, then N differences (combs) at the low rate.
  It needs no multipliers, which is why it's used where the rate is highest.
  Its response is (sin(πfR/fs) / (R·sin(πf/fs)))^N, which has deep nulls
  exactly at the frequencies that fold onto 0 Hz. It droops in the passband,
  and its rejection between nulls is limited.

### 2. Second CIC (shared)

- N=6, decimating by 5, 10 or 20 to 5× the output rate (960 kHz at 192k).
- Its nulls sit at multiples of 960 kHz, the centers of the bands that would
  fold onto the final band. Around each null it rejects more than 100 dB over
  ±96 kHz: −113 dB at 864 kHz, the worst point (panel 1 of the chart).
- It droops 0.8 dB by 96 kHz; the FIR is designed to undo that.
- 75.43 introduced N=6 (stock and 75.22 use N=4) for deeper rejection around
  the nulls.

### 3. x2/5 FIR (shared)

- "x2/5" means the FIR changes the rate by 2/5: 960 kHz in, 384 kHz out at
  192k. Conceptually it inserts a zero between samples (1.92 MHz), filters,
  and keeps every 5th output. In practice it is **polyphase**: it only
  computes the outputs it keeps, and the inserted zeros contribute nothing, so
  each output uses only every other tap (79 or 78 of the 157 multiplies).
- Its job is narrow: flat to 96 kHz (with the CIC droop corrected), and
  −93 dB or better from 280 kHz. Everything from 280 to 480 kHz would fold
  onto the half-band's passband and transition when the rate drops to 384
  kHz (panel 2, shaded).
- **Between 96 and 280 kHz it doesn't care.** The response wanders there
  (panel 2), because the half-band removes those frequencies next. The tap
  count isn't what this buys: the 384k set below is also 157 taps with a much
  narrower transition. Both sets are 157 taps so they share the RTL's run
  schedule and scaling. This set simply has no requirement between 96 and
  280 kHz, so on its own it is only clean to ±96 kHz.
- It keeps 4 extra fraction bits for the half-band.

### 4. IIR half-band (shared)

- Halves the rate: 384 kHz in, 192 kHz out at 192k.
- Flat within 0.01 dB to 94 kHz, −3 dB at 96 kHz, and −98 dB or better from
  102 kHz (panel 3). This is the sharp edge of the whole chain.
- **Half-band** means the filter is symmetric about a quarter of its input
  rate. That symmetry makes it cheap: written as two branches that alternate
  between input samples, each branch is a chain of simple all-pass sections.
- **All-pass sections.** Each section is y[m] = x[m−1] + β·(x[m] − y[m−1]),
  one multiply. Branch 0 has 6 sections, branch 1 has 5, and the output is the
  average of the two branches. The 11 β coefficients make an order-21
  elliptic filter. That's 10 multiplies per output sample (the first section
  has β=0, a plain delay).
- **Why an IIR here.** A FIR (finite impulse response) filter with an edge
  this sharp would need hundreds of taps. SteveH's protocol-2 code has a
  linear-phase half-band FIR of 256 taps (128 multiplies per output) for this
  job. The IIR (infinite impulse response, it feeds its own output back) does
  it in 10, which is what lets it fit beside 12 receivers.
- **The cost of an IIR.**
  - Its phase isn't linear near the band edge, so signals within a few kHz
    of the edge are delayed slightly differently from the rest.
  - A tone right at the edge rings for about 1.5 ms after it starts.
  - Neither is audible on SSB or CW, and neither matters inside the band.
  - It doesn't affect FT8 or FT4 decoding either, even at the edge (see
    below).
- **Fixed point.** 4 fraction bits below the 24-bit output, 31-bit state
  (the worst-case gain inside a branch is 6.7), β in 17-bit fractions. Each
  product is truncated toward zero. Rounding instead would leave small
  limit cycles (the output buzzing by 1–3 LSB after the signal stops);
  truncation toward zero leaves none. Its added noise is 27 dB below the
  rounding noise already in the 18-bit CIC output.
- **Overload.** When the ADC clips, the distortion is made before any filter,
  so the half-band can't make it better or worse. What an IIR adds is a risk
  an FIR doesn't have: if a register inside it overflowed and wrapped, the
  wrong value would keep circulating through the feedback and could lock into
  a full-scale oscillation. That can't happen here:
  - The FIR in front saturates its output, so the half-band never sees more
    than full scale, even from a clipping ADC.
  - The 31-bit state has 3 bits of headroom for the worst-case internal gain
    of 6.7.
  - `test_worst_case` drives the RTL with the full-scale pattern that reaches
    that gain, and `test_full_scale_random` with random full-scale input.
    Both are bit-exact against the model and assert that nothing overflowed.

  The other difference is recovery. The FIR forgets an event after its 157
  taps (82 µs); the half-band rings on near the band edge. After a full-scale
  burst (bit-exact model), its output is below −60 dB of full scale after
  1.1 ms, below −100 dB after 1.8 ms, and exactly zero after 2.5 ms at 192
  ksps (4× longer at 48 ksps). That is short next to the clipping event
  itself. The CICs are recursive too and rely on wraparound arithmetic, which
  is safe for the same reason: their widths are sized for the full growth.

### Phase and delay

The CICs and the FIR are linear phase: every frequency is delayed by the
same amount. The half-band is not. Its group delay (the delay a narrow signal
at that frequency sees) at 192 ksps:

| Offset from the tuning | Half-band group delay |
|---|---|
| 0–20 kHz | 14 µs |
| 50 kHz | 18 µs |
| 70 kHz | 27 µs |
| 80 kHz | 39 µs |
| 90 kHz | 78 µs |
| 94 kHz | 147 µs |
| 96 kHz (band edge) | 280 µs |

At 96k the times double and at 48k they quadruple, because the band is
narrower.

What that means in practice:

- **A single signal doesn't notice.** Across a 3 kHz SSB channel the delay
  changes by about 3 µs at 70 kHz and about 20 µs near 90 kHz. CW, SSB and
  FT8 work on millisecond time scales.
- **Receivers stay matched.** All 12 receivers use identical filters, so two
  receivers tuned the same way have the same phase. Diversity reception and
  other phase-coherent uses between receivers aren't affected.
- **Added latency is tiny:** about 14 µs at 192k.
- **Where it would matter:** using the whole band as one wideband signal
  whose timing must be preserved across frequency (pulse or chirp
  measurements, time-of-arrival work). The outer few kHz of each edge are
  also where the ringing described above happens.
- **PureSignal** isn't in this receive-only build. If the half-band ever goes
  into a transceiver build, check PureSignal, since its feedback receiver
  would see this delay.

### FT8 and FT4 near the band edge

The half-band's phase bend is large across tens of kHz, but an FT8 signal is
only 50 Hz wide and FT4 83 Hz. What a decoder could notice is how much the
filter changes across that width: the difference in delay between the lowest
and highest tones, compared with the symbol length (160 ms for FT8, 48 ms for
FT4), and the change in level. The constant part of the delay only moves the
reported DT by a fraction of a millisecond, and the decoders don't use each
tone's phase.

Worst case for each rate, with the top tone anywhere up to the band edge:

| Output rate | Extra delay at the edge | FT8 delay spread (of 160 ms) | FT4 delay spread (of 48 ms) |
|---|---|---|---|
| 192 ksps | 0.27 ms | 0.005 ms | 0.008 ms |
| 96 ksps | 0.53 ms | 0.019 ms | 0.032 ms |
| 48 ksps | 1.07 ms | 0.077 ms | 0.128 ms |

48 ksps is the worst because everything scales down in frequency and up in
time. Even there the spread is 0.05% of an FT8 symbol and 0.27% of an FT4
symbol. The level is what changes near the edge: the whole signal is
attenuated by about 0.2 dB with the top tone at 99% of the edge, 0.7–0.9 dB at
99.5%, and 2.3–2.9 dB at 100%.

**Decode test.** FT8 and FT4 signals were synthesized from WSJT-X's own
channel symbols (`ft8code`, `ft4code`), passed through the half-band's exact
response, and decoded with WSJT-X's `jt9`. The noise level was set near each
mode's decode threshold (−20.5 dB for FT8, −16.5 dB for FT4), where even a
small loss shows up as missed decodes, and the same 40 noise records were
used for every case. Three versions of each: no filter, the half-band's phase
only, and the full half-band. Decodes out of 40 at 48 ksps, the worst rate
(no filter: FT8 21, FT4 32):

| Top tone at | Signal attenuated | FT8 phase only | FT8 full | FT4 phase only | FT4 full |
|---|---|---|---|---|---|
| 90% of the edge | 0.00 dB | 25 | 25 | 29 | 29 |
| 98% | 0.01 dB | 25 | 24 | 34 | 34 |
| 99% | 0.2 dB | 22 | 17 | 28 | 26 |
| 99.5% | 0.7 dB | 22 | 10 | 28 | 17 |
| 100% | 2.3–2.5 dB | 25 | 0 | 28 | 2 |

- **The phase does nothing measurable.** With the phase alone, the counts
  stay within the spread you get from any small change to a signal at
  threshold. A larger control run (100 noise records) gave FT8 63 with no
  filter, 54 with the phase at 50% of the edge (where it is essentially a
  pure delay), 55 at 99.5% and 51 at 100%; FT4 gave 75, 67, 71 and 77. The
  same held at 192 ksps.
- **The losses come from the level.** With the full filter, decodes fall off
  only as the signal itself is attenuated near the edge.
- **This test is pessimistic.** The noise was added after the filter. In the
  radio, the noise next to the signal goes through the same filter and drops
  with it, so the signal-to-noise ratio falls less than here.

In practice: anything with its top tone below about 98% of the band edge
(94 kHz at 192k, 47 kHz at 96k, 23.5 kHz at 48k) is unaffected. The test
script is `gateware/sim_cocotb/hb_iir/ft8_edge.py`.

**SSB.** A voice signal is wider (300–2700 Hz audio), so it spans more of the
delay curve, but the spread stays small. Delay spread across a 2.4 kHz voice
band, by how far the top of the voice sits inside the band edge:

| Top of the voice inside the edge | 192 ksps | 96 ksps | 48 ksps |
|---|---|---|---|
| 2 kHz | 0.052 ms | 0.080 ms | 0.112 ms |
| 1 kHz | 0.095 ms | 0.151 ms | 0.226 ms |
| 0.5 kHz | 0.131 ms | 0.251 ms | 0.391 ms |
| At the edge | 0.146 ms | 0.380 ms | 0.893 ms |

The ear tolerates differences in delay across the voice band of around a
millisecond or more, and the worst case here is 0.89 ms, only with the voice
right at the edge at 48 ksps. As with FT8, the level is the bigger effect
there: the top of the voice drops 3 dB at the edge. A signal more than about
1 kHz inside the band edge is unaffected at every rate. This is a
calculation, not a listening test.

### Bode plots, stage by stage

The same four stages as Bode plots at 192 ksps: magnitude on top, phase
underneath. Every plot uses the same axes, 1 kHz to 38.4 MHz from the tuning
on a log scale and 0 to −200 dB, because the stages are in cascade: at any
frequency the chain's response is the product of the four, so the dB values
simply add. Each stage is drawn at its own sample rate, and a sampled filter's
response repeats at that rate, which is why the later stages come back up to
0 dB at high frequencies. Those copies are what the earlier stages remove.

The phase is shown with each stage's constant delay taken out, so a
linear-phase filter reads a flat 0°. That constant delay is just latency:
every frequency arrives late by the same amount. Phase is left out where the
magnitude is below −60 dB, where it doesn't matter. Shading marks the
frequencies the next decimation folds into the band; the dotted line is the
96 kHz band edge.

![First CIC](img/rx12/bode_1_cic1.png)

The first CIC is flat to within 0.02 dB across the band and rolls off only
above a few hundred kHz. Its nulls fall on multiples of 4.8 MHz, exactly where
the folding bands are. Phase: linear, 0.4 µs of delay.

![Second CIC](img/rx12/bode_2_cic2.png)

The second CIC droops 0.8 dB by 96 kHz and puts its nulls on multiples of
960 kHz, the folding bands for its 960 kHz output. It repeats every 4.8 MHz;
the first CIC's nulls sit under those copies. Phase: linear, 2.5 µs.

![x2/5 FIR](img/rx12/bode_3_fir.png)

The FIR rises 0.85 dB by 96 kHz to cancel the CIC droop, wanders between 96
and 280 kHz where nothing matters, and is below −93 dB across 280–480 kHz.
It repeats every 1.92 MHz, and the second CIC's nulls sit under those copies.
Phase: linear (its taps are symmetric), 40.6 µs. This is most of the chain's
latency.

![IIR half-band](img/rx12/bode_4_hb.png)

The half-band makes the sharp edge: flat, then −3 dB at 96 kHz and about
−98 dB from 102 kHz. It repeats every 384 kHz, and the FIR's stopband covers
those copies. It is the only stage whose phase bends. Relative to its 13.5 µs
low-frequency delay, the phase is −25° at 50 kHz, −84° at 70 kHz, −151° at
80 kHz, −297° at 90 kHz and −428° at 94 kHz. The slope of that curve is the
extra group delay in the table above.

#### Building the chain one stage at a time

The same stages again, added one at a time. Each plot shows the chain so far
(blue), the next stage (orange) and the two in cascade (black, the sum in
dB). The axes are the same as above. Each new stage runs at a lower sample
rate than the one before, so its response repeats sooner (the dotted
lines). The plots show those copies landing where the chain so far is
already deep in its stopband.

![Steps 1-2](img/rx12/cascade_12.png)

| Offset | First CIC | Second CIC | Cascade |
|---|---|---|---|
| 96 kHz | −0.0 | −0.8 | −0.8 dB |
| 480 kHz | −0.6 | −22.7 | −23.2 dB |
| 960 kHz, 1.92 MHz | −2.3, −9.6 | null | null |
| 4.8 MHz ± 96 kHz | about −136 | −0.8 | about −136 dB |

Below 1 MHz the second CIC does the work; the first is still nearly flat.
The second CIC repeats every 4.8 MHz, its input rate, and climbs back to
0 dB there. Each of those copies lands on one of the first CIC's nulls.

![Steps 1-3](img/rx12/cascade_123.png)

| Offset | CICs | FIR | Cascade |
|---|---|---|---|
| 50 kHz | −0.2 | +0.2 | 0.0 dB |
| 96 kHz | −0.8 | +0.8 | 0.0 dB |
| 200 kHz | −3.7 | −11.3 | −15.0 dB |
| 288 kHz | −7.9 | −104.5 | −112.3 dB |
| 480 kHz | −23.2 | −112.1 | −135.3 dB |

The FIR cancels the CIC droop, so the three are flat to 96 kHz. It does the
anti-alias work for 384 ksps: across 288–480 kHz, which folds into the band
at 384 ksps, the cascade's worst point is −105.0 dB. Between 96 and 288 kHz
it only reaches about −15 dB by 200 kHz, which is fine because nothing there
folds in at 384 ksps. The FIR repeats every 1.92 MHz, its rate after the x2
interpolation, and each copy sits on a CIC null at a multiple of 960 kHz.
Above 480 kHz the cascade never comes back above −117.8 dB.

![Steps 1-4](img/rx12/cascade_1234.png)

| Offset | CICs + FIR | Half-band | Whole chain |
|---|---|---|---|
| 94 kHz | 0.0 | −0.0 | −0.0 dB |
| 96 kHz | 0.0 | −3.1 | −3.1 dB |
| 102 kHz | −0.0 | −98.3 | −98.3 dB |
| 200 kHz | −15.0 | −131.9 | −146.9 dB |
| 288 kHz | −112.3 | −2.8 | −115.1 dB |
| 384 kHz | −117.4 | 0.0 | −117.4 dB |

The half-band alone makes the edge. Across 96–288 kHz, which folds into the
band at 192 ksps, the first three stages barely help, and the whole chain's
worst point is −96.1 dB just above 102 kHz. The half-band repeats every
384 kHz, its input rate, and each copy sits in the FIR's stopband, so above
288 kHz the whole chain stays below −105.0 dB. This is the only step where
the phase bends: the first three stages are linear phase, so the whole
chain's phase is the half-band's.

#### All four together

![Cascade](img/rx12/bode_5_cascade.png)

The black curve is the four stages added in dB. At 96 kHz that is
−0.02 − 0.83 + 0.85 − 3.1 ≈ −3.1 dB. Above the band it never comes back
above about −95 dB: wherever one stage repeats, an earlier one is deep in its
stopband. Read this way, the black curve is how far down a signal at that
offset is before it folds into the band. The phase is the half-band's bend on
top of a 57 µs constant delay, since the other stages add only constant delay.

![Cascade passband](img/rx12/bode_6_passband.png)

The same cascade zoomed to the band you see at 192 ksps: flat to 94 kHz and
−3 dB at 96 kHz. At 96k and 48k the picture is the same with every frequency
halved or quartered and every time doubled or quadrupled. The plots are made
by `markdown/img/rx12/plot_bode.py`.

### 384 ksps

At 384k the FIR uses a second coefficient set (stored in the same ROM),
designed for a 384 kHz output, and the half-band passes its input straight
through. This path is bit-identical to 75.43.

So the two paths use the same CICs and FIR hardware but different FIR cutoffs.
The 192k set can't be used alone at 384k: the outer part of the band would show
its uncontrolled 96–280 kHz region, and signals at 192–288 kHz would fold onto
96–192 kHz only 12–20 dB down. The 384k set is a complete filter by itself.
With the two CICs in cascade:

| | 192k set (feeds the half-band) | 384k set (half-band bypassed) |
|---|---|---|
| Coefficients | `coefsC_n6.txt` | `coefs384_n6.txt` |
| Flat to (±0.1 dB) | 113.6 kHz | 164.6 kHz |
| −3 dB | 135.2 kHz | 181.2 kHz |
| 150–180 kHz | wanders, −4 to −7 dB | 0.0 to −2.6 dB |
| 192 kHz | −12.5 dB | −9.3 dB |
| 230 kHz | −19.8 dB | −100.9 dB |
| Worst case, 288–480 kHz | −105.0 dB | −103.6 dB |

At 384k a signal at 230 kHz folds to 154 kHz, so the 384k set is clean to about
±155 kHz, with a softer edge than the half-band's.

Idea C can't extend to 384k:
- To add a half-band there, the FIR would have to run at 768 kHz, twice as
  often, and the 12 FIR units don't have the clocks for that.
- At 384k the CIC 2 image at 960 − f kHz folds in before any FIR can remove
  it, limiting rejection to about −83 dBc at the band edge anyway.

## The whole chain against 75.43 and stock

![Whole chain at 192 ksps](img/rx12/chain_192k.png)

- **Stock `hl2b5up_cicrx`** (10 receivers, master): CICs only, no FIR. It
  droops from the start (−3 dB at about 44 kHz), and carriers just outside
  the band fold in at about −17 dBc by design (−21 dBc measured).
- **75.43**: the FIR flattens it to about ±80 kHz, then it rolls off (−3 dB
  at 86.4 kHz). A small leak near 285 kHz (−67 dB) folds onto the band edge.
- **75.50**: flat to 95 kHz, −3 dB at 96 kHz, and −96 dB or lower from
  102.5 kHz on.

The same comparison across all four rates (design, one side of the band):

![Design bandwidth across rates](img/rx12/ideac_vs_stock.png)

## How the sharing works

The shared stages run on the 76.8 MHz clock and take turns:

- **CIC 2** reads each stream's integrators from block RAM, updates them, and
  writes them back, one stream per clock. Two lanes of 12 streams.
- **FIR**: 12 units, each with one 18×18 multiplier, each serving 2 streams.
  Each stream's recent samples (a 128-sample ring) live in block RAM. All units step through the taps together and share one coefficient
  ROM. A run of 2 streams × 79 taps takes 158 clocks.
- **Half-band**: one unit for all 24 streams, one multiply per clock. A run
  does one all-pass section for every stream, then the next section: about
  150 clocks per input sample.

Clock budget at 192 ksps (76.8 MHz clock):

| Stage | Has to start every | Takes |
|---|---|---|
| CIC 2 output | 80 clocks (960 kHz) | 24 streams, pipelined |
| FIR run | 160 or 240 clocks (alternating; 384 kHz on average) | 158 clocks |
| Half-band run | 160 or 240 clocks | about 150 clocks |

192k is the tightest; at 96k and 48k there is 2× and 4× more time.

## FPGA cost

| | 75.50 | 75.43 |
|---|---|---|
| Logic elements | 20,556 of 22,320 (92%) | 86% |
| M9K block RAMs | 57 of 66 | not recorded |
| 9-bit multiplier elements | 84 of 132 (64%) | 61% |
| Timing (76.8 MHz clock) | met, +0.36 ns, seed 1 | met |

At 92% there is no room for the transmitter in this build.

## Verification

- **Simulation, bit for bit.** The RTL is checked against a Python model of
  each stage in cocotb:
  - the half-band alone (`gateware/sim_cocotb/hb_iir`);
  - the whole CIC 2 / FIR / half-band chain at every rate, including rate
    switches and saturation (`sim_cocotb/cic_fir`, `HB=1`);
  - the production `radio.v` with all 12 receivers (`sim_cocotb/many_rx`,
    `CHAIN=cicfirhb`).

  The 75.22 and 75.43 regressions still pass unchanged.
- **Bench.** A tinySA carrier into the RX port, with the radio swept across
  it (`software/hermeslite/poke_rx.py --sweep`). Measured (dots) against the
  design (lines):

![Measured sweeps, 75.50 against 75.42/43](img/rx12/sweep7550.png)

- **Band edge in detail.** In 0.25 kHz steps at 192k, both edges, every point
  is within 0.3 dB of the design down to −75 dBc. Below about −90 dBc the
  tinySA's own noise sets the floor, not the radio:

![Band edge fine sweep](img/rx12/edge7550.png)

| Rate | −1 dB | −3 dB (design) |
|---|---|---|
| 192 ksps | 95.56 kHz | 96.03 kHz (96.00) |
| 96 ksps | 47.80 kHz | 48.03 kHz (48.00) |
| 48 ksps | 23.92 kHz | 24.03 kHz (24.00) |
| 384 ksps | 173.6 kHz | 181.0 kHz (181.0) |

- **Quisk.** 12 receivers at 384 ksps ran with no lost packets (278 Mbit/s).
  Quisk's main thread used about 84% of one CPU core. The panadapter is flat
  to the edges at 48, 96 and 192k.

## Where things are

| What | File |
|---|---|
| Mixer | `gateware/rtl/nco/mix2.v` |
| CIC 1 | `gateware/rtl/radio_openhpsdr1/receiver_ciconly.v` (`cic_s1`) |
| CIC 2 and FIR | `gateware/rtl/radio_openhpsdr1/cic_fir_shared.v` |
| Half-band | `gateware/rtl/radio_openhpsdr1/hb_iir_shared.v` |
| Wiring | `gateware/rtl/radio_openhpsdr1/radio.v` |
| FIR coefficients | `gateware/sim_cocotb/cic_fir/designC.py` |
| Half-band design | `gateware/sim_cocotb/hb_iir/design_hb.py` |
| Build | `gateware/variants/hl2b5up_cicfir12_hb` |
| Charts on this page | `markdown/img/rx12/plot_rx12.py` (the measured charts come from `poke_rx.py` logs) |

## Words used on this page

- **Decimate:** keep every Mth sample, dividing the rate by M.
- **Nyquist:** half the sample rate; a complex (I/Q) stream at 192 ksps
  covers −96 to +96 kHz.
- **dBc:** decibels relative to the carrier.
- **CIC:** cascaded integrator-comb filter, a multiplier-free decimator.
- **FIR:** finite impulse response filter; a weighted sum of past inputs.
- **IIR:** infinite impulse response filter; it also feeds back past outputs.
- **Polyphase:** computing only the outputs a decimator keeps.
- **Half-band:** a filter whose response is symmetric about a quarter of its
  sample rate, so it can be split into two cheap branches.
- **All-pass section:** a one-multiply IIR section that changes only phase;
  two branches of them, averaged, make the half-band's magnitude response.
- **M9K:** the FPGA's 9-kilobit block RAM.

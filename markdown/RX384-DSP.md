# Receive DSP at 384 ksps, stage by stage: 75.60

[RX12-DSP.md](RX12-DSP.md) and [RX-DSP-builds.md](RX-DSP-builds.md) build up
the receive chains at 192 ksps one stage at a time. This page does the same at
384 ksps for 75.60 (`hl2b5up_cicfir10_hbtx`: 10 receivers, the transmitter,
UART and ATU). At 384k, 75.60 picks one of two chains by how many receivers
the host asks for:

- **6 to 10 receivers: the usual 384k chain.** This is the 384k chain of 75.43
  and 75.50. The second CIC decimates to 960 kHz and a x2/5 FIR takes it to
  384 kHz. The half-band filter is bypassed.
- **1 to 5 receivers: the double-rate chain** (`RX384_DBL`). This is the 192k
  chain run at twice the clock rate, half-band included. Every shared block
  does twice the work per receiver for half the receivers, so it needs no
  extra memory blocks and only 269 logic elements.

The plots use the same conventions as the 192k pages, with the band at
±192 kHz:

- **Axes.** 1 kHz to 38.4 MHz from the tuning on a log scale, 0 to −200 dB.
- **Colours.** Blue is the chain so far, orange is the next stage, black is the
  two in cascade (the sum in dB).
- **Shading.** The frequencies that this stage's decimation folds into the
  ±192 kHz band.
- **Dotted lines.** Where the new stage's response repeats (its input rate).
- **Phase.** Shown with the constant delay removed, and left out below −60 dB.

## The two chains side by side

![The two 384k chains' passbands](img/rx384/passbands.png)

| At 384 ksps | 6 to 10 receivers | 1 to 5 receivers |
|---|---|---|
| Stages | CIC, CIC, x2/5 FIR | CIC, CIC, x2/5 FIR, IIR half-band |
| Flat within 0.5 dB to | 171 kHz (89%) | 191 kHz (99%) |
| −3 dB | 182 kHz | 192 kHz |
| Aliases below −90 dB to | 144 kHz (75%) | 181 kHz (94%) |
| Aliases below −80 dB to | 162 kHz | 182 kHz |
| Worst alias at 150 / 170 / 182 kHz | −87 / −43 / −17 dB | −99 / −97 / −77 dB |
| Delay | 43.5 µs | 28.5 µs |
| Phase | linear | bends near the edge |

![The worst signal that folds onto each offset](img/rx384/aliases.png)

The alias figures here come from an exact multirate analysis, unlike the
192k pages, which multiply the stages' responses. Multiplying is right only
when every decimation in the chain is to a multiple of the output rate. It
fails for the usual 384k chain, whose second CIC decimates to 960 kHz, 2.5
times 384 kHz (see its step 3 below). The exact analysis follows each input
signal, up to the ADC's 38.4 MHz Nyquist frequency, through every decimation
and through the x2 interpolation inside the FIR, and records what lands on
each output offset. At 192k it gives the same figures as before, because there
the CIC decimates to 960 kHz, exactly 5 × 192 kHz.

The design numbers come from `markdown/img/rx384/plot_384.py`, which also
draws every plot on this page.

## 6 to 10 receivers: the usual 384k chain

| Stage | Where | In | Out | Delay |
|---|---|---|---|---|
| NCO and mixer | per receiver (2 per mixer) | 76.8 MHz | 76.8 MHz | |
| CIC 1, N=4, R=16 | per receiver | 76.8 MHz | 4.8 MHz | 0.39 µs |
| CIC 2, N=6, R=5 | shared | 4.8 MHz | 960 kHz | 2.50 µs |
| x2/5 FIR, 157 taps at 1.92 MHz | shared | 960 kHz | 384 kHz | 40.6 µs |

![6 to 10 receivers, steps 1-2](img/rx384/10rx_step2.png)

| Offset | First CIC | Second CIC | Cascade |
|---|---|---|---|
| 192 kHz | −0.1 | −3.3 | −3.4 dB |
| 768 kHz (960 − 192) | −1.5 | −73.5 | −75.0 dB |
| 1152 kHz (960 + 192) | −3.3 | −91.8 | −95.2 dB |
| 1728 kHz (1920 − 192) | −7.7 | −106.4 | −114.1 dB |

This step is where the band's edge is lost. The second CIC decimates to
960 kHz, so everything within ±192 kHz of a multiple of 960 kHz folds into
the band right here (the shaded zones). The CIC's nulls sit on those
multiples, but the band is ±192 kHz wide, so the zones' edges are far up the
nulls' sides: a signal at 768 kHz is only 75 dB down, and it lands on −192 kHz.

![6 to 10 receivers, steps 1-3](img/rx384/10rx_step3.png)

| Offset | CICs | FIR | Whole chain |
|---|---|---|---|
| 50 kHz | −0.2 | +0.2 | 0.0 dB |
| 150 kHz | −2.1 | +2.1 | 0.0 dB |
| 170 kHz | −2.7 | +2.2 | −0.5 dB |
| 182 kHz | −3.1 | −0.3 | −3.3 dB |
| 192 kHz | −3.4 | −5.9 | −9.3 dB |
| 200 kHz | −3.7 | −13.8 | −17.5 dB |
| 220 kHz | −4.5 | −59.4 | −63.9 dB |

The FIR corrects the CIC droop to 170 kHz and then rolls off: −3 dB at
182 kHz, −9 dB at the band edge. Its own stopband starts near 220 kHz. Two
things limit the band:

- **The FIR's transition.** Signals from 192 to about 220 kHz are not far
  enough down when they fold back: one at 214 kHz lands on −170 kHz only 43 dB
  down. That sets the top 30 kHz of the band.
- **The second CIC's folds, which no FIR can remove.** In this plot the black
  cascade at 768 kHz is −180 dB, because the FIR's stopband is there. That
  product is wrong. The decimation to 960 kHz already moved the 768 kHz signal
  onto −192 kHz before the FIR sees it, and in the band the FIR passes it. The
  true level is the step-2 figure, about −75 dB. Below the FIR's transition,
  these folds set the −90 dB limit at 144 kHz.

## 1 to 5 receivers: the double-rate chain

| Stage | Where | In | Out | Delay |
|---|---|---|---|---|
| NCO and mixer | per receiver (2 per mixer) | 76.8 MHz | 76.8 MHz | |
| CIC 1, N=4, R=8 | per receiver | 76.8 MHz | 9.6 MHz | 0.18 µs |
| CIC 2, N=6, R=5 | shared | 9.6 MHz | 1.92 MHz | 1.25 µs |
| x2/5 FIR, 157 taps at 3.84 MHz (the 192k chain's narrow set) | shared | 1.92 MHz | 768 kHz | 20.3 µs |
| IIR half-band, order 21 | shared | 768 kHz | 384 kHz | 6.75 µs |

From the second CIC on, every rate is twice the 192k chain's and the
coefficients are the same, so every response is the 192k chain's stretched by
2. In the HL2, the first CIC decimates by 8 instead of 16, with its input
shifted 4 bits up so that every register keeps the same scale.

![1 to 5 receivers, steps 1-2](img/rx384/5rx_step2.png)

| Offset | First CIC | Second CIC | Cascade |
|---|---|---|---|
| 192 kHz | −0.0 | −0.8 | −0.9 dB |
| 1728 kHz (1920 − 192) | −1.8 | −112.6 | −114.4 dB |
| 2112 kHz (1920 + 192) | −2.8 | −121.6 | −124.4 dB |

The second CIC now decimates to 1.92 MHz, 5 times the output rate. The
zones that fold here sit much closer to its nulls, so its worst fold is
114 dB down instead of 75. That alone removes the usual chain's limit.

![1 to 5 receivers, steps 1-3](img/rx384/5rx_step3.png)

| Offset | CICs | FIR | Cascade |
|---|---|---|---|
| 182 kHz | −0.8 | +0.8 | 0.0 dB |
| 192 kHz | −0.9 | +0.9 | 0.0 dB |
| 576 kHz (768 − 192) | −7.9 | −104.6 | −112.4 dB |
| 960 kHz (768 + 192) | −23.2 | −112.3 | −135.5 dB |

The FIR makes the output at 768 kHz, twice the final rate. It only has to
keep the band flat and remove what would fold at 768 kHz (from 576 kHz up),
so it has a wide transition between 192 and 576 kHz, and the half-band
handles that region.

![1 to 5 receivers, steps 1-4](img/rx384/5rx_step4.png)

| Offset | Before the half-band | Half-band | Whole chain |
|---|---|---|---|
| 150 kHz | 0.0 | 0.0 | 0.0 dB |
| 182 kHz | 0.0 | 0.0 | 0.0 dB |
| 192 kHz | 0.0 | −3.0 | −3.0 dB |
| 200 kHz | 0.0 | −56.5 | −56.5 dB |
| 220 kHz | 0.0 | −98.7 | −98.7 dB |

The half-band goes from flat at 188 kHz to −98 dB at 204 kHz, so the band is
flat to 191 kHz and clean to 181 kHz. Its own image (it repeats every
768 kHz) falls in the FIR's stopband. Like the 192k chain, it bends the phase
in the last few kHz before the edge, for a total delay of 28.5 µs: two-thirds
of the usual chain's 43.5 µs.

## Checks

- `sim_cocotb/cic_fir`, `DBL=1`: the shared block's output for receivers 0–4
  matches the bit-exact model of the 192k chain, output for output, with
  outputs exactly 200 clocks apart.
- `sim_cocotb/many_rx`, `DBL=1`, through the production `radio.v`:
  - Tones at 20, 100, 170 and 182 kHz read 0.00 dB relative to 20 kHz, as the
    analytic response predicts.
  - A tone at 215 kHz, which folds onto −169 kHz, reads −97.4 dB (analytic
    −97.9 dB).
  - With 6 receivers the output falls back to the usual chain.
- The exact multirate analysis reproduces the earlier 192k figures (75.23 and
  75.50) to within 1 kHz.

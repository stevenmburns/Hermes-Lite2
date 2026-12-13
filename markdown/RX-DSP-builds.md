# Receive DSP, stage by stage: 75.23 and the stock builds

[RX12-DSP.md](RX12-DSP.md) builds up 75.50's receive chain one stage at a
time with Bode plots. This page does the same for three other builds:

- **75.23** (`hl2b5up_cicfir12_tx`): 12 receivers and the transmitter, no
  half-band. It is 75.22 with the UART and ATU enabled. The DSP is the same
  in 75.22 through 75.28.
- **Stock `hl2b5up_main`**: 4 receivers and the transmitter. This is the
  standard HL2 gateware.
- **Stock `hl2b5up_cicrx`** (74.2): 10 receivers, CIC filters only.

Everything is at 192 ksps, using the same axes and conventions as the 75.50
plots:

- **Axes.** 1 kHz to 38.4 MHz from the tuning on a log scale, 0 to −200 dB.
- **Colours.** Blue is the chain so far, orange is the next stage, black is the
  two in cascade (the sum in dB).
- **Shading.** The frequencies that this stage's decimation folds into the
  ±96 kHz band.
- **Dotted lines.** Where the new stage's response repeats (its input rate).
- **Phase.** Shown with the constant delay removed, and left out below −60 dB.

[RX384-DSP.md](RX384-DSP.md) does the same at 384 ksps for 75.60's two 384k
chains (6 to 10 receivers, and the double-rate chain for 1 to 5).

At 96 and 48 ksps the pictures are the same with every frequency halved or
quartered. Only the first CIC stays put, and it is flat across the band
anyway.

All three chains are linear phase from end to end: CICs and symmetric FIRs.
So unlike 75.50's, their phase plots are flat 0° wherever the signal is
above −60 dB, and the only phase effect is a constant delay.

## The four builds side by side

![The four builds' passbands](img/builds/passbands.png)

| At 192 ksps | Stock cicrx (10 rx) | Stock main (4 rx, 1 tx) | 75.23 (12 rx, 1 tx) | 75.50 (12 rx) |
|---|---|---|---|---|
| Stages | CIC, CIC | CIC, CIC, FIR | CIC, CIC, FIR | CIC, CIC, FIR, IIR half-band |
| −3 dB | 43.6 kHz | 94.4 kHz | 87.0 kHz | 96.0 kHz |
| Ripple, 0–80 kHz | 10.6 dB (droop) | 0.27 dB | 0.53 dB | 0.00 dB |
| Worst level from 102 kHz up | −18.0 dB | −88.1 dB | −29.1 dB (edge) | −96.1 dB |
| Worst level from 120 kHz up | −26.2 dB | −88.1 dB | −64.5 dB at 285 kHz | −99.8 dB |
| Delay | 10.4 µs | 319 µs | 65.6 µs | 57.0 µs |
| Phase | linear | linear | linear | bends near the edge |

"Worst level" is how far down a signal at that offset is when it folds into
the band at 192 ksps. Everything above 96 kHz folds in at 192 ksps.

Stock main has a sharp edge. It costs a 976-tap FIR and 0.3 ms of latency,
and it only fits 4 receivers. The two 12-receiver builds share their later
stages between receivers to fit:

- 75.23 has the shortest FIR and gives up the top 9 kHz of the band.
- 75.50 adds the half-band and gets the edge back, for 57 µs of delay and a
  phase bend in the last few kHz.

The design numbers come from `markdown/img/builds/plot_builds.py`, which also
draws every plot on this page.

## 75.23 (`hl2b5up_cicfir12_tx`)

| Stage | Where | In | Out | Delay |
|---|---|---|---|---|
| NCO and mixer | per receiver (2 per mixer) | 76.8 MHz | 76.8 MHz | |
| CIC 1, N=4, R=16 | per receiver | 76.8 MHz | 4.8 MHz | 0.39 µs |
| CIC 2, N=4, R=5 (10, 20) | shared | 4.8 MHz | 960 kHz | 1.67 µs |
| /5 FIR, 123 taps | shared | 960 kHz | 192 kHz | 63.5 µs |

These are the same first two stages as 75.50, except that the second CIC is
N=4 (75.43 moved to N=6). The FIR then makes the whole edge on its own, in
a single /5 step.

![75.23 steps 1-2](img/builds/7523_step2.png)

| Offset | First CIC | Second CIC | Cascade |
|---|---|---|---|
| 96 kHz | −0.0 | −0.6 | −0.6 dB |
| 384 kHz | −0.4 | −9.3 | −9.7 dB |
| 960 kHz ± 96 kHz (worst) | | | −76.9 dB |

The second CIC's nulls sit on multiples of 960 kHz, the frequencies that fold
onto 0 Hz at 960 kHz. Around them, N=4 gives −77 dB at the edges of the
±96 kHz zones. N=6 in 75.43 and 75.50 deepens that to −113 dB. As in 75.50,
each copy of the second CIC (every 4.8 MHz) lands on a first-CIC null.

![75.23 steps 1-3](img/builds/7523_step3.png)

| Offset | CICs | FIR | Whole chain |
|---|---|---|---|
| 50 kHz | −0.2 | +0.1 | −0.1 dB |
| 80 kHz | −0.4 | 0.0 | −0.4 dB |
| 90 kHz | −0.5 | −5.1 | −5.6 dB |
| 96 kHz | −0.6 | −13.6 | −14.2 dB |
| 110 kHz | −0.8 | −69.8 | −70.6 dB |
| 150 kHz | −1.4 | −100.5 | −101.9 dB |
| 288 kHz | −5.3 | −60.1 | −65.4 dB |

The FIR rolls off from about 80 kHz: −3 dB at 87 kHz, and −14 dB at the band
edge. Its stopband is about −100 dB, except for a bump near 285 kHz:

- The bump reaches −60 dB in the FIR, and −65 dB with the CICs.
- At 192 ksps a signal there folds to about 93 kHz, onto the band edge. That
  is the small leak noted for 75.43 in RX12-DSP.md.
- Just past the band, the transition is the weak spot: a signal at 102 kHz is
  only 29 dB down when it folds to −90 kHz.

The FIR repeats every 960 kHz, and each copy lands on a CIC null, as in 75.50.

![75.23 passband](img/builds/7523_passband.png)

## Stock `hl2b5up_main` (4 receivers, 1 transmitter)

| Stage | Where | In | Out | Delay |
|---|---|---|---|---|
| NCO and mixer | per receiver | 76.8 MHz | 76.8 MHz | |
| CIC, N=3, R=5 | per receiver | 76.8 MHz | 15.36 MHz | 0.08 µs |
| variable CIC, N=5, R=10 (5, 20, 40) | per receiver (4 share one `varcic_quad`) | 15.36 MHz | 1.536 MHz | 1.46 µs |
| /8 polyphase FIR, 976 taps (`firX8R8`) | per receiver | 1.536 MHz | 192 kHz | 317 µs |

A different arrangement: a short first CIC, a long variable CIC, and then a
long FIR. The FIR decimates by 8 and does all the band shaping. Its taps are
in `firrom/coefL4.py`, and its stopband is about −90 to −100 dB. It isn't
designed to correct the CIC droop, because the droop is only 0.3 dB at
96 kHz.

![Stock main steps 1-2](img/builds/stock4_step2.png)

| Offset | First CIC | Variable CIC | Cascade |
|---|---|---|---|
| 96 kHz | −0.0 | −0.3 | −0.3 dB |
| 1.536 MHz ± 96 kHz (worst) | | | −117.6 dB |

The two CICs together are deep around every multiple of 1.536 MHz, the
frequencies that fold onto the band at the FIR's input rate. The variable
CIC repeats every 15.36 MHz, and the first CIC's nulls sit under those
copies.

![Stock main steps 1-3](img/builds/stock4_step3.png)

| Offset | CICs | FIR | Whole chain |
|---|---|---|---|
| 80 kHz | −0.2 | +0.1 | −0.1 dB |
| 90 kHz | −0.2 | +0.1 | −0.2 dB |
| 96 kHz | −0.3 | −12.8 | −13.1 dB |
| 100 kHz | −0.3 | −86.5 | −86.8 dB |
| 174 kHz | | | −88.1 dB (worst) |
| 288 kHz | −2.5 | −127.1 | −129.7 dB |

With 976 taps the FIR goes from flat at 90 kHz to −86 dB at 100 kHz. That is
almost as sharp as 75.50's half-band. Above the band nothing comes back
above −88 dB.

The price is latency: half of 976 taps at 1.536 MHz is 317 µs, which is 5.6×
75.50's delay. The FIR repeats every 1.536 MHz, and each copy lands in the
CICs' stopband (below −119 dB).

![Stock main passband](img/builds/stock4_passband.png)

## Stock `hl2b5up_cicrx` (10 receivers, CIC only)

| Stage | Where | In | Out | Delay |
|---|---|---|---|---|
| NCO and mixer | per receiver | 76.8 MHz | 76.8 MHz | |
| CIC 1, N=4, R=16 | per receiver | 76.8 MHz | 4.8 MHz | 0.39 µs |
| CIC 2, N=4, R=25 | shared (`cic_s2_shared`) | 4.8 MHz | 192 kHz | 10.0 µs |

The cheapest chain: no multipliers at all after the mixer, which is how it
fits 10 receivers.

![Stock cicrx steps 1-2](img/builds/stock10_step2.png)

| Offset | First CIC | Second CIC | Cascade |
|---|---|---|---|
| 50 kHz | −0.0 | −4.0 | −4.0 dB |
| 80 kHz | −0.0 | −10.5 | −10.6 dB |
| 96 kHz | −0.0 | −15.7 | −15.7 dB |
| 102 kHz | −0.0 | −18.0 | −18.0 dB |
| 150 kHz | −0.1 | −47.0 | −47.0 dB |
| 275 kHz | −0.2 | −52.8 | −53.0 dB |

The second CIC does all the work, and a CIC is a poor filter for a full
band:

- **Droop.** It droops from the start: −3 dB at 44 kHz and −16 dB at the band
  edge.
- **Folding.** A signal just outside the band at 102 kHz is only 18 dB down
  when it folds to −90 kHz. RX12-DSP.md measured −21 dBc.
- **Sidelobes.** Its nulls fall on multiples of 192 kHz, so a signal there
  folds onto 0 Hz and vanishes. Between the nulls the sidelobes only reach
  −53 dB (near 275 kHz, folding to 83 kHz) and −71 dB.

It is clean only near the centre of the band, where the nulls are.

![Stock cicrx passband](img/builds/stock10_passband.png)

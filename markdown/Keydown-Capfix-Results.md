# Key-down surge: results of the capacitor changes

Bench notes, 24 December 2026. Steve KK7KNB, with analysis by Claude Code. Follows [Keydown-Surge-Followup.md](Keydown-Surge-Followup.md), which proposed the two changes and estimated their effect.

**Update, 28 December:** a bleeder across C88, B109 at 10 nF and a drain-first test build (75.92) remove the residual spike described below; see [Keydown-Bleeder-Results.md](Keydown-Bleeder-Results.md).

Summary:

- **B109, 0.1 µF → 4.7 nF, fixes the slow first dit.** After idle, RF now reaches 90 % at 26 ms after MOX instead of 78 ms (drive 0), and the first element starts like the second. On its own this change makes the key-down spike last longer, so it should go in with the B97/B105 change.
- **B97/B105, 0.1 µF → 10 nF C0G, removes most of the key-down spike.** With stock sequencing (75.24, the same PA keying as 74.2), the first element after idle has no spike. A smaller one is left on an element that follows within about 100 ms: about 2.1 A peak for about 0.5 ms, against about 3 A (the current-sense amplifier's clamp) for more than 1 ms on stock 74.2. PA-current telemetry showed no 4095 readings in 10 key-downs, at drive 0 or at 5 W, against 18–20 on stock 74.2.
- **No change in output at 5 W.** Forward power is within about 1 % of stock 74.2.
- **The drain-on test build (75.90) also loses its PA-enable spike:** 0.71 A peak instead of 3.2 A.
- **My model was optimistic** about the second element: it predicted no spike there. The residual comes partly from the faster bias start overshooting, which the model left out (details below).

![PA current for two CW elements 100 ms apart, measured, one board state per row: stock 74.2; B109 only; B109 + B97/B105; 75.90 with all three caps](images/keydown_surge3/keydown_multiples.png)

Each row is a measurement on the same board, with two 40 ms elements 100 ms apart on one time axis; shading is transmit. Rows 2 and 3 run 75.24, which switches the drain and the bias together at key-down, exactly as stock 74.2 does.

## The changes

Three 0603 caps on the top side; locations are in the follow-up page.

| Part | Was | Now | What it does |
|---|---|---|---|
| B109 | 0.1 µF | 4.7 nF | LP2985 (U19) noise bypass; sets how fast +VBIAS starts. TI recommends 10 nF. |
| B97, B105 | 0.1 µF | 10 nF C0G | DC blocks in the drain-to-gate feedback (in series with R92/R99, 270 Ω) |

At 1.8 MHz, 10 nF is 8.8 Ω in series with 270 Ω, so the HF feedback is essentially unchanged. The 5 W forward power below agrees.

I changed B109 first and measured, then changed B97/B105 and measured again.

## B109 alone

![The first 4 ms of each element: drain, Q3 gate and PA current](images/keydown_surge3/first_4ms.png)

**The first dit.** With the bias supply starting in a few milliseconds, the gate is at 2.8 V by 5 ms instead of 1.3 V, and on the first element after idle the PA current is up (about 0.2 A, the drive-0 quiescent level) by 10 ms instead of after about 55 ms. The first element now behaves like the second.

**The spike gets longer, not higher.** I expected the faster bias to add to the kick and push the gate higher. It didn't. The gate sits on a plateau at about 3.55 V for as long as the drain is still rising: when the PA conducts hard, the drain regulator's current limit slows the drain ramp, and that holds the kick constant. With the bias coming up underneath, the plateau simply lasts longer.

| B109 only, 75.24, drive 0 | Stock 74.2 | B109 4.7 nF |
|---|---|---|
| Gate peak | 3.55 V | 3.56–3.57 V |
| Time above 2 A, first element | 1.0 ms | 1.45–1.61 ms |
| Time above 2 A, second element | 0.6–1.3 ms | 1.0–1.3 ms |
| Drain 10–90 % | 0.22–0.90 ms | 0.22–1.30 ms |

There were no current-limit steps on the drain, and the extra energy is about 12 mJ on the first element. Still, B109 alone is not a change to make by itself.

## B109 + B97/B105

| 75.24, drive 0 (scope, 5 pairs at 60, 100 and 200 ms gaps) | Stock 74.2 | B109 + B97/B105 |
|---|---|---|
| First element: gate peak | 3.55 V | 2.86–2.87 V (the normal bias) |
| First element: current | ≈ 3 A, ≈ 1 ms | a 0.7 A blip, ≈ 0.1 ms |
| Second element: gate peak | 3.53 V | 3.43–3.47 V |
| Second element: current | ≈ 3 A, ≈ 1 ms | 2.1–2.4 A peak, ≈ 0.5 ms wide |
| Drain 10–90 % | 0.22–0.90 ms | 0.22–0.49 ms, a clean ramp |

The 0.7 A blip at the very start of the drain ramp is there in every capture with the new caps, including the 75.90 PA enable below. It appears to be the drain-side capacitors charging through the current-sense resistor, not the PA conducting.

**Telemetry** (10 key-downs, 0.3 s on / 1 s off, MOX with a carrier, 40 m):

| | Stock 74.2 | 75.24, stock caps | 75.24, all three caps |
|---|---|---|---|
| PA-current readings at 4095, drive 0 | 20 | 3 | 0 |
| PA-current readings at 4095, 5 W | 18 | | 0 |
| First key after idle: RF 10 % / 90 %, drive 0 | | 59 / 78 ms | 22 / 26 ms |
| First key after idle: RF 10 % / 90 %, 5 W | 57 / 72 ms | | 23 / 23 ms |
| Other keys: RF 10 % / 90 %, drive 0 | | 24–26 / 34–37 ms | 23–26 / 27–30 ms |
| Steady forward power, 5 W (counts) | 1672–1680 | | 1690–1696 |

The 75.24 stock-caps run had fewer 4095 readings than stock 74.2 because telemetry samples a 1 ms spike only now and then; the scope shows the two builds with the same spike.

### Why a spike is left on the second element

On a second element within about 100 ms, the gate starts from 1.5–2.2 V, because the bias hasn't decayed since the first. It then overshoots its normal 2.87 V to about 3.45 V. Two things add up:

- **The kick through 10 nF is bigger than I estimated.** I scaled the model from the stock caps' marked 100 nF. The stock parts are probably X7R, which under DC bias usually measure well below their marked value, so the fitted gate capacitance was probably too high, and the divider with 10 nF is larger than the 0.1 the model used.
- **The faster bias start overshoots.** On 75.90 there's no drain step at key-down at all, yet the gate still overshoots to 3.07 V on the second element and the PA draws a 0.6 A blip. That overshoot comes from +VBIAS restarting quickly (the LP2985 with a small bypass cap), not from the feedback caps. With the stock B109, the follow-up page saw a smaller version of this, about 2.95 V, at a 60 ms gap.

4.7 nF for B97/B105 would roughly halve the kick, but it wouldn't touch the bias overshoot. I haven't tried it. The residual is about a fifth of the stock spike's charge, and it never reaches the telemetry's 4095 level, so I don't think it's urgent.

## 5 W

Drive 15 on 40 m, into the 40 dB pad:

- **Scope (one pair at a 100 ms gap):** first element, a 0.68 A blip; second element, gate peak 3.38 V and 1.86 A peak.
- **Telemetry:** see the table above. No 4095 readings, the first key's RF on time, forward power within about 1 % of stock.

## The drain-on test build (75.90) with the new caps

![75.90 PA enable, never keyed: drain, gate and current, with B97/B105 at 0.1 µF and at 10 nF](images/keydown_surge3/drainon_pa_enable.png)

- **PA enable:** the one drain step 75.90 has left now kicks the gate to 0.93 V instead of 3.62 V, and the current peaks at 0.71 A (the capacitor-charging blip) instead of 3.2 A.
- **Key-downs:** the first element is clean and starts on time. The second element has the 3.07 V / 0.6 A bias-overshoot blip described above.
- Its cost in receive is unchanged: the drain regulator still runs while the PA is enabled, with its unsynchronised comb around 1.7, 2.5 and 3.4 MHz.

With the caps changed, stock 74.2 sequencing is nearly as clean as 75.90 and has no receive comb, so for a board with the caps changed I don't see a reason to use the drain-on build.

## Open questions

- **Quiescent current is up about 30 %.** With the PA keyed and no carrier, the telemetry reads 447–454 counts at 290 ms, against 341–348 on 17 December. On the square law that's about 30 mV more gate bias; the scope shows the gate settling at 2.87–2.89 V. A cap change shouldn't move the bias voltage, so this may be temperature or something else; I haven't found the cause. It probably also explains why drive-0 forward power reads about 9 % higher than before. At 5 W it makes no measurable difference.
- **PA-current telemetry scale.** The factor-of-two disagreement between the scope and tx_test's conversion, noted on the follow-up page, is still unresolved. Counts and timing are unaffected.
- **Transmit spectrum.** Not measured yet with the new caps; it's next, with the tinySA and the box closed.

## How it was measured

- **Board and setup:** the same HL2 build 9 as before, 40 m, drive 0 (about 0.15 W) and drive 15 (5 W) into a 40 dB pad, 20 ms latency.
- **Scope:** Rigol DS1054Z, grounds at CN1 pin 2. CH1 EXTTR, CH2 +VPA at DB14, CH3 INA199 output (A = V / 2; it clamps near 3 A), CH4 Q3 gate at R92 pad 2. CW keyed from software through the I/Q stream: two 40 ms elements at gaps of 60, 100 and 200 ms.
- **Telemetry:** status frames at 384 ksps, about 1,500 PA-current readings a second.
- **Builds:**
  - stock 74.2 (883a338), stock caps, from the earlier sessions;
  - 75.24 ([v75.24-cicfir12tx](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.24-cicfir12tx), 1142647): 12 receivers plus TX, with the PA keyed exactly as stock 74.2;
  - 75.90 ([v75.90-drainon](https://github.com/stevenmburns/Hermes-Lite2/releases/tag/v75.90-drainon), b722922).
- **Not tested:** other bands with the scope, long transmissions, 4.7 nF in B97/B105, and other boards.

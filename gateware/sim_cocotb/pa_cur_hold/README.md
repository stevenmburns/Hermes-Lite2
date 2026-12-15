# pa_cur_hold

`make` (in the Hermes-Lite2 venv). Checks that the reported PA current keeps its pre-key-down value for
30 ms after the drain supply switches on, through full-scale bursts at 2-4 ms (bias LDO switch-on,
stock 74.2) and 15-22 ms (drain inrush with the bias held on, 75.22 and later), then follows the live
reading; and that in receive it follows the input one clock later. `MS_CLKS` shortens the millisecond.
Run with `EXTRA_ARGS=-GHOLD_MS=10` to see the hold test fail.

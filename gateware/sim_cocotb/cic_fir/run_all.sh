#!/bin/sh
# Each test in its own simulation from power-up (the pruned CIC's state does not
# wash out bit-exactly between tests). Results go to results_<rate>_<test>.log.
set -u
n=${CIC_N:-4}
export CIC_N=$n
export HB=${HB:-0}
[ "$HB" = 1 ] && n=${n}hb
fail=0
for rate in 2 1 0 3; do
  for t in test_full_scale_random test_quiet_random test_saturation test_tones; do
    log=results_n${n}_${rate}_${t}.log
    if make RATE=$rate COCOTB_TEST_FILTER=$t > $log 2>&1 && grep -q 'FAIL=0' $log; then
      echo "N=$n rate $rate $t: pass"
    else
      echo "N=$n rate $rate $t: FAIL (see $log)"; fail=1
    fi
  done
done
log=results_n${n}_switch.log
if make COCOTB_TEST_FILTER=test_rate_switch\$ > $log 2>&1 && grep -q 'FAIL=0' $log; then
  echo "N=$n rate switch: pass"
else
  echo "N=$n rate switch: FAIL (see $log)"; fail=1
fi
log=results_n${n}_switch384.log
if make COCOTB_TEST_FILTER=test_rate_switch_384 > $log 2>&1 && grep -q 'FAIL=0' $log; then
  echo "N=$n rate switch 384: pass"
else
  echo "N=$n rate switch 384: FAIL (see $log)"; fail=1
fi
exit $fail

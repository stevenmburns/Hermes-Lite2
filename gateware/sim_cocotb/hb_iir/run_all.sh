#!/bin/sh
# Each test in its own simulation from power-up (the RAM state carries over
# between tests). Results go to results_<test>.log.
set -u
fail=0
for t in test_full_scale_random test_worst_case test_tones test_quiet_then_zero; do
  log=results_$t.log
  if make COCOTB_TEST_FILTER=$t\$ > $log 2>&1 && grep -q 'FAIL=0' $log; then
    echo "$t: pass"
  else
    echo "$t: FAIL (see $log)"; fail=1
  fi
done
exit $fail

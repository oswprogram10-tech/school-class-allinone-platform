#!/bin/bash
# usage: run_browser.sh <label> <checkout> <port>
S=/tmp/claude-0/-home-user-school-class-allinone-platform/475ad524-fdd2-5bcd-95af-6ac29b765f8e/scratchpad
cd "$2" || exit 1
for t in run_browser_35 run_foundation_browser run_curriculum_browser; do
  [ -f $S/br_${1}_$t.txt ] && grep -q "^EXIT" $S/br_${1}_$t.txt && continue
  TEST_PORT=$3 TEST_RESULT_DIRECTORY=$S/br_$1 TEST_FIXTURE_DIRECTORY=$S/br_${1}_fx timeout 900 node tests/$t.js > $S/br_${1}_$t.txt 2>&1
  echo "EXIT $?" >> $S/br_${1}_$t.txt
done

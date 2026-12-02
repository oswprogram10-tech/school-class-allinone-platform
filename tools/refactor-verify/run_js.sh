#!/bin/bash
# usage: run_js.sh <checkout dir> <out file>; runs each tests/test_*.js separately
cd "$1" || exit 1
: > "$2"
for f in tests/test_*.js; do
  out=$(timeout 300 node --test "$f" 2>&1)
  p=$(echo "$out" | grep -E "^# pass" | awk '{print $3}'); fl=$(echo "$out" | grep -E "^# fail" | awk '{print $3}'); sk=$(echo "$out" | grep -E "^# skipped" | awk '{print $3}')
  echo "$f pass=${p:-?} fail=${fl:-?} skipped=${sk:-?}" >> "$2"
done
echo DONE >> "$2"

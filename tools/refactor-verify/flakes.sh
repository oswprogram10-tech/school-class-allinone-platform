#!/bin/bash
# usage: flakes.sh <old rev> <new rev> files... ; compares pyflakes messages (line numbers stripped)
old=$1; new=$2; shift 2
for f in "$@"; do
  git show "$old:$f" | python -m pyflakes 2>&1 | sed -E 's/^<stdin>:[0-9]+:[0-9]+:? ?//' | sort > /tmp/fl_old.txt
  git show "$new:$f" | python -m pyflakes 2>&1 | sed -E 's/^<stdin>:[0-9]+:[0-9]+:? ?//' | sort > /tmp/fl_new.txt
  echo "== $f: old=$(wc -l < /tmp/fl_old.txt) new=$(wc -l < /tmp/fl_new.txt)"
  diff /tmp/fl_old.txt /tmp/fl_new.txt | grep "^[<>]" | sed 's/^</  removed:/; s/^>/  ADDED:/'
done

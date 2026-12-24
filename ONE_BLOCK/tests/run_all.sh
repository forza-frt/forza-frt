#!/usr/bin/env bash
# Full QA run (about a minute): imports, unit tests, all 60 levels through the UI, layouts,
# solver validation of all 96 levels in 4 shards, and the report. Needs `godot` 4.7 on PATH.
set -u
cd "$(dirname "$0")/.."; mkdir -p build; touch build/.gdignore
godot --headless --import . >build/import.log 2>&1
run() { local name=$1; shift; timeout 300 godot --headless "$@" >"build/$name.log" 2>&1; echo "$? $name"; }
{
  run unit res://tests/run_tests.tscn &
  run layouts res://tests/layouts.tscn &
  run playthrough res://tests/e2e.tscn -- mode=all &
  run regress res://tests/e2e.tscn -- mode=regress &
  for i in 0 1 2 3; do run "validate$i" -s tests/validate_levels.gd -- shard=$i/4 "out=res://build/v$i.json" & done
  wait
} | tee build/status.txt
python3 tools/make_report.py
grep -hE '^FAIL|SCRIPT ERROR' build/{unit,layouts,playthrough,regress,validate?}.log
! grep -qv '^0 ' build/status.txt && echo "ALL GREEN" || { echo "FAILURES, see build/*.log"; exit 1; }

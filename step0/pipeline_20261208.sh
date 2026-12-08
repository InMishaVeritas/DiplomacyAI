#!/usr/bin/env bash
# 2026-12-08: long DeepSeek games -> analysis, then sequential replays of g1 turning points -> analysis -> comparison.
set -u
cd /home/misha/DiplomacyAI
PY=harness/.venv/bin/python
SRC=runs/20261129_123942_baseline_deepseek_g1

while pgrep -f "deepseek_long_g[34]" >/dev/null; do sleep 30; done
echo "== long games done $(date +%T)"
for d in runs/*_deepseek_long_g[34]; do
  tail -1 runs/deepseek_long_${d##*_long_}.log
  $PY step0/analyze.py "$d" --out analysis_v2 > "$d/analyze_v2.log" 2>&1 || echo "analysis failed: $d"
done

for spec in "S1902M F1902M" "F1903M W1903A"; do
  set -- $spec
  for i in 1 2 3; do
    $PY step0/run_game.py --arm baseline --tag replay_g1_${1}_r$i --model deepseek/deepseek-v3.2 --provider featherless/fp8 \
      --no-reasoning --max-year 1903 --budget 0.5 --resume-from $SRC --resume-phase $1 --end-at-phase $2 > runs/replay_g1_${1}_r$i.log 2>&1
    tail -1 runs/replay_g1_${1}_r$i.log
    d=$(ls -d runs/*_replay_g1_${1}_r$i | tail -1)
    $PY step0/analyze.py "$d" --out analysis_v2 --phases $1 > "$d/analyze_v2.log" 2>&1 || echo "analysis failed: $d"
  done
  $PY step0/compare_replays.py $1 $SRC $(ls -d runs/*_replay_g1_${1}_r*) > runs/compare_replays_$1.md
done
echo "== all done $(date +%T)"

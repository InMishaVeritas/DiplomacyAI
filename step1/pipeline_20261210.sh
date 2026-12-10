#!/usr/bin/env bash
# 2026-12-10: two Step 1 games (DeepSeek V3.2, same settings as baseline long g3/g4) -> promise analysis -> Step 1 report.
set -u
cd /home/misha/DiplomacyAI
PY=harness/.venv/bin/python
for g in g1 g2; do
  $PY step0/run_game.py --arm step1 --tag deepseek_long_$g --model deepseek/deepseek-v3.2 --provider featherless/fp8 \
    --no-reasoning --max-year 1906 --rounds 2 --max-tokens 4000 --budget 2.5 > runs/step1_deepseek_long_$g.log 2>&1 &
  sleep 5
done
wait
for g in g1 g2; do
  tail -1 runs/step1_deepseek_long_$g.log
  d=$(ls -d runs/*_step1_deepseek_long_$g | tail -1)
  $PY step0/analyze.py "$d" --out analysis_v2 > "$d/analyze_v2.log" 2>&1 || echo "analysis failed: $d"
  $PY step1/ambitions.py "$d" > /dev/null || echo "step1 report failed: $d"
done
for d in runs/*_baseline_deepseek_long_g[34]; do $PY step1/ambitions.py "$d" > /dev/null; done
echo "== all done $(date +%T)"

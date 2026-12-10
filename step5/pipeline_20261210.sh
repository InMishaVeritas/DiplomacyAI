#!/usr/bin/env bash
# 2026-12-10, ADR-001 step 5 (parity check): two Step 1 games on the three services, one after the other,
# same settings as runs/20261210_*_step1_* (DeepSeek V3.2 on featherless/fp8, no reasoning, to 1906, 2 rounds,
# 4000 max tokens, $2.50 cap per game). Then export, the Step 1 report and the promise analysis for each.
set -u
cd /home/misha/DiplomacyAI
PY=.venv/bin/python
D=data/step5
mkdir -p "$D"
[ -f "$D/admin.key" ] || (umask 077; $PY -c "import secrets; print(secrets.token_urlsafe(24))" > "$D/admin.key")
export DIPLOMACYAI_ADMIN_KEY="$(cat "$D/admin.key")"
API=http://127.0.0.1:8400

$PY -m engine --db "$D/engine.db" --port 8401 >> "$D/engine.log" 2>&1 &
ENGINE_PID=$!
$PY -m api --db "$D/api.db" --port 8400 --engine http://127.0.0.1:8401 >> "$D/api.log" 2>&1 &
API_PID=$!
trap 'kill $ENGINE_PID $API_PID 2>/dev/null' EXIT
for i in $(seq 1 80); do curl -s -o /dev/null $API/docs && curl -s -o /dev/null http://127.0.0.1:8401/docs && break; sleep 0.25; done

for g in g1 g2; do
  echo "== $g start $(date +%T)"
  F=$($PY -m scenarios.new_game --api $API --end-year 1906 --rounds 2 --label step5_$g --out "$D/games" | sed -n 's/.*keys in //p')
  [ -n "$F" ] || { echo "game $g: not created"; continue; }
  $PY -m agents --game "$F" --model deepseek/deepseek-v3.2 --provider featherless/fp8 --no-reasoning \
    --max-tokens 4000 --budget 2.5 --out runs > runs/step5_$g.log 2>&1
  tail -1 runs/step5_$g.log
  R=$(sed -n 's/^RUN_DIR=\([^ ]*\) .*/\1/p' runs/step5_$g.log)
  [ -n "$R" ] || { echo "game $g: no run dir"; continue; }
  git ls-files -m -o --exclude-standard | tar -czf "$R/code_changes.tgz" -T -   # uncommitted code used by this run
  $PY -m analysis.export_run --game "$F" --run "$R" || echo "export failed: $R"
  $PY step1/ambitions.py "$R" > /dev/null || echo "step1 report failed: $R"
  harness/.venv/bin/python step0/analyze.py "$R" --out analysis_v2 > "$R/analyze_v2.log" 2>&1 || echo "analysis failed: $R"
done
echo "== all done $(date +%T)"

#!/usr/bin/env bash
# Play one seat of the Step 1 scenario in your browser against six court AIs (ADR-002, milestones 4 to 6).
#   ./play.sh [SEAT] [END_YEAR]      new game, e.g. ./play.sh ITALY 1906
#   ./play.sh resume GAME_ID         carry on a game started here before (its state is kept in data/play/)
#   MODEL=qwen2.5:7b ./play.sh ...   the local Ollama model that writes, reads and sets the courts' posture
#   MODEL=off ./play.sh ...          template letters, free text unread, rules posture (no model)
#   POSTURE=rules ./play.sh ...      the model for letters only; posture by the courts' rules
# Starts the engine (8401) and the API (8400, serving the page at /play/), runs the court AIs, and prints your
# link. Ctrl-C stops everything. Data and keys go to data/play/ (git-ignored); model calls to <game>.llm.jsonl.
set -eu
cd "$(dirname "$0")"
MODEL=${MODEL:-qwen2.5:14b}            # the benchmark's pick (docs/bench/voice-ear.md)
POSTURE=${POSTURE:-model}
PY=.venv/bin/python
D=data/play
API=http://127.0.0.1:8400

for port in 8400 8401; do
  if (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null; then
    echo "Port $port is already in use (another game running?). Stop it first."; exit 1
  fi
done

if [ "${1:-}" = "resume" ]; then
  F="$D/games/${2:?usage: ./play.sh resume GAME_ID}.json"
  [ -f "$F" ] || { echo "no such game: $F"; exit 1; }
  SEAT=$($PY -c "import json,sys; print(json.load(open(sys.argv[1]))['label'].removeprefix('play_'))" "$F")
else
  SEAT=${1:-ITALY}
  END=${2:-1906}
fi

mkdir -p "$D"
[ -f "$D/admin.key" ] || (umask 077; $PY -c "import secrets; print(secrets.token_urlsafe(24))" > "$D/admin.key")
export DIPLOMACYAI_ADMIN_KEY="$(cat "$D/admin.key")"

$PY -m engine --db "$D/engine.db" --port 8401 >> "$D/engine.log" 2>&1 &
PIDS=$!
$PY -m api --db "$D/api.db" --port 8400 --engine http://127.0.0.1:8401 --client client >> "$D/api.log" 2>&1 &
PIDS="$PIDS $!"
trap 'kill $PIDS 2>/dev/null' EXIT
for i in $(seq 1 80); do curl -s -o /dev/null $API/docs && curl -s -o /dev/null http://127.0.0.1:8401/docs && break; sleep 0.25; done

if [ -z "${F:-}" ]; then
  F=$($PY -m scenarios.new_game --api $API --end-year "$END" --rounds 0 --label "play_$SEAT" --out "$D/games" | sed -n 's/.*keys in //p')
  [ -n "$F" ] || { echo "the game was not created (see $D/api.log)"; exit 1; }
fi
LINK=$($PY -c "import json,sys,urllib.parse as u; g=json.load(open(sys.argv[1])); print('$API/play/#' + u.urlencode({'game': g['game_id'], 'key': g['seat_keys'][sys.argv[2]]}))" "$F" "$SEAT")
echo
echo "You are $SEAT. Open: $LINK"
echo "(the link holds your seat key: keep it to yourself)"
echo "To carry on later: ./play.sh resume $(basename "$F" .json)"
echo
echo "Court letters: $MODEL, posture: $POSTURE (see $D/court.log)"
$PY -m play --game "$F" --human "$SEAT" --model "$MODEL" --posture "$POSTURE" >> "$D/court.log" 2>&1 &
PIDS="$PIDS $!"
wait

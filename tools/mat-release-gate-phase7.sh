#!/bin/bash
# Release the mat-demo operator gate and watch the detour trial.
set -u
NS=zhang-test
POD=mat-demo-hotel-mat-fixture
OUT=out/phase7/mat/trial
mkdir -p "$OUT"

TOKEN=$(python3 -c "import json; print(json.load(open('out/phase7/mat/staged/operator-ready.json'))['token'])")
echo "operator token: $TOKEN"

echo '{"token": "'"$TOKEN"'", "action": "start_navigation"}' > /tmp/operator-start.json
oc -n "$NS" cp /tmp/operator-start.json "$POD:/tmp/phase5-native-results/operator-start.json" -c guard 2>&1 | tail -1
echo "gate released at $(date -u +%H:%M:%SZ)"

start=$SECONDS
goal=0
while [ $((SECONDS - start)) -lt 420 ]; do
  if oc -n "$NS" exec "$POD" -c guard -- grep -q "Goal succeeded" /tmp/phase5-native-results/bt_navigator.log 2>/dev/null; then
    echo "GOAL_SUCCEEDED at $(date -u +%H:%M:%SZ) ($((SECONDS - start))s after release)"
    goal=1
    break
  fi
  phase=$(oc -n "$NS" exec "$POD" -c guard -- cat /tmp/phase5-native-results/operator-ready.json 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('phase','?'))" 2>/dev/null)
  echo "t=$((SECONDS - start))s phase=$phase"
  sleep 15
done

sleep 10
# Snapshot the runtime trees (results + verifier summary)
oc -n "$NS" exec "$POD" -c guard -- tar czf - -C /tmp phase5-native-results phase5-sam3-shared > "$OUT/runtime-snapshot.tgz" 2>/dev/null
ls -la "$OUT/runtime-snapshot.tgz"
if [ "$goal" = "1" ]; then
  echo "DETOUR TRIAL: GOAL REACHED"
else
  echo "DETOUR TRIAL: goal not observed within window — inspect snapshot"
fi

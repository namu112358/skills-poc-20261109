#!/usr/bin/env bash
# W38（原則にどうやってたどり着くか）の 1 連を動かす。poc/tasks/wf-W38-design.md。
# 使い方: poc/scripts/w38_chain.sh <learn-plain|learn-pstack> <連の番号>
#   W10 → W15 → W14 を順に解かせ、課題ごとに採点して指摘を返し、振り返りで書かれた決まり（LEARNED.md）を次の課題に持ち越す。
#   最後に、それまで見ていない W37 を 2 回、最後の決まりを足して解かせて採点する（W37 では振り返りをしない）。
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ARM="$1"; N="$2"
RAW="$ROOT/poc/results/workflow/raw"
RULES="$RAW/w38-$ARM-$N-rules.md"; : > "$RULES"
export POC_MAX_TRIAL_USD=10 POC_MAX_NUDGES=2 POC_ALLOW_W35=1
for W in W10 W15 W14; do
  ID="$W-$ARM-7$N"
  POC_LEARNED_FILE="$RULES" POC_AFTER_HOOK="python3 $ROOT/poc/scripts/w38_feedback.py" bash "$ROOT/poc/scripts/run-trial.sh" "$W" "$ARM" "7$N"
  [[ -s "$RAW/$ID/learned.md" ]] && cp "$RAW/$ID/learned.md" "$RULES"
  echo "finished $ID rules=$(wc -l < "$RULES") lines"
done
for R in "7$N" "8$N"; do
  POC_LEARNED_FILE="$RULES" bash "$ROOT/poc/scripts/run-trial.sh" W37 "$ARM" "$R"
  python3 "$ROOT/poc/scripts/grade_w37.py" "W37-$ARM-$R" | tail -1
  echo "finished W37-$ARM-$R"
done

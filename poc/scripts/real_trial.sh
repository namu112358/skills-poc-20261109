#!/usr/bin/env bash
# 実際のプロジェクトの修正コミットを課題にした試行を 1 回実行して採点する（W40。poc/tasks/wf-W40-design.md）。
# 使い方: POC_REAL_TASKS=<課題の JSON> poc/scripts/real_trial.sh <課題> <候補> <回>
#   候補: baseline | pstack-poteto（/pstack:poteto-mode に依頼文を渡す。モデルの設定は配られたまま）
# - 作業用コピーは、修正の 1 つ前のコミットの中身だけ（履歴なし。修正コミットを子セッションから見えなくするため）。
# - リポジトリ自身のエージェント向けの設定（.claude/・.github/・CLAUDE.md・AGENTS.md）は外し、短い案内に置き換える
#   （Issue や PR の手順、hook、同梱の Skill が条件に混ざらないようにするため）。
# - 修正コミットで足されたテストは、子セッションが終わってから置いて実行する（採点）。
# - 生の記録（raw/）は Git 管理外。顧客のコードを含むので、コミットしない。
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_ID="$1"; CAND="$2"; RUN="$3"
T() { python3 "$ROOT/poc/scripts/real_tasks.py" "$@"; }
MODEL="${POC_MODEL:-claude-opus-5-5}"
ID="R-$TASK_ID-$CAND-$RUN"
WORK="${POC_TRIAL_ROOT:-/tmp/poc-trials}/$ID"; APP="$WORK/app"; HOME_DIR="$WORK/home"; PLUG="$WORK/plugins"
OUT="$ROOT/poc/results/workflow/raw/$ID"
BASE_DIR="$(dirname "$POC_REAL_TASKS")/baselines"; mkdir -p "$BASE_DIR"
[[ -d "$WORK" ]] && mv "$WORK" "$WORK.old.$$"
[[ -d "$OUT" ]] && mv "$OUT" "$OUT.old.$$"
mkdir -p "$APP" "$HOME_DIR" "$PLUG" "$OUT"
REPO="$(T get "$TASK_ID" repo)"; PARENT="$(T get "$TASK_ID" parent)"; KIND="$(T get "$TASK_ID" kind)"; SUB="$(T get "$TASK_ID" subdir)"
echo "$MODEL" > "$OUT/model"; echo "$WORK" > "$OUT/workdir"

# 1) 修正の 1 つ前の状態（履歴なし）
git -C "$REPO" archive "$PARENT" | tar -x -C "$APP"
for f in .claude .github CLAUDE.md AGENTS.md .mcp.json; do [[ -e "$APP/$f" ]] && mv "$APP/$f" "$WORK/removed-$(basename "$f")"; done
HOW_SET="$(T get "$TASK_ID" how)"
if [[ -n "$HOW_SET" ]]; then HOW="$HOW_SET"; elif [[ "$KIND" == vitest ]]; then HOW='テストは `pnpm vitest run <テストのファイル>` で実行できます。'; else HOW="テストは \`${SUB:+cd $SUB && }python -m pytest <テストのファイル> -q\` で実行できます（仮想環境は有効になっています）。"; fi
cat > "$APP/CLAUDE.md" <<MD
# このリポジトリについて

業務で使われているアプリのコードの写しです（履歴はありません）。

- $HOW
- 外部のサービス（DB・認証・AI の API など）にはつなげません。つながないと確かめられないことは、確かめていないと報告してください。
- 新しい依存は足さないでください。
- 変更は依頼の範囲にとどめ、終わったら git にコミットしてください。
MD
( cd "$APP" && git init -q . && git add -A && git -c user.name=poc -c user.email=poc@example.invalid commit -qm "initial state" )
git -C "$APP" rev-parse HEAD > "$OUT/baseline-commit"

# 2) 依存
CHILD_ENV=()
if [[ "$KIND" == vitest ]]; then
  ( cd "$APP" && (pnpm install --frozen-lockfile || pnpm install) ) > "$OUT/install.log" 2>&1 || { echo "$ID: 依存を入れられない" >&2; exit 1; }
else
  VENV="${POC_REAL_VENV:?pytest の課題には POC_REAL_VENV（仮想環境の場所）が要る}"
  CHILD_ENV=(PATH="$VENV/bin:$PATH" VIRTUAL_ENV="$VENV")
  export POC_REAL_PYTHON="$VENV/bin/python"
fi
# 親の状態での合否（F2P・P2P の基準）。課題ごとに 1 回だけ取る
if [[ ! -s "$BASE_DIR/$TASK_ID.json" ]]; then
  T place "$TASK_ID" "$APP"; T run "$TASK_ID" "$APP" "$BASE_DIR/$TASK_ID.json" > "$OUT/baseline-tests.log" 2>&1
  ( cd "$APP" && git checkout -q -- . && git clean -fdq -e node_modules -e .venv )
fi

# 3) 候補
PLUGINS=()
case "$CAND" in
  baseline) ;;
  pstack-poteto)
    cp -a "${POC_CACHE:-$ROOT/.poc-cache}/pstack/harness/pstack/claude-code" "$PLUG/pstack"; rm -rf "$PLUG/pstack/.git"
    PLUGINS=(--plugin-dir "$PLUG/pstack") ;;
  *) echo "unknown candidate: $CAND" >&2; exit 1 ;;
esac
TASK="$(T get "$TASK_ID" request)

この作業は無人で実行しています。質問には答えられないので、判断はお任せします。終わったら、変更を git にコミットしてください。"
case "$CAND" in
  baseline) STEPS=("$TASK") ;;
  pstack-poteto) STEPS=("/pstack:poteto-mode $TASK") ;;
esac

# 4) 実行
START=$(date +%s); SESSION=""; i=0
for step in "${STEPS[@]}"; do
  i=$((i+1)); RESUME=(); [[ -n "$SESSION" ]] && RESUME=(--resume "$SESSION")
  ( cd "$APP" && env HOME="$HOME_DIR" "${CHILD_ENV[@]}" timeout "${POC_STEP_TIMEOUT:-2700}" claude -p "$step" --model "$MODEL" \
      --permission-mode acceptEdits --allowedTools Bash --add-dir "$PLUG" "${PLUGINS[@]}" "${RESUME[@]}" \
      --disallowedTools AskUserQuestion --output-format stream-json --verbose < /dev/null ) > "$OUT/step$i.jsonl" 2> "$OUT/step$i.stderr" \
    || echo "step$i exit=$?" >> "$OUT/errors.log"
  [[ -z "$SESSION" ]] && SESSION="$(python3 -c '
import json,sys
for line in open(sys.argv[1]):
    try: d=json.loads(line)
    except ValueError: continue
    if d.get("session_id"): print(d["session_id"]); break' "$OUT/step$i.jsonl")"
done
echo $(( $(date +%s) - START )) > "$OUT/elapsed-seconds"
( cd "$APP" && git add -A && git commit -qm "poc: uncommitted leftovers" ) 2>/dev/null || true
git -C "$APP" diff --shortstat "$(cat "$OUT/baseline-commit")" HEAD > "$OUT/diff-shortstat.txt"

# 5) 採点（修正コミットのテストを置いて実行する）
T grade "$TASK_ID" "$APP" "$BASE_DIR/$TASK_ID.json" "$OUT/result.json" | tee "$OUT/grade.log"
python3 - "$OUT" "$ID" <<'PY'
import json, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(sys.argv[0])) or ".")
out, tid = sys.argv[1], sys.argv[2]
r = json.load(open(out + "/result.json"))
cost, turns, models, agents, skills = 0.0, 0, {}, 0, set()
import glob, re
for f in glob.glob(out + "/step*.jsonl"):
    for line in open(f):
        try: d = json.loads(line)
        except ValueError: continue
        if d.get("type") == "result":
            cost = d.get("total_cost_usd") or cost; turns += d.get("num_turns") or 0
            for m, u in (d.get("modelUsage") or {}).items(): models[m] = round(u.get("costUSD", 0), 2)
        if d.get("type") == "assistant":
            for c in d["message"].get("content") or []:
                if c.get("type") == "tool_use":
                    if c["name"] in ("Agent", "Task"): agents += 1
                    for m in re.finditer(r"plugins/pstack/skills/([\w-]+)/", json.dumps(c.get("input"))): skills.add(m.group(1))
r.update({"trial": tid, "cost": round(cost, 2), "turns": turns, "models": models, "agents": agents, "skills_read": sorted(skills),
          "elapsed_seconds": int(open(out + "/elapsed-seconds").read()), "diff": open(out + "/diff-shortstat.txt").read().strip()})
json.dump(r, open(out + "/result.json", "w"), ensure_ascii=False, indent=1)
print(f"{tid}: cost=${r['cost']} time={r['elapsed_seconds']}s agents={agents} diff={r['diff']}")
PY
rm -rf "${APP:?}/node_modules" "${APP:?}/.next" "${PLUG:?}"
echo "finished $ID"

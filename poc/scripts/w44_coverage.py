#!/usr/bin/env python3
"""W44: Issue の本文が、W37 の隠しテストの決まり（29 件）を何件押さえているかを、判定役（claude -p）に数えさせる。

使い方: w44_coverage.py <隠しテストの結果がある採点の記録.json> <ISSUE.md>...
判定役には、Issue の本文と決まりの一覧だけを渡す（どの条件が書いた Issue かは渡さない。ファイル名も渡さない）。
出力: 1 行 1 Issue の JSON（押さえた決まりの番号）。判定は 1 Issue につき 2 回行い、2 回とも「書いてある」としたものだけを数える。
"""
import json, subprocess, sys, tempfile

def judge(rules, issue_text):
    prompt = (
        "次の Issue の本文に、下の決まりが 1 つずつ「実装者が守るべきこととして書かれているか」を判定してください。\n"
        "- その決まりを守らないと Issue の記述（期待する動作・受入条件・補足）に反する、と読めるなら true。\n"
        "- 触れていない、または逆のことが書いてあるなら false。迷うものは false。\n"
        "- 出力は JSON だけ。形式: {\"H01\": true, \"H02\": false, ...}\n\n## 決まり\n"
        + "\n".join(f"- {r['id']}: {r['name']}" for r in rules)
        + "\n\n## Issue の本文\n" + issue_text
    )
    with tempfile.TemporaryDirectory() as d:
        out = subprocess.run(["claude", "-p", prompt, "--model", "claude-sonnet-5-5", "--allowedTools", ""],
                             capture_output=True, text=True, cwd=d, timeout=600).stdout
    s = out[out.find("{"): out.rfind("}") + 1]
    return json.loads(s)

def main():
    rules = [{"id": x["id"], "name": x["name"]} for x in json.load(open(sys.argv[1]))["hidden"]]
    for path in sys.argv[2:]:
        text = open(path).read()
        a, b = judge(rules, text), judge(rules, text)
        both = [r["id"] for r in rules if a.get(r["id"]) is True and b.get(r["id"]) is True]
        either = [r["id"] for r in rules if (a.get(r["id"]) is True) != (b.get(r["id"]) is True)]
        print(json.dumps({"issue": path, "covered": len(both), "missing": [r["id"] for r in rules if r["id"] not in both], "disagree": either}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()

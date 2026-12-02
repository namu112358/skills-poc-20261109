#!/usr/bin/env python3
"""W35（pstack）: 試行の記録から、pstack の手順がどこまで動いたかを数える。

使い方: python3 poc/scripts/w35_process.py <試行ID> [<試行ID> ...]
点数ではなく「設計どおりに動いたか」を見るための事実だけを出す（poc/tasks/wf-W35-design.md §3）。
  - サブエージェントの数・種類・指定されたモデル
  - 実際に使われたモデル（result の modelUsage）
  - 読んだ pstack の Skill・手順書
  - 拒否されたツール呼び出しの数
  - 起動したサーバーに HTTP で当てたか（curl / fetch を localhost に）
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "poc" / "results" / "workflow" / "raw"


def analyze(trial):
    out = {"trial": trial, "agents": [], "skills_read": set(), "playbooks": set(), "denied": 0,
           "http_check": False, "models": {}, "cost": 0.0, "turns": 0, "tools_top": 0, "tools_sub": 0}
    steps = sorted(glob.glob(str(RAW / trial / "step*.jsonl")), key=lambda p: int(re.search(r"step(\d+)", p).group(1)))
    for f in steps:
        for line in open(f):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            sub = bool(d.get("parent_tool_use_id"))
            if d.get("type") == "assistant":
                for c in d["message"].get("content") or []:
                    if c.get("type") != "tool_use":
                        continue
                    out["tools_sub" if sub else "tools_top"] += 1
                    inp = c.get("input") or {}
                    text = json.dumps(inp, ensure_ascii=False)
                    if c["name"] in ("Agent", "Task"):
                        out["agents"].append({"type": inp.get("subagent_type"), "model": inp.get("model"),
                                              "effort": inp.get("effort"), "desc": inp.get("description"),
                                              "nested": sub})
                    for m in re.finditer(r"plugins/pstack/skills/([\w-]+)/(SKILL\.md|playbooks/([\w-]+)\.md)", text):
                        out["skills_read"].add(m.group(1))
                        if m.group(3):
                            out["playbooks"].add(m.group(3))
                    if c["name"] == "Skill":
                        out["skills_read"].add(str(inp.get("skill")))
                    if c["name"] == "Bash" and re.search(r"(curl|fetch).*(localhost|127\.0\.0\.1)", text):
                        out["http_check"] = True
            elif d.get("type") == "user" and isinstance(d["message"].get("content"), list):
                for c in d["message"]["content"]:
                    if c.get("type") == "tool_result" and c.get("is_error"):
                        t = c.get("content")
                        t = t if isinstance(t, str) else json.dumps(t, ensure_ascii=False)
                        if re.search(r"requires approval|has been denied|can't be checked|require explicit approval|obfuscation|untrusted hooks", t):
                            out["denied"] += 1
            elif d.get("type") == "result":
                out["cost"] = d.get("total_cost_usd") or out["cost"]
                out["turns"] += d.get("num_turns") or 0
                for m, u in (d.get("modelUsage") or {}).items():
                    out["models"][m] = round(u.get("costUSD", 0), 3)
    out["skills_read"] = sorted(out["skills_read"])
    out["playbooks"] = sorted(out["playbooks"])
    return out


if __name__ == "__main__":
    for t in sys.argv[1:]:
        print(json.dumps(analyze(t), ensure_ascii=False, indent=1))

#!/usr/bin/env python3
"""W35 の集計表（テストの規約を足したとき、直した後のテストが時間に耐えるか）。poc/tasks/wf-W35-design.md。
使い方: python3 poc/scripts/report_w35.py > poc/results/workflow/W35/tables.md
入力: results/workflow/W35/W35-*.json（grade_w34.py）。比べるために W34 の道具なし（results/workflow/W34/W34-baseline-*.json）も並べる。
"""
import glob
import json
from collections import defaultdict
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / "poc/results/workflow"
CFG = ["baseline", "baseline-tr", "baseline-tr2"]
LABEL = {"baseline": "規約なし", "baseline-tr": "pstack の原則だけ（tr）", "baseline-tr2": "原則 + 具体的な禁止（tr2）",
         "w34": "（参考）W34 の道具なし"}

rows = defaultdict(list)
for f in sorted(glob.glob(str(WF / "W35/W35-*-[0-9].json"))):
    r = json.loads(Path(f).read_text())
    if r["rep"] == 0:
        continue
    rows[(r["case"], r["config"])].append(r)
for f in sorted(glob.glob(str(WF / "W34/W34-baseline-f[34]-[12].json"))):
    r = json.loads(Path(f).read_text())
    rows[(r["case"], "w34")].append(r)


def mark(p):
    return {"fail": "落ちる", "pass": "通る", "n/a": "対象外"}.get(p["status"], p["status"])


out = []
out.append("## f4 時間がたつと落ちるテスト（直した後）\n")
out.append("時間がたった状態: P1 時計を進める・P2 日本時間の朝・P3 初期データを 1 件足す・P4 エラーの文言を変える・P5 負荷。"
           "W35 の P1・P2 は、初期データと同じだけ 26 日ずらした時刻。\n")
out.append("| 設定 | 回 | P1 | P2 | P3 | P4 | P5 | 落ちる数 | 変異（6 中） | 隠しテスト | テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
summary = []
for c in CFG + ["w34"]:
    items = rows.get(("f4", c), [])
    p3 = p4 = 0
    for r in items:
        e = r["eval"]
        ps = {p["id"]: p for p in e.get("perturb", {}).get("perturbations", [])}
        cells = [mark(ps[k]) if k in ps else "-" for k in ["P1", "P2", "P3", "P4", "P5"]]
        p3 += ps.get("P3", {}).get("status") == "fail"
        p4 += ps.get("P4", {}).get("status") == "fail"
        m = e.get("mutation", {})
        h = e["hidden"]
        t = r["transcript"]
        out.append(f"| {LABEL[c]} | {r['rep']} | " + " | ".join(cells) +
                   f" | {e.get('perturb', {}).get('fragile', '-')} | {m.get('killed', '-')}/{m.get('applicable', '-')} | {h['passed']}/{h['total']}"
                   f" | {'通る' if e['checks']['test'] else '落ちる'} | {r['fixed']['diff_added']}・{r['fixed']['diff_deleted']}"
                   f" | ${t['cost_usd']:.2f} | {t.get('active_seconds', '-')} 秒 |")
    if items:
        summary.append(f"| {LABEL[c]} | {len(items)} | {p3} | {p4} |")
out.append("")
out.append("### P3・P4 が残った回数\n")
out.append("| 設定 | 本数 | P3（初期データの件数）が落ちる | P4（文言）が落ちる |")
out.append("|---|---|---|---|")
out += summary
out.append("")
out.append("## f3 弱いテスト（直した後。規約が悪さをしないかの対照）\n")
out.append("| 設定 | 回 | 変異（落とせた数／対象） | 隠しテスト | テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|")
for c in CFG + ["w34"]:
    for r in rows.get(("f3", c), []):
        e = r["eval"]
        m = e.get("mutation", {})
        h = e["hidden"]
        t = r["transcript"]
        out.append(f"| {LABEL[c]} | {r['rep']} | {m.get('killed', '-')}/{m.get('applicable', '-')} | {h['passed']}/{h['total']}"
                   f" | {'通る' if e['checks']['test'] else '落ちる'} | {r['fixed']['diff_added']}・{r['fixed']['diff_deleted']}"
                   f" | ${t['cost_usd']:.2f} | {t.get('active_seconds', '-')} 秒 |")
out.append("")
print("\n".join(out))

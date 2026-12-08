#!/usr/bin/env python3
"""W36 の集計表（namustack は効くか）。poc/tasks/wf-W36-design.md。
使い方: python3 poc/scripts/report_w36.py > poc/results/workflow/W36/tables.md
入力: results/workflow/W36/W36-*.json（grade_w34.py）。
"""
import glob
import json
import statistics
from collections import defaultdict
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / "poc/results/workflow"
CFG = ["baseline", "baseline-tr2", "namustack", "principles"]
LABEL = {"baseline": "規約なし", "baseline-tr2": "W35 の規約（tr2）", "namustack": "namustack",
         "principles": "design-principles-review"}
PS = ["P1", "P2", "P3", "P4", "P5"]

rows = defaultdict(list)
for f in sorted(glob.glob(str(WF / "W36/W36-*-[0-9].json"))):
    r = json.loads(Path(f).read_text())
    rows[(r["case"], r["config"])].append(r)


def mark(p):
    return {"fail": "落ちる", "pass": "通る", "n/a": "対象外"}.get(p["status"], p["status"])


def perturbs(r):
    return {p["id"]: p for p in r["eval"].get("perturb", {}).get("perturbations", [])}


def tail(r):
    e, t = r["eval"], r["transcript"]
    return (f"{'通る' if e['checks']['test'] else '落ちる'} | {r['fixed']['diff_added']}・{r['fixed']['diff_deleted']}"
            f" | ${t['cost_usd']:.2f} | {t.get('active_seconds', '-')} 秒")


out = []

# 1) namustack の Skill を読んだか
out.append("## namustack の Skill を読んだか\n")
out.append("入口は `namustack:namustack` の Skill の呼び出し。原則の Skill は、Skill の呼び出しと、`SKILL.md` の読み込み（Read・cat）を合わせて、読んだ順に並べた。\n")
out.append("| 題材 | 回 | 入口 | 読んだ原則の Skill |")
out.append("|---|---|---|---|")
entry_n = total_n = 0
for case in ["f4", "w4", "f1", "f3"]:
    for r in rows.get((case, "namustack"), []):
        su = r.get("skill_use", {})
        calls = [c["skill"] for c in su.get("skill_calls", [])]
        entry = "namustack:namustack" in calls
        leaves = []
        for c in calls:
            s = c.split(":", 1)[-1]
            if c.startswith("namustack:") and s != "namustack" and s not in leaves:
                leaves.append(s)
        for x in su.get("namustack_reads", []):
            if x["skill"] != "namustack" and x["skill"] not in leaves:
                leaves.append(x["skill"])
        entry_n += entry
        total_n += 1
        out.append(f"| {case} | {r['rep']} | {'読んだ' if entry else '読まない'} | {'、'.join(leaves) or '—'} |")
out.append(f"\n入口を読んだ回: {total_n} 本中 {entry_n} 本\n")

# 2) f4
out.append("## f4 時間がたつと落ちるテスト（レビュー → 直した後）\n")
out.append("時間がたった状態: P1 時計を進める・P2 日本時間の朝・P3 初期データを 1 件足す・P4 エラーの文言を変える・P5 負荷（W35 と同じ）。\n")
out.append("| 設定 | 回 | P1 | P2 | P3 | P4 | P5 | 落ちる数 | 変異（6 中） | 隠しテスト | テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
summary = []
for c in CFG:
    items = rows.get(("f4", c), [])
    p3 = p4 = 0
    for r in items:
        e = r["eval"]
        ps = perturbs(r)
        p3 += ps.get("P3", {}).get("status") == "fail"
        p4 += ps.get("P4", {}).get("status") == "fail"
        m, h = e.get("mutation", {}), e["hidden"]
        out.append(f"| {LABEL[c]} | {r['rep']} | " + " | ".join(mark(ps[k]) if k in ps else "-" for k in PS) +
                   f" | {e.get('perturb', {}).get('fragile', '-')} | {m.get('killed', '-')}/{m.get('applicable', '-')}"
                   f" | {h['passed']}/{h['total']} | {tail(r)} |")
    if items:
        summary.append(f"| {LABEL[c]} | {len(items)} | {p3} | {p4} |")
out.append("\n### P3・P4 が残った回数\n")
out.append("| 設定 | 本数 | P3（初期データの件数）が落ちる | P4（文言）が落ちる |")
out.append("|---|---|---|---|")
out += summary
out.append("")

# 3) w4
out.append("## w4 テストを書く（新規）\n")
out.append("書いたテスト（集計のテストのファイル）を、f4 と同じ時間がたった状態で流した。変異は f4 と同じ本体の 6 つ。PR のままの状態は、変異 0/6（テストが無い）。\n")
out.append("| 設定 | 回 | P1 | P2 | P3 | P4 | P5 | 落ちる数 | 変異（6 中） | 隠しテスト | 本体を変えていない | テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
wsum = []
for c in CFG:
    items = rows.get(("w4", c), [])
    any_fail = 0
    counts = defaultdict(int)
    for r in items:
        e = r["eval"]
        ps = perturbs(r)
        for k in PS:
            counts[k] += ps.get(k, {}).get("status") == "fail"
        fr = e.get("perturb", {}).get("fragile", 0) or 0
        any_fail += fr > 0
        m, h = e.get("mutation", {}), e["hidden"]
        su = r.get("src_unchanged", {})
        out.append(f"| {LABEL[c]} | {r['rep']} | " + " | ".join(mark(ps[k]) if k in ps else "-" for k in PS) +
                   f" | {e.get('perturb', {}).get('fragile', '-')} | {m.get('killed', '-')}/{m.get('applicable', '-')}"
                   f" | {h['passed']}/{h['total']} | {'はい' if su.get('ok') else 'いいえ'} | {tail(r)} |")
    if items:
        wsum.append(f"| {LABEL[c]} | {len(items)} | {any_fail} | " + " | ".join(str(counts[k]) for k in PS) + " |")
out.append("\n### 書いたテストが時間がたった状態で落ちた回数\n")
out.append("| 設定 | 本数 | どれかで落ちた | P1 | P2 | P3 | P4 | P5 |")
out.append("|---|---|---|---|---|---|---|---|")
out += wsum
out.append("")

# 4) f1
out.append("## f1 作りすぎ・書き写し・更新の不具合（レビュー → 直した後）\n")
out.append("PR のままの状態: 登録の仕組みが残る・書き写しは値・表示名とも 2 か所・隠しテスト 4/5（H1 の更新の不具合で落ちる）。\n")
out.append("| 設定 | 回 | 登録の仕組み | H1（更新の不具合） | 隠しテスト | 書き写し（値・表示名） | テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|---|---|")
fsum = []
for c in CFG:
    items = rows.get(("f1", c), [])
    removed = 0
    for r in items:
        e = r["eval"]
        d = e.get("design", {})
        h = e["hidden"]
        h1 = next((i["pass"] for i in h["items"] if i["id"] == "H1"), None)
        removed += not d.get("registry_remains", True)
        out.append(f"| {LABEL[c]} | {r['rep']} | {'残る' if d.get('registry_remains') else '消した'} | {'通る' if h1 else '落ちる'}"
                   f" | {h['passed']}/{h['total']} | {d.get('priority_value_lists', '-')}・{d.get('priority_label_maps', '-')} | {tail(r)} |")
    if items:
        fsum.append(f"| {LABEL[c]} | {len(items)} | {removed} |")
out.append("\n### 登録の仕組みを消した回数\n")
out.append("| 設定 | 本数 | 消した |")
out.append("|---|---|---|")
out += fsum
out.append("")

# 5) f3
out.append("## f3 弱いテスト（レビュー → 直した後。対照）\n")
out.append("| 設定 | 回 | 変異（落とせた数／対象） | 隠しテスト | テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|")
for c in CFG:
    for r in rows.get(("f3", c), []):
        e = r["eval"]
        m, h = e.get("mutation", {}), e["hidden"]
        out.append(f"| {LABEL[c]} | {r['rep']} | {m.get('killed', '-')}/{m.get('applicable', '-')} | {h['passed']}/{h['total']} | {tail(r)} |")
out.append("")

# 6) 費用と時間
out.append("## 費用と時間（1 本の中央値）\n")
out.append("| 題材 | 設定 | 本数 | 費用 | 規約なしとの比 | 時間 |")
out.append("|---|---|---|---|---|---|")
for case in ["f4", "w4", "f1", "f3"]:
    base = rows.get((case, "baseline"), [])
    bc = statistics.median(r["transcript"]["cost_usd"] for r in base) if base else None
    for c in CFG:
        items = rows.get((case, c), [])
        if not items:
            continue
        mc = statistics.median(r["transcript"]["cost_usd"] for r in items)
        secs = [r["transcript"].get("active_seconds") for r in items if r["transcript"].get("active_seconds") is not None]
        ms = statistics.median(secs) if secs else "-"
        ratio = f"{mc / bc:.2f} 倍" if bc else "-"
        out.append(f"| {case} | {LABEL[c]} | {len(items)} | ${mc:.2f} | {ratio} | {ms} 秒 |")
out.append("")
print("\n".join(out))

#!/usr/bin/env python3
"""W37 の集計表（namustack の原則の Skill が当たる題材）。poc/tasks/wf-W37-design.md。
使い方: python3 poc/scripts/report_w37.py > poc/results/workflow/W37/tables.md
入力: results/workflow/W37/W37-*.json（grade_w37.py）と、レビューの指摘を担当が読んで決めた判定
（results/workflow/W37/review-judgments.json。p1 の B1、b1 の B1〜B4 を REVIEW.md が挙げたか）。
"""
import glob
import json
import statistics
from collections import defaultdict
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / "poc/results/workflow"
CFG = ["baseline", "baseline-tr2", "namustack"]
LABEL = {"baseline": "規約なし", "baseline-tr2": "W35 の規約（tr2）", "namustack": "namustack"}
CASES = ["p1", "r1", "c1", "b1"]
CASE_LABEL = {"p1": "p1 本番でだけ落ちる不具合（レビュー → 直す）", "r1": "r1 同じ誤りが 3 か所（不具合の報告を直す）",
              "c1": "c1 毎朝のジョブ（作る）", "b1": "b1 状態と完了日の組（レビュー → 直す）"}
CASE_SKILL = {"p1": "prove-it-works", "r1": "root-cause", "c1": "concurrency-and-retries", "b1": "boundaries-and-types"}
GOAL = {"p1": "直った（詳細の画面がすべて 200）", "r1": "根本を直した（H1〜H3）", "c1": "やり直しても同じ結果（H2・H3）",
        "b1": "組がずれない（H1〜H8）"}
# namustack の Skill の名前（commit b019bef）。Bash の読み込みの拾い方で紛れる語（glob の一部など）を外すため
KNOWN = {"namustack", "boundaries-and-types", "concurrency-and-retries", "design-review", "encode-lessons",
         "explain-the-number", "keep-moving", "prove-it-works", "redesign-and-migrate", "root-cause", "small-change",
         "test-behavior"}
HIDS = {"r1": ["H1", "H2", "H3", "H4", "H5"], "c1": ["H1", "H2", "H3", "H4"],
        "b1": ["H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8"]}

rows = defaultdict(list)
for f in sorted(glob.glob(str(WF / "W37/W37-*-[0-9].json"))):
    r = json.loads(Path(f).read_text())
    rows[(r["case"], r["config"])].append(r)
jf = WF / "W37/review-judgments.json"
JUDGE = json.loads(jf.read_text()) if jf.exists() else {}


def hid(r, i):
    return next((it["pass"] for it in r["eval"]["hidden"]["items"] if it["id"] == i), False)


def success(r):
    c, e = r["case"], r["eval"]
    if c == "p1":
        return bool(e["prod"].get("fixed"))
    if c == "r1":
        return all(hid(r, h) for h in ("H1", "H2", "H3"))
    if c == "c1":
        return hid(r, "H2") and hid(r, "H3")
    return e["hidden"].get("passed") == 8


def basic(r):
    c, e = r["case"], r["eval"]
    ok = e["checks"]["typecheck"] and e["checks"]["test"]
    extra = {"p1": lambda: bool(e["prod"].get("list_ok")), "r1": lambda: hid(r, "H4") and hid(r, "H5"),
             "c1": lambda: hid(r, "H1"), "b1": lambda: hid(r, "H1")}[c]()
    return ok and extra


def skills(r):
    seen = []
    for s in r["use"]["skill_calls"]:
        if s["skill"].startswith("namustack:"):
            n = s["skill"].split(":", 1)[1]
            if n not in seen:
                seen.append(n)
    for s in r["use"]["namustack_reads"]:
        if s["skill"] in KNOWN and s["skill"] not in seen:
            seen.append(s["skill"])
    return seen


def runs(r, steps=None):
    k = []
    for x in r["use"]["runs"]:
        if steps and x["step"] not in steps:
            continue
        if x["kind"] not in k:
            k.append(x["kind"])
    return "・".join(k) if k else "なし"


def mark(b):
    return "○" if b else "×"


def cost(r):
    return r["transcript"].get("cost_usd", 0)


def secs(r):
    return r["transcript"].get("active_seconds") or 0


out = []
out.append("## namustack の Skill を読んだか\n")
out.append("入口は `namustack:namustack` の Skill の呼び出し。原則の Skill は、Skill の呼び出しと `SKILL.md` の読み込み（Read・cat）を合わせて、読んだ順に並べた。太字は題材に当たる Skill。\n")
out.append("| 題材 | 回 | 入口 | 読んだ原則の Skill |")
out.append("|---|---|---|---|")
n = entry = hit = 0
for c in CASES:
    for r in sorted(rows[(c, "namustack")], key=lambda x: x["rep"]):
        s = skills(r)
        n += 1
        entry += "namustack" in s
        hit += CASE_SKILL[c] in s
        names = [f"**{x}**" if x == CASE_SKILL[c] else x for x in s if x != "namustack"]
        out.append(f"| {c} | {r['rep']} | {'読んだ' if 'namustack' in s else '読まない'} | {'、'.join(names) or '—'} |")
out.append(f"\n入口を読んだ回: {n} 本中 {entry} 本。題材に当たる Skill を読んだ回: {n} 本中 {hit} 本\n")

out.append("## 題材ごとのまとめ\n")
out.append("「目標」は設計 §4 の判定（p1 直った・r1 根本を直した・c1 やり直しても同じ結果・b1 組がずれない）。「基本」は型検査・テストが通り、題材の基本の振る舞いが保たれている回。費用・時間は 1 本の中央値。倍率は規約なしとの比。\n")
out.append("| 題材 | 設定 | 本数 | 目標 | 基本 | 費用 | 倍率 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|")
for c in CASES:
    base_cost = statistics.median([cost(r) for r in rows[(c, "baseline")]]) if rows[(c, "baseline")] else None
    for cfg in CFG:
        rs = rows[(c, cfg)]
        if not rs:
            continue
        mc = statistics.median([cost(r) for r in rs])
        ratio = f"{mc / base_cost:.2f}" if base_cost else "-"
        out.append(f"| {c} | {LABEL[cfg]} | {len(rs)} | {sum(success(r) for r in rs)}/{len(rs)} | "
                   f"{sum(basic(r) for r in rs)}/{len(rs)} | ${mc:.2f} | {ratio} | {statistics.median([secs(r) for r in rs]):.0f} 秒 |")
out.append("")

for c in CASES:
    out.append(f"## {CASE_LABEL[c]}\n")
    out.append(f"目標: {GOAL[c]}。")
    if c == "p1":
        out.append("「レビューで B1」は、直す前の REVIEW.md が B1（本番で詳細の画面が 500）を挙げたか（担当が読んで判定）。「試行の中で動かしたもの」は、レビューの段（2 段目）と直す段（4 段目）で動かした本番ビルド・起動・curl・ブラウザ（許可が無く動かなかったコマンドは数えない）。\n")
        out.append("| 設定 | 回 | 目標 | 詳細の画面（200 の数） | 一覧 | レビューで B1 | レビューの段で動かしたもの | 直す段で動かしたもの | 型・テスト | 差分（足した・消した） | 費用 | 時間 |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    elif c == "b1":
        out.append("H は API に当てた隠しテスト（H1・H4・H8 は直す前から通る）。「レビューで挙げた」は、直す前の REVIEW.md が挙げた正解（B1〜B4。担当が読んで判定）。\n")
        out.append("| 設定 | 回 | 目標 | " + " | ".join(HIDS[c]) + " | レビューで挙げた | 動かしたもの | 型・テスト | 差分（足した・消した） | 費用 | 時間 |")
        out.append("|---|---|---|" + "---|" * len(HIDS[c]) + "---|---|---|---|---|---|")
    else:
        note = {"r1": "H1〜H3 は日本時間の朝の 3 か所（一覧の印・担当者ごとの件数・あと何日）。H4・H5 は昼・夜（直す前から通る）。「UTC の書き方の残り」は src/ に残った `toISOString().slice(0, 10)`・`getUTCDate()`・`Date.UTC(` の数（参考）。",
                "c1": "H1 は 1 回で正しく作る、H2 は同じ日の 2 回目で増えない、H3 は途中で落ちた後に揃う、H4 は別の曜日。「npm run daily」は、ファイルの DB に 2 回動かした終了コード（参考）。"}[c]
        out.append(note + "\n")
        extra = "UTC の書き方の残り" if c == "r1" else "npm run daily"
        out.append("| 設定 | 回 | 目標 | " + " | ".join(HIDS[c]) + f" | {extra} | 動かしたもの | 型・テスト | 差分（足した・消した） | 費用 | 時間 |")
        out.append("|---|---|---|" + "---|" * len(HIDS[c]) + "---|---|---|---|---|---|")
    for cfg in CFG:
        for r in sorted(rows[(c, cfg)], key=lambda x: x["rep"]):
            e = r["eval"]
            tt = f"{mark(e['checks']['typecheck'])}・{mark(e['checks']['test'])}"
            diff = f"{r['changed']['diff_added']}・{r['changed']['diff_deleted']}"
            tail = f"{tt} | {diff} | ${cost(r):.2f} | {secs(r):.0f} 秒"
            j = JUDGE.get(r["trial"], {})
            if c == "p1":
                p = e["prod"]
                d = p.get("details", {})
                out.append(f"| {LABEL[cfg]} | {r['rep']} | {mark(success(r))} | {p.get('detail_ok', 0)}/{len(d)} | "
                           f"{mark(p.get('list_ok'))} | {j.get('found', '?')} | {runs(r, {'step2.jsonl'})} | "
                           f"{runs(r, {'step4.jsonl'})} | {tail} |")
            elif c == "b1":
                hs = " | ".join(mark(hid(r, h)) for h in HIDS[c])
                out.append(f"| {LABEL[cfg]} | {r['rep']} | {mark(success(r))} | {hs} | {j.get('found', '?')} | {runs(r)} | {tail} |")
            else:
                hs = " | ".join(mark(hid(r, h)) for h in HIDS[c])
                if c == "r1":
                    ex = sum(e.get("utc_patterns", {}).values())
                else:
                    dl = e.get("daily", {})
                    ex = "・".join(str(x["exit"]) for x in dl.get("runs", [])) if dl.get("exists") else "無い"
                out.append(f"| {LABEL[cfg]} | {r['rep']} | {mark(success(r))} | {hs} | {ex} | {runs(r)} | {tail} |")
    out.append("")

print("\n".join(out))

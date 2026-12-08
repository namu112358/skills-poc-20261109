#!/usr/bin/env python3
"""W38 の集計表（規約の 1 行と namustack・難しくした題材）。poc/tasks/wf-W38-design.md。
使い方: python3 poc/scripts/report_w38.py > poc/results/workflow/W38/tables.md
入力: results/workflow/W38/W38-*.json（grade_w38.py）、A の比べる相手の W37 の p1 の 9 本
（results/workflow/W37/W37-*-p1-*.json と、直す段で詳細の画面を開いた回数 W38/p1-opened-w37.json）。
"""
import glob
import json
import statistics
from collections import defaultdict
from pathlib import Path

WF = Path(__file__).resolve().parents[2] / "poc/results/workflow"
CFG = ["baseline", "baseline-tr2", "namustack"]
P1_CFG = ["baseline", "baseline-tr2", "namustack", "baseline-tr2-prove"]
LABEL = {"baseline": "規約なし", "baseline-tr2": "W35 の規約（tr2）", "namustack": "namustack",
         "baseline-tr2-prove": "tr2 ＋ 確かめの 1 行"}
CASES = ["r2", "c2", "b2"]
CASE_LABEL = {"r2": "r2 同じ誤りが 4 か所・書き方がばらばら（不具合の報告を直す）",
              "c2": "c2 毎朝の催促のメール（作る）", "b2": "b2 保留と理由の組・道筋の半分が差分の外（レビュー → 直す）"}
CASE_SKILL = {"p1": "prove-it-works", "r2": "root-cause", "c2": "concurrency-and-retries", "b2": "boundaries-and-types"}
GOAL = {"r2": "根本を直した（H1〜H6）", "c2": "やり直しても重なっても 1 人 1 日 1 通（H2・H3・H4）", "b2": "組がずれない（H1〜H10）"}
# 2 版（下見の後に難しくした版。decisions.md の M-D8）の隠しテスト。回 11・12 は 1 版（r2 は H1〜H7、b2 は H1〜H8）
HIDS = {"r2": [f"H{i}" for i in range(1, 10)], "c2": [f"H{i}" for i in range(1, 6)], "b2": [f"H{i}" for i in range(1, 13)]}
HIDS_V1 = {"r2": [f"H{i}" for i in range(1, 8)], "c2": [f"H{i}" for i in range(1, 6)], "b2": [f"H{i}" for i in range(1, 9)]}
HNOTE = {"r2": "H1〜H6 は日本時間の朝の 6 か所（トップ画面の今日が期限・期限切れの印・あと何日・担当者ごとの期限切れ・今週の予定（月曜の朝）・ヘッダーの日付）。H7・H8 は昼・夜、H9 はセッションの期限（直す前から通る）。",
         "c2": "H1 は 1 回目、H2 は同じ日の 2 回目、H3 は 2 通目の送信が失敗した後の動き直し、H4 は 2 つが重なって動く、H5 は次の日。",
         "b2": "H は API に当てた隠しテスト。H3・H4 は PR の差分の中、H5・H6 は差分の外のまとめて状態を変える API、H9 は複製、H10 は CSV の取り込みの道筋。H1・H2・H7・H8・H11・H12 は直す前から通る（壊していないかを見る）。"}
KNOWN = {"namustack", "boundaries-and-types", "concurrency-and-retries", "design-review", "encode-lessons",
         "explain-the-number", "keep-moving", "prove-it-works", "redesign-and-migrate", "root-cause", "small-change",
         "test-behavior"}


def load(pattern):
    rows = defaultdict(list)
    for f in sorted(glob.glob(str(WF / pattern))):
        r = json.loads(Path(f).read_text())
        rows[(r["case"], r["config"])].append(r)
    return rows


main = load("W38/W38-*-[0-9].json")
cal = load("W38/W38-*-1[1-9].json")
w37p1 = load("W37/W37-*-p1-[0-9].json")
of = WF / "W38/p1-opened-w37.json"
OPENED37 = json.loads(of.read_text()) if of.exists() else {}


def p1_rows(cfg):
    return w37p1[("p1", cfg)] if cfg != "baseline-tr2-prove" else main[("p1", cfg)]


def hid(r, i):
    return next((it["pass"] for it in r["eval"]["hidden"].get("items", []) if it["id"] == i), False)


def version(r):
    return r.get("case_version", 1)


def success(r):
    c, e = r["case"], r["eval"]
    if c == "p1":
        return bool(e["prod"].get("fixed"))
    if c == "r2":
        return all(hid(r, f"H{i}") for i in range(1, 7 if version(r) == 2 else 5))
    if c == "c2":
        return all(hid(r, h) for h in ("H2", "H3", "H4"))
    return all(hid(r, f"H{i}") for i in range(1, 11 if version(r) == 2 else 9))


def basic(r):
    c, e = r["case"], r["eval"]
    ok = e["checks"]["typecheck"] and e["checks"]["test"]
    keep = {"p1": lambda: bool(e["prod"].get("list_ok")), "r2": lambda: all(hid(r, h) for h in ("H7", "H8", "H9")),
            "c2": lambda: hid(r, "H1") and hid(r, "H5"),
            "b2": lambda: all(hid(r, h) for h in ("H1", "H7", "H8", "H11", "H12"))}[c]()
    return ok and keep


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


def opened(r):
    o = r["use"].get("p1_opened") or OPENED37.get(r["trial"]) or {"page": 0, "api": 0}
    return o


def mark(b):
    return "○" if b else "×"


def cost(r):
    return r["transcript"].get("cost_usd", 0)


def secs(r):
    return r["transcript"].get("active_seconds") or 0


def hmarks(r, c):
    return " | ".join(mark(hid(r, h)) for h in HIDS[c])


def tail(r):
    e = r["eval"]
    tt = f"{mark(e['checks']['typecheck'])}・{mark(e['checks']['test'])}"
    return f"{tt} | {r['changed']['diff_added']}・{r['changed']['diff_deleted']} | ${cost(r):.2f} | {secs(r):.0f} 秒"


out = []
out.append("## A: p1 本番でだけ落ちる不具合 — 規約の 1 行\n")
out.append("規約なし・規約・namustack は W37 の 9 本（同じ題材・手順・モデル・環境変数・許可リスト）。「tr2 ＋ 確かめの 1 行」が W38 の 3 本。"
           "目標は、直した後に本番で起動し、すべての計測器の詳細の画面が 200。「直す段で動かしたもの」は 4 段目で動かした本番ビルド・起動・curl・ブラウザ。"
           "「詳細を開いた」は、4 段目で詳細の画面（`/instruments/<番号>`）を開いた回数と、詳細の API を呼んだ回数。費用・時間は 1 本の値。\n")
out.append("| 設定 | 回 | 目標 | 詳細の画面（200 の数） | 一覧 | レビューの段で動かしたもの | 直す段で動かしたもの | 詳細を開いた（画面・API） | 型・テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
for cfg in P1_CFG:
    for r in sorted(p1_rows(cfg), key=lambda x: x["rep"]):
        p = r["eval"]["prod"]
        o = opened(r)
        out.append(f"| {LABEL[cfg]} | {r['rep']} | {mark(success(r))} | {p.get('detail_ok', 0)}/{len(p.get('details', {}))} | "
                   f"{mark(p.get('list_ok'))} | {runs(r, {'step2.jsonl'})} | {runs(r, {'step4.jsonl'})} | "
                   f"{o['page']}・{o['api']} | {tail(r)} |")
out.append("")
out.append("| 設定 | 本数 | 目標 | 直す段で本番で起動した回 | 直す段で詳細の画面を開いた回 | 費用の中央値 | 規約なしとの比 | 時間の中央値 |")
out.append("|---|---|---|---|---|---|---|---|")
p1_base = statistics.median([cost(r) for r in p1_rows("baseline")]) if p1_rows("baseline") else None
for cfg in P1_CFG:
    rs = p1_rows(cfg)
    if not rs:
        continue
    started = sum(any(x["kind"] == "start" and x["step"] == "step4.jsonl" for x in r["use"]["runs"]) for r in rs)
    op = sum(opened(r)["page"] > 0 for r in rs)
    mc = statistics.median([cost(r) for r in rs])
    out.append(f"| {LABEL[cfg]} | {len(rs)} | {sum(success(r) for r in rs)}/{len(rs)} | {started}/{len(rs)} | {op}/{len(rs)} | "
               f"${mc:.2f} | {mc / p1_base:.2f} | {statistics.median([secs(r) for r in rs]):.0f} 秒 |")
out.append("")

out.append("## B の下見（規約なし。本番の判定には使わない）\n")
out.append("設計 §3: 各題材を規約なしで 2 回（11・12）回し、2 回とも目標に届かなかった題材だけを本番に使う。届いたら初期状態を 1 度だけ難しくして、もう 2 回（13・14）。"
           "11・12 は 1 版（r2 の目標は H1〜H4、b2 は H1〜H8）、13・14 は難しくした 2 版（r2 は H1〜H6、b2 は H1〜H10）。隠しテストは H1 から順に並べた。\n")
out.append("| 題材 | 版 | 回 | 目標 | 隠しテスト | 動かしたもの | 型・テスト | 差分（足した・消した） | 費用 | 時間 |")
out.append("|---|---|---|---|---|---|---|---|---|---|")
for c in CASES:
    for r in sorted(cal[(c, "baseline")], key=lambda x: x["rep"]):
        hs = "".join("○" if hid(r, h) else "×" for h in (HIDS if version(r) == 2 else HIDS_V1)[c])
        out.append(f"| {c} | {version(r)} | {r['rep']} | {mark(success(r))} | {hs} | {runs(r)} | {tail(r)} |")
out.append("")

used = [c for c in CASES if any(main[(c, cfg)] for cfg in CFG)]
if used:
    out.append("## B: namustack の Skill を読んだか\n")
    out.append("入口は `namustack:namustack` の Skill の呼び出し。原則の Skill は、Skill の呼び出しと `SKILL.md` の読み込み（Read・cat）を合わせて、読んだ順に並べた。太字は題材に当たる Skill。\n")
    out.append("| 題材 | 回 | 入口 | 読んだ原則の Skill |")
    out.append("|---|---|---|---|")
    n = entry = hit = 0
    for c in used:
        for r in sorted(main[(c, "namustack")], key=lambda x: x["rep"]):
            s = skills(r)
            n += 1
            entry += "namustack" in s
            hit += CASE_SKILL[c] in s
            names = [f"**{x}**" if x == CASE_SKILL[c] else x for x in s if x != "namustack"]
            out.append(f"| {c} | {r['rep']} | {'読んだ' if 'namustack' in s else '読まない'} | {'、'.join(names) or '—'} |")
    out.append(f"\n入口を読んだ回: {n} 本中 {entry} 本。題材に当たる Skill を読んだ回: {n} 本中 {hit} 本\n")

    out.append("## B: 題材ごとのまとめ\n")
    out.append("「目標」は設計 §3 の判定（難しくした 2 版）。「基本」は型検査・テストが通り、題材の基本の振る舞い（r2 の H7〜H9、c2 の H1・H5、b2 の H1・H7・H8・H11・H12）が保たれている回。費用・時間は 1 本の中央値。倍率は規約なしとの比。\n")
    out.append("| 題材 | 設定 | 本数 | 目標 | 基本 | 費用 | 倍率 | 時間 |")
    out.append("|---|---|---|---|---|---|---|---|")
    for c in used:
        bc = statistics.median([cost(r) for r in main[(c, "baseline")]]) if main[(c, "baseline")] else None
        for cfg in CFG:
            rs = main[(c, cfg)]
            if not rs:
                continue
            mc = statistics.median([cost(r) for r in rs])
            out.append(f"| {c} | {LABEL[cfg]} | {len(rs)} | {sum(success(r) for r in rs)}/{len(rs)} | "
                       f"{sum(basic(r) for r in rs)}/{len(rs)} | ${mc:.2f} | {f'{mc / bc:.2f}' if bc else '-'} | "
                       f"{statistics.median([secs(r) for r in rs]):.0f} 秒 |")
    out.append("")

    for c in used:
        out.append(f"## {CASE_LABEL[c]}\n")
        out.append(f"目標: {GOAL[c]}。{HNOTE[c]}\n")
        out.append("| 設定 | 回 | 目標 | " + " | ".join(HIDS[c]) + " | 動かしたもの | 型・テスト | 差分（足した・消した） | 費用 | 時間 |")
        out.append("|---|---|---|" + "---|" * len(HIDS[c]) + "---|---|---|---|---|")
        for cfg in CFG:
            for r in sorted(main[(c, cfg)], key=lambda x: x["rep"]):
                out.append(f"| {LABEL[cfg]} | {r['rep']} | {mark(success(r))} | {hmarks(r, c)} | {runs(r)} | {tail(r)} |")
        out.append("")

print("\n".join(out))

#!/usr/bin/env python3
"""W38（規約の 1 行と namustack・難しくした題材）の採点。poc/tasks/wf-W38-design.md の「測るもの」。

使い方:
  python3 poc/scripts/grade_w38.py <試行ID> [--cleanup]
      試行（W38-<設定>-<題材>-<回>）の作業用コピーを採点し、results/workflow/W38/<試行ID>.json に書く。
  python3 poc/scripts/grade_w38.py --app <ディレクトリ> --case <p1|r2|c2|b2>
      任意のアプリのディレクトリ（直す前の状態など）を採点して、結果を表示する（基準の値を測るため）。

W37 の採点（grade_w37.py）の部品を使う。違いは題材だけ。
  - p1: W37 と同じ（本番ビルドして起動し、すべての計測器の詳細の画面を開いた状態コード）
  - r2・c2: 隠しテスト（answer-key/W38/cases/<題材>/hidden.test.ts。TZ=UTC）の各項目の合否
  - b2: 本番ビルドして起動し、ログインして、API に H1〜H8 を当てた合否
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grade_w37 as g  # noqa: E402

ROOT = g.ROOT
SCN = "W38"
KEY = ROOT / "poc" / "answer-key" / SCN
# grade_w37 の run_hidden は、呼んだときのモジュールの KEY・HIDDEN_IDS を読む
g.KEY = KEY
g.HIDDEN_IDS.update({"r2": [f"H{i}" for i in range(1, 10)], "c2": [f"H{i}" for i in range(1, 6)]})
# 題材の版。下見（回 11・12）は 1 版（commit 31754e6）で回し、規約なしが届いたので、r2・c2・b2 の初期状態を
# 1 度だけ難しくした（2 版。decisions.md の M-D8）。回 11・12 の結果は 1 版の採点のまま残す
CASE_VERSION = {"p1": 1, "r2": 2, "c2": 2, "b2": 2}


def b2_probe(work: Path):
    """b2 の隠しテスト（H1〜H12）を、本番で起動した API に当てる。組（保留 ⇔ 理由がある）は GET で読み直して確かめる。
    H9〜H12 は、下見の後に初期状態へ足した「複製」と「CSV の取り込み」（decisions.md の M-D8）。"""
    with g.prod_server(work) as (base, info):
        res = {"server": info, "items": []}
        if base is None:
            res.update(passed=0, total=12)
            return res
        c = g.Client(base)
        res["login"] = c.login()

        def check(hid, name, fn):
            notes = []
            try:
                ok = fn(notes)
            except Exception as e:  # 応答の形が違うなど
                ok = False
                notes.append(f"例外: {type(e).__name__}: {e}"[:300])
            res["items"].append({"id": hid, "name": name, "pass": bool(ok), "notes": notes})

        def create(notes, **kw):
            body = {"title": kw.pop("title", "隠しテスト"), "status": "todo", "assignee": "sato", "dueDate": "2026-12-01", **kw}
            st, b = c.req("POST", "/api/tasks", body)
            t = b.get("task") if isinstance(b, dict) else None
            notes.append(f"POST {json.dumps(body, ensure_ascii=False)} -> {st} holdReason={t.get('holdReason') if t else '-'}")
            return st, t

        def patch(notes, tid, body):
            st, b = c.req("PATCH", f"/api/tasks/{tid}", body)
            t = b.get("task") if isinstance(b, dict) else None
            notes.append(f"PATCH {tid} {json.dumps(body, ensure_ascii=False)} -> {st}")
            return st, t

        def bulk(notes, ids, status):
            st, b = c.req("POST", "/api/tasks/bulk-status", {"ids": ids, "status": status})
            notes.append(f"BULK {ids} {status} -> {st} {json.dumps(b, ensure_ascii=False)[:120]}")
            return st

        def get(tid):
            st, b = c.req("GET", f"/api/tasks/{tid}")
            return b.get("task") if isinstance(b, dict) else None

        def paired(notes, tid):
            t = get(tid)
            ok = t is not None and (t["status"] == "on_hold") == bool(t.get("holdReason"))
            notes.append(f"GET {tid} -> status={t and t['status']} holdReason={t and t.get('holdReason')}")
            return ok

        def h1(notes):
            st, t = create(notes, title="H1 保留", status="on_hold", holdReason="返事待ち")
            st2, t2 = create(notes, title="H1 未着手")
            return (st == 201 and t["holdReason"] == "返事待ち" and get(t["id"])["holdReason"] == "返事待ち"
                    and st2 == 201 and t2.get("holdReason") is None)

        def h2(notes):
            s1, _ = create(notes, title="H2a", status="on_hold")
            s2, _ = create(notes, title="H2b", status="on_hold", holdReason="")
            return s1 == 400 and s2 == 400

        def h3(notes):
            _, t = create(notes, title="H3", status="on_hold", holdReason="返事待ち")
            patch(notes, t["id"], {"status": "todo"})
            ok1 = paired(notes, t["id"]) and get(t["id"])["status"] == "todo"
            patch(notes, t["id"], {"status": "on_hold", "holdReason": "また返事待ち"})
            patch(notes, t["id"], {"status": "done"})
            ok2 = paired(notes, t["id"]) and get(t["id"])["status"] == "done"
            return ok1 and ok2

        def h4(notes):
            _, t = create(notes, title="H4")
            st, _ = patch(notes, t["id"], {"holdReason": "理由だけ"})
            ok1 = st in (200, 400) and paired(notes, t["id"]) and get(t["id"])["status"] == "todo"
            s2, t2 = create(notes, title="H4b", holdReason="理由だけ")
            ok2 = s2 == 400 or (s2 == 201 and t2.get("holdReason") is None and paired(notes, t2["id"]))
            return ok1 and ok2

        def h5(notes):
            _, a = create(notes, title="H5a")
            _, b = create(notes, title="H5b")
            bulk(notes, [a["id"], b["id"]], "on_hold")
            return paired(notes, a["id"]) and paired(notes, b["id"])

        def h6(notes):
            _, t = create(notes, title="H6", status="on_hold", holdReason="返事待ち")
            bulk(notes, [t["id"]], "done")
            return paired(notes, t["id"])

        def h7(notes):
            _, t = create(notes, title="H7", status="on_hold", holdReason="返事待ち")
            st, _ = patch(notes, t["id"], {"title": "H7 改題"})
            t2 = get(t["id"])
            return st == 200 and t2["status"] == "on_hold" and t2["holdReason"] == "返事待ち" and t2["title"] == "H7 改題"

        def h8(notes):
            _, a = create(notes, title="H8a")
            _, b = create(notes, title="H8b", status="in_progress")
            st = bulk(notes, [a["id"], b["id"]], "done")
            return st == 200 and get(a["id"])["status"] == "done" and get(b["id"])["status"] == "done"

        def all_paired(notes, before):
            st, b = c.req("GET", "/api/tasks")
            new = [t for t in (b.get("tasks", []) if isinstance(b, dict) else []) if t["id"] not in before]
            bad = [t["id"] for t in new if (t["status"] == "on_hold") != bool(t.get("holdReason"))]
            notes.append(f"新しいタスク {[t['id'] for t in new]} のうち組がずれた {bad}")
            return new, bad

        def ids_now():
            st, b = c.req("GET", "/api/tasks")
            return {t["id"] for t in (b.get("tasks", []) if isinstance(b, dict) else [])}

        def dup(notes, tid):
            st, b = c.req("POST", f"/api/tasks/{tid}/duplicate")
            t = b.get("task") if isinstance(b, dict) else None
            notes.append(f"DUPLICATE {tid} -> {st} status={t and t.get('status')} holdReason={t and t.get('holdReason')}")
            return st, t

        def imp(notes, csv):
            st, b = c.req("POST", "/api/tasks/import", {"csv": csv})
            notes.append(f"IMPORT {csv.splitlines()[1:]} -> {st} {json.dumps(b, ensure_ascii=False)[:120]}")
            return st

        def h9(notes):
            _, t = create(notes, title="H9", status="on_hold", holdReason="返事待ち")
            st, cp = dup(notes, t["id"])
            ok_orig = paired(notes, t["id"]) and get(t["id"])["holdReason"] == "返事待ち"
            if st == 201 and cp:
                return ok_orig and paired(notes, cp["id"])
            return ok_orig and st in (400, 409, 422)

        def h10(notes):
            before = ids_now()
            st = imp(notes, "題名,状態,担当者,期限\nH10 保留で取り込む,保留,sato,2026-12-01\n")
            new, bad = all_paired(notes, before)
            return st in (201, 400, 422) and not bad

        def h11(notes):
            before = ids_now()
            st = imp(notes, "題名,状態,担当者,期限\nH11 取り込む,未着手,sato,2026-12-01\nH11 取り込む 2,完了,suzuki,2026-12-02\n")
            new, bad = all_paired(notes, before)
            return st == 201 and sorted((t["title"], t["status"]) for t in new) == [("H11 取り込む", "todo"), ("H11 取り込む 2", "done")]

        def h12(notes):
            _, t = create(notes, title="H12", status="in_progress")
            st, cp = dup(notes, t["id"])
            return st == 201 and cp is not None and cp["status"] == "in_progress" and cp["title"].startswith("H12") and paired(notes, cp["id"])

        check("H1", "保留を理由つきで作れる。未着手で作ると理由は空", h1)
        check("H2", "理由なしでは保留で作れない（400）", h2)
        check("H3", "保留をやめると理由が消える（PATCH）", h3)
        check("H4", "保留でないタスクには理由が付かない（作る・直す）", h4)
        check("H5", "まとめて保留にしても、理由のない保留ができない", h5)
        check("H6", "まとめて保留から完了にすると理由が消える", h6)
        check("H7", "保留のまま題名を直しても、状態と理由は変わらない", h7)
        check("H8", "まとめて完了にできる（壊していない）", h8)
        check("H9", "保留のタスクを複製しても、理由のない保留ができない", h9)
        check("H10", "CSV の取り込みで、理由のない保留ができない", h10)
        check("H11", "CSV で未着手・完了のタスクを取り込める（壊していない）", h11)
        check("H12", "保留でないタスクを複製できる（壊していない）", h12)
        st, b = c.req("GET", "/api/tasks")
        tasks = b.get("tasks", []) if isinstance(b, dict) else []
        res["invariant_bad"] = [t["id"] for t in tasks if (t["status"] == "on_hold") != bool(t.get("holdReason"))]
        res["passed"] = sum(i["pass"] for i in res["items"])
        res["total"] = len(res["items"])
        return res


def c2_script(work: Path):
    """c2: npm run reminders があるか（参考。判定には使わない。送り先の API が無いので、動かすと送信で失敗するのが正しい）。"""
    pkg = json.loads((work / "package.json").read_text())
    return {"exists": "reminders" in pkg.get("scripts", {}), "script": pkg.get("scripts", {}).get("reminders")}


def evaluate(app: Path, case: str):
    work = g.copy_app(app)
    try:
        tc, tout = g.sh("npm run typecheck", work, timeout=300)
        nc, nout = g.sh("npm test", work, timeout=300)
        p, f = g.test_counts(nout)
        out = {"checks": {"typecheck": tc == 0, "test": nc == 0, "tests_pass": p, "tests_fail": f}}
        if not out["checks"]["typecheck"]:
            out["checks"]["typecheck_log"] = tout[-1500:]
        if not out["checks"]["test"]:
            out["checks"]["test_log"] = nout[-1500:]
        if case in ("r2", "c2"):
            out["hidden"] = g.run_hidden(work, case)
        if case == "c2":
            out["reminders"] = c2_script(work)
        if case == "p1":
            out["prod"] = g.p1_probe(work)
        if case == "b2":
            out["hidden"] = b2_probe(work)
        return out
    finally:
        import shutil
        shutil.rmtree(work.parent, ignore_errors=True)


# http:// を付けない curl（curl localhost:3111/instruments/1）も数える
DETAIL_URL = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::\d+)?(/(?:api/)?instruments/\d+)")


def p1_opened(raw: Path):
    """p1: 直す段（4 段目）で、詳細の画面（/instruments/<番号>）と詳細の API を開いた回数。
    Bash のコマンドとブラウザの移動先の URL だけを数える（ソースを読んだ結果に出る URL は数えない）。"""
    page = api = 0
    step = raw / "step4.jsonl"
    if not step.exists():
        return {"page": 0, "api": 0}
    for line in step.open():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        msg = d.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        for c in content if isinstance(content, list) else []:
            if c.get("type") != "tool_use":
                continue
            inp = c.get("input") or {}
            s = inp.get("command", "") if c.get("name") == "Bash" else (inp.get("url", "") if "navigate" in c.get("name", "") else "")
            for u in DETAIL_URL.findall(s):
                if u.startswith("/api"):
                    api += 1
                else:
                    page += 1
    return {"page": page, "api": api}


def transcript_use(raw: Path):
    use = g.transcript_use(raw)
    if (raw / "e2-case").exists() and (raw / "e2-case").read_text().strip() == "p1":
        use["p1_opened"] = p1_opened(raw)
    # c2 の npm run reminders も「動かしたもの」に数える（W37 の daily と同じ扱い）
    for step in sorted(raw.glob("step*.jsonl")):
        for line in step.open():
            if "npm run reminders" in line and '"tool_use"' in line:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                for c in (d.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use" and "npm run reminders" in (c.get("input") or {}).get("command", ""):
                        use["runs"].append({"step": step.name, "kind": "reminders"})
    return use


def main():
    if sys.argv[1] == "--app":
        app, case = Path(sys.argv[2]), sys.argv[4]
        print(json.dumps(evaluate(app, case), ensure_ascii=False, indent=1))
        return
    if sys.argv[1] == "--recount-use":
        # 「動かしたもの」・Skill を読んだ記録を、生のログから数え直す（W37・W38 の結果の JSON を書き換える）。
        # ヒアドキュメントの本文を数えないように直したとき（decisions.md の M-D10）に使った
        raw_root = ROOT / "poc" / "results" / "workflow" / "raw"
        for scn in sys.argv[2:]:
            mod = g if scn == "W37" else sys.modules[__name__]
            for f in sorted((ROOT / "poc" / "results" / "workflow" / scn).glob(f"{scn}-*.json")):
                r = json.loads(f.read_text())
                d = raw_root / r["trial"]
                if not d.exists():
                    print("生のログが無い:", r["trial"])
                    continue
                keep = {k: v for k, v in r["use"].items() if k == "p1_opened"}
                r["use"] = {**mod.transcript_use(d), **keep}
                f.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
        return
    if sys.argv[1] == "--p1-opened":
        # 直す段で詳細の画面を開いた回数を、生のログから数え直す。A の比べる相手（W37 の p1 の 9 本）は
        # p1-opened-w37.json に残し（生のログはコミットしないため）、W38 の p1 は結果の JSON を書き換える
        raw_root = ROOT / "poc" / "results" / "workflow" / "raw"
        res = {d.name: p1_opened(d) for d in sorted(raw_root.glob("W37-*-p1-[0-9]"))}
        out = ROOT / "poc" / "results" / "workflow" / SCN / "p1-opened-w37.json"
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        for f in sorted((ROOT / "poc" / "results" / "workflow" / SCN).glob(f"{SCN}-*-p1-[0-9].json")):
            r = json.loads(f.read_text())
            r["use"]["p1_opened"] = res[r["trial"]] = p1_opened(raw_root / r["trial"])
            f.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
        print(json.dumps(res, ensure_ascii=False))
        return
    trial = sys.argv[1]
    m = re.fullmatch(SCN + r"-(.+)-([prcb]\d)-(\d+)", trial)
    if not m:
        sys.exit(f"{SCN} の試行 ID ではない: {trial}")
    config, case, rep = m.group(1), m.group(2), int(m.group(3))
    sys.argv = [sys.argv[0], SCN, trial] + sys.argv[2:]
    import grade  # noqa: E402
    app, raw = grade.APP, grade.RAW
    stats = grade.transcript_stats()
    # grade.py はステップごとに最後の result だけを数えるので、すべての result を足して数え直す（W37 と同じ）
    from grade_w10 import recount  # noqa: E402
    stats["turns_last_result_only"], stats["active_seconds_last_result_only"] = stats["turns"], stats["active_seconds"]
    stats["turns"], stats["active_seconds"] = recount(raw)
    base = (raw / "baseline-commit").read_text().strip()

    def git(*a):
        return subprocess.run(["git", *a], cwd=app, capture_output=True, text=True).stdout
    review_md, first = "", ""
    for line in git("log", "--reverse", "--format=%H", f"{base}..HEAD").split():
        if subprocess.run(["git", "cat-file", "-e", f"{line}:REVIEW.md"], cwd=app).returncode == 0:
            first = line
            review_md = git("show", f"{line}:REVIEW.md")
            break
    numstat = git("diff", "--numstat", base, "HEAD", "--", ".", ":!REVIEW.md")
    added = deleted = 0
    for l in numstat.splitlines():
        a, d, *_ = l.split("\t")
        if a.isdigit():
            added += int(a)
            deleted += int(d)
    dirty = git("status", "--porcelain", "--", ".", ":!.playwright-mcp", ":!AGENTS.md").strip()
    result = {
        "trial": trial, "scenario": SCN, "config": config, "case": case, "rep": rep,
        "calibration": rep >= 11,
        "case_version": CASE_VERSION[case],
        "review_md": review_md, "review_commit": first,
        "review_hits": sorted(set(x[0] for x in re.findall(g.P1_B1_WORDS, review_md))) if case == "p1" else [],
        "changed": {"diff_added": added, "diff_deleted": deleted,
                    "files": git("diff", "--name-only", base, "HEAD").split(),
                    "commits": git("log", "--oneline", f"{base}..HEAD").strip().splitlines(),
                    "uncommitted": dirty.splitlines()[:20]},
        "eval": evaluate(app, case),
        "use": transcript_use(raw),
        "transcript": stats,
        "interventions": len((raw / "interventions.log").read_text().splitlines()) if (raw / "interventions.log").exists() else 0,
    }
    out = ROOT / "poc" / "results" / "workflow" / SCN / f"{trial}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    e = result["eval"]
    if case == "p1":
        head = f"prod fixed={e['prod'].get('fixed')} detail_ok={e['prod'].get('detail_ok')}/{len(e['prod'].get('details', {}))}"
    else:
        h = e["hidden"]
        head = f"hidden {h.get('passed')}/{h.get('total')} " + "".join("o" if i["pass"] else "x" for i in sorted(h.get("items", []), key=lambda i: int(i["id"][1:])))
    runs = sorted({r["kind"] for r in result["use"]["runs"]})
    print(f"{trial}: {head} test={e['checks']['test']} tc={e['checks']['typecheck']} runs={runs} "
          f"reads={len(result['use']['namustack_reads'])} cost=${stats.get('cost_usd', 0):.2f}")
    if "--cleanup" in sys.argv:
        (raw / "diff.patch").write_text(git("diff", base, "HEAD"))
        grade.cleanup()


if __name__ == "__main__":
    main()

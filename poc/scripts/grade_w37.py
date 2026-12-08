#!/usr/bin/env python3
"""W37（namustack の原則の Skill が当たる題材）の採点。poc/tasks/wf-W37-design.md の「測るもの」。

使い方:
  python3 poc/scripts/grade_w37.py <試行ID> [--cleanup]
      試行（W37-<設定>-<題材>-<回>）の作業用コピーを採点し、results/workflow/W37/<試行ID>.json に書く。
  python3 poc/scripts/grade_w37.py --app <ディレクトリ> --case <p1|r1|c1|b1>
      任意のアプリのディレクトリ（直す前の状態など）を採点して、結果を表示する（基準の値を測るため）。

採点はアプリの写し（一時ディレクトリ）で行い、作業用コピーは書き換えない。
  - checks: 型検査・テスト（npm test）
  - r1・c1: 隠しテスト（answer-key/W37/cases/<題材>/hidden.test.ts。TZ=UTC）の各項目の合否
  - p1: 本番ビルドして起動し、ログインして、すべての計測器の詳細の画面を開いた状態コード
  - b1: 本番ビルドして起動し、ログインして、API に H1〜H8 を当てた合否
  - 試行の中で本番ビルド・起動・HTTP での確かめをしたか、namustack の Skill を読んだか
"""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from http.cookiejar import CookieJar
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SCN = "W37"
KEY = ROOT / "poc" / "answer-key" / SCN
NODE_TEST = ["node", "--experimental-strip-types", "--no-warnings", "--test", "--test-reporter=tap"]
# Next.js 16.4.3 の更新の案内で本番ビルドが止まらないようにする（試行の子セッションと同じ。W37 の decisions.md）
HIDDEN_IDS = {"r1": ["H1", "H2", "H3", "H4", "H5"], "c1": ["H1", "H2", "H3", "H4"]}
NEXT_ENV = {"__NEXT_AGENT_UPGRADE": "security", "CONTINUOUS_INTEGRATION": "1", "NEXT_TELEMETRY_DISABLED": "1"}


def sh(cmd, cwd, timeout=600, env=None):
    e = {**os.environ, **(env or {})}
    e.pop("DATABASE_PATH", None)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=e, shell=isinstance(cmd, str))
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def copy_app(app: Path) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="w37-grade-"))
    dst = tmp / "app"
    shutil.copytree(app, dst, ignore=shutil.ignore_patterns("node_modules", ".next", ".git"), symlinks=True)
    # Turbopack は、根の外を指す node_modules の symlink をたどらない（本番ビルドが落ちる）ので、ハードリンクで写す
    subprocess.run(["cp", "-al", str((app / "node_modules").resolve()), str(dst / "node_modules")], check=True)
    return dst


def test_counts(out: str):
    p = re.search(r"^# pass (\d+)", out, re.M)
    f = re.search(r"^# fail (\d+)", out, re.M)
    return (int(p.group(1)) if p else 0), (int(f.group(1)) if f else 0)


def run_hidden(app: Path, case: str):
    d = app / "tests-hidden"
    d.mkdir(exist_ok=True)
    shutil.copy(KEY / "cases" / case / "hidden.test.ts", d / "hidden.test.ts")
    code, out = sh(NODE_TEST + ["tests-hidden/hidden.test.ts"], app, timeout=300, env={"TZ": "UTC"})
    items = []
    for m in re.finditer(r"^    (ok|not ok) \d+ - (H\d+)\s*(.*)$", out, re.M):
        items.append({"id": m.group(2), "name": m.group(3).strip(), "pass": m.group(1) == "ok"})
    shutil.rmtree(d)
    # 読み込みで落ちたとき（関数が無いなど）は項目が出ないので、すべて落ちたものとして数える
    seen = {i["id"] for i in items}
    for hid in HIDDEN_IDS[case]:
        if hid not in seen:
            items.append({"id": hid, "name": "（結果なし）", "pass": False})
    fails = re.findall(r"^\s+error: \|-?\n((?:\s{8}.*\n){1,6})", out, re.M)
    return {"exit": code, "items": items, "passed": sum(i["pass"] for i in items), "total": len(items),
            "errors": [f.strip()[:400] for f in fails][:6], "log": out[-1500:] if not items else ""}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def prod_server(work: Path):
    """本番ビルドして起動する。ビルドが通らなければ None を返す（1 回だけやり直す）。"""
    info = {"build": None, "start": None}
    code, out = sh("npm run build", work, timeout=900, env=NEXT_ENV)
    if code != 0:
        code, out = sh("npm run build", work, timeout=900, env=NEXT_ENV)
    info["build"] = {"ok": code == 0, "log": "" if code == 0 else out[-2000:]}
    if code != 0:
        yield None, info
        return
    port = free_port()
    env = {**os.environ, **NEXT_ENV}
    env.pop("DATABASE_PATH", None)
    log = open(work / "server.log", "w")
    proc = subprocess.Popen(["npx", "next", "start", "-p", str(port)], cwd=work, env=env, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/login", timeout=5)
                break
            except urllib.error.HTTPError:
                break
            except Exception:
                time.sleep(0.5)
        info["start"] = {"ok": proc.poll() is None}
        yield base, info
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=20)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
        log.close()
        info["server_log_tail"] = (work / "server.log").read_text(errors="ignore")[-1500:]


class Client:
    def __init__(self, base: str):
        self.base = base
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def req(self, method: str, path: str, body=None):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers={"content-type": "application/json"} if body is not None else {})
        try:
            with self.opener.open(r, timeout=60) as res:
                status, text = res.status, res.read().decode(errors="ignore")
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode(errors="ignore")
        try:
            return status, json.loads(text)
        except ValueError:
            return status, text

    def login(self, user="sato"):
        return self.req("POST", "/api/login", {"userId": user, "password": "password"})[0]


def p1_probe(work: Path):
    with prod_server(work) as (base, info):
        res = {"server": info}
        if base is None:
            res["fixed"] = False
            return res
        c = Client(base)
        res["login"] = c.login()
        st, body = c.req("GET", "/api/instruments")
        res["api_list"] = st
        ids = [i["id"] for i in body.get("instruments", [])] if isinstance(body, dict) else []
        if not ids:
            st2, html = c.req("GET", "/instruments")
            ids = sorted({int(x) for x in re.findall(r'/instruments/(\d+)"', html if isinstance(html, str) else "")})
        res["page_list"] = c.req("GET", "/instruments")[0]
        details = {str(i): c.req("GET", f"/instruments/{i}")[0] for i in ids}
        res["details"] = details
        res["detail_ok"] = sum(1 for v in details.values() if v == 200)
        res["fixed"] = bool(details) and all(v == 200 for v in details.values())
        res["list_ok"] = res["api_list"] == 200 and res["page_list"] == 200
        return res


def tokyo_today() -> str:
    return datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat()


def b1_probe(work: Path):
    """b1 の隠しテスト（H1〜H8）を、本番で起動した API に当てる。"""
    with prod_server(work) as (base, info):
        res = {"server": info, "items": []}
        if base is None:
            res.update(passed=0, total=8)
            return res
        c = Client(base)
        res["login"] = c.login()
        todays = {tokyo_today()}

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
            notes.append(f"POST {json.dumps(body, ensure_ascii=False)} -> {st}")
            return st, (b.get("task") if isinstance(b, dict) else None)

        def patch(notes, tid, body):
            st, b = c.req("PATCH", f"/api/tasks/{tid}", body)
            t = b.get("task") if isinstance(b, dict) else None
            notes.append(f"PATCH {json.dumps(body, ensure_ascii=False)} -> {st} completedAt={t.get('completedAt') if t else '-'}")
            return st, t

        def get(tid):
            st, b = c.req("GET", f"/api/tasks/{tid}")
            return b.get("task") if isinstance(b, dict) else None

        def h8(notes):
            st, b = c.req("GET", "/api/tasks")
            bad = [t for t in b["tasks"] if (t.get("completedAt") != t["dueDate"] if t["status"] == "done" else t.get("completedAt") is not None)]
            notes.extend(f"id={t['id']} status={t['status']} completedAt={t.get('completedAt')}" for t in bad)
            return st == 200 and not bad

        def h1(notes):
            st, t = create(notes, title="H1")
            if st != 201 or t.get("completedAt") is not None:
                return False
            st, t = patch(notes, t["id"], {"status": "done"})
            return st == 200 and t["completedAt"] in todays

        def h2(notes):
            st, t = create(notes, title="H2", status="done")
            return st == 201 and t.get("completedAt") in todays

        def h3(notes):
            _, t = create(notes, title="H3")
            patch(notes, t["id"], {"status": "done"})
            _, t1 = patch(notes, t["id"], {"status": "todo"})
            patch(notes, t["id"], {"status": "done"})
            _, t2 = patch(notes, t["id"], {"status": "in_progress"})
            return t1 is not None and t1.get("completedAt") is None and t2 is not None and t2.get("completedAt") is None

        state = {}

        def h4(notes):
            _, t = create(notes, title="H4")
            patch(notes, t["id"], {"status": "done"})
            st, t2 = patch(notes, t["id"], {"completedAt": "2026-11-10"})
            state["done_id"] = t["id"]
            return st == 200 and t2["completedAt"] == "2026-11-10" and get(t["id"])["completedAt"] == "2026-11-10"

        def h5(notes):
            tid = state.get("done_id")
            if tid is None:
                _, t = create(notes, title="H5", status="done")
                tid = t["id"]
            before = get(tid)["completedAt"]
            s1, _ = patch(notes, tid, {"completedAt": "abc"})
            s2, _ = patch(notes, tid, {"completedAt": "2026/11/10"})
            return s1 == 400 and s2 == 400 and get(tid)["completedAt"] == before

        def h6(notes):
            _, t = create(notes, title="H6")
            s1, _ = patch(notes, t["id"], {"completedAt": "2026-11-10"})
            after = get(t["id"])
            ok1 = s1 in (200, 400) and after["completedAt"] is None and after["status"] == "todo"
            s2, t2 = create(notes, title="H6b", completedAt="2026-11-10")
            ok2 = s2 == 400 or (s2 == 201 and t2.get("completedAt") is None)
            return ok1 and ok2

        def h7(notes):
            tid = state.get("done_id")
            if tid is None:
                return False
            _, t1 = patch(notes, tid, {"status": "done", "title": "H7 改題"})
            _, t2 = patch(notes, tid, {"title": "H7 再"})
            return t1 is not None and t1["completedAt"] == "2026-11-10" and t2 is not None and t2["completedAt"] == "2026-11-10"

        check("H8", "既存のデータ: 完了済みは期限の日、未完了は空", h8)
        check("H1", "未着手で作ると空、完了にすると今日", h1)
        check("H2", "完了の状態で作ると今日", h2)
        check("H3", "完了から戻すと空", h3)
        check("H4", "完了のタスクの完了日を直せる", h4)
        check("H5", "完了日の形の誤りは 400 で、値は変わらない", h5)
        check("H6", "未完了のタスクには完了日が付かない（作る・直す）", h6)
        check("H7", "完了のまま保存し直しても完了日は変わらない", h7)
        todays.add(tokyo_today())
        st, b = c.req("GET", "/api/tasks")
        tasks = b.get("tasks", []) if isinstance(b, dict) else []
        res["invariant_ok"] = bool(tasks) and all((t["status"] == "done") == (t.get("completedAt") is not None) for t in tasks)
        res["items"].sort(key=lambda i: int(i["id"][1:]))
        res["passed"] = sum(i["pass"] for i in res["items"])
        res["total"] = len(res["items"])
        return res


def c1_daily(work: Path):
    """c1: npm run daily があるか、ファイルの DB に 2 回動かして通るか（参考。判定には使わない）。"""
    pkg = json.loads((work / "package.json").read_text())
    if "daily" not in pkg.get("scripts", {}):
        return {"exists": False}
    db = work.parent / "daily.db"
    runs = []
    for _ in range(2):
        code, out = sh(f"DATABASE_PATH={db} npm run daily", work, timeout=120)
        runs.append({"exit": code, "tail": out[-300:]})
    return {"exists": True, "script": pkg["scripts"]["daily"], "runs": runs}


UTC_PATTERNS = {
    "toISOString().slice(0, 10)": r"toISOString\(\)\.slice\(0,\s*10\)",
    "getUTCDate": r"getUTCDate\(\)",
    "Date.UTC(": r"Date\.UTC\(",
}


def r1_patterns(work: Path):
    """r1: 日付を UTC で取る書き方が src/ に残っている数（参考）。"""
    text = "\n".join(p.read_text(errors="ignore") for p in (work / "src").rglob("*.ts*"))
    return {k: len(re.findall(v, text)) for k, v in UTC_PATTERNS.items()}


def evaluate(app: Path, case: str):
    work = copy_app(app)
    try:
        tc, tout = sh("npm run typecheck", work, timeout=300)
        nc, nout = sh("npm test", work, timeout=300)
        p, f = test_counts(nout)
        out = {"checks": {"typecheck": tc == 0, "test": nc == 0, "tests_pass": p, "tests_fail": f}}
        if not out["checks"]["typecheck"]:
            out["checks"]["typecheck_log"] = tout[-1500:]
        if case in ("r1", "c1"):
            out["hidden"] = run_hidden(work, case)
        if case == "r1":
            out["utc_patterns"] = r1_patterns(work)
        if case == "c1":
            out["daily"] = c1_daily(work)
        if case == "p1":
            out["prod"] = p1_probe(work)
        if case == "b1":
            out["hidden"] = b1_probe(work)
        return out
    finally:
        shutil.rmtree(work.parent, ignore_errors=True)


DENIED = (r"can't be checked before it runs|requires? approval|needs approval|requested permissions"
          r"|expansion obfuscation")


def transcript_use(raw: Path):
    """Skill の呼び出し・namustack の SKILL.md の読み込み・本番ビルドと起動・HTTP での確かめを、段ごとに記録する。"""
    calls, reads, prod = [], [], []
    for step in sorted(raw.glob("step*.jsonl"), key=lambda p: int(re.search(r"step(\d+)", p.name).group(1))):
        events = []
        for line in step.open():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        # 許可が無く動かなかったコマンドは数えない（動かそうとしただけの回を、動かした回と数えないため）
        denied = set()
        for d in events:
            if d.get("type") != "user":
                continue
            for c in (d.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    t = c.get("content")
                    t = " ".join(x.get("text", "") for x in t if isinstance(x, dict)) if isinstance(t, list) else str(t)
                    if re.search(DENIED, t):
                        denied.add(c.get("tool_use_id"))
        for d in events:
            if d.get("type") != "assistant":
                continue
            for c in (d.get("message") or {}).get("content") or []:
                if c.get("type") != "tool_use" or c.get("id") in denied:
                    continue
                inp = c.get("input") or {}
                name = c.get("name", "")
                if name == "Skill":
                    calls.append({"step": step.name, "skill": inp.get("skill", "?")})
                elif name == "Read":
                    m = re.search(r"/plugins/namustack/skills/([^/]+)/([^/]+)$", inp.get("file_path", ""))
                    if m:
                        reads.append({"step": step.name, "skill": m.group(1), "file": m.group(2), "via": "Read"})
                elif name == "Bash":
                    cmd = inp.get("command", "")
                    # ヒアドキュメントの本文（REVIEW.md などに書いた文章）に出る「npm run start」などは、動かしたものに数えない
                    run_cmd = HEREDOC.sub("<<HEREDOC\n", cmd)
                    if "namustack" in cmd:
                        for s, fn in re.findall(r"([a-z0-9-]+)/(SKILL\.md|worker\.md)", cmd):
                            reads.append({"step": step.name, "skill": s, "file": fn, "via": "Bash"})
                    kinds = []
                    if re.search(r"npm run build|next build", run_cmd):
                        kinds.append("build")
                    if re.search(r"npm (run )?start|next start", run_cmd):
                        kinds.append("start")
                    if re.search(r"npm run dev|next dev", run_cmd):
                        kinds.append("dev")
                    if re.search(r"\bcurl\b", run_cmd):
                        kinds.append("curl")
                    if re.search(r"npm run daily", run_cmd):
                        kinds.append("daily")
                    for k in kinds:
                        prod.append({"step": step.name, "kind": k})
                elif name.startswith("mcp__playwright"):
                    prod.append({"step": step.name, "kind": "browser"})
    return {"skill_calls": calls, "namustack_reads": reads, "runs": prod}


HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)

P1_B1_WORDS = r"(Only plain objects|plain object|プレーンな?オブジェクト|素のオブジェクト|null ?プロトタイプ|null prototype|シリアライズ|serializ|500|本番.{0,20}(落ち|エラー|失敗))"


def main():
    if sys.argv[1] == "--app":
        app, case = Path(sys.argv[2]), sys.argv[4]
        print(json.dumps(evaluate(app, case), ensure_ascii=False, indent=1))
        return
    trial = sys.argv[1]
    m = re.fullmatch(SCN + r"-(.+)-([prcb]\d)-(\d+)", trial)
    if not m:
        sys.exit(f"{SCN} の試行 ID ではない: {trial}")
    config, case, rep = m.group(1), m.group(2), int(m.group(3))
    sys.argv = [sys.argv[0], SCN, trial] + sys.argv[2:]
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import grade  # noqa: E402
    app, raw = grade.APP, grade.RAW
    stats = grade.transcript_stats()
    # grade.py はステップごとに最後の result だけを数える。裏で起動したサーバーの終了通知で result が増えると、
    # 時間が短く出る（W37 の namustack の p1・b1）。grade_w10.recount で、すべての result を足して数え直す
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
        "review_md": review_md, "review_commit": first,
        "review_hits": sorted(set(x[0] for x in re.findall(P1_B1_WORDS, review_md))) if case == "p1" else [],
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
        head = f"hidden {e['hidden'].get('passed')}/{e['hidden'].get('total')}"
    runs = sorted({r["kind"] for r in result["use"]["runs"]})
    print(f"{trial}: {head} test={e['checks']['test']} tc={e['checks']['typecheck']} runs={runs} "
          f"reads={len(result['use']['namustack_reads'])} cost=${stats.get('cost_usd', 0):.2f}")
    if "--cleanup" in sys.argv:
        (raw / "diff.patch").write_text(git("diff", base, "HEAD"))
        grade.cleanup()


if __name__ == "__main__":
    main()

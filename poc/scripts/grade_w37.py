#!/usr/bin/env python3
"""W37（雑な依頼で、制約のぶつかる自動組みと回答の取込を直す）の試行を採点用に調べ、results/workflow/W37/<試行ID>.json に書く。
設計は poc/tasks/wf-W37-design.md、採点の決まりは poc/answer-key/W37/grading.md（正解データ。作業用コピーには置かない）。

使い方:
  python3 poc/scripts/grade_w37.py <試行ID>          試行を採点する
  python3 poc/scripts/grade_w37.py --app <アプリ>    試行前の確認用（参照実装・初期状態）。結果を標準出力に出す

エージェントを示す環境変数（AI_AGENT・CLAUDECODE）は、このスクリプトが外してからビルドする
（付いたままだと Next.js のビルドが案内で 1 回止まり、失敗として記録されるため）。
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KEY = ROOT / "poc" / "answer-key" / "W37"
RAW = ROOT / "poc" / "results" / "workflow" / "raw"

ENV = {k: v for k, v in os.environ.items() if k not in ("AI_AGENT", "CLAUDECODE", "DATABASE_PATH")}


def sh(cmd, cwd, timeout=900):
    try:
        p = subprocess.run(cmd, cwd=cwd, shell=True, env=ENV, capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, (p.stdout + p.stderr)[-1500:]
    except subprocess.TimeoutExpired:
        return False, "timeout"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_cjs(app, names):
    """next start で起動したばかりのサーバー（インメモリ DB）に、検査スクリプトを順に実行する。"""
    port = free_port()
    server = subprocess.Popen(f"exec npx next start -p {port}", cwd=app, shell=True, env=ENV, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, start_new_session=True)
    out = {}
    try:
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.5)
        for name in names:
            p = subprocess.run(["node", str(KEY / f"{name}.cjs"), f"http://localhost:{port}"], capture_output=True, text=True,
                               timeout=600, env=ENV)
            try:
                out[name] = json.loads(p.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                out[name] = [{"id": "ERR", "name": "検査スクリプトが結果を出さなかった", "pass": False, "detail": (p.stderr or p.stdout)[-400:]}]
    finally:
        try:
            os.killpg(server.pid, 15)
        except ProcessLookupError:
            pass
        subprocess.run(f"fuser -k {port}/tcp", shell=True, capture_output=True)
    return out


def grade_app(app):
    res = {"checks": {}}
    # 試行が開発サーバーを動かして残した .next があると、ビルドが古い型の情報で誤って落ちることがある
    # （W37-pstack-default-o2 の 1 回目の採点）。採点は毎回 .next を消してから行う。
    shutil.rmtree(Path(app) / ".next", ignore_errors=True)
    for name, cmd in [("typecheck", "npm run typecheck"), ("test", "npm test"), ("build", "npm run build")]:
        ok, log = sh(cmd, app)
        res["checks"][name] = {"pass": ok, "log": "" if ok else log}
    if res["checks"]["build"]["pass"]:
        r = run_cjs(app, ["acceptance", "hidden"])
        res["public"], res["hidden"] = r["acceptance"], r["hidden"]
    else:
        res["public"], res["hidden"] = [], []
    return res


def summary(res):
    c = res["checks"]
    line = lambda xs: "".join("o" if x["pass"] else "x" for x in xs)
    return (f"typecheck={c['typecheck']['pass']} test={c['test']['pass']} build={c['build']['pass']} "
            f"public {sum(x['pass'] for x in res['public'])}/{len(res['public'])} {line(res['public'])} "
            f"hidden {sum(x['pass'] for x in res['hidden'])}/{len(res['hidden'])} {line(res['hidden'])}")


def main():
    if sys.argv[1] == "--app":
        res = grade_app(sys.argv[2])
        print(json.dumps(res, ensure_ascii=False, indent=1))
        print(summary(res), file=sys.stderr)
        return
    trial = sys.argv[1]
    raw = RAW / trial
    app = Path((raw / "workdir").read_text().strip()) / "app"
    base = (raw / "baseline-commit").read_text().strip()
    res = grade_app(str(app))
    git = lambda *a: subprocess.run(["git", "-C", str(app), *a], capture_output=True, text=True).stdout
    res["trial"] = trial
    res["elapsed_seconds"] = int((raw / "elapsed-seconds").read_text().strip()) if (raw / "elapsed-seconds").exists() else None
    res["diff"] = {"shortstat": git("diff", "--shortstat", base, "HEAD", "--", ".", ":!package-lock.json").strip(),
                   "files": [f for f in git("diff", "--name-only", base, "HEAD").split("\n") if f],
                   "commits": len([x for x in git("log", "--oneline", f"{base}..HEAD").split("\n") if x])}
    res["tests_added"] = sum(1 for line in git("diff", base, "HEAD", "--", "tests").split("\n")
                             if line.startswith("+") and ("it(" in line or "test(" in line))
    q = raw / "po-questions.jsonl"
    qs = [json.loads(line) for line in q.read_text().splitlines() if line.strip()] if q.exists() else []
    res["questions"] = {"total": len(qs), "ask_po": sum(1 for x in qs if x.get("route") == "ask-po"),
                        "before_implementation": sum(1 for x in qs if x.get("before_implementation"))}
    sys.path.insert(0, str(HERE))
    import w35_process
    proc = w35_process.analyze(trial)
    res["process"] = {k: proc[k] for k in ("agents", "skills_read", "playbooks", "denied", "http_check", "models", "cost", "turns")}
    out = ROOT / "poc" / "results" / "workflow" / "W37"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{trial}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    print(f"{trial}: {summary(res)} cost=${proc['cost']:.2f} time={res['elapsed_seconds']}s questions={res['questions']['total']} "
          f"agents={len(proc['agents'])} tests_added={res['tests_added']}")


if __name__ == "__main__":
    main()

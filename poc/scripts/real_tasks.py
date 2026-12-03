#!/usr/bin/env python3
"""実際のプロジェクトの修正コミットを課題にする試行（W40）の補助。poc/tasks/wf-W40-design.md。

課題の一覧（リポジトリの場所・コミット・テストのファイル・依頼文）は、顧客のコードに関わるので、このリポジトリには置かない。
環境変数 POC_REAL_TASKS が指す JSON（リポジトリの外）から読む。形:
  [{"id": "K1", "repo": "/path/to/repo", "fix": "<40 桁>", "parent": "<40 桁>", "kind": "vitest" | "pytest",
    "subdir": "",            # テストを実行するディレクトリ（リポジトリの直下からの相対。pytest の backend など）
    "tests": ["path/to/a.test.ts"],   # 修正コミットで足された・変わったテストのファイル（リポジトリの直下からの相対）
    "extra": [],             # テストが読む、修正コミットで足された補助のファイル
    "exclude": [],           # 採点から外すテスト（名前の一部）。修正で足された非公開の関数名・引数名を直接使うテストなど、
                             # 依頼文に名前を書かないと通せないもの
    "how": "",               # 作業用コピーの案内に書く、テストの実行のしかた（空なら既定）
    "request": "利用者の言葉での依頼文"}]

使い方:
  real_tasks.py get <課題> <キー>             課題の項目を 1 つ出す（tests は空白区切り）
  real_tasks.py place <課題> <アプリ>         修正コミットのテスト（と補助のファイル）をアプリの写しに置く
  real_tasks.py run <課題> <アプリ> <出力>    テストを実行して、テストごとの合否を JSON に書く
  real_tasks.py grade <課題> <アプリ> <基準の JSON> <出力>
        テストを置いて実行し、基準（親の状態での合否）と比べて F2P（親で落ちるテスト）・P2P（親で通るテスト）の通過を出す
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ENV = {k: v for k, v in os.environ.items() if k not in ("AI_AGENT", "CLAUDECODE")}


def task(tid):
    for t in json.loads(Path(os.environ["POC_REAL_TASKS"]).read_text()):
        if t["id"] == tid:
            return t
    sys.exit(f"課題が無い: {tid}")


def place(t, app):
    for f in t["tests"] + t.get("extra", []):
        data = subprocess.run(["git", "-C", t["repo"], "show", f"{t['fix']}:{f}"], capture_output=True, check=True).stdout
        p = Path(app) / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def run(t, app, out):
    """テストごとの合否 {名前: bool} を返す。実行そのものが落ちた（収集できない）ときは {"__collect__": False}。"""
    cwd = Path(app) / t.get("subdir", "")
    rel = [os.path.relpath(Path(app) / f, cwd) for f in t["tests"]]
    res = {}
    if t["kind"] == "vitest":
        report = Path(out).with_suffix(".vitest.json")
        report.unlink(missing_ok=True)
        subprocess.run(["pnpm", "vitest", "run", *rel, "--reporter=json", f"--outputFile={report}"], cwd=cwd, env=ENV,
                       capture_output=True, text=True, timeout=1200)
        if report.exists():
            for tf in json.loads(report.read_text()).get("testResults", []):
                name = os.path.relpath(tf.get("name", ""), cwd)
                if not tf.get("assertionResults"):
                    res[f"{name}::__collect__"] = False
                for a in tf.get("assertionResults", []):
                    res[f"{name}::{a.get('fullName')}"] = a.get("status") == "passed"
    else:
        py = os.environ.get("POC_REAL_PYTHON", "python")
        p = subprocess.run([py, "-m", "pytest", *rel, "-q", "-rA", "-p", "no:cacheprovider", "--no-header", "-o", "addopts="], cwd=cwd,
                           env={**ENV, "PYTHONPATH": "src"}, capture_output=True, text=True, timeout=1800)
        for line in p.stdout.splitlines():
            m = re.match(r"^(PASSED|FAILED|ERROR)\s+(\S+)", line)
            if m:
                res[m.group(2)] = m.group(1) == "PASSED"
    res = {k: v for k, v in res.items() if not any(x in k for x in t.get("exclude", []))}
    if not res:
        res["__collect__"] = False
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return res


def main():
    cmd, tid = sys.argv[1], sys.argv[2]
    t = task(tid)
    if cmd == "get":
        v = t.get(sys.argv[3], "")
        print(" ".join(v) if isinstance(v, list) else v)
    elif cmd == "place":
        place(t, sys.argv[3])
    elif cmd == "run":
        r = run(t, sys.argv[3], sys.argv[4])
        print(f"{tid}: {sum(r.values())}/{len(r)} 通過")
    elif cmd == "grade":
        app, base_path, out = sys.argv[3], sys.argv[4], sys.argv[5]
        base = json.loads(Path(base_path).read_text())
        place(t, app)
        r = run(t, app, out + ".tests.json")
        f2p = [k for k, ok in base.items() if not ok]
        p2p = [k for k, ok in base.items() if ok]
        # 親の状態では収集できなかった（ファイルごと落ちた）場合は、修正後に現れるテストを全部 F2P に数える
        if any(k.endswith("__collect__") for k in f2p):
            f2p = [k for k in r if not k.endswith("__collect__")]
            p2p = []
        result = {"task": tid, "f2p_total": len(f2p), "f2p_pass": sum(1 for k in f2p if r.get(k)),
                  "p2p_total": len(p2p), "p2p_pass": sum(1 for k in p2p if r.get(k)),
                  "f2p_failed": [k.split("::", 1)[-1] for k in f2p if not r.get(k)],
                  "p2p_failed": [k.split("::", 1)[-1] for k in p2p if not r.get(k)]}
        result["resolved"] = result["f2p_pass"] == result["f2p_total"] and result["p2p_pass"] == result["p2p_total"]
        Path(out).write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(f"{tid}: F2P {result['f2p_pass']}/{result['f2p_total']} P2P {result['p2p_pass']}/{result['p2p_total']} "
              f"{'解決' if result['resolved'] else '未解決'}")


if __name__ == "__main__":
    main()

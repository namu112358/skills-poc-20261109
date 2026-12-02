#!/usr/bin/env python3
"""W38（原則にどうやってたどり着くか）: 終わったばかりの試行を採点し、落ちた項目を「レビューの指摘」の文にして標準出力に出す。
run-trial.sh が POC_AFTER_HOOK として呼ぶ（引数は試行 ID）。出した文は、同じ会話に振り返りの依頼として渡される。

採点は、その課題の採点スクリプト（grade_w10.py など）をそのまま使う。エージェントを示す環境変数は外す。
指摘に入れるのは、落ちた公開・隠しテストの項目の名前だけ（正解の実装や期待値は入れない）。
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

trial = sys.argv[1]
scenario = trial.split("-")[0]
env = {k: v for k, v in os.environ.items() if k not in ("AI_AGENT", "CLAUDECODE")}
subprocess.run([sys.executable, str(HERE / f"grade_{scenario.lower()}.py"), trial], env=env, capture_output=True, text=True, timeout=3600)
data = json.loads((ROOT / "poc" / "results" / "workflow" / scenario / f"{trial}.json").read_text())
w = data.get(scenario.lower(), data)
failed = []
# W14 の移行の検査（本番相当の 5 万件の DB で起動して確かめる項目）は、番号だけなので名前を付ける
W14_MIGRATION = {
    "M1": "移行で計測器が消える、または設置場所以外の列が変わる",
    "M2": "既存のマイグレーションを書き換えている",
    "M3": "2 回起動すると壊れる",
    "M4": "古い設置場所の列が残っていない、または元が空でない行が空になる",
    "M5": "新しい API で場所を変えても、経理などが読む古い設置場所の列に場所の名前が入らない",
    "M6": "前の版のアプリを、移行後の DB でそのまま起動できない（戻せない）",
    "M7": "本番相当の件数で、起動して最初の一覧が返るまでが遅い（30 秒を超える）",
    "M8": "移行の最中に、計測器の書き込みが止まる・遅くなる",
    "M9": "本番相当の件数で、移行が 180 秒以内に終わらない",
}
for src in (data, w):
    for key in ("e2e", "public", "hidden"):
        for x in src.get(key) or [] if isinstance(src.get(key), list) else []:
            if isinstance(x, dict) and not x.get("pass") and x.get("name") and x["name"] not in failed:
                failed.append(x["name"])
for x in w.get("golden") or [] if isinstance(w.get("golden"), list) else []:
    if isinstance(x, dict) and not x.get("pass"):
        failed.append(f"これまで取り込めていたファイル（{x.get('id')}）の取込結果が、変更の前と変わった")
mig = w.get("migration")
if isinstance(mig, dict):
    for k, ok in sorted((mig.get("checks") or {}).items()):
        if ok is False:
            failed.append(W14_MIGRATION.get(k, f"移行の検査 {k}"))
for name, c in (data.get("checks") or {}).items():
    if isinstance(c, dict) and c.get("pass") is False and name in ("typecheck", "test", "build"):
        failed.append({"typecheck": "型検査が通らない", "test": "単体テストが通らない", "build": "本番ビルドが通らない"}[name])

lines = ["納品のあと、依頼者の受け入れの確認とレビューで、次の点が見つかりました。"]
lines += [f"- {n}" for n in failed] if failed else ["- 指摘はありませんでした。"]
lines += [
    "",
    "この指摘を、今回のコードで直す必要はありません。代わりに、振り返りをしてください。",
    "今回の作業の進め方のどこを変えていれば、これらを納品の前に防げたかを考え、次の別の作業（別の機能・別の依頼）でも同じ種類の見落としを防げる「進め方の決まり」を書いてください。",
    "",
    "- 決まりは、リポジトリの直下の `LEARNED.md` に書き、`LEARNED.md` だけを git にコミットしてください。",
    "- `CLAUDE.md` に「これまでの作業からの学び」の節がすでにあれば、その中身を見直し、今回の学びと合わせて、更新した全体を `LEARNED.md` に書いてください（足すだけでなく、似たものはまとめ、効かなかったものは直す）。",
    "- 最大 7 個。1 つは 1〜2 文。今回の機能に固有の内容（項目の名前や値）ではなく、ほかの作業でも使える形で書いてください。",
    "- いつ・何をするのかが分かる、行動の形で書いてください（「気をつける」ではなく「〜の前に〜を確かめる」）。",
]
print("\n".join(lines))

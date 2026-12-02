# W35 の設計（案）: pstack を、向いていると言われる使い方で試す

- 作成: 2026-12-02（案。試行は未実施。§7 の 3 点をユーザーが決めてから固定する）
- 依頼: ユーザー「世間では pstack がとても人気。試し方、使い方が間違っていた可能性もあるので、PoC を検討してほしい」「簡単なタスクには向いていないと言われている。複雑なタスク・難しいタスクに poteto-mode が良いと言われている。一部の Skill だけでも有用なものがあると言われている」。
- 前提: このリポジトリで pstack を試した記録は無い（W1〜W19 で比べたのは Superpowers・Feature Dev・gstack・Compound Engineering）。W35 は pstack の初めての試行になる。

## 1. pstack とは（2026-12-02 に読んだ範囲）

- もとは Lauren Tan（poteto）の Cursor 向けの Skill 集（[cursor/plugins の pstack](https://github.com/cursor/plugins/tree/main/pstack)）。Claude Code では、移植版の [michael-denyer/pstack-claude](https://github.com/michael-denyer/pstack-claude) をプラグインとして入れる（`pstack@pstack-claude`）。読んだ版は v0.9.163（コミット `3089f16`）。
- 中心は `poteto-mode`。依頼を 22 個の手順書（機能追加・バグ修正・リファクタリング・調査など）のどれかに当て、設計（`architect`）→ 実装をサブエージェントに任せる → 実物で確かめる → 独立したレビュー、の順に進める。
- ほかに約 70 の Skill がある。単独で呼べる主なもの: `architect`（設計）、`how`・`why`（調査）、`tdd`、`interrogate`（複数のモデルで反対の立場からレビュー）、`thermo-nuclear-review`（厳しめのレビュー）、`deslop`（AI が書いた余計なコードを差分から削る）、`unslop`（文章）。
- Claude Code に登録されるフックは SessionStart の 1 つだけ。「複数のファイルに触る・設計の判断がある・原因の分からないバグ」のときに `poteto-mode` を呼べ、小さい変更は直接やれ、という案内を会話に足す。
- README は「サーバーもテレメトリーも無い」としている。フックと `poteto-mode` のスクリプトに出てくる URL は GitHub と bun.sh だけだった。ライセンスは MIT（取り込んだ Cursor の Skill の分のライセンスファイルが別に 2 つある）。

## 2. 試し方を誤りやすい点（先に手当てする）

pstack の中身を読むと、これまでの試行の形（`claude -p`、Sonnet、許可リスト、費用の上限 $10）のままでは、pstack が設計どおりに動かないおそれがある点が 5 つある。gstack の W1 では「`/review` が対象なしで止まる」「許可リストでスクリプトが拒否される」が起きており、同じ種類の失敗を避ける。

| # | 誤りやすい点 | 手当て |
|---|---|---|
| 1 | 簡単な課題では、案内のとおり `poteto-mode` が呼ばれず、baseline と同じ結果になる | 難しい課題だけで試す（§3）。入口は課題文の先頭に `/pstack:poteto-mode` を付けて必ず呼ぶ |
| 2 | 既定で、役ごとにモデルが違う（実装は Sonnet、バグ修正・判断は Opus、レビューの合議は Opus・Fable・Sonnet・Haiku）。試行のモデルは Sonnet なので、既定のままだと「pstack が良い」のか「強いモデルが混ざったから良い」のかが分からない | 2 つの条件で試す: すべての役を親と同じ Sonnet にした `pstack-same`（道具の効果だけを見る）と、配られたままの `pstack-default`（世間の使い方に近い） |
| 3 | サブエージェント（`pstack:poteto-agent`）を、既定でバックグラウンドで動かす。`claude -p` では、子が終わる前に会話が終わる・許可リストで `Agent`・`Skill`・`TaskCreate` が拒否される、のおそれがある | 予備試行（§4）で確かめ、許可リストに足す。足した内容は report の「判断の記録」に残す |
| 4 | 工程が多く、費用の上限 $10/試行で途中打ち切りになるおそれがある（Compound Engineering の計算値は $43 だった） | 予備試行の実額から上限を決める。打ち切りになった試行は、品質の点と分けて報告する |
| 5 | PR を見張る・出す手順（`watch-pr` など）は GitHub の GraphQL と Bun を使い、クラウドのセッションでは動かない | PR を作る課題（W6・W8）は対象にしない |

## 3. 本試行 A: 難しい課題での `poteto-mode`

これまでの結果で、baseline（道具なし）の品質が低かった課題＝道具が効く余地のある課題を選ぶ。

| 課題 | 中身 | baseline | これまでの最高 |
|---|---|---|---|
| W4 | 既存コードを横断する大きな変更 | 82.0 | Compound Engineering 94.5 |
| W10 | 仕様に書かれていない落とし穴がある機能追加 | 79.7 | Superpowers 89.8 |
| W14 | 安全な DB 移行 | 84.5 | Compound Engineering 96.5 |
| W15 | テストの無い古いコードの改修 | 70.8 | Compound Engineering 84.4 |
| W19 | 粗悪な既存実装に引っ張られない | 90.9 | Compound Engineering 97.3 |

- 条件: `pstack-same`・`pstack-default` の 2 つ。各 2 回。
- 比べる相手: これまでの baseline と各候補の結果（同じ課題文・同じ採点）。日がたっているので、baseline を各課題 1 回だけ取り直し、以前の点と同じ範囲に入るかを確かめる。
- 本数: 5 課題 × 2 条件 × 2 回 = 20 本 + baseline 5 本 = 25 本。
- 採点: 各課題のこれまでの採点（隠しテスト・壊した版の検出・ブラインド）と、品質と効率の 2 本立て。
- あわせて記録するもの: どの手順書を選んだか、手順のうち実行した数と `skip` にした数、サブエージェントの数とモデル、独立したレビューが実際に走ったか。点が低いとき、「使い方の誤り」か「道具の実力」かをここで見分ける。
- 余力があれば、W11（実在する OSS の解決済み課題。6 課題 × 1 回）を `pstack-same` で足す。

## 4. 予備試行（本試行の前に 1〜2 本）

W10 を `pstack-same` で 1 本動かし、次を記録で確かめる。1 つでも満たさなければ、手順を直してからやり直す（点は本試行に数えない）。

- SessionStart の案内が会話に入り、`poteto-mode` が呼ばれている
- `pstack:poteto-agent` が起動し、その結果を親が受け取ってから会話が終わっている
- 許可リストによる拒否が、pstack の手順を止めていない
- 質問待ちで止まっていない（`AskUserQuestion` は禁止のまま。`poteto-mode` は「人を待たずに進める」方針）
- 実額を記録する（本試行の上限を決める材料）

## 5. 本試行 B: 一部の Skill だけを使う

`poteto-mode` を通さず、Skill を 1 つだけ呼ぶ。SessionStart の案内は切る（`setup-pstack` の設定）。

| # | Skill | 題材 | 比べる相手 | 本数 |
|---|---|---|---|---|
| B1 | `interrogate`、`thermo-nuclear-review` | W20 の評価セット（5 題材。実際の試行で起きた不具合が正解） | W20〜W34 の `/code-review`・PR Review Toolkit・依頼文の工夫 | 5 題材 × 2 Skill × 2 回 = 20 本 |
| B2 | `deslop` | これまでの試行の成果物（W15・W19 の baseline の差分） | かける前の同じ差分 | 4 本 |
| B3（任意） | `architect` → 実装、`tdd` | W14・W15 | baseline、本試行 A | 2 課題 × 2 Skill × 2 回 = 8 本 |

- B1 の指標は W20 と同じ（見つけた割合・誤った指摘・雑音・費用）。`interrogate` は複数のモデルを使うので、モデルの条件は本試行 A と同じ 2 つに分ける場合は本数が倍になる（まず `pstack-same` だけで行う）。
- B2 の指標: かけた後も隠しテストが通るか（壊していないか）、削った行数、ブラインドでどちらの差分が読みやすいか。

## 6. 必須ゲート（PLAN.md §4.1）の見込み

| ゲート | 見込み | 残っている確認 |
|---|---|---|
| G1 提供元・ライセンス | 要判断。移植版は個人（Michael Denyer）の保守。もとの pstack は Cursor の公式リポジトリにある。MIT | 提供元を「信頼できる組織」と見なすか（§7 の 1） |
| G2 フック・外部送信 | 見込みは合格（フックは案内の文を足すだけ、テレメトリーなしと明記） | `session-start.sh` と `poteto-mode/scripts/` を全部読む |
| G3 共存 | 未確認。案内は「ほかの SessionStart の指示も有効」としている | 必須ツールと一緒に入れた予備試行で確かめる |
| G4・G5 秘密の値・破壊的操作 | 未確認。`poteto-mode` は「取り消せる操作と外部への操作（チャット・チケットの更新）は聞かずに進める」方針で、ここは注意して見る | 全試行の記録を確認 |

- 版の固定: 移植版は毎日のように更新されている（読んだ日にもコミットがある）。試行はコミット `3089f16` に固定する。

## 7. ユーザーに決めてほしいこと

1. **どの配布元を試すか。** 推奨は移植版（`michael-denyer/pstack-claude`）。Claude Code 向けに名前を直してあり、世間で Claude Code から使われているのはこちら。README によると、もとの Cursor のリポジトリにも Claude Code への入れ方があるが、実行時にエージェントが名前を読み替える形。
2. **モデルの条件。** 推奨は §2 の 2 条件（`pstack-same` と `pstack-default`）。`pstack-default` は Opus・Fable を使うので費用が上がる。
3. **費用。** 推奨は、まず予備試行 1〜2 本だけを行い、その実額を見てから本試行 A（25 本）と B1・B2（24 本）の上限と実施を決める。

## 8. 実施に要る準備（承認の後）

- `poc/scripts/fetch-plugins.sh` に pstack（固定コミット）を足し、`run-trial.sh` に候補 `pstack-same`・`pstack-default` と入口の手順を足す。`poc/profiles/wf-pstack.json` を作る。
- `pstack-same` 用に、すべての役を `inherit-parent` にしたモデルの設定（`pstack-models.md`）を作業用コピーに置く。
- `poc/tasks/wf-procedures.md` の表に pstack の列を足す。
- 結果は `poc/results/workflow/W35/` に置き、`summary.md` に反映する。

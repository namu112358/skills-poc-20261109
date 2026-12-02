# W35 の設計: pstack を、向いていると言われる使い方で試す

- 作成: 2026-12-02（予備試行の前に固定。本試行の本数と上限は、予備試行の結果を見てユーザーが決める）
- 結果: [poc/results/workflow/W35/report.md](../results/workflow/W35/report.md)（2026-12-02。本試行 A は W10・W15・W14・W19 を実施、W4・W11 は未実施。本試行 B は `interrogate`・`blast-radius`・`deslop`・`no-comments` を実施）
- 依頼: ユーザー「世間では pstack がとても人気。試し方、使い方が間違っていた可能性もあるので、PoC を検討してほしい」「簡単なタスクには向いていないと言われている。複雑なタスク・難しいタスクに poteto-mode が良いと言われている。一部の Skill だけでも有用なものがあると言われている」。
- 前提: このリポジトリで pstack を試した記録は無い（W1〜W19 で比べたのは Superpowers・Feature Dev・gstack・Compound Engineering）。W35 は pstack の初めての試行になる。

## 1. pstack とは（2026-12-02 に読んだ範囲）

Lauren Tan（poteto）が作った Skill 集。Claude Code から入れられる版が 2 つある。

| | 本人の版 | 移植版 |
|---|---|---|
| 置き場所 | Cursor の公式リポジトリ [cursor/plugins](https://github.com/cursor/plugins/tree/main/pstack)（作者は Lauren Tan） | 個人のリポジトリ [michael-denyer/pstack-claude](https://github.com/michael-denyer/pstack-claude) |
| 入れ方 | `/plugin marketplace add cursor/plugins` → `/plugin install pstack@cursor-plugins` | `/plugin marketplace add michael-denyer/pstack-claude` → `/plugin install pstack@pstack-claude` |
| 読んだ版 | v0.15.50（コミット `398a438`） | v0.9.163（コミット `3089f16`） |
| Claude Code への合わせ方 | Skill の文は Cursor の名前のまま。会話の最初に対応表（`docs/harness/claude-code.md`）を読んで読み替える | Skill の文を Claude Code の名前に書き換えてある |
| フック | なし（`poteto-mode` は `/pstack:poteto-mode` と打ったときだけ動く） | SessionStart の 1 つ（複数のファイルに触る・設計の判断がある・原因の分からないバグのときに `poteto-mode` を呼べ、と会話に足す） |
| 既定のモデル | ほぼすべての役が Opus（推論の強さ xhigh）。合議に Fable | 実装は Sonnet、バグ修正・判断は Opus、合議に Opus・Fable・Sonnet・Haiku |
| Skill の数 | 59 | 68 |

- どちらも中心は `poteto-mode`。依頼を手順書（機能追加・バグ修正・リファクタリング・調査など）のどれかに当て、設計（`architect`）→ 実装をサブエージェントに任せる → 実物で確かめる → 独立したレビュー、の順に進める。
- 単独で呼べる主な Skill: `architect`（設計）、`how`・`why`（調査）、`tdd`、`interrogate`（複数のモデルで反対の立場からレビュー）、`unslop`（文章）。`deslop`（AI が書いた余計なコードを差分から削る）と `thermo-nuclear-review`（厳しめのレビュー）は、本人の版では別のプラグイン（`cursor-team-kit`・`thermos`）にあり、移植版は同梱している。
- どちらも MIT。移植版の README は「サーバーもテレメトリーも無い」としている。
- **W35 の主な対象は本人の版にする**（2026-12-02、ユーザーの「ローレンタンのものはありますか？」を受けて変更）。提供元が Cursor の公式リポジトリで、必須ゲート G1 の判断がしやすいため。移植版は、予備試行で 1 本だけ並べて、動き方の違いを見る。

## 2. 試し方を誤りやすい点（先に手当てする）

pstack の中身を読むと、これまでの試行の形（`claude -p`、Sonnet、許可リスト、費用の上限 $10）のままでは、pstack が設計どおりに動かないおそれがある点が 5 つある。gstack の W1 では「`/review` が対象なしで止まる」「許可リストでスクリプトが拒否される」が起きており、同じ種類の失敗を避ける。

| # | 誤りやすい点 | 手当て |
|---|---|---|
| 1 | 簡単な課題では `poteto-mode` が呼ばれず（本人の版は打たないと動かない。移植版は案内が「小さい変更は直接やれ」）、baseline と同じ結果になる | 難しい課題だけで試す（§3）。入口は課題文の先頭に `/pstack:poteto-mode` を付けて必ず呼ぶ |
| 2 | 既定のモデルが試行のモデルより強い（本人の版はほぼすべての役が Opus の xhigh）。試行のモデルは Sonnet なので、既定のままだと「pstack が良い」のか「強いモデルが混ざったから良い」のかが分からない | 2 つの条件で試す: すべての役を親と同じ Sonnet にした `pstack-same`（道具の効果だけを見る）と、ユーザーが指定した割り当ての `pstack-tiered`（実装は Sonnet、検索などのただの作業は Haiku、複雑な内容は Fable。`poc/tasks/wf-W35-pstack-models-tiered.md`）。配られたまま（ほぼ全役 Opus）の `pstack-default` は本試行から外す |
| 3 | サブエージェント（`pstack:poteto-agent`）に実装を任せ、起動したサーバーで確かめる。これまでの許可リストでは、そのためのコマンドが拒否される | 予備試行（§4）で実際に起きた（任せた実装が 1 行も進まず、親が自分で書いた）。W35 の試行では Bash を全体で許可し、baseline の取り直しにも同じ許可を当てる |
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

- 条件: `pstack-same`・`pstack-tiered` の 2 つ。各 2 回。親の会話（設計し、任せ、確かめる役）は、これまでの試行と比べられるよう、どちらも Sonnet。
- 比べる相手: 今の環境で取り直した baseline（各課題 2 回。pstack と同じ許可を当てる）。11 月の結果は参考として並べる。11 月から、Claude Code の版・Next.js のビルドの動き（案内で 1 回止まる）・許可の広さが変わっているため。
- 本数: 5 課題 × 3 条件（baseline を含む）× 2 回 = 30 本。2 つの波に分ける。
  - 第 1 波: W10・W15（baseline が最も低い 2 課題）。
  - 判断点: 「興味深いデータ」を、(a) pstack と baseline の品質の差が同じ条件の 2 回の差より大きい（どちらの方向でも）、または (b) 手順が設計どおりに動いたと確かめたうえで差が無い、と決めておく。(a) なら第 2 波で再現を見る。(b) なら難しさを上げる（W4・W11）か、本試行 B に進む。
  - 第 2 波: W4・W14・W19。
- 採点: 各課題のこれまでの採点（隠しテスト・壊した版の検出・ブラインド）と、品質と効率の 2 本立て。
- あわせて記録するもの: どの手順書を選んだか、手順のうち実行した数と `skip` にした数、サブエージェントの数とモデル、独立したレビューが実際に走ったか。点が低いとき、「使い方の誤り」か「道具の実力」かをここで見分ける。
- 余力があれば、W11（実在する OSS の解決済み課題。6 課題 × 1 回）を `pstack-same` で足す。

## 4. 予備試行（本試行の前に 1〜2 本）

W10 を `pstack-same`（本人の版）で 1 本、`pstack-port-same`（移植版）で 1 本動かし、次を記録で確かめる。1 つでも満たさなければ、手順を直してからやり直す（点は本試行に数えない）。

- `poteto-mode` が呼ばれ、手順書（機能追加）の手順が進んでいる
- `pstack:poteto-agent` が起動し、その結果を親が受け取ってから会話が終わっている
- 許可リストによる拒否が、pstack の手順を止めていない
- 質問待ちで止まっていない（`AskUserQuestion` は禁止のまま。`poteto-mode` は「人を待たずに進める」方針）
- 実額を記録する（本試行の上限を決める材料）

## 5. 本試行 B: 一部の Skill だけを使う

`poteto-mode` を通さず、Skill を 1 つだけ呼ぶ。`thermo-nuclear-review` と `deslop` は本人の版の pstack に入っていないので、同じリポジトリの `thermos`・`cursor-team-kit` から入れる。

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
| G1 提供元・ライセンス | 本人の版は合格の見込み（Cursor の公式リポジトリ、MIT）。移植版は個人の保守で要判断 | 移植版を使う場合だけ、提供元の判断 |
| G2 フック・外部送信 | 見込みは合格（本人の版はフックなし。移植版のフックは案内の文を足すだけ） | Skill が呼ぶスクリプトを全部読む |
| G3 共存 | 未確認。案内は「ほかの SessionStart の指示も有効」としている | 必須ツールと一緒に入れた予備試行で確かめる |
| G4・G5 秘密の値・破壊的操作 | 未確認。`poteto-mode` は「取り消せる操作と外部への操作（チャット・チケットの更新）は聞かずに進める」方針で、ここは注意して見る | 全試行の記録を確認 |

- 版の固定: どちらも頻繁に更新されている（読んだ前日・当日にもコミットがある）。試行は §1 の表のコミットに固定する（`poc/scripts/fetch-plugins.sh`）。

## 7. 決まったこと（2026-12-02、ユーザー）

1. **配布元:** 本人の版（cursor/plugins）を主な対象にする。移植版は予備試行で 1 本だけ並べる。
2. **モデルの条件:** `pstack-same` と `pstack-tiered`（実装は Sonnet、ただの作業は Haiku、複雑な内容は Fable）。
3. **費用と進め方:** 予備試行の後、「興味深いデータが取れるまで回しておいて」「意味のある計画を立て、順序だてて進める」との指示。上限は 1 試行 $10 のまま、波ごとに結果を見て次を決める。

## 8. 準備

- 済み: `poc/scripts/fetch-plugins.sh` に 2 つの版を固定コミットで追加。`run-trial.sh` に候補 `pstack-same`・`pstack-default`・`pstack-port-same` と入口（`/pstack:poteto-mode <課題>`）を追加。すべての役を親と同じモデルにする設定は `poc/tasks/wf-W35-pstack-models-same.md`（本人の版）と `wf-W35-pstack-port-models-same.md`（移植版）で、試行ごとの専用 HOME に置く（作業用コピーには置かない）。
- `poc/tasks/wf-procedures.md` に「W35（pstack）の手順」の節を足した。
- 試行の途中で足した条件: `pstack-clean`（道具なしで実装 → `/deslop` → `/pstack:no-comments`）、`pstack-blast`・`pstack-interrogate`・`pstack-interrogate-same`（W20 系の題材で Skill を 1 つだけ呼ぶ）。許可とモデルの固定の変更は、結果レポートの「判断の記録」に書いた。
- 結果は `poc/results/workflow/W35/` に置く。ブラインドレビューをしていないので、`summary.md`（100 点換算）には反映していない。

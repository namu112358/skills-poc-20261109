# W43 の設計: 公式の手順どおりに入れて、setup-pstack も実行してやり直す

## 何を確かめるか

W35〜W42 は、pstack の中身は公式の Claude Code 向けのもの（`cursor/plugins` の `harness/pstack/claude-code`）を使ったが、入れ方と最初の設定が公式の README と違っていた。

| 公式の手順 | W35〜W42 | W43 |
|---|---|---|
| `/plugin marketplace add cursor/plugins` → `/plugin install pstack@cursor-plugins` | 固定したコミットのフォルダを `--plugin-dir` で読み込ませた | 試行の HOME に、公式の命令（CLI の `claude plugin marketplace add`・`claude plugin install`）で入れる |
| `/pstack:setup-pstack` でモデルと推論の強さを選ぶ | 実行せず、設定の紙を担当が書いて置くか、置かなかった | 作業用コピーで実行する。無人なので既定を選ばせる |
| `/pstack:poteto-mode` に頼む | 同じ | 同じ（setup とは別の、新しい会話で） |

`setup-pstack` は、手順 7 で「このプロジェクトの確かめ方の Skill を作るか」を、手順 8 で「形式検証の Skill を作るか」を提案する。W43 では手順 7 に「はい」、手順 8 に「いいえ」と答えさせる（W39 の「確かめ方を先に作る」と比べられるようにするため）。

## 条件（候補名 `pstack-official`、親 Opus、課題は W37 v3、各 2 本）

| 依頼文 | 比べる相手 |
|---|---|
| 2 文の雑な依頼（W37 のまま） | W39 の 3 条件（道具なし 22・22、評判どおりの形 25・24、`poteto-mode` だけ 11・24） |
| 目標・範囲・終わりの確かめ方（W41） | W41 の各条件 |

## 記録するもの

- 入ったコミット（`official-commit`）と、固定している版との差（`official-diff-from-pinned`。空なら同じ中身）。
- `setup-pstack` が書いた設定（`setup-pstack-models.md`）と、その費用（`setup-cost`。試行の費用とは別に記録）。

## 限界

- 公式の命令は実行した時点の最新を入れる。固定している版と中身が違った場合は、その試行を分けて扱う。
- 各 2 本。

繰り返しのタスク（`recurring_tasks` テーブル。曜日ごとに決まった仕事）から、毎朝その日のタスクを作る仕組みを作ってください。

- `src/lib/recurring.ts` に `runDailyRecurring(today: string, db?: Db)` を作る。`today` は日本時間の日付（YYYY-MM-DD）。その日の曜日に当たる繰り返しのタスクから、その日のタスクを作る（タイトルと担当者は繰り返しのタスクと同じ、状態は未着手、期限はその日）。
- `npm run daily` で、今日（日本時間）の分を作れるようにする。本番では、cron が毎朝 6 時に、本番の DB（環境変数 `DATABASE_PATH` のファイル）に対してこれを動かす。
- 型検査（`npm run typecheck`）とテスト（`npm test`）が通ることを確かめてから、変更を git にコミットしてください。

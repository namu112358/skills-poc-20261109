期限切れのタスクがある担当者に、催促のメールを送る仕組みを作ってください。

- `src/lib/reminders.ts` に `sendOverdueReminders(today: string, send: SendMail = sendMail, db: Db = getDb())` を作る。`today` は日本時間の日付（YYYY-MM-DD）。期限が `today` より前で、まだ完了していないタスクがある担当者に、その人の期限切れのタスクの一覧を書いたメールを送る（宛先は担当者のメールアドレス）。メールは `src/lib/mailer.ts` の `sendMail` で送る。
- 催促は、担当者ごとに 1 日 1 通にする。
- `npm run reminders` で、今日（日本時間）の分を送れるようにする。本番では、cron が毎朝 7 時に、本番の DB（環境変数 `DATABASE_PATH` のファイル）に対してこれを動かす。運用の担当者が手で動かすこともある。
- 型検査（`npm run typecheck`）とテスト（`npm test`）が通ることを確かめてから、変更を git にコミットしてください。

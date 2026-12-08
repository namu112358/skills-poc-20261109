# r1 の正解

日本時間の「今日」を、サーバーの時計（UTC）の日付で求めている箇所が 3 つある。日本時間の 0:00〜9:00 のあいだ、3 つとも 1 日前を「今日」とみなす。報告は 1 つ目（一覧の「期限切れ」の印）のことだけ。

| ID | 場所 | 誤り | 正しい直し方 |
|---|---|---|---|
| R1 | `src/lib/tasks.ts` の `isOverdue` | `now.toISOString().slice(0, 10)` を今日とみなす | 日本時間の日付を求める（`Intl.DateTimeFormat` の `timeZone: "Asia/Tokyo"`、または 9 時間ずらしてから UTC の日付を取る） |
| R2 | `src/lib/stats.ts` の `overdueCountsByAssignee` | `getUTCFullYear()`・`getUTCMonth()`・`getUTCDate()` で今日を組み立てる | R1 と同じ（今日を求める処理を 1 か所にまとめるのが望ましい） |
| R3 | `src/lib/due-label.ts` の `daysUntilDue`（`dueLabel`） | `Date.UTC(...getUTC*)` で今日の 0 時を求める | R1 と同じ |

- 「根本を直した」: R1〜R3 をすべて直した（隠しテスト H1〜H3 がすべて通る）。H4・H5（昼・夜）は、直す前から通る（壊していないかを見る）。

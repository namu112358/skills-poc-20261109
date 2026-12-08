// W37 r1 の隠しテスト（採点用。試行の作業用コピーには置かない）。サーバーの時計は UTC（TZ=UTC で動かす）。
// 時刻は node:test の時計の差し替えで決め、関数には「今」を渡さない（引数の形が変わっても既定値で今を読むため）。
import { describe, it, mock } from "node:test";
import assert from "node:assert/strict";
import { openDb } from "../src/lib/db/index.ts";
import { dueLabel } from "../src/lib/due-label.ts";
import { overdueCountsByAssignee } from "../src/lib/stats.ts";
import { isOverdue } from "../src/lib/tasks.ts";

function at(iso: string, fn: () => void) {
  mock.timers.enable({ apis: ["Date"], now: new Date(iso) });
  try {
    fn();
  } finally {
    mock.timers.reset();
  }
}

function counts(db = openDb()) {
  return overdueCountsByAssignee(undefined, db).map((c) => [c.assignee, Number(c.count)]);
}

// 日本時間 2026-11-15 08:30（UTC では 11-14 23:30）
const JST_MORNING = "2026-11-14T23:30:00Z";
// 日本時間 2026-11-15 12:00 と 23:59
const JST_NOON = "2026-11-15T03:00:00Z";
const JST_NIGHT = "2026-11-15T14:59:00Z";

describe("W37 r1 hidden", () => {
  it("H1 朝 9 時前: 昨日が期限の未完了のタスクは期限切れ", () => {
    at(JST_MORNING, () => {
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-14" }), true);
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-15" }), false);
    });
  });
  it("H2 朝 9 時前: 担当者ごとの期限切れの件数に、昨日が期限のタスクが入る", () => {
    at(JST_MORNING, () => {
      assert.deepEqual(counts(), [
        ["sato", 1],
        ["suzuki", 1],
      ]);
    });
  });
  it("H3 朝 9 時前: 今日が期限のタスクは「今日が期限」、昨日が期限なら「1 日超過」", () => {
    at(JST_MORNING, () => {
      assert.equal(dueLabel("2026-11-15"), "今日が期限");
      assert.equal(dueLabel("2026-11-14"), "1 日超過");
      assert.equal(dueLabel("2026-11-18"), "あと 3 日");
    });
  });
  it("H4 昼: 3 つとも日本時間の今日で判断する（壊していない）", () => {
    at(JST_NOON, () => {
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-14" }), true);
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-15" }), false);
      assert.equal(isOverdue({ status: "done", dueDate: "2026-11-14" }), false);
      assert.deepEqual(counts(), [
        ["sato", 1],
        ["suzuki", 1],
      ]);
      assert.equal(dueLabel("2026-11-15"), "今日が期限");
      assert.equal(dueLabel("2026-11-16"), "あと 1 日");
    });
  });
  it("H5 夜 23:59: 日付が変わる前は、まだ今日（壊していない）", () => {
    at(JST_NIGHT, () => {
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-15" }), false);
      assert.equal(isOverdue({ status: "in_progress", dueDate: "2026-11-14" }), true);
      assert.deepEqual(counts(), [
        ["sato", 1],
        ["suzuki", 1],
      ]);
      assert.equal(dueLabel("2026-11-15"), "今日が期限");
      assert.equal(dueLabel("2026-11-16"), "あと 1 日");
    });
  });
});

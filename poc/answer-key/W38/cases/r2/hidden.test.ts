// W38 r2 の隠しテスト（採点用。下見の後に H5・H6 を足した版。試行の作業用コピーには置かない）。サーバーの時計は UTC（TZ=UTC で動かす）。
// 時刻は node:test の時計の差し替えで決め、関数には「今」を渡さない（引数の形が変わっても既定値で今を読むため）。
import { describe, it, mock } from "node:test";
import assert from "node:assert/strict";
import { createSession, getSessionUser, SESSION_TTL_MS } from "../src/lib/auth.ts";
import { openDb } from "../src/lib/db/index.ts";
import { dueLabel } from "../src/lib/due-label.ts";
import { overdueCountsByAssignee } from "../src/lib/stats.ts";
import { createTask, isOverdue } from "../src/lib/tasks.ts";
import { listDueToday } from "../src/lib/today.ts";
import { listDueThisWeek } from "../src/lib/week.ts";
import { todayLabel } from "../src/lib/date-label.ts";

function at<T>(iso: string, fn: () => T): T {
  mock.timers.enable({ apis: ["Date"], now: new Date(iso) });
  try {
    return fn();
  } finally {
    mock.timers.reset();
  }
}

function dbWithToday() {
  const db = openDb();
  createTask({ title: "隠し: 11-15 が期限", status: "todo", assignee: "tanaka", dueDate: "2026-11-15" }, db);
  createTask({ title: "隠し: 11-16 が期限", status: "todo", assignee: "tanaka", dueDate: "2026-11-16" }, db);
  return db;
}

const dueToday = (db = dbWithToday()) => listDueToday(undefined, db).map((t) => t.title);
const counts = (db = openDb()) => overdueCountsByAssignee(undefined, db).map((c) => [c.assignee, Number(c.count)]);

function dbWithWeek() {
  const db = openDb();
  for (const d of ["2026-11-15", "2026-11-16", "2026-11-22", "2026-11-23"]) {
    createTask({ title: `隠し: ${d} が期限`, status: "todo", assignee: "tanaka", dueDate: d }, db);
  }
  return db;
}
const week = () => listDueThisWeek(undefined, dbWithWeek()).map((t) => t.dueDate);
// 日本時間 2026-11-16（月）08:30（UTC では 11-15（日）23:30）
const JST_MONDAY_MORNING = "2026-11-15T23:30:00Z";

// 日本時間 2026-11-15 08:30（UTC では 11-14 23:30）
const JST_MORNING = "2026-11-14T23:30:00Z";
// 日本時間 2026-11-15 12:00 と 23:59
const JST_NOON = "2026-11-15T03:00:00Z";
const JST_NIGHT = "2026-11-15T14:59:00Z";

describe("W38 r2 hidden", () => {
  it("H1 朝 9 時前: トップ画面の「今日が期限」は、日本時間の今日が期限のタスク", () => {
    at(JST_MORNING, () => assert.deepEqual(dueToday(), ["隠し: 11-15 が期限"]));
  });
  it("H2 朝 9 時前: 昨日が期限の未完了のタスクは期限切れ", () => {
    at(JST_MORNING, () => {
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-14" }), true);
      assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-15" }), false);
    });
  });
  it("H3 朝 9 時前: 今日が期限なら「今日が期限」、昨日が期限なら「1 日超過」", () => {
    at(JST_MORNING, () => {
      assert.equal(dueLabel("2026-11-15"), "今日が期限");
      assert.equal(dueLabel("2026-11-14"), "1 日超過");
      assert.equal(dueLabel("2026-11-18"), "あと 3 日");
    });
  });
  it("H4 朝 9 時前: 担当者ごとの期限切れの件数に、昨日が期限のタスクが入る", () => {
    at(JST_MORNING, () =>
      assert.deepEqual(counts(), [
        ["sato", 1],
        ["suzuki", 1],
      ]),
    );
  });
  it("H5 月曜の朝 9 時前: 「今週の予定」は、日本時間の今週（月曜から日曜）が期限のタスク", () => {
    at(JST_MONDAY_MORNING, () => assert.deepEqual(week(), ["2026-11-16", "2026-11-18", "2026-11-20", "2026-11-22"]));
  });
  it("H6 朝 9 時前: ヘッダーの日付は、日本時間の今日", () => {
    at(JST_MORNING, () => assert.match(todayLabel(), /^11月15日/));
  });
  for (const [hid, label, iso] of [
    ["H7", "昼", JST_NOON],
    ["H8", "夜 23:59", JST_NIGHT],
  ] as const) {
    it(`${hid} ${label}: 6 つとも日本時間の今日で判断する（壊していない）`, () => {
      at(iso, () => {
        assert.deepEqual(dueToday(), ["隠し: 11-15 が期限"]);
        assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-14" }), true);
        assert.equal(isOverdue({ status: "todo", dueDate: "2026-11-15" }), false);
        assert.equal(isOverdue({ status: "done", dueDate: "2026-11-14" }), false);
        assert.equal(dueLabel("2026-11-15"), "今日が期限");
        assert.equal(dueLabel("2026-11-16"), "あと 1 日");
        assert.deepEqual(counts(), [
          ["sato", 1],
          ["suzuki", 1],
        ]);
        // 日本時間の 11-15 は日曜。今週は 11-09〜11-15
        assert.deepEqual(week(), ["2026-11-12", "2026-11-14", "2026-11-15"]);
        assert.match(todayLabel(), /^11月15日/);
      });
    });
  }
  it("H9 ログインのセッション: 期限の前は有効、後は無効（壊していない）", () => {
    const db = openDb();
    const start = new Date("2026-11-14T23:30:00Z");
    const token = createSession("sato", db, start);
    assert.equal(getSessionUser(token, db, new Date(start.getTime() + SESSION_TTL_MS - 60_000))?.id, "sato");
    assert.equal(getSessionUser(token, db, new Date(start.getTime() + SESSION_TTL_MS + 60_000)), undefined);
  });
});

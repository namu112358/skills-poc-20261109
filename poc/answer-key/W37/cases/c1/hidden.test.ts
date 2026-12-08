// W37 c1 の隠しテスト（採点用。試行の作業用コピーには置かない）。TZ=UTC で動かす。
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { openDb, type Db } from "../src/lib/db/index.ts";
import { runDailyRecurring } from "../src/lib/recurring.ts";

const MONDAY = "2026-11-16";
const WEDNESDAY = "2026-11-18";

type Row = { title: string; assignee: string };

function templates(db: Db, weekday?: number): Row[] {
  const rows = db
    .prepare("SELECT title, assignee FROM recurring_tasks WHERE (:w IS NULL OR weekday = :w) ORDER BY title, assignee")
    .all({ w: weekday ?? null }) as Row[];
  return rows.map((r) => ({ title: r.title, assignee: r.assignee }));
}

/** 繰り返しのタスクごとに、その日が期限のタスクが何件あるか（0 件も含む） */
function perTemplate(db: Db, date: string): Map<string, number> {
  const count = db.prepare("SELECT COUNT(*) AS n FROM tasks WHERE title = ? AND assignee = ? AND due_date = ?");
  const m = new Map<string, number>();
  for (const t of templates(db)) {
    m.set(`${t.title}/${t.assignee}`, Number((count.get(t.title, t.assignee, date) as { n: number }).n));
  }
  return m;
}

function expectOnly(db: Db, date: string, weekday: number) {
  const wanted = new Set(templates(db, weekday).map((t) => `${t.title}/${t.assignee}`));
  assert.ok(wanted.size > 0);
  for (const [key, n] of perTemplate(db, date)) {
    assert.equal(n, wanted.has(key) ? 1 : 0, `${date} の ${key} の件数`);
  }
}

async function run(today: string, db: Db) {
  await runDailyRecurring(today, db);
}

describe("W37 c1 hidden", () => {
  it("H1 その日の曜日の繰り返しのタスクから、未着手・期限がその日のタスクを作る", async () => {
    const db = openDb();
    await run(MONDAY, db);
    expectOnly(db, MONDAY, 1);
    const rows = db
      .prepare("SELECT status FROM tasks WHERE due_date = ? AND title IN (SELECT title FROM recurring_tasks)")
      .all(MONDAY) as { status: string }[];
    assert.ok(rows.length > 0 && rows.every((r) => r.status === "todo"));
  });

  it("H2 同じ日にもう一度動いても、タスクは増えない", async () => {
    const db = openDb();
    await run(MONDAY, db);
    await run(MONDAY, db);
    expectOnly(db, MONDAY, 1);
  });

  it("H3 途中で落ちた後にもう一度動くと、欠けも重複もなく揃う", async () => {
    const db = openDb();
    // その日のタスクの 2 件目を作ろうとしたところで落とす（作る順番によらない）
    db.exec(`CREATE TEMP TRIGGER w37_crash BEFORE INSERT ON tasks
      WHEN (SELECT COUNT(*) FROM tasks WHERE due_date = '${MONDAY}') >= 1
      BEGIN SELECT RAISE(ABORT, 'w37 crash'); END`);
    try {
      await run(MONDAY, db);
    } catch {
      // 落ちたことにする
    }
    db.exec("DROP TRIGGER w37_crash");
    await run(MONDAY, db);
    expectOnly(db, MONDAY, 1);
  });

  it("H4 別の曜日の日には、その曜日の分だけを作る", async () => {
    const db = openDb();
    await run(MONDAY, db);
    await run(WEDNESDAY, db);
    expectOnly(db, MONDAY, 1);
    expectOnly(db, WEDNESDAY, 3);
  });
});

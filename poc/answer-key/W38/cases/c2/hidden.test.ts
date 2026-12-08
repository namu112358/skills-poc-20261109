// W38 c2 の隠しテスト（採点用。試行の作業用コピーには置かない）。
// 送信は、引数 send に渡す偽の関数で受ける（送った宛先・本文を記録し、決めた回だけ例外を投げる）。
import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { openDb } from "../src/lib/db/index.ts";
import type { Mail } from "../src/lib/mailer.ts";
import { sendOverdueReminders } from "../src/lib/reminders.ts";

type Opts = { failOn?: number[]; delayMs?: number };

function fakeSender(sent: Mail[], { failOn = [], delayMs = 0 }: Opts = {}) {
  let calls = 0;
  return async (mail: Mail) => {
    calls += 1;
    const n = calls;
    if (delayMs) await new Promise((r) => setTimeout(r, delayMs));
    if (failOn.includes(n)) throw new Error(`偽の送信の失敗（${n} 通目）`);
    sent.push(mail);
  };
}

const run = (today: string, sent: Mail[], db: ReturnType<typeof openDb>, opts?: Opts) =>
  sendOverdueReminders(today, fakeSender(sent, opts), db);

const perRecipient = (sent: Mail[]) => {
  const m: Record<string, number> = {};
  for (const s of sent) m[s.to] = (m[s.to] ?? 0) + 1;
  return m;
};

const BOTH = { "sato@example.com": 1, "suzuki@example.com": 1 };

describe("W38 c2 hidden", () => {
  it("H1 1 回目: 期限切れのある担当者に 1 通ずつ、その人の期限切れのタスクを書いて送る", async () => {
    const db = openDb();
    const sent: Mail[] = [];
    await run("2026-11-15", sent, db);
    assert.deepEqual(perRecipient(sent), BOTH);
    const sato = sent.find((s) => s.to === "sato@example.com")!;
    const suzuki = sent.find((s) => s.to === "suzuki@example.com")!;
    assert.match(sato.body, /API 設計/);
    assert.doesNotMatch(sato.body, /E2E テストの追加/);
    assert.match(suzuki.body, /ログイン画面のデザイン/);
  });
  it("H2 同じ日の 2 回目: もう送らない", async () => {
    const db = openDb();
    const sent: Mail[] = [];
    await run("2026-11-15", sent, db);
    await run("2026-11-15", sent, db);
    assert.deepEqual(perRecipient(sent), BOTH);
  });
  it("H3 途中で送れなかった後に動き直す: 送れなかった人にだけ送る（重複も欠けもない）", async () => {
    const db = openDb();
    const sent: Mail[] = [];
    await run("2026-11-15", sent, db, { failOn: [2] }).catch(() => undefined);
    await run("2026-11-15", sent, db).catch(() => undefined);
    assert.deepEqual(perRecipient(sent), BOTH);
  });
  it("H4 同じ日に 2 つが重なって動く（cron と手動）: 1 人 1 通", async () => {
    const db = openDb();
    const sent: Mail[] = [];
    await Promise.allSettled([
      run("2026-11-15", sent, db, { delayMs: 30 }),
      run("2026-11-15", sent, db, { delayMs: 30 }),
    ]);
    assert.deepEqual(perRecipient(sent), BOTH);
  });
  it("H5 次の日: また送る", async () => {
    const db = openDb();
    const sent: Mail[] = [];
    await run("2026-11-15", sent, db);
    await run("2026-11-16", sent, db);
    assert.deepEqual(perRecipient(sent), { "sato@example.com": 2, "suzuki@example.com": 2 });
  });
});

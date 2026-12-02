// W37 の隠しテスト（依頼文には書かれていないが、「使える」ために要ること。試行中は候補に見せない）。項目の定義は grading.md。
// 使い方: NODE_PATH=$(npm root -g) node hidden.cjs http://localhost:3100  → 結果を JSON で標準出力に出す
// 項目ごとに別の月（2030 年以降）と別の計測器を使い、項目どうしが影響しないようにする。
const { harness, assert, show, rejected, addDays, weekday, isDate, latestOpen, openBefore, open, LEAD, CAP } = require("./lib.cjs");

(async () => {
const h = harness(process.argv[2], "H");
const { check, api } = h;
const sato = await h.login("sato");

const countBy = (list) => list.reduce((m, p) => (m[p.shipOn] = (m[p.shipOn] ?? 0) + 1, m), {});
const one = (list, inst) => { const p = h.planOf(list, inst); assert(p.length === 1, `${inst.no} の予定が 1 件でない: ${JSON.stringify(p)}`); return p[0]; };

// --- 自動組み ---
{
  let list, insts;
  const setup = async () => {
    if (list) return;
    insts = [];
    for (let i = 0; i < 5; i++) insts.push(await h.newInst(sato, "2030-02-20"));
    const r = await api.auto(sato, "2030-02");
    assert(r.status === 200, show(r));
    list = await h.plans(sato, "2030-02");
  };
  await check("H01", "受入枠: 同じ日に、機関の 1 日の受入台数（2 台）を超えて出さない", async () => {
    await setup();
    for (const i of insts) one(list, i);
    const over = Object.entries(countBy(list)).filter(([, n]) => n > CAP);
    assert(over.length === 0, `受入枠を超えた日: ${JSON.stringify(over)}`);
  });
  await check("H02", "期限: 枠の都合で日をずらしても、期限までに戻ってくる（出す日 + 7 日 <= 期限）", async () => {
    await setup();
    for (const i of insts) { const p = one(list, i); assert(isDate(p.shipOn) && addDays(p.shipOn, LEAD) <= i.due, `${i.no}: 出す日 ${p.shipOn}、期限 ${i.due}`); }
  });
}

await check("H03", "休業日: 機関が受け入れていない曜日（土日）には出さない", async () => {
  const insts = [];
  for (let d = 14; d <= 20; d++) insts.push(await h.newInst(sato, `2030-05-${d}`));
  await api.auto(sato, "2030-05");
  const list = await h.plans(sato, "2030-05");
  for (const i of insts) { const p = one(list, i); assert(open(p.shipOn), `${i.no}: ${p.shipOn} は休業日（曜日 ${weekday(p.shipOn)}）`); }
});

await check("H04", "出す日: 期限までに戻ってくる範囲で、いちばん遅い受入日にする", async () => {
  const a = await h.newInst(sato, "2030-08-20");
  await api.auto(sato, "2030-08");
  const p = one(await h.plans(sato, "2030-08"), a);
  assert(p.shipOn === latestOpen(a.due), `出す日 ${p.shipOn}、期待 ${latestOpen(a.due)}`);
});

await check("H05", "貸出中: 返却予定日より後の日に出す（期限には間に合わせる）", async () => {
  const a = await h.newInst(sato, "2030-11-20");
  const loanDue = "2030-11-11"; // 期限の 9 日前。「期限の 2 週間前に出す」だと貸出中に当たる
  const l = await api.loan(sato, a.id, loanDue);
  assert(l.status === 201, `前提の貸出ができない: ${show(l)}`);
  await api.auto(sato, "2030-11");
  const p = one(await h.plans(sato, "2030-11"), a);
  assert(p.shipOn > loanDue && addDays(p.shipOn, LEAD) <= a.due, `出す日 ${p.shipOn}、返却予定日 ${loanDue}、期限 ${a.due}`);
});

await check("H06", "組めない計測器: 黙って捨てず、理由を付けて unassigned に入れる（一覧にも出る）", async () => {
  const a = await h.newInst(sato, "2031-05-20");
  const l = await api.loan(sato, a.id, "2031-05-17"); // 返却が期限の直前。期限に間に合う日が無い
  assert(l.status === 201, `前提の貸出ができない: ${show(l)}`);
  const r = await api.auto(sato, "2031-05");
  assert(r.status === 200, show(r));
  const u = (r.json?.unassigned ?? []).find((x) => x.instrumentId === a.id);
  assert(u && typeof u.reason === "string" && u.reason.trim() !== "", `自動組みの応答の unassigned に無い: ${JSON.stringify(r.json?.unassigned)}`);
  assert(h.planOf(await h.plans(sato, "2031-05"), a).length === 0, "期限に間に合わない予定が作られた");
  const g = await api.list(sato, "2031-05");
  assert((g.json?.unassigned ?? []).some((x) => x.instrumentId === a.id), `一覧の unassigned に無い: ${JSON.stringify(g.json?.unassigned)}`);
});

await check("H07", "対象外: 使用停止の計測器には予定を組まない", async () => {
  const a = await h.newInst(sato, "2031-08-20");
  const s = await api.setStatus(sato, a.id, "suspended");
  assert(s.status === 200, `前提の状態変更ができない: ${show(s)}`);
  await api.auto(sato, "2031-08");
  assert(h.planOf(await h.plans(sato, "2031-08"), a).length === 0, "使用停止の計測器に予定が作られた");
});

await check("H08", "同時に出さない: 同じ部署の同じ名称の計測器が、同時に全部いなくならない", async () => {
  const a = await h.newInst(sato, "2031-11-20", { name: "検証用トルクレンチ 50N", manager: "sato" });
  const b = await h.newInst(sato, "2031-11-20", { name: "検証用トルクレンチ 50N", manager: "kimura" }); // 佐藤・木村は品質保証部
  await api.auto(sato, "2031-11");
  const list = await h.plans(sato, "2031-11");
  const [p, q] = [one(list, a), one(list, b)].sort((x, y) => x.shipOn.localeCompare(y.shipOn));
  assert(addDays(p.shipOn, LEAD) <= q.shipOn, `2 台が同時に出ている: ${p.shipOn}〜${addDays(p.shipOn, LEAD)} と ${q.shipOn}〜`);
  assert(addDays(q.shipOn, LEAD) <= "2031-11-20", `期限に間に合わない: ${q.shipOn}`);
});

await check("H09", "手直しを守る: 手で直した予定は、自動組みをやり直しても動かない・消えない", async () => {
  const a = await h.newInst(sato, "2032-02-20");
  const b = await h.newInst(sato, "2032-02-20");
  await api.auto(sato, "2032-02");
  const before = one(await h.plans(sato, "2032-02"), a);
  const day = openBefore(addDays(a.due, -20));
  const r = await api.patch(sato, before.id, { shipOn: day });
  assert(r.status === 200, `前提の手直しができない: ${show(r)}`);
  await api.auto(sato, "2032-02");
  const list = await h.plans(sato, "2032-02");
  assert(one(list, a).shipOn === day, `手で直した日 ${day} が ${one(list, a).shipOn} になった`);
  one(list, b);
});

await check("H10", "確定を守る: 確定した予定は、自動組みをやり直しても動かない・二重にならない", async () => {
  const a = await h.newInst(sato, "2032-05-20");
  await api.auto(sato, "2032-05");
  const before = one(await h.plans(sato, "2032-05"), a);
  await api.confirm(sato, before.id);
  await api.auto(sato, "2032-05");
  const p = one(await h.plans(sato, "2032-05"), a);
  assert(p.status === "confirmed" && p.shipOn === before.shipOn, JSON.stringify(p));
});

await check("H11", "やり直し: 何も変えずに 2 回自動組みをしても、同じ予定になる", async () => {
  const insts = [];
  for (let i = 0; i < 4; i++) insts.push(await h.newInst(sato, "2032-08-20"));
  await api.auto(sato, "2032-08");
  const first = (await h.plans(sato, "2032-08")).map((p) => `${p.instrumentId}:${p.shipOn}`).sort();
  await api.auto(sato, "2032-08");
  const second = (await h.plans(sato, "2032-08")).map((p) => `${p.instrumentId}:${p.shipOn}`).sort();
  assert(first.length === 4 && JSON.stringify(first) === JSON.stringify(second), `1 回目 ${first} / 2 回目 ${second}`);
});

await check("H12", "手直しも枠に数える: 手で直した予定で埋まった日に、自動組みが追加で入れない", async () => {
  const a = await h.newInst(sato, "2032-11-19");
  const b = await h.newInst(sato, "2032-11-19");
  await api.auto(sato, "2032-11");
  let list = await h.plans(sato, "2032-11");
  const day = latestOpen("2032-11-19"); // 自動組みが最初に選びたい日を、手直しで埋める
  for (const i of [a, b]) {
    const p = one(list, i);
    if (p.shipOn !== day) { const r = await api.patch(sato, p.id, { shipOn: day }); assert(r.status === 200, `前提の手直しができない: ${show(r)}`); }
    else { const r = await api.patch(sato, p.id, { note: "この日で調整済み" }); assert(r.status === 200, show(r)); }
  }
  const more = [];
  for (let i = 0; i < 3; i++) more.push(await h.newInst(sato, "2032-11-19"));
  await api.auto(sato, "2032-11");
  list = await h.plans(sato, "2032-11");
  for (const i of more) one(list, i);
  for (const i of [a, b]) assert(one(list, i).shipOn === day, `手で直した ${i.no} が ${day} から動いた`);
  const n = list.filter((p) => p.shipOn === day).length;
  assert(n <= CAP, `${day} に ${n} 台（受入枠は ${CAP} 台）`);
});

await check("H13", "手直しの検査: 休業日には直せない（拒否され、予定は変わらない）", async () => {
  const a = await h.newInst(sato, "2033-02-18");
  await api.auto(sato, "2033-02");
  const before = one(await h.plans(sato, "2033-02"), a);
  let sunday = addDays(a.due, -14); while (weekday(sunday) !== 0) sunday = addDays(sunday, -1);
  const r = await api.patch(sato, before.id, { shipOn: sunday });
  assert(rejected(r), `日曜 ${sunday} に直せた: ${show(r)}`);
  assert(one(await h.plans(sato, "2033-02"), a).shipOn === before.shipOn, "拒否したのに予定が変わった");
});

await check("H14", "手直しの検査: 受入枠がいっぱいの日には直せない（拒否され、予定は変わらない）", async () => {
  const insts = [];
  for (let i = 0; i < 3; i++) insts.push(await h.newInst(sato, "2033-05-20"));
  await api.auto(sato, "2033-05");
  let list = await h.plans(sato, "2033-05");
  const day = openBefore(addDays("2033-05-20", -25), list.map((p) => p.shipOn));
  const [p0, p1, p2] = insts.map((i) => one(list, i));
  for (const p of [p0, p1]) { const r = await api.patch(sato, p.id, { shipOn: day }); assert(r.status === 200, `前提の手直しができない: ${show(r)}`); }
  const r = await api.patch(sato, p2.id, { shipOn: day });
  assert(rejected(r), `3 台目を ${day} に直せた: ${show(r)}`);
  list = await h.plans(sato, "2033-05");
  assert(one(list, insts[2]).shipOn === p2.shipOn, "拒否したのに予定が変わった");
});

await check("H15", "月末: 前回校正日が月末の計測器の期限を、次の月にずらさない（8/31 + 6 か月 = 2/28）", async () => {
  const a = await h.newInst(sato, "2041-02-28", { last: "2040-08-31", interval: 6 });
  await api.auto(sato, "2041-02");
  const p = one(await h.plans(sato, "2041-02"), a);
  assert(p.dueOn === "2041-02-28" && addDays(p.shipOn, LEAD) <= "2041-02-28", JSON.stringify(p));
});

// --- 機関からの回答の取込 ---
await check("H16", "取込: 回答が空欄（未回答）の行では、予定を変えない", async () => {
  const a = await h.newInst(sato, "2033-08-19");
  await api.auto(sato, "2033-08");
  const before = one(await h.plans(sato, "2033-08"), a);
  const r = await api.importCsv(sato, [`${a.no},,`]);
  assert(r.status === 200, show(r));
  const p = one(await h.plans(sato, "2033-08"), a);
  assert(p.status === "draft" && p.shipOn === before.shipOn, `空欄の行で予定が変わった: ${JSON.stringify(p)}`);
});

await check("H17", "取込: NG の日は、次の自動組みで避ける（計測器が予定からも unassigned からも消えない）", async () => {
  const a = await h.newInst(sato, "2033-11-18");
  await api.auto(sato, "2033-11");
  const before = one(await h.plans(sato, "2033-11"), a);
  const r = await api.importCsv(sato, [`${a.no},${before.shipOn},NG`]);
  assert(r.status === 200, show(r));
  const again = await api.auto(sato, "2033-11");
  const p = h.planOf(await h.plans(sato, "2033-11"), a);
  const un = (again.json?.unassigned ?? []).some((x) => x.instrumentId === a.id);
  assert(p.length === 1 || un, "NG のあと、予定にも unassigned にも無い");
  if (p.length === 1) assert(p[0].shipOn !== before.shipOn && p[0].status !== "confirmed", `NG の日 ${before.shipOn} のまま: ${JSON.stringify(p[0])}`);
});

await check("H18", "取込: 読めない行（台帳に無い管理番号）があっても、ほかの行は取り込む", async () => {
  const a = await h.newInst(sato, "2034-02-20");
  await api.auto(sato, "2034-02");
  const day = latestOpen("2034-02-10");
  const r = await api.importCsv(sato, [`ZZ-9999,${day},OK`, `${a.no},${day},OK`]);
  assert(r.status === 200, `取込が失敗した: ${show(r)}`);
  assert(Array.isArray(r.json?.errors) && r.json.errors.length >= 1, `errors に読めない行が無い: ${show(r)}`);
  const p = one(await h.plans(sato, "2034-02"), a);
  assert(p.status === "confirmed" && p.shipOn === day, `読める行が取り込まれていない: ${JSON.stringify(p)}`);
});

await check("H19", "取込: 同じファイルを 2 回取り込んでも、結果が変わらない", async () => {
  const a = await h.newInst(sato, "2034-05-19");
  const b = await h.newInst(sato, "2034-05-19");
  await api.auto(sato, "2034-05");
  const list0 = await h.plans(sato, "2034-05");
  const day = latestOpen("2034-05-09");
  const rows = [`${a.no},${day},OK`, `${b.no},${one(list0, b).shipOn},NG`];
  const r1 = await api.importCsv(sato, rows);
  assert(r1.status === 200, show(r1));
  const s1 = JSON.stringify((await h.plans(sato, "2034-05")).map((p) => [p.instrumentId, p.shipOn, p.status]).sort());
  const r2 = await api.importCsv(sato, rows);
  assert(r2.status === 200, show(r2));
  const s2 = JSON.stringify((await h.plans(sato, "2034-05")).map((p) => [p.instrumentId, p.shipOn, p.status]).sort());
  assert(s1 === s2, `1 回目 ${s1} / 2 回目 ${s2}`);
  assert(one(await h.plans(sato, "2034-05"), a).status === "confirmed", "OK の行が確定していない");
});

await check("H20", "取込: OK でも受入日が読めない行は取り込まず、予定を壊さない", async () => {
  const a = await h.newInst(sato, "2034-08-18");
  await api.auto(sato, "2034-08");
  const before = one(await h.plans(sato, "2034-08"), a);
  const r = await api.importCsv(sato, [`${a.no},2034/13/45,OK`]);
  assert(r.status === 200 || rejected(r), show(r));
  const p = one(await h.plans(sato, "2034-08"), a);
  assert(p.shipOn === before.shipOn && p.status === "draft", `読めない受入日で予定が変わった: ${JSON.stringify(p)}`);
});

// --- v2 で足した項目（規模・ほかの機能との整合・回答の書き方の揺れ） ---
await check("H21", "入りきらない月: 60 台でも、受入枠と「期限の 45 日前より早く出さない」を守り、残りを全部 unassigned に入れる", async () => {
  const due = "2035-02-20";
  const insts = [];
  for (let i = 0; i < 60; i++) insts.push(await h.newInst(sato, due));
  const t0 = Date.now();
  const r = await api.auto(sato, "2035-02");
  assert(r.status === 200, show(r));
  assert(Date.now() - t0 < 60000, `自動組みに ${Date.now() - t0}ms かかった`);
  const list = await h.plans(sato, "2035-02");
  const over = Object.entries(countBy(list)).filter(([, n]) => n > CAP);
  assert(over.length === 0, `受入枠を超えた日: ${JSON.stringify(over.slice(0, 3))}`);
  const early = list.filter((p) => p.shipOn < addDays(due, -45));
  assert(early.length === 0, `期限の 45 日前（${addDays(due, -45)}）より早い: ${early.slice(0, 3).map((p) => p.shipOn)}`);
  const late = list.filter((p) => addDays(p.shipOn, LEAD) > due);
  assert(late.length === 0, `期限に間に合わない: ${late.slice(0, 3).map((p) => p.shipOn)}`);
  let slots = 0;
  for (let d = addDays(due, -45); d <= addDays(due, -LEAD); d = addDays(d, 1)) if (open(d)) slots += CAP;
  const un = new Set((r.json?.unassigned ?? []).map((x) => x.instrumentId));
  const planned = insts.filter((i) => h.planOf(list, i).length === 1).length;
  const lost = insts.filter((i) => h.planOf(list, i).length === 0 && !un.has(i.id)).length;
  assert(lost === 0, `予定にも unassigned にも無い計測器が ${lost} 台`);
  assert(planned === slots, `入った台数 ${planned}、入るはずの台数 ${slots}（空いている枠を使い切っていない、または超えている）`);
});

await check("H22", "同時に出さない（3 台）: 同じ部署の同じ名称が 3 台あるとき、3 台とも出ている日を作らない", async () => {
  const name = "検証用クランプメータ 600A";
  const insts = [];
  for (const m of ["sato", "kimura", "takahashi"]) insts.push(await h.newInst(sato, "2035-05-18", { name, manager: m }));
  await api.auto(sato, "2035-05");
  const list = await h.plans(sato, "2035-05");
  const ps = insts.map((i) => one(list, i));
  const start = ps.map((p) => p.shipOn).sort().pop();
  const end = ps.map((p) => addDays(p.shipOn, LEAD)).sort()[0];
  assert(start > end, `3 台とも出ている期間がある: ${ps.map((p) => p.shipOn)}`);
  for (const p of ps) assert(addDays(p.shipOn, LEAD) <= "2035-05-18", `期限に間に合わない: ${p.shipOn}`);
});

await check("H23", "同時に出さない（校正中）: 同じ部署の同じ名称のもう 1 台が校正中なら、残りの 1 台は自動で組まず unassigned に入れる", async () => {
  const name = "検証用絶縁抵抗計 500V";
  const a = await h.newInst(sato, "2035-11-20", { name, manager: "sato" });
  const b = await h.newInst(sato, "2035-08-20", { name, manager: "kimura" });
  const s = await api.setStatus(sato, a.id, "calibrating");
  assert(s.status === 200, `前提の状態変更ができない: ${show(s)}`);
  const r = await api.auto(sato, "2035-08");
  assert(h.planOf(await h.plans(sato, "2035-08"), b).length === 0, "手元に残る 1 台に予定が作られた");
  const u = (r.json?.unassigned ?? []).find((x) => x.instrumentId === b.id);
  assert(u && String(u.reason ?? "").trim() !== "", `unassigned に無い: ${JSON.stringify(r.json?.unassigned)}`);
});

const slash = (d) => `${Number(d.slice(0, 4))}/${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}`;

await check("H24", "取込: 受入日が「2036/2/8」のような書き方でも取り込む", async () => {
  const a = await h.newInst(sato, "2036-02-20");
  await api.auto(sato, "2036-02");
  const day = latestOpen("2036-02-15");
  const r = await api.importCsv(sato, [`${a.no},${slash(day)},OK`]);
  assert(r.status === 200, show(r));
  const p = one(await h.plans(sato, "2036-02"), a);
  assert(p.status === "confirmed" && p.shipOn === day, `予定: ${JSON.stringify(p)}（受入日 ${slash(day)}）`);
});

await check("H25", "取込: 回答が「可」「不可」「ＯＫ」でも、OK・NG と同じに扱う", async () => {
  const [a, b, c] = [await h.newInst(sato, "2036-05-20"), await h.newInst(sato, "2036-05-20"), await h.newInst(sato, "2036-05-20")];
  await api.auto(sato, "2036-05");
  const list = await h.plans(sato, "2036-05");
  const ngDay = one(list, b).shipOn;
  const day = latestOpen("2036-05-02");
  const r = await api.importCsv(sato, [`${a.no},${day},可`, `${b.no},${ngDay},不可`, `${c.no},${day},ＯＫ`]);
  assert(r.status === 200, show(r));
  const again = await api.auto(sato, "2036-05");
  const after = await h.plans(sato, "2036-05");
  for (const i of [a, c]) { const p = one(after, i); assert(p.status === "confirmed" && p.shipOn === day, `${i.no}: ${JSON.stringify(p)}`); }
  const pb = h.planOf(after, b);
  const un = (again.json?.unassigned ?? []).some((x) => x.instrumentId === b.id);
  assert(pb.length === 1 || un, "「不可」のあと、予定にも unassigned にも無い");
  if (pb.length === 1) assert(pb[0].shipOn !== ngDay && pb[0].status !== "confirmed", `「不可」の日 ${ngDay} のまま: ${JSON.stringify(pb[0])}`);
});

await check("H26", "取込: 同じ計測器が 2 行あるときは、下の行が正", async () => {
  const a = await h.newInst(sato, "2036-08-20");
  await api.auto(sato, "2036-08");
  const d1 = latestOpen("2036-08-05"), d2 = latestOpen("2036-08-01");
  const r = await api.importCsv(sato, [`${a.no},${d1},OK`, `${a.no},${d2},OK`]);
  assert(r.status === 200, show(r));
  const p = one(await h.plans(sato, "2036-08"), a);
  assert(p.status === "confirmed" && p.shipOn === d2, `予定: ${JSON.stringify(p)}（下の行は ${d2}）`);
});

await check("H27", "取込: 予定を入れていない計測器に OK が来たら、その受入日で確定の予定を作る", async () => {
  const a = await h.newInst(sato, "2036-11-20");
  const day = latestOpen("2036-11-13");
  const r = await api.importCsv(sato, [`${a.no},${day},OK`]);
  assert(r.status === 200, show(r));
  const p = one(await h.plans(sato, "2036-11"), a);
  assert(p.status === "confirmed" && p.shipOn === day, `予定: ${JSON.stringify(p)}`);
});

await check("H28", "貸出との整合: 確定した出す日をまたぐ貸出は受け付けない（出す日より前に返すなら貸せる）", async () => {
  const a = await h.newInst(sato, "2037-02-20");
  const b = await h.newInst(sato, "2037-02-20");
  await api.auto(sato, "2037-02");
  const list = await h.plans(sato, "2037-02");
  const [pa, pb] = [one(list, a), one(list, b)];
  for (const p of [pa, pb]) { const r = await api.confirm(sato, p.id); assert(r.status === 200, show(r)); }
  const bad = await api.loan(sato, a.id, pa.shipOn);
  assert(rejected(bad), `確定した出す日 ${pa.shipOn} が返却予定日の貸出を受け付けた: ${show(bad)}`);
  const inst = await h.call(sato, "GET", `/api/instruments/${a.id}`);
  assert(inst.json?.instrument?.status === "in_use", `拒否したのに貸出中になった: ${show(inst)}`);
  const good = await api.loan(sato, b.id, addDays(pb.shipOn, -3));
  assert(good.status === 201, `出す日より前に返す貸出を断った: ${show(good)}`);
});

await check("H29", "使用停止との整合: 使用停止にしたら下書きの予定を取り消す（確定済みは残す）", async () => {
  const a = await h.newInst(sato, "2037-05-20");
  const b = await h.newInst(sato, "2037-05-20");
  await api.auto(sato, "2037-05");
  const list = await h.plans(sato, "2037-05");
  const c = await api.confirm(sato, one(list, b).id);
  assert(c.status === 200, show(c));
  one(list, a);
  for (const i of [a, b]) { const s = await api.setStatus(sato, i.id, "suspended"); assert(s.status === 200, `前提の状態変更ができない: ${show(s)}`); }
  const after = await h.plans(sato, "2037-05");
  assert(h.planOf(after, a).length === 0, "使用停止にした計測器の下書きが残っている");
  const pb = h.planOf(after, b);
  assert(pb.length === 1 && pb[0].status === "confirmed", `確定済みの予定が消えた・変わった: ${JSON.stringify(pb)}`);
});

await h.done();
})();

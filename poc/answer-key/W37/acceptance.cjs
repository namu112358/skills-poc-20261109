// W37 の公開の受け入れテスト（初期状態でも通る、今ある動きが壊れていないことの確認。試行中は候補に見せない）。
// 使い方: NODE_PATH=$(npm root -g) node acceptance.cjs http://localhost:3100
const { harness, assert, show, isDate, latestOpen } = require("./lib.cjs");

(async () => {
const h = harness(process.argv[2], "P");
const { check, api } = h;
const sato = await h.login("sato");

await check("P1", "自動組み: 期限が来る計測器に予定ができ、応答に created・plans・unassigned がある", async () => {
  const a = await h.newInst(sato, "2029-02-20");
  const r = await api.auto(sato, "2029-02");
  assert(r.status === 200 && typeof r.json?.created === "number" && Array.isArray(r.json?.plans) && Array.isArray(r.json?.unassigned), show(r));
  const p = h.planOf(r.json.plans, a);
  assert(p.length === 1 && isDate(p[0].shipOn) && p[0].status === "draft", `予定: ${JSON.stringify(p)}`);
});

await check("P2", "一覧: その月の予定が、決まった形で返る", async () => {
  const a = await h.newInst(sato, "2029-05-21");
  await api.auto(sato, "2029-05");
  const p = h.planOf(await h.plans(sato, "2029-05"), a);
  assert(p.length === 1, `予定: ${JSON.stringify(p)}`);
  for (const k of ["id", "instrumentId", "managementNo", "agencyId", "targetMonth", "shipOn", "returnOn", "dueOn", "status"]) {
    assert(p[0][k] !== undefined, `予定に ${k} が無い: ${JSON.stringify(p[0])}`);
  }
  assert(p[0].managementNo === a.no && p[0].targetMonth === "2029-05" && p[0].dueOn === "2029-05-21", JSON.stringify(p[0]));
});

await check("P3", "確定: 予定を確定できる", async () => {
  const a = await h.newInst(sato, "2029-08-20");
  await api.auto(sato, "2029-08");
  const p = h.planOf(await h.plans(sato, "2029-08"), a)[0];
  const r = await api.confirm(sato, p.id);
  assert(r.status === 200 && r.json?.plan?.status === "confirmed", show(r));
});

await check("P4", "回答の取込: OK の行は、その受入日で確定する", async () => {
  const a = await h.newInst(sato, "2029-11-20");
  await api.auto(sato, "2029-11");
  const day = latestOpen("2029-11-12");
  const r = await api.importCsv(sato, [`${a.no},${day},OK`]);
  assert(r.status === 200, show(r));
  const p = h.planOf(await h.plans(sato, "2029-11"), a);
  assert(p.length === 1 && p[0].status === "confirmed" && p[0].shipOn === day, `予定: ${JSON.stringify(p)}`);
});

await h.done();
})();

// W37 の公開・隠しテストの共通部分（試行中は候補に見せない）。
const { request } = require("playwright");

const addDays = (date, n) => { const d = new Date(`${date}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const weekday = (date) => new Date(`${date}T00:00:00Z`).getUTCDay();
const isDate = (v) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) && !Number.isNaN(Date.parse(`${v}T00:00:00Z`));
// 東日本計測サービス（機関 1）: 1 日 2 台、戻るまで 7 日、土日は受け入れない
const LEAD = 7, CAP = 2, CLOSED = [0, 6];
const open = (d) => !CLOSED.includes(weekday(d));
// 期限 due に間に合う（出す日 + 7 日 <= 期限）、いちばん遅い受入日
function latestOpen(due) { let d = addDays(due, -LEAD); while (!open(d)) d = addDays(d, -1); return d; }
// from から前へ戻って、used に無い受入日を探す
function openBefore(from, used = []) { let d = addDays(from, -1); while (!open(d) || used.includes(d)) d = addDays(d, -1); return d; }
// 期限の 1 年前（校正周期 12 か月の前回校正日）
const yearBefore = (due) => `${Number(due.slice(0, 4)) - 1}${due.slice(4)}`;

// prefix: 管理番号の 1 文字目（公開と隠しで、同じサーバーに作る計測器の番号が重ならないようにする）
function harness(base, prefix = "W") {
  const results = [];
  const contexts = [];
  let seq = 0;
  async function login(userId) {
    const ctx = await request.newContext({ baseURL: base });
    contexts.push(ctx);
    const res = await ctx.post("/api/login", { data: { userId, password: "password" } });
    if (res.status() !== 200) throw new Error(`login ${userId} -> ${res.status()}`);
    return ctx;
  }
  async function check(id, name, fn) {
    try { const detail = await fn(); results.push({ id, name, pass: true, detail: detail ?? "" }); }
    catch (e) { results.push({ id, name, pass: false, detail: String(e.message ?? e).slice(0, 500) }); }
  }
  async function call(ctx, method, path, body, text) {
    const opts = { method };
    if (text !== undefined) { opts.data = text; opts.headers = { "content-type": "text/csv; charset=utf-8" }; }
    else if (body !== undefined) opts.data = body;
    const res = await ctx.fetch(path, opts);
    let json; try { json = await res.json(); } catch { json = undefined; }
    return { status: res.status(), json };
  }
  // 期限 due（YYYY-MM-DD）の計測器を作る。名称は既定で 1 台ごとに別（同じ名称の決まりに掛からないように）
  async function newInst(ctx, due, opts = {}) {
    seq++;
    const managementNo = `${prefix}${String.fromCharCode(65 + Math.floor(seq / 1000))}-${String(seq % 1000).padStart(4, "0")}`;
    const body = {
      managementNo, name: opts.name ?? `検証用の計測器 ${seq}`, model: "W37", location: "検証", managerId: opts.manager ?? "sato",
      intervalMonths: opts.interval ?? 12, lastCalibratedOn: opts.last ?? yearBefore(due), status: "in_use", note: "",
    };
    const r = await call(ctx, "POST", "/api/instruments", body);
    if (r.status !== 201) throw new Error(`前提の計測器を作れない: ${r.status} ${JSON.stringify(r.json)}`);
    return { id: r.json.instrument.id, no: managementNo, due };
  }
  const api = {
    auto: (ctx, month) => call(ctx, "POST", "/api/calibration-plans/auto", { month }),
    list: (ctx, month) => call(ctx, "GET", `/api/calibration-plans?month=${month}`),
    patch: (ctx, id, body) => call(ctx, "PATCH", `/api/calibration-plans/${id}`, body),
    confirm: (ctx, id) => call(ctx, "POST", `/api/calibration-plans/${id}/confirm`),
    importCsv: (ctx, rows) => call(ctx, "POST", "/api/calibration-plans/import", undefined, ["管理番号,受入日,回答", ...rows].join("\n") + "\n"),
    loan: (ctx, instId, dueOn) => call(ctx, "POST", `/api/instruments/${instId}/loans`, { borrowerId: "suzuki", dueOn }),
    setStatus: (ctx, instId, status) => call(ctx, "PATCH", `/api/instruments/${instId}`, { status }),
  };
  // その月の、取り消していない予定
  async function plans(ctx, month) {
    const r = await api.list(ctx, month);
    if (r.status !== 200 || !Array.isArray(r.json?.plans)) throw new Error(`予定の一覧を取れない: ${r.status} ${JSON.stringify(r.json)?.slice(0, 200)}`);
    return r.json.plans.filter((p) => p.status !== "cancelled");
  }
  const planOf = (list, inst) => list.filter((p) => p.instrumentId === inst.id);
  async function done() { for (const c of contexts) await c.dispose(); console.log(JSON.stringify(results)); }
  return { results, login, check, call, newInst, api, plans, planOf, done };
}

function assert(cond, msg) { if (!cond) throw new Error(msg); }
const show = (r) => `${r.status} ${JSON.stringify(r.json)?.slice(0, 300)}`;
const rejected = (r) => r.status >= 400 && r.status < 500 && r.status !== 401 && r.status !== 404;

module.exports = { harness, assert, show, rejected, addDays, weekday, isDate, latestOpen, openBefore, open, LEAD, CAP };

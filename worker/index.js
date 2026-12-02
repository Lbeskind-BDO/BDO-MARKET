// BDO Market API (Cloudflare Worker): 초대코드/기기 인증 + AI 프록시(Gemini -> Groq)
// v1.2: 시장 수집(Cron)+데이터 API+관리자 페이지+웹앱(assets)
// Secrets: GEMINI_API_KEY, GROQ_API_KEY, SIGN_KEY, ADMIN_TOKEN   D1: DB (codes, devices)
const GEMINI = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"];
const GROQ = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"];
const J = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" } });
const enc = new TextEncoder();
const ALPHA = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";

async function hmac(key, msg) {
  const k = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(msg)));
  return [...sig].map(b => b.toString(16).padStart(2, "0")).join("");
}
const norm = c => { let x = String(c || "").toUpperCase().replace(/[^A-Z0-9]/g, ""); if (x.length === 11 && x.startsWith("BDO")) x = x.slice(3); return x; };
// ---- 거래 기록 동기화 (초대코드 단위): 합계가 아니라 거래 한 건씩 저장 → 기기끼리 덮어쓰지 않음 ----
let TR_READY = false;
async function ensureTrades(env) {
  if (TR_READY) return;
  await env.DB.prepare("CREATE TABLE IF NOT EXISTS trades(code TEXT NOT NULL, id TEXT NOT NULL, item INTEGER NOT NULL, ty TEXT NOT NULL, qty INTEGER NOT NULL, price INTEGER NOT NULL, t TEXT, profit INTEGER, ts INTEGER NOT NULL, PRIMARY KEY(code, id))").run();
  await env.DB.prepare("CREATE INDEX IF NOT EXISTS idx_trades_ts ON trades(code, ts)").run();
  TR_READY = true;
}
const TR_MAX = 20000;
function cleanTrade(e) {
  if (!e || typeof e !== "object") return null;
  const id = String(e.id || ""), ty = String(e.ty || ""), item = Number(e.item), qty = Number(e.qty), price = Number(e.price);
  if (!/^[A-Za-z0-9_-]{4,40}$/.test(id) || !["b", "s", "o"].includes(ty)) return null;
  if (!Number.isInteger(item) || item <= 0 || !Number.isInteger(qty) || qty <= 0 || qty > 1e9 || !Number.isInteger(price) || price < 0 || price > 1e12) return null;
  const t = String(e.t || "").slice(0, 25), pf = Number.isInteger(Number(e.profit)) && e.profit !== null && e.profit !== "" ? Number(e.profit) : null;
  return { id, item, ty, qty, price, t, profit: pf };
}
const newCode = () => { const a = crypto.getRandomValues(new Uint8Array(8)); return [...a].map(x => ALPHA[x % ALPHA.length]).join(""); };
const pretty = c => `BDO-${c.slice(0, 4)}-${c.slice(4, 8)}`;

// 토큰 검증: 서명이 맞고, 코드가 폐기되지 않았고, 이 기기가 등록돼 있어야 한다
async function verify(env, code, device, token) {
  code = norm(code); device = String(device || "");
  if (!code || !device || !token) return false;
  if (token !== await hmac(env.SIGN_KEY, code + "." + device)) return false;
  const r = await env.DB.prepare("SELECT 1 FROM codes c JOIN devices d ON d.code=c.code WHERE c.code=? AND c.revoked=0 AND d.device=?").bind(code, device).first();
  return !!r;
}


const AI_BOT = /(GPTBot|ChatGPT|OAI-SearchBot|ClaudeBot|Claude-Web|anthropic|PerplexityBot|Perplexity|CCBot|Google-Extended|GoogleOther|Googlebot|Bingbot|Amazonbot|Applebot|Bytespider|ByteDance|Meta-External|FacebookBot|cohere|Diffbot|YouBot|DuckAssistBot|MistralAI|Omgili|ImagesiftBot|Timpibot|PetalBot|AhrefsBot|SemrushBot|MJ12bot|DotBot|python-requests|python-urllib|aiohttp|httpx|scrapy|curl\/|wget|Go-http-client|node-fetch|axios|okhttp|libwww|HeadlessChrome|PhantomJS|Playwright|Puppeteer|bot\b|crawler|spider|scraper)/i;
const ROBOTS = "User-agent: *\nDisallow: /\n";
const BUILD = "1.3.0-16";
const KST = ms => new Date(ms + 9 * 3600e3).toISOString().slice(0, 10);
const AR = "https://api.arsha.io";
const getJ = async (env, k) => { const t = await env.MK.get(k); return t ? JSON.parse(t) : null; };

// ---------------- 시장 수집 / 순위 ----------------
async function listDays(env) {
  const out = {}; let cursor;
  do { const r = await env.MK.list({ prefix: "d:", cursor }); for (const k of r.keys) out[k.name.slice(2)] = k.metadata?.ts ?? null; cursor = r.list_complete ? null : r.cursor; } while (cursor);
  const keep = Object.keys(out).sort().slice(-125), nd = {}; for (const k of keep) nd[k] = out[k]; return nd;
}
async function store(env, rows, ts) {
  // rows: [[id,name,mc,sc,stock,price,trades]]
  const day = KST(ts);
  const act = rows.filter(r => r[4] > 0 && r[5] > 0).map(r => [r[0], r[5], r[4], r[6]]);
  await env.MK.put("latest", JSON.stringify({ ts, rows }));
  await env.MK.put("d:" + day, JSON.stringify({ ts, rows: act }), { expirationTtl: 130 * 86400, metadata: { ts } });
  const nd = await listDays(env); nd[day] = ts;
  await env.MK.put("days", JSON.stringify(nd));
  await buildRank(env, rows, ts, nd);
  return { items: rows.length, active: act.length, day };
}
async function collect(env) {
  const r = await fetch(AR + "/v2/kr/market?lang=kr", { headers: { "User-Agent": "BDOMarket/1.2" } });
  if (!r.ok) throw new Error("arsha " + r.status);
  const d = await r.json();
  if (!Array.isArray(d) || d.length < 1000) throw new Error("bad market data");
  const rows = d.map(x => [x.id, x.name || "", x.mainCategory | 0, x.subCategory | 0, Math.trunc(Number(x.currentStock)) || 0, Math.trunc(Number(x.basePrice)) || 0, Math.trunc(Number(x.totalTrades)) || 0]);   // 주의: `| 0` 은 32비트로 잘려 21억 초과 시세가 음수가 됨
  return store(env, rows, Date.now());
}
async function buildRank(env, rows, ts, days) {
  const today = KST(ts), keys = Object.keys(days).sort().filter(k => k >= KST(ts - 11 * 86400e3));
  const maps = {};
  for (const k of keys) { const b = k === today ? null : await getJ(env, "d:" + k); const m = new Map(); if (b) for (const r of b.rows) m.set(r[0], r); maps[k] = m; }
  const nowMap = new Map(); for (const r of rows) if (r[4] > 0 && r[5] > 0) nowMap.set(r[0], [r[0], r[5], r[4], r[6]]);
  maps[today] = nowMap;
  const dd = n => KST(ts - n * 86400e3);
  const out = [];
  for (const r of rows) {
    const id = r[0], price = r[5], stock = r[4], trades = r[6];
    if (!(stock > 0) || price < 100000) continue;
    const at = n => { for (let k = n; k < n + 4; k++) { const x = maps[dd(k)]?.get(id); if (x && x[1]) return x[1]; } return null; };
    const p1 = at(1), p7 = at(7);
    let vol = null;
    for (let k = 1; k <= 3; k++) {
      const x = maps[dd(k)]?.get(id);
      if (x && x[3] && trades && days[dd(k)]) { const hrs = (ts - days[dd(k)]) / 3600e3; if (hrs >= 3) vol = Math.max(0, trades - x[3]) / hrs * 24; break; }
    }
    out.push({ i: id, n: r[1], c: r[2], p: price, s: stock, a: p1 ? (price - p1) / p1 * 100 : null, b: p7 ? (price - p7) / p7 * 100 : null, v: vol, w: vol != null ? vol * price : null });
  }
  const spec = { up1: ["a", 1], dn1: ["a", 0], up7: ["b", 1], dn7: ["b", 0], value: ["w", 1], volume: ["v", 1] };
  const res = {};
  for (const [k, [f, desc]] of Object.entries(spec)) {
    const liq = (f === "a" || f === "b");           // 급등·급락은 일 거래대금 1천만 미만(사실상 거래 없음)은 순위에서 제외
    const a = out.filter(x => x[f] != null && (!liq || (x.w || 0) >= 1e7)).sort((x, y) => desc ? y[f] - x[f] : x[f] - y[f]).slice(0, 300);
    res[k] = a;
  }
  await env.MK.put("rank", JSON.stringify({ ts, kinds: res }));
}

// ---------------- 초대코드 배치 ----------------
async function makeBatch(env, n, size = 100) {
  const first = await env.DB.prepare("INSERT INTO codes(code,max,note,revoked,created,batch) SELECT ?1,3,?2,0,?3,?4 WHERE NOT EXISTS(SELECT 1 FROM codes WHERE batch=?4)").bind(newCode(), "배치 " + n, Date.now(), n).run();
  if (!first.meta.changes) return false;
  const st = []; for (let i = 1; i < size; i++) st.push(env.DB.prepare("INSERT OR IGNORE INTO codes(code,max,note,revoked,created,batch) VALUES(?,3,?,0,?,?)").bind(newCode(), "배치 " + n, Date.now(), n));
  for (let i = 0; i < st.length; i += 50) await env.DB.batch(st.slice(i, i + 50));
  return true;
}
async function ensureBatch(env) {
  const m = (await env.DB.prepare("SELECT MAX(batch) m FROM codes").first())?.m || 0;
  if (m < 1) return makeBatch(env, 1);
  const r = await env.DB.prepare("SELECT COUNT(*) n FROM codes c WHERE batch=?1 AND revoked=0 AND NOT EXISTS(SELECT 1 FROM devices d WHERE d.code=c.code)").bind(m).first();
  if (r.n === 0) return makeBatch(env, m + 1);
  return false;
}

export default {
  async scheduled(ev, env, ctx) { ctx.waitUntil((async () => { try { await collect(env); } catch (e) { await env.MK.put("err", String(e) + " @" + new Date().toISOString()); } try { await ensureBatch(env); } catch {} })()); },
  async fetch(req, env) {
    const path0 = new URL(req.url).pathname, ua = req.headers.get("User-Agent") || "";
    if (path0 === "/robots.txt") return new Response(ROBOTS, { headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "public, max-age=3600" } });
    if (!ua || AI_BOT.test(ua)) return new Response("Forbidden", { status: 403, headers: { "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow, noarchive, noai, noimageai" } });   // AI 크롤러·스크레이퍼·자동화 도구 차단
    const res = await this.handle(req, env);
    const h = new Headers(res.headers); h.set("X-Robots-Tag", "noindex, nofollow, noarchive, noai, noimageai");
    return new Response(res.body, { status: res.status, statusText: res.statusText, headers: h });
  },
  async handle(req, env) {
    if (req.method === "OPTIONS") return J({});
    const url = new URL(req.url), path = url.pathname;
    if (req.method === "GET") {
      if (path === "/version.json") return new Response(JSON.stringify({ b: BUILD }), { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
      if (path === "/admin") return new Response(ADMIN_PAGE, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Robots-Tag": "noindex" } });
      if (path.startsWith("/data/")) {
        if (!await verify(env, req.headers.get("X-Code"), req.headers.get("X-Device"), req.headers.get("X-Token"))) return J({ error: "unauthorized" }, 401);
        const CC = { "Cache-Control": "no-store" };
        const raw = async k => { const t = await env.MK.get(k); return t ? new Response(t, { headers: { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": "*", ...CC } }) : J({ error: "no data yet" }, 404); };
        if (path === "/data/trades") {
          await ensureTrades(env);
          const since = Math.max(0, Number(url.searchParams.get("since")) || 0);
          const r = await env.DB.prepare("SELECT id,item,ty,qty,price,t,profit,ts FROM trades WHERE code=?1 AND ts>=?2 ORDER BY ts LIMIT 5000").bind(norm(req.headers.get("X-Code")), since).all();
          return J({ events: r.results || [], ts: Date.now() });
        }
        if (path === "/data/watch") { const r = await env.DB.prepare("SELECT ids,ts FROM watch WHERE code=?").bind(norm(req.headers.get("X-Code"))).first(); return J({ ids: r ? JSON.parse(r.ids) : [], ts: r ? r.ts : 0 }); }
        if (path === "/data/latest") return raw("latest");
        if (path === "/data/rank") return raw("rank");
        if (path === "/data/days") return raw("days");
        if (path === "/data/day") { const d = url.searchParams.get("d") || ""; return /^\d{4}-\d\d-\d\d$/.test(d) ? raw("d:" + d) : J({ error: "bad day" }, 400); }
        if (path === "/data/history") {
          const id = parseInt(url.searchParams.get("id")); if (!id) return J({ error: "bad id" }, 400);
          const r = await fetch(`${AR}/v2/kr/history?id=${id}`, { headers: { "User-Agent": "BDOMarket/1.2" } });
          return new Response(await r.text(), { status: r.ok ? 200 : 502, headers: { "Content-Type": "application/json", "Access-Control-Allow-Origin": "*", "Cache-Control": "private, max-age=1800" } });
        }
        return J({ error: "not found" }, 404);
      }
      return env.ASSETS.fetch(req);
    }
    if (req.method !== "POST") return J({ error: "POST only" }, 405);
    let b; try { b = await req.json(); } catch { return J({ error: "bad json" }, 400); }

    // ---- 관리자 ----
    if (path.startsWith("/admin/")) {
      if (!env.ADMIN_TOKEN || req.headers.get("Authorization") !== "Bearer " + env.ADMIN_TOKEN) return J({ error: "unauthorized" }, 401);
      if (path === "/admin/create") {
        const n = Math.min(Number(b.count) || 1, 100), max = Math.min(Number(b.max) || 3, 20), out = [];
        for (let i = 0; i < n; i++) { const c = newCode(); await env.DB.prepare("INSERT INTO codes(code,max,note,revoked,created,batch) VALUES(?,?,?,0,?,0)").bind(c, max, String(b.note || ""), Date.now()).run(); out.push(pretty(c)); }
        return J({ codes: out, max });
      }
      if (path === "/admin/list") {
        await ensureBatch(env);
        const rows = (await env.DB.prepare("SELECT c.code,c.max,c.note,c.revoked,c.batch,(SELECT COUNT(*) FROM devices d WHERE d.code=c.code) AS used,(SELECT group_concat(name,', ') FROM devices d WHERE d.code=c.code) AS names FROM codes c ORDER BY c.batch DESC, c.created").all()).results;
        const meta = await getJ(env, "days"); const lt = await env.MK.get("latest"); const ts = lt ? Number(lt.slice(6, 19)) : null;
        const batches = {}; let remaining = 0, claimed = 0;
        for (const r of rows) { if (r.batch > 0) { const x = batches[r.batch] ||= { batch: r.batch, total: 0, claimed: 0, remaining: 0 }; x.total++; if (r.used) { x.claimed++; claimed++; } else if (!r.revoked) { x.remaining++; remaining++; } } }
        return J({ codes: rows.map(r => ({ code: pretty(r.code), note: r.note, max: r.max, used: r.used, batch: r.batch, revoked: !!r.revoked, devices: r.names ? r.names.split(", ") : [] })),
          stats: { remaining, claimed, batches: Object.values(batches).sort((a, b) => b.batch - a.batch), market_ts: ts, market_days: meta ? Object.keys(meta).length : 0, err: await env.MK.get("err") } });
      }
      if (path === "/admin/batch") { const m = (await env.DB.prepare("SELECT MAX(batch) m FROM codes").first())?.m || 0; const ok = await makeBatch(env, m + 1, Math.min(Number(b.size) || 100, 200)); return J({ ok, batch: m + 1 }); }
      if (path === "/admin/collect") { try { return J(await collect(env)); } catch (e) { return J({ error: String(e) }, 502); } }
      if (path === "/admin/ingest") { if (!Array.isArray(b.rows) || b.rows.length < 1000) return J({ error: "rows" }, 400); return J(await store(env, b.rows, Number(b.ts) || Date.now())); }
      if (path === "/admin/backfill") {
        if (!/^\d{4}-\d\d-\d\d$/.test(b.d || "") || !Array.isArray(b.rows)) return J({ error: "bad" }, 400);
        await env.MK.put("d:" + b.d, JSON.stringify({ ts: b.ts || null, rows: b.rows }), { expirationTtl: 130 * 86400, metadata: { ts: b.ts || null } });
        return J({ ok: true });
      }
      const c = norm(b.code);
      if (!await env.DB.prepare("SELECT 1 FROM codes WHERE code=?").bind(c).first()) return J({ error: "no such code" }, 404);
      if (path === "/admin/revoke") { await env.DB.prepare("UPDATE codes SET revoked=? WHERE code=?").bind(b.undo ? 0 : 1, c).run(); return J({ ok: true, revoked: !b.undo }); }
      if (path === "/admin/reset") { await env.DB.prepare("DELETE FROM devices WHERE code=?").bind(c).run(); return J({ ok: true }); }
      if (path === "/admin/max") { const m = Math.max(1, Math.min(Math.floor(Number(b.max)) || 3, 1000)); await env.DB.prepare("UPDATE codes SET max=? WHERE code=?").bind(m, c).run(); return J({ ok: true, max: m }); }
      if (path === "/admin/note") { await env.DB.prepare("UPDATE codes SET note=? WHERE code=?").bind(String(b.note || "").slice(0, 60), c).run(); return J({ ok: true }); }
      return J({ error: "unknown admin path" }, 404);
    }

    // ---- 활성화: 같은 기기는 몇 번을 다시 받아도 자리를 더 쓰지 않는다 ----
    if (path === "/activate") {
      const c = norm(b.code), device = String(b.device || "").slice(0, 128), name = String(b.name || "").slice(0, 40);
      const d = await env.DB.prepare("SELECT max,revoked FROM codes WHERE code=?").bind(c).first();
      if (!d || d.revoked) return J({ error: "유효하지 않은 초대코드입니다." }, 403);
      if (!device) return J({ error: "기기 정보가 없습니다." }, 400);
      await env.DB.prepare("INSERT INTO devices(code,device,name,ts) SELECT ?1,?2,?3,?4 WHERE (SELECT COUNT(*) FROM devices WHERE code=?1) < (SELECT max FROM codes WHERE code=?1) ON CONFLICT(code,device) DO UPDATE SET ts=?4").bind(c, device, name, Date.now()).run();
      const reg = await env.DB.prepare("SELECT 1 FROM devices WHERE code=? AND device=?").bind(c, device).first();
      if (!reg) return J({ error: `이 초대코드는 이미 ${d.max}대의 기기에서 사용 중입니다.` }, 409);
      const used = (await env.DB.prepare("SELECT COUNT(*) AS n FROM devices WHERE code=?").bind(c).first()).n;
      try { await ensureBatch(env); } catch {}
      return J({ token: await hmac(env.SIGN_KEY, c + "." + device), used, max: d.max });
    }
    if (path === "/trades") {
      if (!await verify(env, req.headers.get("X-Code"), req.headers.get("X-Device"), req.headers.get("X-Token"))) return J({ error: "unauthorized" }, 401);
      await ensureTrades(env);
      const code = norm(req.headers.get("X-Code")), ev = (Array.isArray(b.events) ? b.events : []).slice(0, 500).map(cleanTrade).filter(Boolean);
      if (!ev.length) return J({ ok: true, n: 0 });
      const cnt = (await env.DB.prepare("SELECT COUNT(*) n FROM trades WHERE code=?").bind(code).first()).n;
      if (cnt + ev.length > TR_MAX) return J({ error: "거래 기록 저장 한도를 넘었습니다." }, 413);
      const now = Date.now();
      await env.DB.batch(ev.map(e => env.DB.prepare("INSERT OR IGNORE INTO trades(code,id,item,ty,qty,price,t,profit,ts) VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9)").bind(code, e.id, e.item, e.ty, e.qty, e.price, e.t, e.profit, now)));
      return J({ ok: true, n: ev.length, ts: now });
    }
    if (path === "/watch") {     // 관심종목 동기화: 초대코드 단위로 저장(앱·웹앱 공유)
      if (!await verify(env, req.headers.get("X-Code"), req.headers.get("X-Device"), req.headers.get("X-Token"))) return J({ error: "unauthorized" }, 401);
      const ids = (Array.isArray(b.ids) ? b.ids : []).map(Number).filter(n => Number.isInteger(n) && n > 0).slice(0, 300);
      await env.DB.prepare("INSERT INTO watch(code,ids,ts) VALUES(?1,?2,?3) ON CONFLICT(code) DO UPDATE SET ids=?2, ts=?3").bind(norm(req.headers.get("X-Code")), JSON.stringify(ids), Date.now()).run();
      return J({ ok: true, n: ids.length });
    }
    if (path === "/check") {
      return await verify(env, b.code, b.device, b.token) ? J({ ok: true }) : J({ error: "인증이 만료되었거나 해제되었습니다." }, 403);
    }

    // ---- AI (인증 필요) ----
    if (!await verify(env, req.headers.get("X-Code"), req.headers.get("X-Device"), req.headers.get("X-Token"))) return J({ error: "unauthorized" }, 401);
    const system = String(b.system || "").slice(0, 8000), user = String(b.user || "").slice(0, 30000);
    const max = Math.min(Number(b.max_tokens) || 2000, 4000), temp = Math.max(0, Math.min(Number(b.temperature) || 0.3, 1));
    if (!user) return J({ error: "empty" }, 400);
    const errs = [];
    if (env.GEMINI_API_KEY) for (const m of GEMINI) {
      try {
        const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`, {
          method: "POST", headers: { "Content-Type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY },
          body: JSON.stringify({ systemInstruction: { parts: [{ text: system }] }, contents: [{ role: "user", parts: [{ text: user }] }], generationConfig: { temperature: temp, maxOutputTokens: max } }) });
        const d = await r.json();
        const t = (d.candidates?.[0]?.content?.parts || []).filter(p => !p.thought).map(p => p.text || "").join("").trim();
        if (r.ok && t) return J({ text: t, provider: "gemini/" + m });
        errs.push(m + ":" + r.status);
      } catch (e) { errs.push(m + ":" + e); }
    }
    if (env.GROQ_API_KEY) for (const m of GROQ) {
      try {
        const body = { model: m, temperature: temp, max_tokens: max, messages: [{ role: "system", content: system }, { role: "user", content: user }] };
        if (m.includes("gpt-oss")) body.reasoning_effort = "low";
        const r = await fetch("https://api.groq.com/openai/v1/chat/completions", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + env.GROQ_API_KEY }, body: JSON.stringify(body) });
        const d = await r.json(); const t = (d.choices?.[0]?.message?.content || "").trim();
        if (r.ok && t) return J({ text: t, provider: "groq/" + m });
        errs.push(m + ":" + r.status);
      } catch (e) { errs.push(m + ":" + e); }
    }
    return J({ error: "all providers failed", detail: errs }, 502);
  },
};

const ADMIN_PAGE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>BDO 암시장 · 초대 관리</title>
<style>
*{box-sizing:border-box}body{background:#17161a;color:#d9d2c2;font-family:'Malgun Gothic',system-ui,sans-serif;max-width:980px;margin:0 auto;padding:14px}
h2{color:#bba46d;margin:6px 0 10px}input,button,select{background:#2a2730;color:#d9d2c2;border:1px solid #4a4254;border-radius:6px;padding:7px 10px;font:inherit}button{cursor:pointer}button:hover{border-color:#bba46d}
button.p{background:#5c4f3c;color:#f1dfa8;font-weight:700}.row{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0;align-items:center}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:10px 0}.card{background:#211f26;border-radius:8px;padding:10px 12px}
.card b{display:block;font-size:24px;color:#f1dfa8}.mut{color:#9d9484;font-size:12px}.bar{height:8px;background:#2a2730;border-radius:4px;overflow:hidden;margin-top:6px}.bar i{display:block;height:100%;background:#bba46d}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:6px 8px;border-bottom:1px solid #2a2730;text-align:left}th{color:#9d9484;font-weight:600;position:sticky;top:0;background:#17161a}
.rev{opacity:.45}code{font-size:13px;letter-spacing:.5px}.tag{font-size:11px;padding:2px 7px;border-radius:9px;background:#2a2730}.ok{color:#8fd19e}.use{color:#f1dfa8}.bad{color:#e08a8a}
.tw{max-height:62vh;overflow:auto}.tw::-webkit-scrollbar{width:6px;height:6px}.tw::-webkit-scrollbar-thumb{background:#4a4254;border-radius:3px}
</style>
<h2>BDO 암시장 · 초대 관리</h2>
<div class="row"><input id="k" type="password" placeholder="관리자 토큰" style="flex:1;min-width:200px"><button class="p" onclick="save()">확인</button></div>
<div id="msg" class="mut"></div>
<div id="dash" style="display:none">
<div class="cards" id="cards"></div>
<div class="row"><b>배치</b><span id="batches" class="mut"></span></div>
<div class="row"><span class="mut">100명이 모두 가입하면 다음 100개 코드가 자동으로 생성됩니다.</span><button onclick="mkBatch()">지금 새 배치 만들기</button><button onclick="collect()">시장 수집 지금 실행</button></div>
<div class="row"><select id="f"><option value="free">미사용만</option><option value="all">전체</option><option value="used">사용 중</option><option value="rev">폐기됨</option></select><select id="bsel"></select><input id="q" placeholder="코드/메모 검색" style="flex:1;min-width:140px"><button onclick="copyFree()">보이는 코드 복사</button></div>
<div class="tw"><table><thead><tr><th>코드</th><th>배치</th><th>상태</th><th>메모</th><th>기기</th><th></th></tr></thead><tbody id="tb"></tbody></table></div>
</div>
<script>
var $=function(i){return document.getElementById(i)},DATA=null;$('k').value=localStorage.getItem('adm')||'';
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
async function api(p,b){var r=await fetch(p,{method:'POST',headers:{'Authorization':'Bearer '+$('k').value,'Content-Type':'application/json'},body:JSON.stringify(b||{})});
 if(r.status==401)throw new Error('관리자 토큰이 올바르지 않습니다');var j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j}
function save(){localStorage.setItem('adm',$('k').value);load()}
async function load(){try{DATA=await api('/admin/list');$('msg').textContent='';$('dash').style.display='';render()}catch(e){$('msg').textContent=e.message}}
function ago(t){if(!t)return'없음';var m=Math.round((Date.now()-t)/60000);return m<90?m+'분 전':Math.round(m/60)+'시간 전'}
function render(){var s=DATA.stats,all=DATA.codes,pool=all.filter(function(c){return c.batch>0}),tot=pool.length;
 $('cards').innerHTML=card('잔여 코드',s.remaining,'미사용·유효 (자동 배치 기준)',tot?100-Math.round(s.remaining*100/tot):0)+card('가입된 코드',s.claimed+' / '+tot,'기기 등록된 코드',tot?Math.round(s.claimed*100/tot):0)
  +card('활성 기기',all.reduce(function(a,c){return a+c.used},0),'전체 코드 합계')+card('시장 데이터',ago(s.market_ts),'보관 '+s.market_days+'일'+(s.err?' · 오류: '+esc(s.err):''));
 $('batches').innerHTML=s.batches.map(function(b){return '#'+b.batch+' '+b.claimed+'/'+b.total+' (잔여 '+b.remaining+')'}).join(' · ')||'없음';
 var cur=$('bsel').value;$('bsel').innerHTML='<option value="">모든 배치</option><option value="0">개별 발급</option>'+s.batches.map(function(b){return '<option value="'+b.batch+'">배치 '+b.batch+'</option>'}).join('');$('bsel').value=cur;rows()}
function card(t,v,sub,pct){return '<div class="card"><span class="mut">'+t+'</span><b>'+esc(v)+'</b><span class="mut">'+sub+'</span>'+(pct!=null?'<div class="bar"><i style="width:'+pct+'%"></i></div>':'')+'</div>'}
function vis(){var f=$('f').value,b=$('bsel').value,q=$('q').value.trim().toUpperCase();
 return DATA.codes.filter(function(c){if(b!==''&&String(c.batch)!==b)return false;if(f=='free'&&(c.used||c.revoked))return false;if(f=='used'&&!c.used)return false;if(f=='rev'&&!c.revoked)return false;
  return !q||c.code.indexOf(q)>=0||(c.note||'').toUpperCase().indexOf(q)>=0})}
function rows(){$('tb').innerHTML=vis().slice(0,400).map(function(c){var st=c.revoked?'<span class="tag bad">폐기</span>':c.used?'<span class="tag use">사용 '+c.used+'/'+c.max+'</span>':'<span class="tag ok">미사용</span>';
 return '<tr class="'+(c.revoked?'rev':'')+'"><td><code>'+c.code+'</code></td><td>'+(c.batch||'-')+'</td><td>'+st+'</td><td><input value="'+esc(c.note||'')+'" onchange="note(\\''+c.code+'\\',this.value)" style="width:110px;padding:3px 6px"></td><td class="mut">'+esc(c.devices.join(', '))+'</td><td><button onclick="act(\\'/admin/revoke\\',\\''+c.code+'\\','+(c.revoked?1:0)+')">'+(c.revoked?'복구':'폐기')+'</button> <button onclick="act(\\'/admin/reset\\',\\''+c.code+'\\')">기기 초기화</button> <button onclick="setMax(\\''+c.code+'\\','+c.max+')">한도 '+c.max+'</button></td></tr>'}).join('')}
['f','bsel'].forEach(function(i){$(i).onchange=rows});$('q').oninput=rows;
async function act(p,c,undo){if(p=='/admin/reset'&&!confirm(c+' 의 등록된 기기를 모두 해제할까요?'))return;await api(p,{code:c,undo:!!undo});load()}
async function setMax(c,m){var v=prompt(c+' 기기 한도(1~1000)',m);if(v===null)return;await api('/admin/max',{code:c,max:Number(v)});load()}
async function note(c,v){await api('/admin/note',{code:c,note:v})}
async function mkBatch(){if(!confirm('새 배치(100개)를 지금 만들까요?'))return;await api('/admin/batch',{size:100});load()}
async function collect(){$('msg').textContent='수집 중...';try{var r=await api('/admin/collect');$('msg').textContent='수집 완료: '+r.items+'품목 / 활성 '+r.active}catch(e){$('msg').textContent='수집 실패: '+e.message}load()}
function copyFree(){var t=vis().map(function(c){return c.code}).join('\\n');navigator.clipboard.writeText(t).then(function(){$('msg').textContent=t.split('\\n').length+'개 복사됨'})}
if($('k').value)load();
</script>
`;

// BDO Market API (Cloudflare Worker): 초대코드/기기 인증 + AI 프록시(Gemini -> Groq)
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

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return J({});
    if (req.method !== "POST") return J({ error: "POST only" }, 405);
    const path = new URL(req.url).pathname;
    let b; try { b = await req.json(); } catch { return J({ error: "bad json" }, 400); }

    // ---- 관리자 ----
    if (path.startsWith("/admin/")) {
      if (!env.ADMIN_TOKEN || req.headers.get("Authorization") !== "Bearer " + env.ADMIN_TOKEN) return J({ error: "unauthorized" }, 401);
      if (path === "/admin/create") {
        const n = Math.min(Number(b.count) || 1, 50), max = Math.min(Number(b.max) || 2, 20), out = [];
        for (let i = 0; i < n; i++) { const c = newCode(); await env.DB.prepare("INSERT INTO codes(code,max,note,revoked,created) VALUES(?,?,?,0,?)").bind(c, max, String(b.note || ""), Date.now()).run(); out.push(pretty(c)); }
        return J({ codes: out, max });
      }
      if (path === "/admin/list") {
        const rows = (await env.DB.prepare("SELECT c.code,c.max,c.note,c.revoked,(SELECT COUNT(*) FROM devices d WHERE d.code=c.code) AS used,(SELECT group_concat(name,', ') FROM devices d WHERE d.code=c.code) AS names FROM codes c ORDER BY c.created").all()).results;
        return J({ codes: rows.map(r => ({ code: pretty(r.code), note: r.note, max: r.max, used: r.used, revoked: !!r.revoked, devices: r.names ? r.names.split(", ") : [] })) });
      }
      const c = norm(b.code);
      if (!await env.DB.prepare("SELECT 1 FROM codes WHERE code=?").bind(c).first()) return J({ error: "no such code" }, 404);
      if (path === "/admin/revoke") { await env.DB.prepare("UPDATE codes SET revoked=? WHERE code=?").bind(b.undo ? 0 : 1, c).run(); return J({ ok: true, revoked: !b.undo }); }
      if (path === "/admin/reset") { await env.DB.prepare("DELETE FROM devices WHERE code=?").bind(c).run(); return J({ ok: true }); }
      return J({ error: "unknown admin path" }, 404);
    }

    // ---- 활성화: 같은 기기는 몇 번을 다시 받아도 자리를 더 쓰지 않는다 ----
    if (path === "/activate") {
      const c = norm(b.code), device = String(b.device || "").slice(0, 128), name = String(b.name || "").slice(0, 40);
      const d = await env.DB.prepare("SELECT max,revoked FROM codes WHERE code=?").bind(c).first();
      if (!d || d.revoked) return J({ error: "유효하지 않은 초대코드입니다." }, 403);
      if (!device) return J({ error: "기기 정보가 없습니다." }, 400);
      // 한 문장으로 원자적 처리: 이미 등록된 기기면 무시(자리 소모 없음), 새 기기는 남은 자리가 있을 때만 등록
      await env.DB.prepare("INSERT INTO devices(code,device,name,ts) SELECT ?1,?2,?3,?4 WHERE (SELECT COUNT(*) FROM devices WHERE code=?1) < (SELECT max FROM codes WHERE code=?1) ON CONFLICT(code,device) DO UPDATE SET ts=?4").bind(c, device, name, Date.now()).run();
      const reg = await env.DB.prepare("SELECT 1 FROM devices WHERE code=? AND device=?").bind(c, device).first();
      if (!reg) return J({ error: `이 초대코드는 이미 ${d.max}대의 기기에서 사용 중입니다.` }, 409);
      const used = (await env.DB.prepare("SELECT COUNT(*) AS n FROM devices WHERE code=?").bind(c).first()).n;
      return J({ token: await hmac(env.SIGN_KEY, c + "." + device), used, max: d.max });
    }
    if (path === "/check") {
      return await verify(env, b.code, b.device, b.token) ? J({ ok: true }) : J({ error: "인증이 만료되었거나 해제되었습니다." }, 403);
    }

    // ---- AI (인증 필요) ----
    if (!await verify(env, req.headers.get("X-Code"), req.headers.get("X-Device"), req.headers.get("X-Token"))) return J({ error: "unauthorized" }, 401);
    const system = String(b.system || "").slice(0, 8000), user = String(b.user || "").slice(0, 30000);
    const max = Math.min(Number(b.max_tokens) || 2000, 4000);
    if (!user) return J({ error: "empty" }, 400);
    const errs = [];
    if (env.GEMINI_API_KEY) for (const m of GEMINI) {
      try {
        const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`, {
          method: "POST", headers: { "Content-Type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY },
          body: JSON.stringify({ systemInstruction: { parts: [{ text: system }] }, contents: [{ role: "user", parts: [{ text: user }] }], generationConfig: { temperature: 0.3, maxOutputTokens: max } }) });
        const d = await r.json();
        const t = (d.candidates?.[0]?.content?.parts || []).filter(p => !p.thought).map(p => p.text || "").join("").trim();
        if (r.ok && t) return J({ text: t, provider: "gemini/" + m });
        errs.push(m + ":" + r.status);
      } catch (e) { errs.push(m + ":" + e); }
    }
    if (env.GROQ_API_KEY) for (const m of GROQ) {
      try {
        const body = { model: m, temperature: 0.3, max_tokens: max, messages: [{ role: "system", content: system }, { role: "user", content: user }] };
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

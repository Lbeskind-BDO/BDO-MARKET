// BDO Market AI proxy (Cloudflare Worker). Secrets: GEMINI_API_KEY, GROQ_API_KEY, (optional) APP_TOKEN
// 배포: npx wrangler secret put GEMINI_API_KEY ; npx wrangler secret put GROQ_API_KEY ; npx wrangler deploy
const GEMINI = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"];
const GROQ = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"];
const J = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json; charset=utf-8" } });

export default {
  async fetch(req, env) {
    if (req.method !== "POST") return J({ error: "POST only" }, 405);
    if (env.APP_TOKEN && req.headers.get("X-Token") !== env.APP_TOKEN) return J({ error: "unauthorized" }, 401);
    let b; try { b = await req.json(); } catch { return J({ error: "bad json" }, 400); }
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

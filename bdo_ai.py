# -*- coding: utf-8 -*-
"""AI 호출 모듈: Gemini -> Groq 순서로 자동 폴백. 프록시(Cloudflare Worker)가 설정되면 키는 Worker에만 존재.
   프록시 미설정 시(개발용) cfg의 gemini_key / groq_key 로 직접 호출."""
import json, os, urllib.request, urllib.error
import bdo_core as core
import bdo_version as ver

GEMINI_MODELS = ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-flash-latest"]
GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]

def _post(url, payload, headers, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "User-Agent": "BDOMarket/" + ver.VERSION, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:150]}")

def _gemini(key, model, system, user, max_tokens, temp=0.3):
    d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", {
        "systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": temp, "maxOutputTokens": max_tokens}}, {"x-goog-api-key": key})
    return "".join(p.get("text", "") for p in d["candidates"][0]["content"].get("parts", []) if not p.get("thought")).strip()

def _groq(key, model, system, user, max_tokens, temp=0.3):
    body = {"model": model, "temperature": temp, "max_tokens": max_tokens, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if "gpt-oss" in model: body["reasoning_effort"] = "low"
    d = _post("https://api.groq.com/openai/v1/chat/completions", body, {"Authorization": "Bearer " + key})
    return (d["choices"][0]["message"].get("content") or "").strip()

def ask(system, user, max_tokens=3000, temp=0.3):
    """-> (text, provider). 모든 공급자가 실패하면 RuntimeError."""
    cfg = core.load_cfg()
    proxy = cfg.get("ai_proxy_url") or ver.AI_PROXY_URL
    errs = []
    if proxy:
        try:
            import bdo_license
            d = _post(proxy, {"system": system, "user": user, "max_tokens": max_tokens, "temperature": temp}, bdo_license.headers(), timeout=90)
            if d.get("text"): return d["text"].strip(), d.get("provider", "proxy")
            errs.append("proxy empty")
        except Exception as e: errs.append(f"proxy: {e}"); core.log(f"AI 프록시 실패: {str(e)[:120]}")
    gk = cfg.get("gemini_key") or os.environ.get("GEMINI_API_KEY", "")
    qk = cfg.get("groq_key") or os.environ.get("GROQ_API_KEY", "")
    for key, fn, models, name in ((gk, _gemini, GEMINI_MODELS, "gemini"), (qk, _groq, GROQ_MODELS, "groq")):
        if not key: continue
        for m in models:
            try:
                t = fn(key, m, system, user, max_tokens, temp)
                if t: return t, f"{name}/{m}"
            except Exception as e: errs.append(f"{m}: {e}"); core.log(f"AI {m} 실패: {str(e)[:120]}")
    e = RuntimeError("AI 호출 실패 - " + (errs[-1][:160] if errs else "사용 가능한 키/프록시가 없습니다"))
    e.errs = errs; raise e

def too_large(e):
    """입력이 공급자 한도(413/TPM/429/컨텍스트)를 넘어서 실패했는지"""
    t = " ".join(getattr(e, "errs", []) or [str(e)])
    return any(k in t for k in ("413", "Request too large", "TPM", "429", "too large", "exceeds", "RESOURCE_EXHAUSTED"))

def ask_tiered(build, tiers=3, temp=0.85):
    """build(tier) -> (system, user, max_tokens). 한도 초과면 한 단계 작은 입력으로 자동 재시도. -> (text, provider, tier)"""
    last = None
    for t in range(tiers):
        sys_p, usr, mx = build(t)
        try:
            txt, prov = ask(sys_p, usr, mx, temp); return txt, prov, t
        except RuntimeError as e:
            last = e; core.log(f"AI 단계{t} 실패: {str(e)[:140]}")
            if not too_large(e): break
    raise last

PERSONA = "너는 검은사막의 탐욕스럽고 장난기 많은 '흑정령'이다. 말투는 '히히!', '파트너' 를 섞되 숫자는 정확히 쓴다."

def market_commentary(summary):
    sys_p = PERSONA + """
아래 거래소 순위 데이터(실제 수집값)만 근거로 시황을 해설해라. 없는 수치는 지어내지 마라. 투자 권유가 아니라 참고 의견임을 마지막에 한 줄로 밝혀라.
형식: 최대 5줄, 각 줄은 '제목|설명'. 급등/급락 원인은 데이터로 알 수 없으면 '원인 불명, 패치/이벤트 확인 필요' 라고 써라."""
    return ask(sys_p, summary)

def item_comment(name, series_text):
    sys_p = PERSONA + "\n주어진 가격 추이만 근거로 3줄 이내로 해설해라(추세, 변동성, 주의점). 지어낸 수치 금지. '제목|설명' 형식 1~3줄."
    return ask(sys_p, f"[{name}]\n{series_text}", 1500)

def recommend(cand_text, watch_text):
    sys_p = PERSONA + """
[내 관심종목]과 [후보] 실제 수집 데이터만 근거로, 후보 중에서 관심종목에 추가해 볼 만한 품목을 최대 5개 골라라.
후보 목록에 없는 품목은 절대 추천하지 마라. 고를 때는 거래대금(유동성), 재고, 24시간/7일 변동을 근거로 삼고 없는 수치는 지어내지 마라.
형식: 한 줄에 하나, '품목명|근거 한 줄'. 품목명은 후보 목록 표기 그대로. 마지막 줄은 '※ 투자 권유가 아닌 참고 의견' 한 줄."""
    return ask(sys_p, f"[내 관심종목]\n{watch_text or '(없음)'}\n\n[후보]\n{cand_text}", 1500)

# -*- coding: utf-8 -*-
"""AI 매매 제안: 관심종목의 3개월 가격 추이·보유 현황·연구소 소식을 토큰 예산 안에 압축해 프롬프트로 만들고,
AI 응답(품목|행동|수량|가격|근거)을 코드로 다시 검증한다(예산·보유수량·가격대·거래량 한도)."""
import math, re

PERSONA = "너는 검은사막의 탐욕스럽고 장난기 많은 '흑정령'이다. 말투는 '히히!', '파트너' 를 섞되 숫자는 정확히 쓴다."
CAPS = (24, 18, 12)                     # 단계별 최대 품목 수
RES_CHARS = (900, 500, 0)               # 단계별 연구소 소식 글자 수
OUT_TOK = (1400, 1200, 1000)
SELL_MAX_RATIO = 0.2                    # 수량 상한: 일 판매량의 20%


def short(n):
    if n is None: return "-"
    n = float(n)
    if n >= 1e8: return f"{n / 1e8:.2f}억"
    if n >= 1e4: return f"{n / 1e4:.0f}만"
    return f"{n:.0f}"


def parse_money(t):
    """'5억', '3,000만', '1.5억', '500000000' -> int / 실패 None"""
    t = str(t or "").replace(",", "").replace(" ", "").strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(억|만)?", t)
    if not m: return None
    v = float(m.group(1)) * {"억": 1e8, "만": 1e4, None: 1}[m.group(2)]
    return int(v) if v > 0 else None


def trend(prices, cur=None):
    """prices: 오래된 -> 최신 일별 가격(0/None 제외). 최근 90일 요약 dict, 기록이 짧으면 None"""
    hp = [p for p in prices if p][-90:]
    if len(hp) < 10: return None
    cur = cur or hp[-1]
    lo, hi = min(hp), max(hp)
    wk = hp[::-1][::7][::-1]                                   # 최신 기준 7일 간격
    return {"lo": lo, "hi": hi, "avg": sum(hp) / len(hp), "pos": (cur - lo) / (hi - lo) * 100 if hi > lo else 50,
            "ch30": (cur / hp[-31] - 1) * 100 if len(hp) > 30 else None, "ch90": (cur / hp[0] - 1) * 100, "wk": wk, "n": len(hp)}


def _pc(v): return "-" if v is None else f"{v:+.1f}%"


def line(it, tm, tier):
    """it: {name, cur, d1, d7, tr, stock, sales, qty, avg}"""
    s = f"- {it['name']}: 현재 {short(it['cur'])} (24h {_pc(it.get('d1'))}, 7일 {_pc(it.get('d7'))})"
    t = it.get("tr")
    if t:
        s += f" | {t['n']}일 저 {short(t['lo'])}·평균 {short(t['avg'])}·고 {short(t['hi'])}, 위치 {t['pos']:.0f}%(0=저점)"
        if tier < 2: s += f" | 30일 {_pc(t['ch30'])}, 90일 {_pc(t['ch90'])}"
        if tier < 1: s += " | 주간 " + ">".join(short(x) for x in t["wk"])
    else: s += " | 3개월 기록 부족"
    if it.get("stock") is not None: s += f" | 재고 {it['stock']:,}"
    if it.get("sales"): s += f", 일판매 {int(it['sales']):,}"
    if it.get("qty"): s += f" | 보유 {it['qty']:,}개 @{short(it['avg'])}, 손익분기 {short(math.ceil(it['avg'] / tm))}"
    return s


SYSTEM = PERSONA + """
[내 관심종목]의 최근 3개월 가격 추이·보유 현황과 [연구소 소식]을 근거로, 지금 무엇을 얼마나 얼마에 사거나 팔지 제안해라.
규칙:
- 반드시 [내 관심종목]에 있는 품목만 다뤄라. 행동은 매수/매도/관망 중 하나.
- 매수: 3개월 위치가 낮고(저점 부근) 추세가 꺾이지 않았을 때 우선. 이미 고점이거나 급등 직후면 관망. 총 매수 금액은 투자 예산 이내.
- 매도: 보유 품목만, 수량은 보유 이내. 가격은 손익분기(세후) 이상이 원칙이고, 그 아래면 손절임을 근거에 밝혀라.
- 수량은 일 판매량의 20% 이내(일판매가 없으면 보수적으로). 가격은 현재가의 70~130% 안. 수량·가격은 쉼표 없는 정수.
- 연구소 소식은 해당 품목에 실제로 영향이 있을 때만 근거로 써라. 없는 수치는 지어내지 마라.
형식: 한 줄에 하나, '품목명|행동|수량|가격|근거 한 줄'. 품목명은 목록 표기 그대로. 관망은 수량·가격을 0으로. 최대 6줄.
마지막 줄은 '※ 투자 권유가 아닌 참고 의견' 한 줄."""


def build(items, research, budget, tm, tier):
    """-> (system, user, max_tokens). tier가 클수록 입력을 줄인다."""
    t = min(tier, 2)
    held = [i for i in items if i.get("qty")]; rest = [i for i in items if not i.get("qty")]
    use = (held + rest)[:CAPS[t]]
    parts = [f"[투자 예산] {budget:,} 은화 (거래소 수수료 반영률 {tm:.5f})", "[내 관심종목]\n" + "\n".join(line(i, tm, t) for i in use)]
    r = (research or "").strip()[:RES_CHARS[t]]
    if r: parts.append("[연구소 소식 요약]\n" + r)
    return SYSTEM, "\n\n".join(parts), OUT_TOK[t], use


def parse(txt, items, budget, tm):
    """AI 응답 검증 -> (plans, note). plans: [{name, act, qty, price, cur, why, loss, be, cost}]"""
    by = {i["name"]: i for i in items}
    plans, left = [], budget
    note = next((l.strip() for l in txt.split("\n") if l.strip().startswith("※")), "※ 투자 권유가 아닌 참고 의견")
    for ln in txt.split("\n"):
        if ln.count("|") < 4: continue
        nm, act, q, p, why = [x.strip() for x in ln.split("|", 4)]
        nm = re.sub(r"^[\s\-\*\d\.\)]+", "", nm).strip().strip("*[]")
        it = by.get(nm)
        if not it or act not in ("매수", "매도", "관망"): continue
        qty = int(re.sub(r"\D", "", q) or 0); price = int(re.sub(r"\D", "", p) or 0)
        cur = it["cur"]; held = it.get("qty") or 0
        if cur and price: price = int(min(max(price, cur * 0.7), cur * 1.3))
        if act == "매수":
            if qty < 1 or price < 1: act = "관망"
            else:
                if it.get("sales"): qty = min(qty, max(1, int(it["sales"] * SELL_MAX_RATIO)))
                qty = min(qty, left // price)
                if qty < 1: act = "관망"
                else: left -= qty * price
        elif act == "매도":
            if held < 1 or qty < 1 or price < 1: act = "관망"
            else: qty = min(qty, held)
        if act == "관망": qty = price = 0
        be = math.ceil(it["avg"] / tm) if held else 0
        plans.append({"name": nm, "act": act, "qty": qty, "price": price, "cur": cur, "why": why, "be": be,
                      "loss": bool(act == "매도" and be and price < be), "cost": qty * price if act == "매수" else 0,
                      "pos": (it.get("tr") or {}).get("pos"), "held": held})
    order = {"매수": 0, "매도": 1, "관망": 2}
    plans.sort(key=lambda x: order[x["act"]])
    return plans, note

# -*- coding: utf-8 -*-
"""가치변환: 거래소에서 산 원재료를 (간이 연금/가열 등으로) 더 비싼 아이템으로 바꿨을 때 남는 이익 계산.
아이템 ID는 거래소 DB(bdo_market.db items)에서 이름으로 조회해 확인한 값이다."""
import math

NAMES = {44335: "응축된 벨의 마력", 45332: "벨의 심장", 44336: "연금석 조각",
         44362: "가모스의 심장", 9771: "역류한 가모스의 심장", 9751: "헤세드 결정", 16004: "응축된 마력의 블랙스톤"}

# base = (원재료 id, 개수), mats = 추가로 사서 넣는 재료 [(id, 개수)], out = 결과 아이템 id
CONVERSIONS = [
    {"key": "bell", "name": "벨의 심장", "how": "간이 연금", "out": 45332, "base": (44335, 1), "mats": [(44336, 1500)]},
    {"key": "gamos", "name": "역류한 가모스의 심장", "how": "가열", "out": 9771, "base": (44362, 1), "mats": [(9751, 5), (16004, 3)]},
]


def all_ids():
    s = []
    for c in CONVERSIONS:
        for i in [c["out"], c["base"][0]] + [m[0] for m in c["mats"]]:
            if i not in s: s.append(i)
    return s


def compute(c, P, tm, n=1, hold=None):
    """c: CONVERSIONS 항목, P: {id: (가격, 재고)}, tm: 수수료 배수, n: 변환 횟수, hold: (보유수량, 평단) 원재료 보유분.
    -> dict (rows, 원가, 판매가, 가치상승, 순이익 ...)"""
    n = max(1, int(n))
    bid, bq = c["base"]
    need = [(bid, bq * n, "원재료")] + [(i, q * n, "추가 재료") for i, q in c["mats"]]
    rows, missing, short = [], [], []
    base_cost = mats_cost = 0
    for i, q, kind in need:
        pr, st = P.get(i, (0, None))
        if not pr: missing.append(i)
        sub = pr * q
        if kind == "원재료": base_cost += sub
        else: mats_cost += sub
        if st is not None and st < q: short.append(i)
        rows.append({"id": i, "name": NAMES.get(i, str(i)), "qty": q, "price": pr, "sub": sub, "stock": st, "kind": kind})
    op, ost = P.get(c["out"], (0, None))
    if not op: missing.append(c["out"])
    gross = op * n
    net = int(gross * tm)
    total = base_cost + mats_cost
    r = {"rows": rows, "n": n, "out_id": c["out"], "out_name": NAMES.get(c["out"], c["name"]), "out_price": op, "out_stock": ost,
         "base_cost": base_cost, "mats_cost": mats_cost, "total": total, "gross": gross, "net": net,
         "gain": gross - base_cost,                      # 가치 상승(세전): 결과 가치 - 원재료 가치
         "profit_gross": gross - total, "profit": net - total,
         "be": math.ceil(total / (tm * n)) if total else 0,   # 결과 1개당 손익분기 판매가(세후)
         "roi": (net - total) / total * 100 if total else 0, "missing": missing, "short": short, "own": None}
    if hold and hold[0] >= bq * n and hold[1]:
        own_base = hold[1] * bq * n
        r["own"] = {"avg": hold[1], "profit": net - own_base - mats_cost}
    return r

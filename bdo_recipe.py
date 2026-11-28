# -*- coding: utf-8 -*-
"""패치노트 분석용: 글에 나온 아이템의 시세 + 제작/용도 정보(검통디 아이템 XML)를 모아 AI에 넘길 텍스트를 만든다.
   아이템 번호는 거래소 품목 ID와 같다. 필요한 아이템만 받아 7일간 저장(전체 크롤링 안 함)."""
import os, re, json, time, urllib.request, urllib.error
import xml.etree.ElementTree as ET
import bdo_core as core
import bdo_market as mk

BASE = "https://korbdo.co.kr/xml/ko-kr/"
TTL = 7 * 86400
_SKIP = {"itemKey", "itemName", "itemIcon", "itemDesc", "collect", "node", "shop", "makelist"}

def _path(): return os.path.join(core.DATA_DIR, "recipe_cache.json")

def _load():
    try:
        with open(_path(), encoding="utf-8") as f: return json.load(f)
    except Exception: return {}

def _save(c):
    try:
        os.makedirs(core.DATA_DIR, exist_ok=True)
        with open(_path(), "w", encoding="utf-8") as f: json.dump(c, f, ensure_ascii=False)
    except Exception as e: core.log(f"레시피 캐시 저장 실패: {e}")

def _parse(x):
    r = ET.fromstring(x)
    desc = (r.findtext("itemDesc") or "").replace("\\n", " ").strip()
    made = []
    for el in r:
        if el.tag in _SKIP: continue
        its = [f"{(i.findtext('name') or '?')}×{(i.findtext('count') or '1')}" for i in el.findall("item")]
        if its: made.append(f"{el.tag}: " + ", ".join(its[:10]))
    used = [(i.findtext("name") or "").strip() for i in r.findall("makelist/item")]
    return {"name": r.findtext("itemName") or "", "desc": desc[:220], "made": made[:6], "used": [u for u in used if u][:12], "n_used": len(used)}

def fetch(i, cache):
    k = str(i); e = cache.get(k)
    if e and time.time() - e.get("ts", 0) < TTL: return e.get("d") or {}
    try:
        req = urllib.request.Request(f"{BASE}{i}.xml", headers={"User-Agent": "Mozilla/5.0 BDOMarket"})
        d = _parse(urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as ex:
        d = {} if ex.code == 404 else None
    except Exception as ex:
        core.log(f"레시피 {i} 실패: {str(ex)[:80]}"); d = None
    if d is not None: cache[k] = {"ts": time.time(), "d": d}
    return d or {}

def mentioned(text, maxn=60):
    """글에 나온 거래소 품목(이름 3자 이상). 더 긴 품목 이름 안에서만 나온 횟수는 빼고 세어, 많이 언급된 순으로 최대 maxn개"""
    names = mk.item_names()
    hit = {}
    for i, n in names.items():
        if len(n) >= 3 and n in text: hit.setdefault(n, i)
    cnt = {n: text.count(n) for n in hit}
    eff = {}
    for n in hit:
        inner = sum(cnt[L] for L in hit if L != n and len(L) > len(n) and n in L)
        eff[n] = cnt[n] - inner
    ch = [(n, hit[n]) for n in sorted((n for n in hit if eff[n] > 0), key=lambda n: (-eff[n], -len(n)))]
    return ch[:maxn]

def context(text, maxn=60, limit=12000):
    ch = mentioned(text, maxn)
    if not ch: return ""
    rows = {r["id"]: r for r in mk.rows_for([i for _, i in ch])}
    empty = mk.inactive_ids([i for _, i in ch])
    cache = _load(); out = []; total = 0
    for n, i in ch:
        r = rows.get(i) or {}
        p = f"현재가 {r['price']:,}, 재고 {r['stock']:,}" if r.get("price") and r.get("stock") is not None else "시세 데이터 없음"
        if i in empty: p = "현재 거래소 재고 0(매물 없음)" + (f", 마지막 기록가 {r['price']:,}" if r.get("price") else "")
        if r.get("ch1") is not None: p += f", 24h {r['ch1']:+.1f}%"
        if r.get("ch7") is not None: p += f", 7일 {r['ch7']:+.1f}%"
        d = fetch(i, cache)
        parts = [f"- {n}: {p}"]
        if d.get("made"): parts.append("제작법: " + " / ".join(d["made"][:2])[:130])
        if d.get("used"): parts.append(f"재료로 쓰임 {d['n_used']}건: " + ", ".join(d["used"][:5]))
        line = " | ".join(parts)
        if total + len(line) > limit: break
        out.append(line); total += len(line) + 1
    _save(cache)
    return "\n".join(out)

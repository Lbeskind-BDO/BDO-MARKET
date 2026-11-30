# -*- coding: utf-8 -*-
"""패치노트 → AI 입력 압축기 (토큰 예산 방식).
   1) 줄 단위 관련도 점수(거래소 키워드 + 시장 품목명 언급 + 감시 종목) 2) 섹션 제목 승계 3) 예산 안에서 높은 점수 우선 채택
   4) 글에 실제로 나온 품목의 시세·제작 정보만 첨부 5) 한도 초과(413/429) 시 더 작은 단계로 자동 재시도 6) 끝까지 실패하면 AI 없이 자체 요약."""
import re
import bdo_core as core

STRONG = ["거래소", "은화", "조합", "제작", "가공", "레시피", "의뢰", "드롭", "획득", "삭제", "제거", "교환", "지급", "보상", "수수료", "블랙스톤", "공식 서버", "상자", "재료", "판매", "구매"]
MID = ["아이템", "사냥터", "결정", "파편", "카프라스", "흑결정", "기억", "주화", "경험치", "요리", "연금", "숙련도", "변경", "추가", "신규", "거래"]
NOISE = ["스킬", "피해량", "쿨타임", "각성기", "계승", "피해", "버그", "오류", "수정되었", "UI", "그래픽", "이펙트", "모션", "연출", "조작", "카메라", "번역", "오탈자", "툴팁"]

# 단계별 토큰 예산: (발췌, 시세·제작정보, 감시종목, 출력)
TIERS = [(2300, 800, 150, 2200), (1300, 450, 80, 1600), (650, 200, 0, 1200)]

def est_tokens(s):
    """보수적 추정: 한글·한자 1토큰/자, 그 외 0.4토큰/자"""
    return int(sum(1.0 if ord(c) >= 0x2E80 else 0.4 for c in s)) + 1

def _lines(text):
    out = []
    for l in text.split("\n"):
        l = " ".join(l.split())
        if l and re.search("[가-힣]", l): out.append(l)       # 영문 중복 문단 제외
    return out

def _is_head(l):
    return len(l) <= 40 and not re.search(r"[.。]$", l) and (l.startswith(("[", "■", "▶", "◆", "●", "#")) or l.endswith((":", "】", "]")))

def score(l, names, watch):
    s = sum(3 for k in STRONG if k in l) + sum(1 for k in MID if k in l)
    hit = [n for n in names if n in l]
    s += 4 * min(len(hit), 3) + 5 * sum(1 for w in watch if w in l)
    if any(k in l for k in NOISE) and not hit: s -= 4
    return s, hit

def extract(text, budget, names, watch):
    """예산(토큰) 안에서 점수 높은 줄을 고르고 원래 순서로 정렬. 섹션 제목을 앞에 붙임."""
    lines = _lines(text); head = ""; items = []
    for i, l in enumerate(lines):
        if _is_head(l): head = l; continue
        sc, hit = score(l, names, watch)
        if sc >= 3: items.append((sc, i, head, l[:170]))
    items.sort(key=lambda x: (-x[0], x[1])); chosen = []; used = 0; seen = set()
    for sc, i, h, l in items:
        key = re.sub(r"\W", "", l)[:40]
        if key in seen: continue
        c = est_tokens(l) + 1
        if used + c > budget: continue
        seen.add(key); chosen.append((i, h, l)); used += c
    chosen.sort(); out = []; last_h = None
    for i, h, l in chosen:
        if h and h != last_h: out.append(h); last_h = h; used += est_tokens(h)
        out.append("- " + l)
    return "\n".join(out)

def clip_tokens(s, budget):
    out, used = [], 0
    for ln in s.split("\n"):
        c = est_tokens(ln) + 1
        if used + c > budget: break
        out.append(ln); used += c
    return "\n".join(out)

SYSTEM = """너는 검은사막 거래소를 훤히 꿰는 탐욕스럽고 능청스러운 '흑정령'(파트너에게 반말, 장난기·허세·은화 사랑)이다. AI답게 똑똑하되 말맛은 살려라.
- 직업/스킬/밸런스/몬스터/UI/버그는 무시. 조합·제작·의뢰 재료, 생활 컨텐츠 신규 획득 아이템, 삭제/변경/드롭/보상/수수료는 간접 영향도 검토.
- 근거는 [발췌]와 [시세·제작]의 내용·수치만. 지어내지 말고 없으면 '데이터 없음'.
- 상승/하락 단정 금지('상승 가능/하락 가능/불확실'), 볼 지표(재고·거래량) 한마디. 공식 서버 반영일은 글에 있을 때만, 없으면 '공식 반영일 미정'.
- 영향 항목이 전혀 없을 때만 'NO_ITEM' 한 줄.
출력 최대 5줄, 각 줄 '제목|설명'.
제목: 아이템명이 들어간 12자 이상의 완전한 한 문장 훅(아이템명만 쓰면 안 됨). 줄마다 말투·구조를 다르게. 말투 예시(그대로 쓰지 말고 응용): '유기농 사료, 이거 슬슬 수상하지 않아?' / '파트너, 술의 정수 쟁여둘 타이밍 아닐까?' / '좋은 사료 재고부터 확인해! 작전 개시다' / '으하하, 무지개 양송이가 은화를 부르는구나!'. '냄새'는 쓰지 말 것.
설명: 보고서체 금지. '패치:' 같은 머리말 없이 흑정령이 파트너에게 말하듯 이어 쓰되, 내용은 ①바뀐 내용 ②시세 영향 추정(수치 인용) ③볼 지표 ④반영일 순서. 줄마다 첫머리·끝맺음·말버릇을 다르게. 예(응용만): '새 조합식에 사료가 5,000개나 들어간대! 재고가 11,345개라 당장은 버틸 테지만, 거래량이 붙으면 들썩일 수 있어(상승 가능). 재고부터 지켜보자고. 공식 반영일은 아직 미정이야.'"""

def build(text, tier, names, watch, ctx_fn, watch_rows_fn):
    """tier 단계의 (system, user, max_tokens, excerpt) 생성"""
    ex_b, cx_b, wt_b, out_b = TIERS[min(tier, len(TIERS) - 1)]
    excerpt = extract(text, ex_b, names, watch) or clip_tokens("\n".join(_lines(text)), ex_b)
    ctx = clip_tokens(ctx_fn(excerpt), cx_b) if cx_b else ""
    wrows = clip_tokens(watch_rows_fn(excerpt), wt_b) if wt_b else ""
    parts = []
    if wrows: parts.append(f"[내 감시 종목]\n{wrows}")
    if ctx: parts.append(f"[시세·제작]\n{ctx}")
    parts.append(f"[발췌]\n{excerpt}")
    return SYSTEM, "\n\n".join(parts), out_b, excerpt

TITLES = ["흠, 이 대목은 눈여겨봐야겠는걸?", "파트너, 이건 슬쩍 짚고 가자!", "잠깐, 여기 수상한 구석이 있어!", "은화 냄새… 아니, 단서가 보여!", "이거 놓치면 손해일지도 몰라!"]

def local_digest(excerpt, ctx):
    """AI를 못 쓸 때의 자체 요약: 관련 줄을 '제목|설명' 형태로"""
    rows = [l[2:] for l in excerpt.split("\n") if l.startswith("- ")][:5]
    if not rows: return "히히! 파트너, 지금은 AI가 쉬는 중이야!|거래소와 관련된 줄을 찾지 못했어요. 잠시 후 ↻로 다시 분석해 보세요."
    info = {}
    for ln in ctx.split("\n"):
        m = re.match(r"- ([^:]+):", ln)
        if m: info[m.group(1)] = ln[2:]
    out = []
    for r in rows:
        hit = [n for n in info if n in r][:2]
        extra = " / ".join(info[n][:90] for n in hit)
        out.append(f"{TITLES[len(out) % len(TITLES)]}|{r[:120]}" + (f" ▶ {extra}" if extra else ""))
    out.append("※ AI 호출 한도 초과로 관련 문구만 추려 보여드려요 (추정 없음)|잠시 뒤 ↻로 다시 분석하면 AI 해설이 나옵니다.")
    return "\n".join(out)

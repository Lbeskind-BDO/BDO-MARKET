# -*- coding: utf-8 -*-
"""전체 거래소(약 1.2만 품목) 시세 스냅샷 + 순위 분석. SQLite(WAL) 사용: 앱과 백그라운드 수집기가 동시에 접근해도 안전."""
import os, sqlite3, time
from collections import defaultdict
from datetime import date, datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
import bdo_core as core

DB_PATH = os.path.join(core.DATA_DIR, "bdo_market.db")
KEEP_DAYS = 125
CATEGORIES = {1: "주무기", 5: "보조무기", 10: "각성무기", 15: "방어구", 20: "장신구", 25: "재료", 30: "강화 재료",
              35: "소비", 40: "생활도구", 45: "연금석", 50: "마력결정", 55: "외형·기타", 60: "염색약",
              65: "탈것 용품", 70: "선박", 75: "마차", 80: "가구·장식", 85: "광명석"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, name TEXT, main_cat INT, sub_cat INT, active INT DEFAULT 0,
                                 prefilled INT DEFAULT 0, trades INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS snap(day TEXT, id INT, price INT, stock INT, trades INT, PRIMARY KEY(day, id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS runs(day TEXT PRIMARY KEY, ts REAL);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS idx_items_name ON items(name);
CREATE INDEX IF NOT EXISTS idx_snap_id ON snap(id, day);
"""

def conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL"); c.execute("PRAGMA busy_timeout=30000")
    c.executescript(SCHEMA)
    return c

def _srv(path, timeout=60):
    """서버(Worker) 데이터 API. 초대코드/기기 인증 헤더 필요."""
    import bdo_license as lic, bdo_version as ver
    base = (core.load_cfg().get("api_base") or ver.API_BASE).rstrip("/")
    return core.http_json(base + path, timeout=timeout, tries=2, headers=lic.headers())

_SRV_TS = [None]
def fetch_bulk():
    """서버가 1시간마다 모아 둔 전체 시세를 받는다. 서버 장애 시에만 거래소(Arsha)를 직접 호출."""
    try:
        j = _srv("/data/latest", 90)
        _SRV_TS[0] = j.get("ts")
        return [{"id": r[0], "name": r[1], "mainCategory": r[2], "subCategory": r[3], "currentStock": r[4], "basePrice": r[5], "totalTrades": r[6]} for r in j["rows"]]
    except Exception as e:
        core.log(f"서버 데이터 실패, 직접 수집: {e}"); _SRV_TS[0] = None
        return core.http_json(f"{core.API}/v2/kr/market?lang=kr", timeout=90, tries=2)

def sync_days(limit=15):
    """서버가 보관 중인 지난 일별 스냅샷 중 이 PC에 없는 것을 내려받는다(순위 계산용)."""
    try: days = _srv("/data/days")
    except Exception as e: core.log(f"일별 목록 실패: {e}"); return 0
    today = date.today().isoformat(); c = conn(); n = 0
    try:
        have = {r[0] for r in c.execute("SELECT k FROM meta WHERE k LIKE 'sync_%'")}
        todo = [d for d in sorted(days, reverse=True) if d < today and "sync_" + d not in have][:limit]
        for d in todo:
            try: b = _srv("/data/day?d=" + d)
            except Exception: continue
            with c:
                c.executemany("INSERT OR IGNORE INTO snap VALUES(?,?,?,?,?)", [(d, r[0], r[1], r[2], r[3]) for r in b.get("rows", [])])
                if b.get("ts"): c.execute("INSERT OR IGNORE INTO runs VALUES(?,?)", (d, b["ts"] / 1000))
                c.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", ("sync_" + d, "1"))
            n += 1
    finally: c.close()
    if n: core.log(f"서버 일별 스냅샷 {n}일 동기화")
    return n

# ------------------------------------------------------------------ 수집
def snapshot(extra_ids=()):
    """전 품목 1회 호출. 재고가 있는 품목(+감시 종목)의 오늘 값을 저장."""
    rows = fetch_bulk()
    if not isinstance(rows, list) or len(rows) < 1000:
        raise RuntimeError(f"시장 응답 이상: {type(rows).__name__} len={len(rows) if hasattr(rows, '__len__') else '?'}")
    today = date.today().isoformat(); extra = set(extra_ids)
    items = [(r["id"], r.get("name", ""), r.get("mainCategory", 0), r.get("subCategory", 0),
              1 if r.get("currentStock", 0) > 0 else 0, r.get("totalTrades", 0)) for r in rows]
    snaps = [(today, r["id"], int(r.get("basePrice", 0)), int(r.get("currentStock", 0)), int(r.get("totalTrades", 0)))
             for r in rows if int(r.get("basePrice", 0)) > 0 and (r.get("currentStock", 0) > 0 or r["id"] in extra)]
    cutoff = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    c = conn()
    try:
        with c:
            c.executemany("""INSERT INTO items(id,name,main_cat,sub_cat,active,trades) VALUES(?,?,?,?,?,?)
                             ON CONFLICT(id) DO UPDATE SET name=excluded.name, main_cat=excluded.main_cat,
                             sub_cat=excluded.sub_cat, active=excluded.active, trades=excluded.trades""", items)
            c.executemany("INSERT OR REPLACE INTO snap VALUES(?,?,?,?,?)", snaps)
            c.execute("INSERT OR REPLACE INTO runs VALUES(?,?)", (today, (_SRV_TS[0] / 1000) if _SRV_TS[0] else time.time()))
            c.execute("DELETE FROM snap WHERE day<?", (cutoff,)); c.execute("DELETE FROM runs WHERE day<?", (cutoff,))
            c.execute("INSERT OR REPLACE INTO meta VALUES('last_snapshot',?)", (datetime.now().isoformat(timespec="seconds"),))
    finally: c.close()
    core.log(f"시장 스냅샷 저장 {len(snaps)}/{len(rows)}품목")
    try: sync_days()
    except Exception as e: core.log(f"일별 동기화 오류: {e}")
    return len(rows), len(snaps)

def prefill(limit=250, workers=4):
    """과거 일별 가격을 인기 품목부터 limit개씩 채운다(여러 번 실행되며 점진적으로 완성)."""
    c = conn()
    try:
        last = c.execute("SELECT v FROM meta WHERE k='prefill_reset'").fetchone()
        if not last or time.time() - float(last[0]) > 7 * 86400:     # 일시 실패(-1) 품목을 주 1회 재시도
            with c:
                c.execute("UPDATE items SET prefilled=0 WHERE prefilled=-1")
                c.execute("INSERT OR REPLACE INTO meta VALUES('prefill_reset',?)", (str(time.time()),))
        ids = [r[0] for r in c.execute("SELECT id FROM items WHERE active=1 AND prefilled=0 ORDER BY trades DESC LIMIT ?", (limit,))]
    finally: c.close()
    if not ids: return 0
    def work(i):
        time.sleep(0.1)
        try: return i, core.fetch_history(i)
        except Exception: return i, None
    with ThreadPoolExecutor(max_workers=workers) as ex: res = list(ex.map(work, ids))
    c = conn(); done = 0
    try:
        with c:
            for i, h in res:
                if h is None: c.execute("UPDATE items SET prefilled=-1 WHERE id=?", (i,)); continue
                c.executemany("INSERT OR IGNORE INTO snap VALUES(?,?,?,NULL,NULL)", [(d, i, p) for d, p in h[-KEEP_DAYS:]])
                c.execute("UPDATE items SET prefilled=1 WHERE id=?", (i,)); done += 1
    finally: c.close()
    core.log(f"과거 가격 프리필 {done}/{len(ids)}품목")
    return done

# ------------------------------------------------------------------ 조회
def item_count():
    c = conn()
    try: return c.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    finally: c.close()

def status():
    c = conn()
    try:
        n = c.execute("SELECT COUNT(*) FROM items WHERE active=1").fetchone()[0]
        pf = c.execute("SELECT COUNT(*) FROM items WHERE active=1 AND prefilled=1").fetchone()[0]
        ls = c.execute("SELECT v FROM meta WHERE k='last_snapshot'").fetchone()
        days = c.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        return {"active": n, "prefilled": pf, "last": ls[0] if ls else "", "run_days": days}
    finally: c.close()

def search(q, limit=40):
    q = q.strip()
    if not q: return []
    c = conn()
    try:
        rows = c.execute("SELECT id,name FROM items WHERE name LIKE ? ORDER BY (name=?) DESC, active DESC, trades DESC LIMIT ?",
                         (f"%{q}%", q, limit)).fetchall()
        return [(i, n) for i, n in rows]
    finally: c.close()

def item_rec(item_id):
    """감시 목록에 없는 품목도 차트로 볼 수 있게, 스냅샷에서 감시종목과 같은 모양의 기록을 만든다."""
    c = conn()
    try:
        rows = c.execute("SELECT day,price,stock,trades FROM snap WHERE id=? ORDER BY day", (item_id,)).fetchall()
    finally: c.close()
    rec = core.new_rec()
    prev = None
    for day, price, stock, trades in rows:
        rec["history_dates"].append(day); rec["history_price"].append(price); rec["history_stock"].append(stock)
        sales = None
        if prev and trades is not None and prev[1] is not None and (date.fromisoformat(day) - date.fromisoformat(prev[0])).days == 1:
            sales = max(0, trades - prev[1])
        rec["history_sales"].append(sales); prev = (day, trades)
    if rows:
        d, p, s, t = rows[-1]; rec["live"] = {"price": p, "stock": s if s is not None else 0, "last_sold": p, "ts": d}
    return rec

def _series(days=11):
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    c = conn()
    try:
        rows = c.execute("SELECT id,day,price,stock,trades FROM snap WHERE day>=?", (cutoff,)).fetchall()
        info = {r[0]: (r[1], r[2]) for r in c.execute("SELECT id,name,main_cat FROM items WHERE active=1")}
        runs = {r[0]: r[1] for r in c.execute("SELECT day,ts FROM runs WHERE day>=?", (cutoff,))}
    finally: c.close()
    ser = defaultdict(dict)
    for i, d, p, s, t in rows: ser[i][d] = (p, s, t)
    return ser, info, runs

def rankings(kind="up1", cat=None, min_price=100000, limit=200):
    """kind: up1/dn1(24h), up7/dn7(7일), value(일 환산 거래대금), volume(일 환산 거래량)"""
    ser, info, runs = _series()
    today = date.today(); out = []
    for i, days in ser.items():
        if i not in info: continue
        last = max(days); ld = date.fromisoformat(last)
        if (today - ld).days > 1: continue
        price, stock, trades = days[last]
        if not stock or price < min_price: continue
        name, mc = info[i]
        if cat and mc != cat: continue
        def price_at(n):
            for k in range(n, n + 4):
                d = (ld - timedelta(days=k)).isoformat()
                if d in days and days[d][0]: return days[d][0]
        p1, p7 = price_at(1), price_at(7)
        ch1 = (price - p1) / p1 * 100 if p1 else None
        ch7 = (price - p7) / p7 * 100 if p7 else None
        vol = None
        for k in (1, 2, 3):                                  # 직전 스냅샷 대비 경과시간으로 일 환산
            d = (ld - timedelta(days=k)).isoformat()
            if d in days and days[d][2] and trades and last in runs and d in runs:
                hrs = (runs[last] - runs[d]) / 3600
                if hrs >= 3: vol = max(0, trades - days[d][2]) / hrs * 24
                break
        out.append({"id": i, "name": name, "cat": mc, "price": price, "stock": stock, "ch1": ch1, "ch7": ch7,
                    "vol": vol, "value": vol * price if vol is not None else None})
    key = {"up1": ("ch1", True), "dn1": ("ch1", False), "up7": ("ch7", True), "dn7": ("ch7", False),
           "value": ("value", True), "volume": ("vol", True)}[kind]
    out = [r for r in out if r[key[0]] is not None]
    out.sort(key=lambda r: r[key[0]], reverse=key[1])
    return out[:limit]

def summary_text(n=8, min_price=100000):
    """AI 시장 해설용 요약 텍스트"""
    parts = []
    for kind, title in (("up1", "24시간 급등"), ("dn1", "24시간 급락"), ("value", "일 환산 거래대금 상위")):
        rows = rankings(kind, min_price=min_price, limit=n)
        if not rows: continue
        lines = []
        for r in rows:
            extra = f"24h {r['ch1']:+.1f}%" if r["ch1"] is not None else ""
            if kind == "value" and r["value"]: extra += f" 거래대금≈{r['value'] / 1e8:,.1f}억"
            lines.append(f"- {r['name']}: {r['price']:,} ({extra.strip()}) 재고 {r['stock']:,}")
        parts.append(f"[{title}]\n" + "\n".join(lines))
    return "\n\n".join(parts)

def item_names():
    """거래소 품목 id -> 이름 (재고 0인 품목 포함)"""
    c = conn()
    try: return {r[0]: r[1] for r in c.execute("SELECT id,name FROM items")}
    finally: c.close()

def inactive_ids(ids):
    """지금 거래소 재고가 0인(매물 없는) 품목 id 집합"""
    ids = list(ids)
    if not ids: return set()
    c = conn()
    try: return {r[0] for r in c.execute(f"SELECT id FROM items WHERE active=0 AND id IN ({','.join('?' * len(ids))})", ids)}
    finally: c.close()

def reco_candidates(exclude=(), min_price=100000):
    """AI 추천 후보: 거래대금 상위 + 7일 급등/급락 (이미 보는 종목 제외)"""
    seen = {}
    for kind, n in (("value", 25), ("up7", 8), ("dn7", 6)):
        for r in rankings(kind, min_price=min_price, limit=n):
            if r["name"] not in exclude: seen.setdefault(r["id"], r)
    return list(seen.values())

def reco_text(cands):
    out = []
    for r in cands:
        v = f" 거래대금≈{r['value'] / 1e8:,.1f}억" if r.get("value") else ""
        c1 = f"24h {r['ch1']:+.1f}%" if r["ch1"] is not None else "24h -"
        c7 = f"7일 {r['ch7']:+.1f}%" if r["ch7"] is not None else "7일 -"
        out.append(f"- {r['name']}: {r['price']:,} ({c1}, {c7}) 재고 {r['stock']:,}{v}")
    return "\n".join(out)

def rows_for(ids):
    """지정 품목들의 최신 가격/재고/24h/7일 변동 (순위 행과 같은 모양)"""
    ids = list(ids)
    if not ids: return []
    cutoff = (date.today() - timedelta(days=11)).isoformat()
    c = conn()
    try:
        q = ",".join("?" * len(ids))
        names = {r[0]: (r[1], r[2]) for r in c.execute(f"SELECT id,name,main_cat FROM items WHERE id IN ({q})", ids)}
        snaps = c.execute(f"SELECT id,day,price,stock FROM snap WHERE id IN ({q}) AND day>=? ORDER BY day", (*ids, cutoff)).fetchall()
    finally: c.close()
    ser = defaultdict(dict)
    for i, d, p, s in snaps: ser[i][d] = (p, s)
    out = {}
    for i in ids:
        days = ser.get(i)
        nm = names.get(i, ("", 0))
        if not days: out[i] = {"id": i, "name": nm[0], "cat": nm[1], "price": 0, "stock": None, "ch1": None, "ch7": None, "vol": None, "value": None}; continue
        last = max(days); ld = date.fromisoformat(last); price, stock = days[last]
        def at(n):
            for k in range(n, n + 4):
                d = (ld - timedelta(days=k)).isoformat()
                if d in days and days[d][0]: return days[d][0]
        p1, p7 = at(1), at(7)
        out[i] = {"id": i, "name": nm[0], "cat": nm[1], "price": price, "stock": stock,
                  "ch1": (price - p1) / p1 * 100 if p1 else None, "ch7": (price - p7) / p7 * 100 if p7 else None, "vol": None, "value": None}
    return [out[i] for i in ids]

def browse(cat=None, q="", limit=400):
    """전체 탐색: 거래소에 재고가 있는 품목을 누적 거래량 순으로(분류/이름 필터)"""
    sql = "SELECT id FROM items WHERE active=1"; args = []
    if cat: sql += " AND main_cat=?"; args.append(cat)
    if q.strip(): sql += " AND name LIKE ?"; args.append(f"%{q.strip()}%")
    sql += " ORDER BY trades DESC LIMIT ?"; args.append(limit)
    c = conn()
    try: ids = [r[0] for r in c.execute(sql, args)]
    finally: c.close()
    return rows_for(ids)

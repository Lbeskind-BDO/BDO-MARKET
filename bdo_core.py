# -*- coding: utf-8 -*-
"""BDO 흑정령의 암시장 - 공용 코어 (메인 앱 + 백그라운드 수집기가 함께 사용)"""
import os, sys, json, threading, ssl, time, base64, shutil, subprocess, urllib.request, urllib.error
from datetime import date, datetime, timedelta, timezone

FROZEN = getattr(sys, "frozen", False)
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)                      # 아이콘 등 읽기 전용 리소스
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", APP_DIR), "BDOMarket") if FROZEN else APP_DIR   # 설치형은 쓰기 가능한 사용자 폴더
BASE = DATA_DIR
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "bdo_stock_db.json")
CFG_PATH = os.path.join(DATA_DIR, "bdo_config.json")
LOG_PATH = os.path.join(DATA_DIR, "bdo_fetch.log")
LEGACY_DIR = os.path.join(os.path.expanduser("~"), "Documents", "BDO 주식")

def _migrate_legacy():
    """설치형 첫 실행: 개발용 폴더(Documents\\BDO 주식)의 포트폴리오/설정을 한 번 이월"""
    if not FROZEN or os.path.exists(DB_PATH): return
    for fn in ("bdo_stock_db.json", "bdo_config.json"):
        src = os.path.join(LEGACY_DIR, fn)
        try:
            if os.path.exists(src): shutil.copy2(src, os.path.join(DATA_DIR, fn))
        except Exception: pass
_migrate_legacy()

def asset(name):
    """번들/개발 환경 공통 리소스 경로(아이콘 등). 사용자 폴더에 같은 이름이 있으면 그것을 우선."""
    for p in (os.path.join(DATA_DIR, name), os.path.join(RES_DIR, "assets", name), os.path.join(APP_DIR, name)):
        if os.path.exists(p): return p
    return os.path.join(APP_DIR, name)
SCHEMA = 2
MAX_DAYS = 120
API = "https://api.arsha.io"

# 거래소 시세가 실제로 확인된 ID만 등록 (크론석/기운 강장제/단단한 흑결정은 거래소 미등록 품목)
FIXED_ITEMS = {"기억의 파편": 44195, "뾰족한 흑결정 조각": 4998, "카프라스의 돌": 721003}
POOL_ITEMS = {
    "마력의 파편": 4918, "카부아의 파편": 59881, "고어로 기록된 두루마리": 40228,
    "숲의 진노": 4917, "봉인된 검은 마력의 수정": 768160,
    "고대 유적의 결정 조각": 40218, "금기의 서": 40220,
    "응축된 마력의 블랙스톤": 16004,
}

# ---------------------------------------------------------------- 로그
def log(msg):
    try:
        line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n"
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 200_000:
            with open(LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
                tail = f.readlines()[-400:]
            with open(LOG_PATH, "w", encoding="utf-8") as f:
                f.writelines(tail)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass

# ---------------------------------------------------------------- 파일 락 + 원자적 저장
class FileLock:
    def __init__(self, path, timeout=25, stale=60):
        self.path, self.timeout, self.stale, self.fd = path + ".lock", timeout, stale, None
    def __enter__(self):
        t0 = time.time()
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY); return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > self.stale: os.remove(self.path); continue
                except OSError: pass
                if time.time() - t0 > self.timeout: raise TimeoutError(f"lock timeout: {self.path}")
                time.sleep(0.1)
    def __exit__(self, *a):
        try: os.close(self.fd)
        except Exception: pass
        try: os.remove(self.path)
        except Exception: pass

def _read_json(path, default):
    if not os.path.exists(path): return default
    try:
        with open(path, "r", encoding="utf-8") as f: return json.load(f)
    except Exception as e:
        log(f"JSON 읽기 실패 {os.path.basename(path)}: {e}")
        try: shutil.copy2(path, path + f".corrupt-{datetime.now():%Y%m%d%H%M%S}")
        except Exception: pass
        return default

def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=1)
    for i in range(10):
        try: os.replace(tmp, path); return
        except PermissionError: time.sleep(0.2)
    os.replace(tmp, path)

# ---------------------------------------------------------------- 설정 / DB
def load_cfg(): return _read_json(CFG_PATH, {})
def mutate_cfg(fn):
    with FileLock(CFG_PATH):
        cfg = _read_json(CFG_PATH, {}); fn(cfg); _write_json(CFG_PATH, cfg)
    return cfg

def get_watch_items():
    """이름->ID (저장 순서 유지). cfg['watch'] 가 감시 목록의 유일한 원본. 최초 1회 기존(고정+풀+추가-삭제) 목록으로 이관."""
    cfg = load_cfg()
    if isinstance(cfg.get("watch"), dict) and cfg["watch"]:
        w = dict(cfg["watch"]); _old, _new = "응축된 마력의 블랙스톤 (무기)", "응축된 마력의 블랙스톤"      # 무기/방어구 통합 → 이름 정리
        if _old in w:
            w = {(_new if k == _old else k): v for k, v in w.items()}
            mutate_cfg(lambda c: c.__setitem__("watch", dict(w)))
        return w
    items = {**FIXED_ITEMS, **POOL_ITEMS, **cfg.get("custom_items", {})}
    for n in cfg.get("removed_items", []): items.pop(n, None)
    mutate_cfg(lambda c: c.setdefault("watch", dict(items)) if not c.get("watch") else None)
    return items

def watch_add(name, item_id):
    mutate_cfg(lambda c: c.setdefault("watch", {}).__setitem__(name, int(item_id)))
    watch_push()

def watch_remove(name):
    mutate_cfg(lambda c: c.get("watch", {}).pop(name, None))
    watch_push()

# ---- 관심종목 서버 동기화 (초대코드 단위: 데스크톱 앱 <-> 웹앱)
def _srv_req(path, payload=None):
    import bdo_license as lic, bdo_version as ver
    base = (load_cfg().get("api_base") or ver.API_BASE).rstrip("/")
    req = urllib.request.Request(base + path, data=None if payload is None else json.dumps(payload).encode(), method="GET" if payload is None else "POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "BDOMarket/" + ver.VERSION, **lic.headers()})
    with urllib.request.urlopen(req, timeout=15) as r: return json.loads(r.read().decode())

def watch_push():
    def job():
        try: _srv_req("/watch", {"ids": list(get_watch_items().values())})
        except Exception as e: log(f"관심종목 업로드 실패: {e!r}")
    threading.Thread(target=job, daemon=True).start()

def _item_name(i):
    try:
        import bdo_market as mk
        c = mk.conn()
        try: r = c.execute("SELECT name FROM items WHERE id=?", (i,)).fetchone()
        finally: c.close()
        return r[0] if r and r[0] else None
    except Exception: return None

def watch_pull():
    """서버 목록을 가져와 로컬과 다르면 반영. 바뀌었으면 True. 서버에 아직 없으면 로컬을 올린다."""
    try:
        j = _srv_req("/data/watch")
        local = get_watch_items()
        if not j.get("ts"): _srv_req("/watch", {"ids": list(local.values())}); return False
        ids = j.get("ids") or []
        if not ids or ids == list(local.values()): return False
        id2name = {v: k for k, v in local.items()}
        new = {}
        for i in ids: new[id2name.get(i) or _item_name(i) or f"ID {i}"] = i
        mutate_cfg(lambda c: c.__setitem__("watch", new))
        return True
    except Exception as e:
        log(f"관심종목 동기화 실패: {e!r}"); return False

# ---------------------------------------------------------------- 거래 기록 동기화 (초대코드 단위, 기기끼리 합침)
import uuid, hashlib

def new_trade_id(): return uuid.uuid4().hex[:12]

def _legacy_id(name, e):
    return "L" + hashlib.sha1(f"{name}|{e.get('t')}|{e.get('type')}|{e.get('qty')}|{e.get('price')}".encode("utf-8")).hexdigest()[:11]

def _name_to_id(name):
    i = get_watch_items().get(name)
    if i: return int(i)
    try:
        import bdo_market as mk
        c = mk.conn()
        try: r = c.execute("SELECT id FROM items WHERE name=? ORDER BY active DESC, trades DESC LIMIT 1", (name,)).fetchone()
        finally: c.close()
        return int(r[0]) if r else None
    except Exception: return None

def _ev(e):
    ty = {"buy": "b", "sell": "s", "open": "o"}.get(e.get("type"), "b")
    return {"id": e["id"], "item": e.get("iid"), "ty": ty, "qty": int(e.get("qty", 0)), "price": int(e.get("price", 0)),
            "t": e.get("t") or "", "profit": e.get("profit")}

def replay(events):
    """거래 기록을 시간순으로 다시 계산 -> (보유수량, 평단). 모든 기기가 같은 결과가 나온다."""
    q = a = 0
    for e in sorted(events, key=lambda e: (e.get("t") or "", e["id"])):
        if e["ty"] in ("b", "o"):
            tq = q + e["qty"]; a = int(((a * q) + (e["price"] * e["qty"])) / tq) if tq else 0; q = tq
        else:
            q = max(0, q - e["qty"])
            if q == 0: a = 0
    return q, a

def _prepare_local(db):
    """로컬 거래 기록에 id/아이템번호를 붙이고, 기록에 없는 기존 보유분은 '이월' 거래로 만든다. 바뀌면 True."""
    changed = False
    for name, r in db.items():
        if name.startswith("_") or not isinstance(r, dict): continue
        logs = r.setdefault("trade_log", [])
        if not logs and not r.get("qty"): continue
        iid = _name_to_id(name)
        if not iid: continue
        for e in logs:
            if not e.get("id"): e["id"] = _legacy_id(name, e); changed = True
            if not e.get("iid"): e["iid"] = iid; changed = True
        evs = [_ev(e) for e in logs]
        ql, al = replay(evs)
        qty = int(r.get("qty", 0) or 0)
        if qty > ql and not any(e.get("type") == "open" for e in logs):
            dq = qty - ql
            price = int((int(r.get("avg_price", 0)) * qty - al * ql) / dq) if dq else 0
            if price <= 0: price = int(r.get("avg_price", 0)) or 1
            t0 = min((e.get("t") or "" for e in logs), default="") or datetime.now().isoformat(timespec="seconds")
            logs.append({"t": t0, "type": "open", "qty": dq, "price": price, "id": "O" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:11], "iid": iid})
            changed = True
    return changed

def trades_sync():
    """로컬 거래 기록 <-> 서버. 다른 기기의 거래가 반영돼 로컬이 바뀌면 True."""
    try:
        chg = {"v": False}
        def prep(db):
            if _prepare_local(db): chg["v"] = True
        mutate_db(prep)
        cfg = load_cfg(); sent = set(cfg.get("trades_up", []))
        db = load_db(); mine = {}
        for name, r in db.items():
            if name.startswith("_") or not isinstance(r, dict): continue
            for e in r.get("trade_log", []):
                if e.get("id") and e.get("iid"): mine[e["id"]] = _ev(e)
        todo = [e for i, e in mine.items() if i not in sent]
        for k in range(0, len(todo), 400):
            _srv_req("/trades", {"events": todo[k:k + 400]})
            sent.update(e["id"] for e in todo[k:k + 400])
        j = _srv_req("/data/trades?since=" + str(int(cfg.get("trades_ts", 0))))
        new = [e for e in (j.get("events") or []) if e.get("id") and e["id"] not in mine]
        sent.update(e["id"] for e in (j.get("events") or []) if e.get("id"))
        if new:
            import bdo_market as mk
            names = mk.item_names()
            iid2name = {}
            for nm, r in load_db().items():
                if not nm.startswith("_") and isinstance(r, dict):
                    for e in r.get("trade_log", []):
                        if e.get("iid"): iid2name[int(e["iid"])] = nm
            for nm, i in get_watch_items().items(): iid2name.setdefault(int(i), nm)
            def merge(db):
                touched = set()
                for e in new:
                    i = int(e["item"]); nm = iid2name.get(i) or names.get(i) or f"ID {i}"
                    r = db.setdefault(nm, new_rec()); _fix_rec(r); iid2name[i] = nm
                    r["trade_log"].append({"t": e.get("t") or "", "type": {"b": "buy", "s": "sell", "o": "open"}.get(e["ty"], "buy"), "qty": int(e["qty"]), "price": int(e["price"]),
                                           "profit": e.get("profit"), "id": e["id"], "iid": i})
                    touched.add(nm)
                for nm in touched:
                    r = db[nm]; r["trade_log"].sort(key=lambda x: (x.get("t") or "", x.get("id") or ""))
                    r["qty"], r["avg_price"] = replay([_ev(x) for x in r["trade_log"] if x.get("id") and x.get("iid")])
            mutate_db(merge); chg["v"] = True
        mutate_cfg(lambda c: (c.__setitem__("trades_up", sorted(sent)), c.__setitem__("trades_ts", max(0, int(j.get("ts", 0)) - 10000))))
        return chg["v"]
    except Exception as e:
        log(f"거래 동기화 실패: {e!r}"); return False

def trades_sync_async(cb=None):
    def job():
        ch = trades_sync()
        if cb and ch: cb()
    threading.Thread(target=job, daemon=True).start()


def new_rec():
    return {"history_dates": [], "history_price": [], "history_stock": [], "history_sales": [],
            "avg_price": 0, "qty": 0, "last_total_trades": 0, "last_trades_date": "",
            "start_of_day_trades": 0, "hist_date": "", "live": {}, "trade_log": [], "alert": None}

def _fix_rec(rec):
    for k, v in new_rec().items(): rec.setdefault(k, v)
    n = len(rec["history_dates"])
    for k in ("history_price", "history_stock", "history_sales"):
        rec[k] = (rec[k] + [None] * n)[:n]

_MIG_LOGGED = False
def _migrate(raw):
    """v1(난수 가짜 재고/판매량 포함) -> v2. 구버전은 백업 후 포트폴리오만 이월."""
    if raw.get("_meta", {}).get("schema") == SCHEMA: return raw
    if raw:
        try: shutil.copy2(DB_PATH, os.path.join(DATA_DIR, "bdo_stock_db.v1_backup.json"))
        except Exception: pass
    db = {"_meta": {"schema": SCHEMA}}
    for name, old in raw.items():
        if name.startswith("_") or not isinstance(old, dict): continue
        rec = new_rec(); rec["avg_price"] = int(old.get("avg_price", 0) or 0); rec["qty"] = int(old.get("qty", 0) or 0)
        db[name] = rec
    global _MIG_LOGGED
    if not _MIG_LOGGED: log("DB를 v2로 마이그레이션 (가짜 재고/판매 데이터 폐기, 포트폴리오 이월)"); _MIG_LOGGED = True
    return db

def load_db():
    raw = _read_json(DB_PATH, {})
    db = _migrate(raw)
    _old = "응축된 마력의 블랙스톤 (무기)"                      # 무기/방어구 통합 → 이름에서 (무기) 제거
    if _old in db:
        v = db.pop(_old); db.setdefault("응축된 마력의 블랙스톤", v)
    for k, v in db.items():
        if not k.startswith("_"): _fix_rec(v)
    return db

def mutate_db(fn):
    with FileLock(DB_PATH):
        db = load_db(); fn(db); _write_json(DB_PATH, db)
    return db

def db_mtime():
    try: return os.path.getmtime(DB_PATH)
    except OSError: return 0

# ---------------------------------------------------------------- 통신
_CTX = ssl.create_default_context()
_CTX_LAX = ssl._create_unverified_context()
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
           "Accept": "application/json, text/html, */*"}

def http_get(url, timeout=12, tries=3, headers=None):
    last = None
    for i in range(tries):
        for ctx in (_CTX, _CTX_LAX):
            try:
                req = urllib.request.Request(url, headers={**HEADERS, **(headers or {})})
                with urllib.request.urlopen(req, context=ctx, timeout=timeout) as r: return r.read()
            except ssl.SSLError as e: last = e; continue
            except urllib.error.URLError as e:
                last = e
                if isinstance(getattr(e, "reason", None), ssl.SSLError): continue
                break
            except Exception as e: last = e; break
        time.sleep(1.5 * (i + 1))
    raise last if last else RuntimeError("http_get 실패")

def http_json(url, **kw): return json.loads(http_get(url, **kw).decode("utf-8"))

def fetch_item(item_id):
    """현재 시세. 거래소 미등록(가격 0)이면 None"""
    d = http_json(f"{API}/v2/kr/item?id={item_id}&lang=kr")
    if isinstance(d, list):
        d = next((x for x in d if x.get("sid", 0) == 0), d[0] if d else {})
    price = int(d.get("basePrice", 0) or 0)
    if price <= 0: return None
    return {"price": price, "stock": int(d.get("currentStock", 0) or 0), "trades": int(d.get("totalTrades", 0) or 0),
            "last_sold": int(d.get("lastSoldPrice", 0) or 0), "name": d.get("name", "")}

def fetch_history(item_id):
    """[(YYYY-MM-DD, price)] 오름차순. 신형 {history:{ms:price}} / 구형 리스트 모두 대응"""
    try:
        import bdo_license as lic, bdo_version as ver
        base = (load_cfg().get("api_base") or ver.API_BASE).rstrip("/")
        d = http_json(f"{base}/data/history?id={item_id}", headers=lic.headers())
    except Exception:
        d = http_json(f"{API}/v2/kr/history?id={item_id}")
    if isinstance(d, list) and d and isinstance(d[0], dict) and "history" in d[0]: d = d[0]
    h = d.get("history", d) if isinstance(d, dict) else {}
    out = []
    if isinstance(h, dict):
        for ts, p in h.items():
            try:
                day = datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc).date().isoformat()
                if int(p) > 0: out.append((day, int(p)))
            except Exception: pass
    out.sort()
    return out

# ---------------------------------------------------------------- 기록 갱신
def _merge_history(rec, hist):
    cur = {d: [p, s, a] for d, p, s, a in zip(rec["history_dates"], rec["history_price"], rec["history_stock"], rec["history_sales"])}
    for d, p in hist:
        if d in cur: cur[d][0] = p            # 과거 가격은 서버 값이 정답, 재고/판매는 보존
        else: cur[d] = [p, None, None]
    days = sorted(cur)[-MAX_DAYS:]
    rec["history_dates"] = days
    rec["history_price"] = [cur[d][0] for d in days]
    rec["history_stock"] = [cur[d][1] for d in days]
    rec["history_sales"] = [cur[d][2] for d in days]

def _apply_live(rec, live, today):
    curr = live["trades"]; last_d = rec["last_trades_date"]
    yday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    if last_d == today and rec["start_of_day_trades"] > 0: base = rec["start_of_day_trades"]
    elif last_d == yday and rec["last_total_trades"] > 0: base = rec["last_total_trades"]
    else: base = curr                      # 쉰 기간의 거래량을 하루에 몰아넣지 않는다
    rec["start_of_day_trades"] = base
    sales = max(0, curr - base)
    if today in rec["history_dates"]:
        i = rec["history_dates"].index(today)
        rec["history_price"][i], rec["history_stock"][i], rec["history_sales"][i] = live["price"], live["stock"], sales
    else:
        rec["history_dates"].append(today); rec["history_price"].append(live["price"])
        rec["history_stock"].append(live["stock"]); rec["history_sales"].append(sales)
        for k in ("history_dates", "history_price", "history_stock", "history_sales"): rec[k] = rec[k][-MAX_DAYS:]
    rec["last_total_trades"], rec["last_trades_date"] = curr, today
    rec["live"] = {"price": live["price"], "stock": live["stock"], "last_sold": live["last_sold"],
                   "ts": datetime.now().isoformat(timespec="seconds")}

def notify(title, msg):
    if os.name != "nt": return
    try:
        esc = lambda s: str(s).replace("'", "''")
        ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
              "$n=New-Object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::Information;$n.Visible=$true;"
              f"$n.ShowBalloonTip(10000,'{esc(title)}','{esc(msg)}',[System.Windows.Forms.ToolTipIcon]::Info);Start-Sleep 11;$n.Dispose()")
        enc = base64.b64encode(ps.encode("utf-16le")).decode()
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
                         creationflags=0x08000000)
    except Exception as e: log(f"알림 실패: {e}")

def run_update(items=None, progress=None, workers=4):
    """전 종목 시세 갱신. 반환: (성공 수, 실패 이름 리스트)"""
    from concurrent.futures import ThreadPoolExecutor
    items = items or get_watch_items()
    today = date.today().isoformat()
    snap = load_db()
    def work(nm):
        iid = items[nm]; rec = snap.get(nm) or new_rec(); live = hist = None
        try: live = fetch_item(iid)
        except Exception as e: log(f"{nm}({iid}) 시세 실패: {e}")
        if live and (rec.get("hist_date") != today or len(rec["history_dates"]) < 60):
            try: hist = fetch_history(iid)
            except Exception as e: log(f"{nm}({iid}) 히스토리 실패: {e}")
        if progress: progress(nm)
        return nm, live, hist
    with ThreadPoolExecutor(max_workers=workers) as ex: results = list(ex.map(work, list(items)))
    ok, fail, alerts = 0, [], []
    def apply(db):
        nonlocal ok
        for nm, live, hist in results:
            if nm not in db: db[nm] = new_rec()
            rec = db[nm]; _fix_rec(rec)
            if not live: fail.append(nm); continue
            if hist: _merge_history(rec, hist); rec["hist_date"] = today
            _apply_live(rec, live, today); ok += 1
            al = rec.get("alert")
            if al and al.get("price"):
                hit = live["price"] >= al["price"] if al.get("op") == ">=" else live["price"] <= al["price"]
                if hit and al.get("fired") != today:
                    al["fired"] = today; alerts.append((nm, live["price"], al))
        m = db.setdefault("_meta", {"schema": SCHEMA})
        m["last_attempt"] = datetime.now().isoformat(timespec="seconds")
        if ok: m["last_fetch"] = m["last_attempt"]
        m["last_ok"], m["last_fail"] = ok, fail
    mutate_db(apply)
    for nm, price, al in alerts:
        notify("🔮 BDO 가격 알림", f"{nm} 현재가 {price:,} 은화 ({'≥' if al.get('op') == '>=' else '≤'} {al['price']:,})")
    try:                                   # 전 품목 스냅샷(1회 호출) + 과거 가격 프리필 - 실패해도 감시종목 갱신에는 영향 없음
        import bdo_market as mk
        mk.snapshot(set(items.values())); mk.prefill(250)
    except Exception as e: log(f"시장 스냅샷 실패: {e!r}")
    log(f"갱신 완료 성공 {ok} / 실패 {len(fail)} {fail if fail else ''}")
    return ok, fail

# ---------------------------------------------------------------- 종목 검색(추가 기능)
def search_items(keyword, limit=40):
    import bdo_market as mk
    rows = mk.search(keyword, limit)
    if not rows and mk.item_count() == 0:          # 첫 실행: 스냅샷이 아직 없으면 즉시 한 번 받는다
        mk.snapshot(); rows = mk.search(keyword, limit)
    return rows

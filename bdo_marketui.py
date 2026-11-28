# -*- coding: utf-8 -*-
"""시장 창 (v1.3): 프레임리스·라운드 창, 상단 상시 검색, 분류 칩(클릭 즉시 반영), ★ 한 번 클릭으로 관심 추가/해제."""
import threading, platform, ctypes, tkinter as tk
import tkinter.font as tkfont
import bdo_market as mk
import bdo_core as core

BG = "#0f0e0d"; SURF = "#171513"; SURF2 = "#211e1b"; LINE = "#2b2621"; TEXT = "#e9dfcf"; MUT = "#8d8574"
ACC = "#8c52ff"; GOLD = "#e8d0a9"; UP = "#ff5a5a"; DN = "#4d94ff"; UPBG = "#3a1d1f"; DNBG = "#1b2943"
F = "Malgun Gothic"
TABS = [("mine", "★ 내 관심"), ("browse", "전체 · 검색"), ("up", "급등"), ("dn", "급락"), ("value", "거래대금"), ("volume", "거래량")]
MINP = [("전체", 0), ("1만+", 10000), ("10만+", 100000), ("100만+", 1000000)]

def fmt_big(v):
    if v is None: return "-"
    return f"{v/1e8:,.1f}억" if v >= 1e8 else f"{v/1e4:,.0f}만" if v >= 1e4 else f"{v:,.0f}"
def fmt_pct(v): return "-" if v is None else f"{v:+.1f}%"

def _round(win):
    if platform.system() != "Windows": return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, win.winfo_width() + 1, win.winfo_height() + 1, 18, 18)
        ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
    except Exception: pass

def rr(c, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)

class DarkScroll(tk.Canvas):
    """얇은 다크 스크롤바 (내 스크롤 UI)"""
    def __init__(self, parent, command):
        super().__init__(parent, width=8, bg=BG, highlightthickness=0, bd=0)
        self.cmd = command; self.lo = 0.0; self.hi = 1.0; self._d = 0
        self.bind("<Configure>", lambda e: self._draw()); self.bind("<ButtonPress-1>", self._press); self.bind("<B1-Motion>", self._move)
    def set(self, lo, hi): self.lo, self.hi = float(lo), float(hi); self._draw()
    def _draw(self):
        self.delete("all"); h = self.winfo_height()
        if self.hi - self.lo >= 0.999 or h < 10: return
        y0 = self.lo * h; y1 = max(self.hi * h, y0 + 28)
        rr(self, 1, y0, 7, y1, 3, fill="#4a4238", outline="")
    def _press(self, e):
        h = max(self.winfo_height(), 1)
        if self.lo * h <= e.y <= self.hi * h: self._d = e.y - self.lo * h
        else: self._d = (self.hi - self.lo) * h / 2; self._move(e)
    def _move(self, e):
        h = max(self.winfo_height(), 1); self.cmd("moveto", (e.y - self._d) / h)

def shell(parent, w, h, title, resizable=False, minsize=(760, 520)):
    """프레임리스 라운드 창. -> (win, body, titlebar)"""
    from bdo_dpi import S
    w, h = S(w), S(h); minsize = (S(minsize[0]), S(minsize[1]))
    win = tk.Toplevel(parent); win.overrideredirect(True); win.configure(bg=LINE)
    try: x = parent.winfo_x() + (parent.winfo_width() - w) // 2; y = parent.winfo_y() + (parent.winfo_height() - h) // 2
    except Exception: x = y = 80
    win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
    body = tk.Frame(win, bg=BG); body.pack(fill="both", expand=True, padx=1, pady=1)
    bar = tk.Frame(body, bg=BG); bar.pack(fill="x")
    ttl = tk.Label(bar, text=title, font=(F, 13, "bold"), bg=BG, fg=GOLD); ttl.pack(side="left", padx=(18, 8), pady=10)
    cl = tk.Label(bar, text="✕", font=(F, 13), bg=BG, fg=MUT, cursor="hand2", padx=16); cl.pack(side="right")
    cl.bind("<Button-1>", lambda e: win.destroy())
    cl.bind("<Enter>", lambda e: cl.config(fg="#ff6b6b")); cl.bind("<Leave>", lambda e: cl.config(fg=MUT))
    drag = {}
    def sd(e): drag["x"] = e.x_root - win.winfo_x(); drag["y"] = e.y_root - win.winfo_y()
    def dd(e): win.geometry(f"+{e.x_root - drag['x']}+{e.y_root - drag['y']}")
    for wd in (bar, ttl): wd.bind("<ButtonPress-1>", sd); wd.bind("<B1-Motion>", dd)
    job = {}
    if resizable:
        grip = tk.Label(win, text="◢", font=(F, 10), bg=BG, fg=MUT, cursor="size_nw_se"); grip.place(relx=1.0, rely=1.0, x=-3, y=-3, anchor="se")
        st = {}
        def gs(e): st.update(x=e.x_root, y=e.y_root, w=win.winfo_width(), h=win.winfo_height())
        def gd(e):
            win.geometry(f"{max(minsize[0], st['w'] + e.x_root - st['x'])}x{max(minsize[1], st['h'] + e.y_root - st['y'])}")
            if job.get("j"): win.after_cancel(job["j"])
            job["j"] = win.after(80, lambda: _round(win))
        grip.bind("<ButtonPress-1>", gs); grip.bind("<B1-Motion>", gd)
    win.bind("<Escape>", lambda e: win.destroy())
    win.after(30, lambda: _round(win)); win.focus_force()
    return win, body, bar

def _wrap(frame, widgets, gap=6):
    """칩을 가로로 채우고 넘치면 줄바꿈"""
    def lay(_=None):
        W = frame.winfo_width()
        if W < 60: return
        x = y = rh = 0
        for w in widgets:
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x + ww > W and x > 0: x = 0; y += rh + gap; rh = 0
            w.place(x=x, y=y); x += ww + gap; rh = max(rh, wh)
        if int(frame.cget("height")) != y + rh: frame.configure(height=y + rh)
    frame.bind("<Configure>", lay)
    return lay

def open_market_window(app, on_add, on_remove=None, tab="browse"):
    """app: 메인 앱(root), on_add(item_id, name)/on_remove(name) -> (성공, 메시지)"""
    win, body, bar = shell(app.root, 960, 720, "시장", resizable=True)
    S = {"kind": "browse", "cat": None, "period": 1, "minp": 100000, "rows": [], "msg": "", "gen": 0, "hover": -1, "wids": set()}

    # ---- 검색창 (제목줄에 상시 노출)
    sv = tk.StringVar()
    sbox = tk.Frame(bar, bg=SURF2, highlightbackground=LINE, highlightthickness=1); sbox.pack(side="left", fill="x", expand=True, padx=(4, 6), pady=8)
    tk.Label(sbox, text="⌕", font=(F, 13), bg=SURF2, fg=MUT).pack(side="left", padx=(10, 2))
    ent = tk.Entry(sbox, textvariable=sv, bg=SURF2, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0, font=(F, 12)); ent.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
    ph = tk.Label(sbox, text="아이템 이름으로 검색 (예: 기억의 파편)", font=(F, 11), bg=SURF2, fg=MUT, cursor="xterm"); ph.bind("<Button-1>", lambda e: ent.focus_set())
    def ph_upd(*_):
        if sv.get(): ph.place_forget()
        else: ph.place(in_=ent, x=2, rely=0.5, anchor="w")
    ph_upd()

    # ---- 탭
    trow = tk.Frame(body, bg=BG); trow.pack(fill="x", padx=14, pady=(2, 6))
    tabw = {}
    def mkpill(parent, text, cmd, sel=False, pad=(14, 6)):
        l = tk.Label(parent, text=text, font=(F, 10, "bold"), padx=pad[0], pady=pad[1], cursor="hand2", bg=ACC if sel else SURF2, fg="white" if sel else MUT)
        l.bind("<Button-1>", lambda e: cmd())
        return l
    def paint(widgets, key_sel):
        for k, w in widgets.items():
            on = (k == key_sel)
            w.config(bg=ACC if on else SURF2, fg="white" if on else MUT)
            w.bind("<Enter>", lambda e, w=w, on=on: None if on else w.config(fg=TEXT)); w.bind("<Leave>", lambda e, w=w, on=on: None if on else w.config(fg=MUT))
    for k, t in TABS:
        w = mkpill(trow, t, lambda k=k: pick(k)); w.pack(side="left", padx=(0, 6)); tabw[k] = w
    ai = tk.Label(trow, text="✦ AI 시황 해설", font=(F, 10, "bold"), padx=14, pady=6, cursor="hand2", bg=BG, fg=ACC, highlightbackground=ACC, highlightthickness=1)
    ai.pack(side="right"); ai.bind("<Button-1>", lambda e: ai_comment())

    # ---- 분류 칩 (클릭하면 즉시 반영)
    crow = tk.Frame(body, bg=BG, height=30); crow.pack(fill="x", padx=14)
    catw = {}; chips = []
    for key, name in [(None, "전체")] + list(mk.CATEGORIES.items()):
        w = tk.Label(crow, text=name, font=(F, 9, "bold"), padx=10, pady=3, cursor="hand2", bg=SURF2, fg=MUT)
        w.bind("<Button-1>", lambda e, k=key: setcat(k)); catw[key] = w; chips.append(w)
    _wrap(crow, chips, 5)()
    # ---- 보조 필터 (순위 탭에서만)
    frow = tk.Frame(body, bg=BG);
    perw = {}; minw = {}
    tk.Label(frow, text="기간", font=(F, 9), bg=BG, fg=MUT).pack(side="left", padx=(0, 6))
    for k, t in ((1, "24시간"), (7, "7일")):
        w = mkpill(frow, t, lambda k=k: setper(k), pad=(10, 3)); w.config(font=(F, 9, "bold")); w.pack(side="left", padx=(0, 4)); perw[k] = w
    tk.Label(frow, text="최소 가격", font=(F, 9), bg=BG, fg=MUT).pack(side="left", padx=(18, 6))
    for t, v in MINP:
        w = mkpill(frow, t, lambda v=v: setmin(v), pad=(10, 3)); w.config(font=(F, 9, "bold")); w.pack(side="left", padx=(0, 4)); minw[v] = w

    # ---- 목록 (캔버스 한 장에 직접 그림)
    lw = tk.Frame(body, bg=BG); lw.pack(fill="both", expand=True, padx=14, pady=(8, 0))
    hdr = tk.Canvas(lw, height=26, bg=BG, highlightthickness=0); hdr.pack(fill="x", padx=(0, 9))
    mid = tk.Frame(lw, bg=BG); mid.pack(fill="both", expand=True)
    cv = tk.Canvas(mid, bg=BG, highlightthickness=0, bd=0)
    sb = DarkScroll(mid, cv.yview)
    cv.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y", padx=(0, 1)); cv.pack(side="left", fill="both", expand=True)
    status = tk.Label(body, text="", font=(F, 9), bg=BG, fg=MUT, anchor="w"); status.pack(fill="x", padx=18, pady=(4, 10))
    fn = tkfont.Font(family=F, size=11); fb = tkfont.Font(family=F, size=11, weight="bold")
    RH = 46

    def columns(W):
        order = [("value", 104, 800), ("stock", 92, 660), ("d7", 82, 560), ("d1", 82, 0), ("price", 124, 0)]
        x = W - 12; out = {}
        for k, w, minw_ in order:
            if W >= minw_: out[k] = x; x -= w
        return out, x
    def trunc(text, maxw):
        if fn.measure(text) <= maxw: return text
        while text and fn.measure(text + "…") > maxw: text = text[:-1]
        return text + "…"
    LBL = {"price": "현재가", "d1": "24시간", "d7": "7일", "stock": "재고", "value": "일 거래대금"}
    def draw_header(_=None):
        hdr.delete("all"); W = hdr.winfo_width() - 0
        cols, left = columns(W)
        hdr.create_text(64, 13, text="아이템", anchor="w", fill=MUT, font=(F, 9, "bold"))
        for k, x in cols.items(): hdr.create_text(x - 8, 13, text=LBL[k], anchor="e", fill=MUT, font=(F, 9, "bold"))
    def draw(keep=False):
        y0 = cv.yview()[0]
        cv.delete("all"); rows = S["rows"]; W = max(cv.winfo_width(), 300)
        if not rows:
            cv.create_text(W // 2, 110, text=S["msg"] or "표시할 항목이 없습니다.", fill=MUT, font=(F, 12), width=W - 80, justify="center")
            cv.configure(scrollregion=(0, 0, W, 240)); return
        cols, left = columns(W); wids = S["wids"]
        for i, r in enumerate(rows):
            y = i * RH
            rr(cv, 6, y + 3, W - 6, y + RH - 3, 10, fill=SURF, outline="", tags=(f"bg{i}",))
            on = r["id"] in wids
            cv.create_text(34, y + RH // 2, text="★" if on else "☆", fill=GOLD if on else "#5d564a", font=(F, 16), tags=("star",))
            cv.create_text(64, y + RH // 2, text=trunc(r["name"], max(80, left - 64 - 16)), anchor="w", fill=TEXT, font=fn)
            if r.get("price"): cv.create_text(cols["price"] - 8, y + RH // 2, text=f"{r['price']:,}", anchor="e", fill=GOLD, font=fb)
            else: cv.create_text(cols["price"] - 8, y + RH // 2, text="-", anchor="e", fill=MUT, font=fn)
            for k, key in (("d1", "ch1"), ("d7", "ch7")):
                if k not in cols: continue
                v = r.get(key); x = cols[k] - 8
                if v is None: cv.create_text(x, y + RH // 2, text="-", anchor="e", fill=MUT, font=fn); continue
                up = v > 0; dn = v < 0
                rr(cv, x - 66, y + 10, x, y + RH - 10, 8, fill=UPBG if up else DNBG if dn else SURF2, outline="")
                cv.create_text(x - 33, y + RH // 2, text=f"{v:+.1f}%", fill=UP if up else DN if dn else MUT, font=(F, 10, "bold"))
            if "stock" in cols: cv.create_text(cols["stock"] - 8, y + RH // 2, text=f"{r['stock']:,}" if r.get("stock") is not None else "-", anchor="e", fill=MUT, font=fn)
            if "value" in cols: cv.create_text(cols["value"] - 8, y + RH // 2, text=fmt_big(r.get("value")), anchor="e", fill=MUT, font=fn)
        cv.configure(scrollregion=(0, 0, W, len(rows) * RH + 8))
        if keep: cv.yview_moveto(y0)
        S["hover"] = -1

    # ---- 상호작용
    def row_at(e):
        i = int(cv.canvasy(e.y) // RH); return i if 0 <= i < len(S["rows"]) else -1
    def on_move(e):
        i = row_at(e)
        if i != S["hover"]:
            if S["hover"] >= 0: cv.itemconfigure(f"bg{S['hover']}", fill=SURF)
            if i >= 0: cv.itemconfigure(f"bg{i}", fill=SURF2)
            S["hover"] = i
        cv.config(cursor="hand2" if i >= 0 and e.x < 60 else "")
    def on_click(e):
        i = row_at(e)
        if i >= 0 and e.x < 60: toggle(i)
    def on_dbl(e):
        i = row_at(e)
        if i >= 0 and e.x >= 60: toggle(i)
    cv.bind("<Motion>", on_move); cv.bind("<Button-1>", on_click); cv.bind("<Double-Button-1>", on_dbl)
    win.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))
    cv.bind("<Configure>", lambda e: (draw(True), draw_header())); hdr.bind("<Configure>", draw_header)

    def say(t):
        if win.winfo_exists(): status.config(text=t)
    def toggle(i):
        r = S["rows"][i]; adding = r["id"] not in S["wids"]
        if not adding and on_remove is None: say("이 창에서는 해제할 수 없습니다."); return
        say("처리 중...")
        def bg():
            try: ok, msg = on_add(r["id"], r["name"]) if adding else on_remove(r["name"])
            except Exception as e: ok, msg = False, f"실패: {str(e)[:80]}"
            def fin():
                if not win.winfo_exists(): return
                S["wids"] = set(core.get_watch_items().values())
                if ok and not adding and S["kind"] == "mine": reload()
                else: draw(True)
                say(("✓ " if ok else "⚠ ") + msg)
            win.after(0, fin)
        threading.Thread(target=bg, daemon=True).start()

    def sync_ui():
        paint(tabw, S["kind"]); paint(catw, S["cat"]); paint(perw, S["period"]); paint(minw, S["minp"])
        rank = S["kind"] in ("up", "dn", "value", "volume")
        if rank and not frow.winfo_ismapped(): frow.pack(fill="x", padx=14, pady=(8, 0), before=lw)
        else: frow.pack_forget()
    def pick(k, keep_text=False):
        S["kind"] = k
        if k != "browse" and sv.get() and not keep_text: sv.set("")
        sync_ui(); reload()
    def setcat(k): S["cat"] = k; sync_ui(); reload()
    def setper(p): S["period"] = p; sync_ui(); reload()
    def setmin(v): S["minp"] = v; sync_ui(); reload()

    def reload():
        S["gen"] += 1; gen = S["gen"]; kind = S["kind"]; cat = S["cat"]; text = sv.get().strip(); per = S["period"]; minp = S["minp"]
        say("불러오는 중...")
        def bg():
            try:
                wids = set(core.get_watch_items().values())
                if kind == "mine":
                    rows = mk.rows_for(list(core.get_watch_items().values()))
                    if cat: rows = [r for r in rows if r.get("cat") == cat]
                    msg = f"관심종목 {len(rows)}개"
                    empty = "아직 관심종목이 없어요.\n[전체 · 검색] 탭에서 ☆를 눌러 추가해 보세요."
                elif kind == "browse":
                    rows = mk.browse(cat, text, 400)
                    msg = f"{len(rows)}개 · ☆ 클릭으로 관심종목 추가/해제" + (f" · '{text}' 검색" if text else " · 거래가 많은 순")
                    empty = f"'{text}' 검색 결과가 없습니다." if text else "표시할 항목이 없습니다."
                else:
                    rk = {"up": f"up{per}", "dn": f"dn{per}"}.get(kind, kind)
                    rows = mk.rankings(rk, cat=cat, min_price=minp, limit=300)
                    s = mk.status(); msg = f"{len(rows)}개 · 최근 수집 {s['last'].replace('T', ' ')}"
                    empty = ("거래대금·거래량은 3시간 이상 간격의 수집이 2회 이상 쌓이면 표시됩니다.\n잠시 후 다시 확인해 주세요." if kind in ("value", "volume") else "조건에 맞는 항목이 없습니다. 최소 가격이나 분류를 바꿔 보세요.")
            except Exception as e:
                rows, wids, msg, empty = [], set(), f"조회 실패: {str(e)[:80]}", f"조회 실패: {str(e)[:80]}"
            def fin():
                if not win.winfo_exists() or gen != S["gen"]: return
                S["rows"] = rows; S["wids"] = wids; S["msg"] = empty
                cv.yview_moveto(0); draw(); say(msg)
            win.after(0, fin)
        threading.Thread(target=bg, daemon=True).start()

    tm = {}
    def on_type(*_):
        ph_upd()
        if tm.get("j"): win.after_cancel(tm["j"])
        def go():
            if S["kind"] != "browse": S["kind"] = "browse"; sync_ui()
            reload()
        tm["j"] = win.after(220, go)
    sv.trace_add("write", on_type)

    def ai_comment():
        say("AI가 시장을 읽는 중...")
        def bg():
            try:
                import bdo_ai
                txt, prov = bdo_ai.market_commentary(mk.summary_text())
                win.after(0, lambda: show_ai(txt, prov))
            except Exception as e:
                m = f"AI 실패: {str(e)[:100]}"; win.after(0, lambda: say(m))
        threading.Thread(target=bg, daemon=True).start()
    def show_ai(txt, prov):
        if not win.winfo_exists(): return
        say(f"AI 해설 완료 ({prov})")
        w, b, _ = shell(win, 640, 460, "AI 시황 해설")
        t = tk.Text(b, bg=SURF, fg=TEXT, font=(F, 11), wrap="word", relief="flat", padx=16, pady=12, bd=0, spacing3=6)
        sbb = DarkScroll(b, t.yview)
        t.configure(yscrollcommand=sbb.set); sbb.pack(side="right", fill="y", padx=(0, 6), pady=(0, 14)); t.pack(fill="both", expand=True, padx=(14, 0), pady=(0, 14))
        t.insert("1.0", "\n\n".join(l.replace("|", "\n   ", 1) for l in txt.split("\n") if l.strip())); t.config(state="disabled")

    S["kind"] = tab if tab in dict(TABS) else {"up1": "up", "dn1": "dn", "up7": "up", "dn7": "dn"}.get(tab, "browse")
    if tab in ("up7", "dn7"): S["period"] = 7
    sync_ui(); win.after(60, reload)
    if S["kind"] == "browse": win.after(120, ent.focus_set)
    return win

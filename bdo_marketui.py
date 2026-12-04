# -*- coding: utf-8 -*-
"""시장 창 (v1.3): 프레임리스·라운드 창, 상단 상시 검색, 분류 칩(클릭 즉시 반영), ★ 한 번 클릭으로 관심 추가/해제."""
import threading, platform, ctypes, tkinter as tk
import tkinter.font as tkfont
import bdo_market as mk
import bdo_core as core
import bdo_dpi as dpi
import re
px = dpi.S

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
    def __init__(self, parent, command, bg=None):
        super().__init__(parent, width=8, bg=bg or BG, highlightthickness=0, bd=0)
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

def wheel(win):
    """플로팅 창 어디서든 마우스 휠로 스크롤: 포인터 아래 위젯의 가장 가까운 스크롤 캔버스를 움직인다"""
    def h(e):
        try:
            w = win.winfo_containing(e.x_root, e.y_root) or e.widget
            if w is None or w.winfo_toplevel() is not win: return
            if w.winfo_class() in ("Text", "Listbox", "Treeview", "TCombobox"): return
            if w.winfo_class() == "Canvas" and w.bind("<MouseWheel>"): return          # 자체 핸들러가 이미 처리
            c = w
            while c is not None and c is not win:
                if c.winfo_class() == "Canvas" and str(c.cget("yscrollcommand")): break
                c = c.master
            else: return
            if c is None or c is win: return
            c.yview_scroll(-3 if e.delta > 0 else 3, "units")
        except Exception: pass
    win.bind("<MouseWheel>", h, add="+")
    win.bind("<Enter>", lambda e: win.focus_set() if e.widget is win else None, add="+")

POPS = []; _watch_on = {"v": False}

def _activate(win):
    """프레임리스 창도 진짜 활성 창이 되게 함 → 한글 입력(IME)이 이 창의 입력칸에 붙고, 클릭해도 뒤로 안 감"""
    try:
        import ctypes
        hw = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        ctypes.windll.user32.SetForegroundWindow(hw)
    except Exception: pass
    try: win.focus_force()
    except Exception: pass

def front(win, parent):
    """플로팅 창은 항상 프로그램 창 앞: 메인 창이 활성화되면 곧바로 다시 앞으로 올린다"""
    root = parent.winfo_toplevel()
    POPS.append(win)
    win.lift(); win.after(60, lambda: _activate(win))
    def click(e):
        try:
            f = win.focus_displayof()
            if f is None or f.winfo_toplevel() is not win: _activate(win)
        except Exception: _activate(win)
    win.bind("<ButtonPress-1>", click, add="+")
    def watch():
        POPS[:] = [w for w in POPS if w.winfo_exists()]
        if not POPS: _watch_on["v"] = False; return
        try:
            f = root.focus_displayof(); top = f.winfo_toplevel() if f else None
        except Exception: top = None
        if top is root:                                   # 포커스가 메인 창으로 넘어갔다 = 팝업이 뒤로 밀린 상황
            for w in POPS: w.lift()
            _activate(POPS[-1])
        root.after(250, watch)
    if not _watch_on["v"]: _watch_on["v"] = True; root.after(250, watch)

def shell(parent, w, h, title, resizable=False, minsize=(760, 520)):
    """프레임리스 라운드 창. -> (win, body, titlebar)"""
    from bdo_dpi import S
    w, h = S(w), S(h); minsize = (S(minsize[0]), S(minsize[1]))
    win = tk.Toplevel(parent); win.overrideredirect(True); win.configure(bg=LINE)
    front(win, parent); wheel(win)
    try: x = parent.winfo_x() + (parent.winfo_width() - w) // 2; y = parent.winfo_y() + (parent.winfo_height() - h) // 2
    except Exception: x = y = 80
    # 부모가 있는 모니터 안에 두고(음수 좌표 = 왼쪽 모니터도 그대로), 마지막으로 닫은 위치/크기가 있으면 복원
    try:
        l, t, r, b_ = dpi.work_rect(parent.winfo_x() + parent.winfo_width() // 2, parent.winfo_y() + parent.winfo_height() // 2)
        x = min(max(x, l), max(l, r - w)); y = min(max(y, t), max(t, b_ - h))
    except Exception: pass
    key = "".join(c for c in title if c.isalnum())[:24] or "win"
    try:
        sv = (core.load_cfg().get("wpos") or {}).get(key)
        if sv and dpi.monitor_rects(int(sv["x"]) + 40, int(sv["y"]) + 20, must_contain=True):
            x, y = int(sv["x"]), int(sv["y"])
            if resizable and sv.get("w") and sv.get("h"): w, h = max(minsize[0], int(sv["w"] * dpi.F)), max(minsize[1], int(sv["h"] * dpi.F))
    except Exception: pass
    win.geometry(f"{w}x{h}+{x}+{y}")
    def _remember(e):
        if e.widget is not win: return
        try:
            gx, gy, gw, gh = win.winfo_x(), win.winfo_y(), win.winfo_width(), win.winfo_height()
            core.mutate_cfg(lambda c: c.setdefault("wpos", {}).__setitem__(key, {"x": gx, "y": gy, "w": round(gw / dpi.F, 1), "h": round(gh / dpi.F, 1)}))
        except Exception: pass
    win.bind("<Destroy>", _remember, add="+")
    body = tk.Frame(win, bg=BG); body.pack(fill="both", expand=True, padx=1, pady=1)
    bar = tk.Frame(body, bg=BG); bar.pack(fill="x")
    ttl = tk.Label(bar, text=title, font=(F, 13, "bold"), bg=BG, fg=GOLD); ttl.pack(side="left", padx=(18, 8), pady=10)
    cl = tk.Label(bar, text="✕", font=(F, 13), bg=BG, fg=MUT, cursor="hand2", padx=16); cl.pack(side="right")
    cl.bind("<Button-1>", lambda e: win.destroy())
    cl.bind("<Enter>", lambda e: cl.config(fg="#ff6b6b")); cl.bind("<Leave>", lambda e: cl.config(fg=MUT))
    tip(cl, "닫기 (Esc)")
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
            if x + ww > W and x > 0: x = 0; y += rh + px(gap); rh = 0
            dpi.place_px(w, x=x, y=y); x += ww + px(gap); rh = max(rh, wh)
        if int(frame.cget("height")) != y + rh: frame.configure(height=y + rh)
    frame.bind("<Configure>", lay)
    return lay

# ---------------- 공용 UI 부품 (툴팁 · 버튼 · 카드 · 대화상자) ----------------
def fmtnum(v):
    """숫자 표시용: 정수면 천 단위 쉼표, 소수면 유효숫자 4자리"""
    if v is None: return ""
    return f"{int(v):,}" if float(v).is_integer() else f"{v:,.4g}"

def commas(ent):
    """입력칸에 숫자를 치면 즉시 천 단위 쉼표가 붙는다. (숫자/-/. 만 있을 때만 · '5억' 같은 단위 입력은 그대로 둠)"""
    import re as _re
    def fix(_e=None):
        t = ent.get()
        if not _re.fullmatch(r"-?[\d,]*(\.\d*)?", t): return
        sign = "-" if t.startswith("-") else ""; body = t.lstrip("-")
        ip, dot, fp = body.partition(".")
        ip = ip.replace(",", "")
        new = sign + (f"{int(ip):,}" if ip else "") + dot + fp
        if new == t: return
        digits_before = sum(ch.isdigit() for ch in t[:ent.index("insert")])
        ent.delete(0, "end"); ent.insert(0, new)
        pos = 0; seen = 0
        while pos < len(new) and seen < digits_before:
            if new[pos].isdigit(): seen += 1
            pos += 1
        ent.icursor(pos)
    ent.bind("<KeyRelease>", fix, add="+"); ent.bind("<FocusOut>", fix, add="+")
    return ent

def hint(ent, text):
    """입력칸이 비어 있을 때만 흐린 안내 글자를 칸 안에 보여준다 (textvariable 값에 섞이지 않음)"""
    lb = tk.Label(ent, text=text, font=ent.cget("font"), bg=ent.cget("bg"), fg="#6f6b7d", anchor="w", cursor="xterm", bd=0, padx=0, pady=0, highlightthickness=0)
    lb.bind("<Button-1>", lambda e: ent.focus_set())
    def upd():
        try:
            if not ent.winfo_exists(): return
            show = not ent.get() and ent.focus_get() is not ent
            if show: lb.place(x=6, rely=0.5, anchor="w")
            else: lb.place_forget()
            ent.after(200, upd)
        except Exception: pass
    upd(); return ent

def tip(w, text, delay=450):
    """버튼/라벨에 마우스를 올리면 잠시 뒤 뜨는 다크 툴팁. text는 문자열 또는 문자열을 돌려주는 함수. 모니터 가장자리에서는 안쪽으로 밀어 준다."""
    st = {"job": None, "win": None}
    def hide(_=None):
        if st["job"]:
            try: w.after_cancel(st["job"])
            except Exception: pass
            st["job"] = None
        if st["win"]:
            try: st["win"].destroy()
            except Exception: pass
            st["win"] = None
    def show():
        st["job"] = None
        try:
            if not w.winfo_exists(): return
            t = text() if callable(text) else text
            if not t: return
            tw = tk.Toplevel(w); tw.overrideredirect(True)
            try: tw.attributes("-topmost", True)
            except Exception: pass
            tk.Label(tw, text=t, font=(F, 9), bg=SURF2, fg=GOLD, justify="left", padx=10, pady=6, wraplength=300, bd=0, highlightthickness=1, highlightbackground=LINE).pack()
            tw.update_idletasks()
            tww, twh = tw.winfo_reqwidth(), tw.winfo_reqheight()
            cx, cy, ww, wh = w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()
            try: l, t0, r, b = dpi.work_rect(cx + ww // 2, cy + wh // 2)
            except Exception: l, t0, r, b = 0, 0, w.winfo_screenwidth(), w.winfo_screenheight()
            x = min(max(cx, l + 4), r - tww - 4); y = cy + wh + 6
            if y + twh > b - 4: y = cy - twh - 6
            tw.geometry(f"+{x}+{y}"); st["win"] = tw
        except Exception: pass
    def enter(_=None): hide(); st["job"] = w.after(delay, show)
    w.bind("<Enter>", enter, add="+"); w.bind("<Leave>", hide, add="+"); w.bind("<ButtonPress>", hide, add="+"); w.bind("<Destroy>", hide, add="+")
    return w

def btn(parent, text, cmd, kind="pri", tip_text=None, **kw):
    """둥근 느낌의 플랫 버튼(라벨). kind: pri(보라) / sec(어두운) / dan(빨강) / ghost"""
    bg, fg, hov = {"pri": (ACC, "white", "#a077ff"), "sec": (SURF2, GOLD, "#2b2621"), "dan": ("#782828", "white", "#9b3333"), "ghost": (SURF, MUT, SURF2)}[kind]
    l = tk.Label(parent, text=text, font=(F, 10, "bold"), bg=bg, fg=fg, padx=14, pady=6, cursor="hand2", **kw)
    l.bind("<Button-1>", lambda e: cmd()); l.bind("<Enter>", lambda e: l.config(bg=hov), add="+"); l.bind("<Leave>", lambda e: l.config(bg=bg), add="+")
    if tip_text: tip(l, tip_text)
    return l

class RoundCard(tk.Frame):
    """둥근 모서리 카드 (외곽선 색 지정 가능). 위젯은 .inner 에 담는다."""
    def __init__(self, parent, fill=None, line=None, radius=12, outer=None, **kw):
        super().__init__(parent, bg=outer or BG, bd=0, highlightthickness=0, **kw)
        self._fill, self._line, self._r = fill or SURF, line or LINE, px(radius)
        self._cv = tk.Canvas(self, bg=outer or BG, highlightthickness=0, bd=0); self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        self._cv.bind("<Configure>", self._cfg)
        self.inner = tk.Frame(self, bg=self._fill); self.inner.pack(fill="both", expand=True, padx=3, pady=3)
    def _cfg(self, e):
        w, h = e.width, e.height; r = max(1, min(self._r, h // 2, w // 2)); self._cv.delete("rr")
        rr(self._cv, 0, 0, w - 1, h - 1, r, fill=self._line, outline="", tags="rr")
        r2 = max(1, r - 1); rr(self._cv, 1, 1, w - 2, h - 2, r2, fill=self._fill, outline="", tags="rr")

def card(parent, bg=None, line=None, radius=12, **kw):
    return RoundCard(parent, fill=bg or SURF, line=line or LINE, radius=radius, **kw)

def chip(parent, text, bg=SURF2, fg=GOLD, **kw):
    return tk.Label(parent, text=text, font=(F, 9, "bold"), bg=bg, fg=fg, padx=8, pady=2, **kw)

def _modal(parent, title, w, h):
    win, body, _bar = shell(parent, w, h, title)
    try: win.grab_set()
    except Exception: pass
    return win, body

def _h(msg, base=140):
    lines = sum(max(1, -(-len(x) // 26)) for x in str(msg).split("\n"))
    return min(base + 24 * lines, 460)

def info(parent, title, msg, ok="확인"):
    win, body = _modal(parent, title, 420, _h(msg, 150))
    tk.Label(body, text=msg, font=(F, 10), bg=BG, fg=TEXT, wraplength=370, justify="left").pack(padx=24, pady=(8, 10), anchor="w")
    btn(body, ok, win.destroy).pack(side="bottom", pady=(0, 18))
    win.bind("<Return>", lambda e: win.destroy()); parent.wait_window(win)

def confirm(parent, title, msg, ok="확인", cancel="취소", danger=False):
    res = {"v": False}
    win, body = _modal(parent, title, 420, _h(msg, 170))
    tk.Label(body, text=msg, font=(F, 11), bg=BG, fg=TEXT, wraplength=370, justify="left").pack(padx=24, pady=(8, 10), anchor="w")
    row = tk.Frame(body, bg=BG); row.pack(side="bottom", pady=(0, 18))
    def yes(): res["v"] = True; win.destroy()
    btn(row, ok, yes, "dan" if danger else "pri").pack(side="left", padx=6)
    btn(row, cancel, win.destroy, "sec").pack(side="left", padx=6)
    win.bind("<Return>", lambda e: yes()); parent.wait_window(win); return res["v"]

def ask_text(parent, title, prompt, initial="", ok="확인"):
    res = {"v": None}
    win, body = _modal(parent, title, 420, _h(prompt, 210))
    tk.Label(body, text=prompt, font=(F, 10), bg=BG, fg=TEXT, wraplength=370, justify="left").pack(padx=24, pady=(8, 6), anchor="w")
    ent = tk.Entry(body, font=(F, 12), bg=SURF, fg="white", insertbackground="white", relief="flat", highlightthickness=1, highlightbackground=LINE, highlightcolor=ACC)
    ent.pack(fill="x", padx=24, ipady=5); ent.insert(0, initial); ent.focus_set(); ent.select_range(0, tk.END)
    row = tk.Frame(body, bg=BG); row.pack(side="bottom", pady=(0, 18))
    def yes(*_): res["v"] = ent.get(); win.destroy()
    btn(row, ok, yes).pack(side="left", padx=6); btn(row, "취소", win.destroy, "sec").pack(side="left", padx=6)
    ent.bind("<Return>", yes); parent.wait_window(win); return res["v"]

def open_market_window(app, on_add, on_remove=None, tab="browse"):
    """app: 메인 앱(root), on_add(item_id, name)/on_remove(name) -> (성공, 메시지)"""
    win, body, bar = shell(app.root, 960, 720, "시장", resizable=True)
    S = {"kind": "browse", "cat": None, "period": 1, "minp": 100000, "rows": [], "msg": "", "gen": 0, "hover": -1, "wids": set(), "all": [], "base": "", "flt": {}}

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
        tip(w, {"mine": "내가 고른 관심종목만 모아 봅니다", "browse": "전체 거래소 품목을 이름으로 검색하고 둘러봅니다", "up": "기간 내 가격이 가장 많이 오른 순위", "dn": "기간 내 가격이 가장 많이 내린 순위", "value": "하루 거래대금(가격×판매량)이 큰 순위", "volume": "하루 판매 개수가 많은 순위"}.get(k, t))
    ai = tk.Label(trow, text="✦ AI 시황 해설", font=(F, 10, "bold"), padx=14, pady=6, cursor="hand2", bg=BG, fg=ACC, highlightbackground=ACC, highlightthickness=1)
    ai.pack(side="right"); ai.bind("<Button-1>", lambda e: ai_comment())
    tip(ai, "지금 보이는 순위 데이터를 바탕으로 AI가 시황을 짧게 해설합니다")

    # ---- 분류 칩 (클릭하면 즉시 반영)
    crow = tk.Frame(body, bg=BG, height=30); crow.pack(fill="x", padx=14)
    catw = {}; chips = []
    for key, name in [(None, "전체")] + list(mk.CATEGORIES.items()):
        w = tk.Label(crow, text=name, font=(F, 9, "bold"), padx=10, pady=3, cursor="hand2", bg=SURF2, fg=MUT)
        w.bind("<Button-1>", lambda e, k=key: setcat(k)); catw[key] = w; chips.append(w)
        tip(w, "모든 분류를 봅니다" if key is None else f"{name} 분류만 봅니다")
    _wrap(crow, chips, 5)()
    # ---- 보조 필터 (순위 탭에서만)
    frow = tk.Frame(body, bg=BG);
    perw = {}; minw = {}
    tk.Label(frow, text="기간", font=(F, 9), bg=BG, fg=MUT).pack(side="left", padx=(0, 6))
    for k, t in ((1, "24시간"), (7, "7일")):
        w = mkpill(frow, t, lambda k=k: setper(k), pad=(10, 3)); w.config(font=(F, 9, "bold")); w.pack(side="left", padx=(0, 4)); perw[k] = w
        tip(w, f"급등·급락 순위를 {t} 변동률 기준으로 계산합니다")
    tk.Label(frow, text="최소 가격", font=(F, 9), bg=BG, fg=MUT).pack(side="left", padx=(18, 6))
    for t, v in MINP:
        w = mkpill(frow, t, lambda v=v: setmin(v), pad=(10, 3)); w.config(font=(F, 9, "bold")); w.pack(side="left", padx=(0, 4)); minw[v] = w
        tip(w, "가격 제한 없이 모두 봅니다" if not v else f"현재가 {t[:-1]} 은화 이상인 품목만 봅니다")

    # ---- 목록 (캔버스 한 장에 직접 그림)
    lw = tk.Frame(body, bg=BG); lw.pack(fill="both", expand=True, padx=14, pady=(8, 0))
    hdr = tk.Canvas(lw, height=26, bg=BG, highlightthickness=0); hdr.pack(fill="x", padx=(0, 9))
    mid = tk.Frame(lw, bg=BG); mid.pack(fill="both", expand=True)
    cv = tk.Canvas(mid, bg=BG, highlightthickness=0, bd=0)
    sb = DarkScroll(mid, cv.yview)
    cv.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y", padx=(0, 1)); cv.pack(side="left", fill="both", expand=True)
    sbar = tk.Frame(body, bg=BG); sbar.pack(fill="x", padx=18, pady=(4, 10))
    status = tk.Label(sbar, text="", font=(F, 9), bg=BG, fg=MUT, anchor="w"); status.pack(side="left", fill="x", expand=True)
    fclear = tk.Label(sbar, text="", font=(F, 9, "bold"), bg=BG, fg=ACC, cursor="hand2")
    fclear.bind("<Button-1>", lambda e: clear_filters()); tip(fclear, "걸려 있는 열 필터를 모두 해제합니다")
    tip(hdr, "열 제목을 누르면 그 열의 값 범위(최소~최대)로 거를 수 있습니다")
    fn = tkfont.Font(family=F, size=11); fb = tkfont.Font(family=F, size=11, weight="bold")
    RH = px(46)

    def columns(W):
        order = [("value", px(104), px(800)), ("stock", px(92), px(660)), ("d7", px(82), px(560)), ("d1", px(82), 0), ("price", px(124), 0)]
        x = W - px(12); out = {}
        for k, w, minw_ in order:
            if W >= minw_: out[k] = x; x -= w
        return out, x
    def trunc(text, maxw):
        if fn.measure(text) <= maxw: return text
        while text and fn.measure(text + "…") > maxw: text = text[:-1]
        return text + "…"
    LBL = {"name": "아이템", "price": "현재가", "d1": "24시간", "d7": "7일", "stock": "재고", "value": "일 거래대금"}
    KEY = {"price": "price", "d1": "ch1", "d7": "ch7", "stock": "stock", "value": "value"}
    HITS = []
    def draw_header(_=None):
        hdr.delete("all"); W = hdr.winfo_width() - 0; hh = hdr.winfo_height(); HITS.clear()
        cols, left = columns(W); mid_y = hh // 2
        def lab(k, x, anchor, x0, x1):
            on = k in S["flt"]
            hdr.create_text(x, mid_y, text=LBL[k] + (" ●" if on else " ▾"), anchor=anchor, fill=ACC if on else MUT, font=(F, 9, "bold"))
            HITS.append((x0, x1, k))
        lab("name", px(64), "w", px(56), max(px(120), left - px(10)))
        for k, x in cols.items(): lab(k, x - px(8), "e", x - px({"value": 104, "stock": 92, "d7": 82, "d1": 82, "price": 124}[k]), x)
    def hdr_click(e):
        for x0, x1, k in HITS:
            if x0 <= e.x <= x1: open_filter(k, e.x); return
        close_pop()
    hdr.bind("<Button-1>", hdr_click); hdr.config(cursor="hand2")
    def draw(keep=False):
        y0 = cv.yview()[0]
        cv.delete("all"); rows = S["rows"]; W = max(cv.winfo_width(), px(300))
        if not rows:
            cv.create_text(W // 2, px(110), text=S["msg"] or "표시할 항목이 없습니다.", fill=MUT, font=(F, 12), width=W - px(80), justify="center")
            cv.configure(scrollregion=(0, 0, W, px(240))); return
        cols, left = columns(W); wids = S["wids"]; mid_y = RH // 2
        for i, r in enumerate(rows):
            y = i * RH
            rr(cv, px(6), y + px(3), W - px(6), y + RH - px(3), px(10), fill=SURF, outline="", tags=(f"bg{i}",))
            on = r["id"] in wids
            cv.create_text(px(34), y + mid_y, text="★" if on else "☆", fill=GOLD if on else "#5d564a", font=(F, 16), tags=("star",))
            cv.create_text(px(64), y + mid_y, text=trunc(r["name"], max(px(80), left - px(64) - px(16))), anchor="w", fill=TEXT, font=fn)
            if r.get("price"): cv.create_text(cols["price"] - px(8), y + mid_y, text=f"{r['price']:,}", anchor="e", fill=GOLD, font=fb)
            else: cv.create_text(cols["price"] - px(8), y + mid_y, text="-", anchor="e", fill=MUT, font=fn)
            for k, key in (("d1", "ch1"), ("d7", "ch7")):
                if k not in cols: continue
                v = r.get(key); x = cols[k] - px(8)
                if v is None: cv.create_text(x, y + mid_y, text="-", anchor="e", fill=MUT, font=fn); continue
                up = v > 0; dn = v < 0
                rr(cv, x - px(66), y + px(10), x, y + RH - px(10), px(8), fill=UPBG if up else DNBG if dn else SURF2, outline="")
                cv.create_text(x - px(33), y + mid_y, text=f"{v:+.1f}%", fill=UP if up else DN if dn else MUT, font=(F, 10, "bold"))
            if "stock" in cols: cv.create_text(cols["stock"] - px(8), y + mid_y, text=f"{r['stock']:,}" if r.get("stock") is not None else "-", anchor="e", fill=MUT, font=fn)
            if "value" in cols: cv.create_text(cols["value"] - px(8), y + mid_y, text=fmt_big(r.get("value")), anchor="e", fill=MUT, font=fn)
        cv.configure(scrollregion=(0, 0, W, len(rows) * RH + px(8)))
        if keep: cv.yview_moveto(y0)
        S["hover"] = -1

    # ---- 열(컬럼) 필터: 머리글을 누르면 조건 입력 창이 뜬다
    def parse_num(t):
        t = (t or "").replace(",", "").replace("%", "").replace(" ", "")
        if not t: return None
        neg = t.startswith("-"); t = t.lstrip("+-")
        mult = {"억": 1e8, "만": 1e4, "천": 1e3, "백": 1e2}
        parts = re.findall(r"(\d+(?:\.\d+)?)(억|만|천|백)?", t)
        if not parts or "".join(a + b for a, b in parts) != t: raise ValueError(t)
        v = sum(float(a) * (mult[b] if b else 1) for a, b in parts)
        return -v if neg else v
    def refilter():
        rows = S["all"]; f = S["flt"]
        if "name" in f: q = f["name"].lower(); rows = [r for r in rows if q in r["name"].lower()]
        for k, (lo, hi) in ((k, v) for k, v in f.items() if k != "name"):
            key = KEY[k]
            def ok(r, key=key, lo=lo, hi=hi):
                v = r.get(key)
                if v is None: return False
                return (lo is None or v >= lo) and (hi is None or v <= hi)
            rows = [r for r in rows if ok(r)]
        S["rows"] = rows
        n = len(f)
        fclear.config(text=f"필터 {n}개 해제 ✕" if n else "")
        if n: fclear.pack(side="right")
        else: fclear.pack_forget()
        draw_header()
    def apply_filters(keep=False):
        refilter(); S["msg"] = "필터 조건에 맞는 항목이 없습니다." if S["flt"] else (S["msg"] or "")
        cv.yview_moveto(0); draw()
        say(S["base"] + (f" · 필터 {len(S['rows'])}/{len(S['all'])}개" if S["flt"] else ""))
    def clear_filters(): close_pop(); S["flt"] = {}; apply_filters()
    POP = {}
    def close_pop():
        if POP.get("w") is not None:
            try: POP["w"].destroy()
            except Exception: pass
            POP["w"] = None
    UNIT = {"price": "은화 (예: 10만, 1억)", "d1": "% (예: 5, -3)", "d7": "% (예: 10)", "stock": "개 (예: 100)", "value": "은화 (예: 10억, 5000만)"}
    def open_filter(k, x):
        close_pop()
        pw = tk.Toplevel(win); pw.overrideredirect(True); pw.configure(bg=ACC); POP["w"] = pw
        inn = tk.Frame(pw, bg=BG); inn.pack(padx=1, pady=1)
        tk.Label(inn, text=f"{LBL[k]} 필터", font=(F, 10, "bold"), bg=BG, fg=GOLD).pack(anchor="w", padx=14, pady=(12, 6))
        def field(label, init):
            r = tk.Frame(inn, bg=BG); r.pack(fill="x", padx=14, pady=3)
            tk.Label(r, text=label, font=(F, 9), bg=BG, fg=MUT, width=5, anchor="w").pack(side="left")
            sv2 = tk.StringVar(value=init)
            e = tk.Entry(r, textvariable=sv2, bg=SURF2, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0, font=(F, 11), width=16, justify="right"); e.pack(side="left", ipady=5, padx=(4, 0))
            if label != "포함": commas(e)
            return sv2, e
        cur = S["flt"].get(k)
        if k == "name":
            v1, e1 = field("포함", cur or ""); v2 = None
            tk.Label(inn, text="아이템 이름에 들어가는 글자", font=(F, 8), bg=BG, fg=MUT).pack(anchor="w", padx=14)
        else:
            fm = fmtnum
            v1, e1 = field("최소", fm(cur[0]) if cur else ""); v2, e2 = field("최대", fm(cur[1]) if cur else "")
            tk.Label(inn, text=UNIT[k], font=(F, 8), bg=BG, fg=MUT).pack(anchor="w", padx=14)
        msg = tk.Label(inn, text="", font=(F, 8), bg=BG, fg="#ff8a8a"); msg.pack(anchor="w", padx=14)
        def apply(_=None):
            try:
                if k == "name":
                    t = v1.get().strip()
                    if t: S["flt"]["name"] = t
                    else: S["flt"].pop("name", None)
                else:
                    lo, hi = parse_num(v1.get()), parse_num(v2.get())
                    if lo is not None and hi is not None and lo > hi: lo, hi = hi, lo
                    if lo is None and hi is None: S["flt"].pop(k, None)
                    else: S["flt"][k] = (lo, hi)
            except ValueError:
                msg.config(text="숫자를 확인해 주세요 (예: 10만, 1억)"); return
            close_pop(); apply_filters()
        def reset():
            S["flt"].pop(k, None); close_pop(); apply_filters()
        br = tk.Frame(inn, bg=BG); br.pack(fill="x", padx=14, pady=(8, 12))
        for t, cmd, bgc, fgc in (("적용", apply, ACC, "white"), ("해제", reset, SURF2, MUT)):
            b = tk.Label(br, text=t, font=(F, 10, "bold"), padx=16, pady=5, cursor="hand2", bg=bgc, fg=fgc); b.pack(side="left", padx=(0, 6)); b.bind("<Button-1>", lambda e, c=cmd: c())
            tip(b, "입력한 범위로 목록을 거릅니다" if t == "적용" else "이 열의 필터를 해제합니다")
        pw.bind("<Return>", apply); pw.bind("<Escape>", lambda e: close_pop())
        pw.update_idletasks()
        rx = hdr.winfo_rootx() + x - pw.winfo_reqwidth() // 2; ry = hdr.winfo_rooty() + hdr.winfo_height() + px(4)
        rx = max(win.winfo_rootx() + 4, min(rx, win.winfo_rootx() + win.winfo_width() - pw.winfo_reqwidth() - 4))
        pw.geometry(f"+{rx}+{ry}"); pw.lift(); e1.focus_force()

    # ---- 상호작용
    def row_at(e):
        i = int(cv.canvasy(e.y) // RH); return i if 0 <= i < len(S["rows"]) else -1
    def on_move(e):
        i = row_at(e)
        if i != S["hover"]:
            if S["hover"] >= 0: cv.itemconfigure(f"bg{S['hover']}", fill=SURF)
            if i >= 0: cv.itemconfigure(f"bg{i}", fill=SURF2)
            S["hover"] = i
        cv.config(cursor="hand2" if i >= 0 and e.x < px(60) else "")
    def on_click(e):
        close_pop(); i = row_at(e)
        if i >= 0 and e.x < px(60): toggle(i)
    def on_dbl(e):
        i = row_at(e)
        if i >= 0 and e.x >= px(60): toggle(i)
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
                S["all"] = rows; S["wids"] = wids; S["base"] = msg; S["empty"] = empty
                refilter(); S["msg"] = "필터 조건에 맞는 항목이 없습니다." if S["flt"] and S["all"] else empty
                cv.yview_moveto(0); draw()
                say(msg + (f" · 필터 {len(S['rows'])}/{len(rows)}개" if S["flt"] else ""))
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

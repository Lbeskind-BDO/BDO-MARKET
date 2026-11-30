import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import matplotlib.font_manager as fm
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import threading
import bdo_version as ver
import time
import numpy as np
from PIL import Image, ImageTk
from bs4 import BeautifulSoup
import platform
import os
import webbrowser
import ctypes
import re
from datetime import date, datetime
import random
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bdo_core as core
import bdo_dpi as dpi
dpi.init()
from bdo_dpi import S

# ==========================================
# ★ 통신 모듈 & SSL 무시 
# ==========================================
import urllib.request
import urllib.error
import urllib.parse
import ssl
import json

urllib3_disable = True
try:
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
except: pass

if platform.system() == 'Windows':
    try:
        myappid = 'libeskind.bdo.hts.terminal.final.master.perfect'
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except: pass

# ==========================================
# 폰트 및 HTS 테마 세팅
# ==========================================
font_name = 'Malgun Gothic'
if platform.system() == 'Darwin': font_name = 'AppleGothic'
else: 
    font_path = "C:/Windows/Fonts/malgun.ttf"
    if os.path.exists(font_path): fm.fontManager.addfont(font_path); font_name = fm.FontProperties(fname=font_path).get_name()

plt.rcParams['font.family'] = font_name
plt.rcParams['axes.unicode_minus'] = False

BDO_BG = "#15141a"; BDO_PANEL_BG = "#1e1c24"; BDO_BORDER = "#2a2832"
BDO_GOLD_LIGHT = "#d9c58f"; BDO_GOLD_DARK = "#b38b4d"; BDO_TEXT = "#cfcbd8"; BDO_PURPLE = "#8b5cf6"
C_PRICE = "#d9c58f"    
C_STOCK = "#8b5cf6"    
C_SALES = "#32a852"    
C_UP = "#ff3b3b"; C_DN = "#3b8cff"
AI_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]

class NewsAccordionItem(tk.Frame):
    def __init__(self, parent, title, content):
        super().__init__(parent, bg="#151311", highlightbackground=BDO_BORDER, highlightthickness=1)
        self.show = False
        self.title_btn = tk.Button(self, text=" 🔮 " + title, anchor="w", font=("Malgun Gothic", 13, "bold"), bg="#221e1a", fg=BDO_PURPLE, activebackground="#2a2832", activeforeground="white", relief="flat", borderwidth=0, cursor="hand2", command=self.toggle, padx=10, pady=10)
        self.title_btn.pack(fill="x")
        self.content_lbl = tk.Label(self, text=content, font=("Malgun Gothic", 12), bg="#151311", fg=BDO_TEXT, justify="left", wraplength=1000, padx=20, pady=15, anchor="w")

    def toggle(self):
        if self.show: self.content_lbl.pack_forget(); self.title_btn.config(bg="#221e1a")
        else: self.content_lbl.pack(fill="x"); self.title_btn.config(bg="#2f2c38") 
        self.show = not self.show

class RCard(tk.Frame):
    """둥근 모서리 카드. .inner 프레임에 위젯을 담는다(내용 크기에 맞춰 자연스럽게 늘어난다). width를 주면 폭 고정."""
    def __init__(self, parent, bg, outer, radius=14, pad=None, width=None, **kw):
        super().__init__(parent, bg=outer, **kw)
        pad = int(radius * 0.3) + 1
        self._bg, self._r = bg, radius
        self._cv = tk.Canvas(self, bg=outer, highlightthickness=0, bd=0)
        self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        self._cv.bind("<Configure>", self._cfg)
        self.inner = tk.Frame(self, bg=bg); self.inner.pack(fill="both", expand=True, padx=pad, pady=pad)
        if width: self.configure(width=S(width)); self.pack_propagate(False)
    def _cfg(self, e):
        w, h = e.width, e.height; r = max(1, min(self._r, h // 2, w // 2))
        self._cv.delete("rr")
        pts = [r, 0, w - r, 0, w, 0, w, r, w, h - r, w, h, w - r, h, r, h, 0, h, 0, h - r, 0, r, 0, 0]
        self._cv.create_polygon(pts, smooth=True, fill=self._bg, outline="", tags="rr")

class FlowFrame(tk.Frame):
    """자식 위젯(그룹)을 왼쪽부터 배치하고 폭이 모자라면 다음 줄로 넘기는 프레임(반응형 툴바용)"""
    def __init__(self, master, gap=8, **kw):
        super().__init__(master, **kw); self.items = []; self.gap = gap; self._fw = 0; self._pending = False
        self.bind("<Configure>", self._on_cfg)
    def add(self, w):
        self.items.append(w); self._sched()
    def _on_cfg(self, e):
        if abs(e.width - self._fw) > 2: self._fw = e.width; self._sched()
    def _sched(self):
        if not self._pending: self._pending = True; self.after_idle(self._layout)
    def _layout(self):
        self._pending = False
        W = max(self._fw, self.winfo_width(), 50); x = y = rh = 0
        for w in self.items:
            self.update_idletasks()
            rw, rhh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + rw > W: x = 0; y += rh + S(2); rh = 0
            dpi.place_px(w, x=x, y=y); x += rw + S(self.gap); rh = max(rh, rhh)
        h = y + rh
        if int(self.cget("height") or 0) != h: self.configure(height=h)

class BDOTerminalApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BDO 흑정령의 암시장")
        _w, _h, _x, _y, self._start_max = dpi.saved_geometry()
        self.root.geometry(f"{_w}x{_h}+{_x}+{_y}")
        
        self.root.configure(bg="#000000")
        self.root.overrideredirect(True)
        self._fixing = False
        self.root.bind("<Map>", self.on_window_map)
        
        self.main_container = tk.Frame(self.root, bg=BDO_BG)
        self.main_container.pack(fill="both", expand=True, padx=0, pady=0)

        self.drag_x = 0
        self.drag_y = 0

        try:
            icon_img = ImageTk.PhotoImage(Image.open(core.asset("흑정령.webp")))
            self.root.iconphoto(False, icon_img)
            self.app_icon = icon_img 
        except: pass 
        self.root.after(300, self._apply_appwindow)

        self.images = {}
        self.current_item = "기억의 파편"
        self.local_db = core.load_db()
        self.db_seen = core.db_mtime()
        self.refreshing = False
        self._max_geo = None

        self.price_var = tk.StringVar(); self.price_var.trace_add("write", self.format_price)
        self.qty_var = tk.StringVar(); self.qty_var.trace_add("write", self.format_qty)
        
        self.vp_var = tk.BooleanVar(value=True) 
        self.fame_var = tk.StringVar(value="7000 이상") 
        for _v in (self.vp_var, self.fame_var): _v.trace_add("write", lambda *_: self.after(10, self._tax_changed))   # 수수료 설정이 바뀌면 손익 표시 갱신
        
        self.setup_ui()
        self.apply_rounded_corners(self.root) 
        self.root.after(100, self.init_market_data)

    def apply_rounded_corners(self, target_widget):
        if platform.system() == "Windows":
            try:
                target_widget.update_idletasks()
                width = target_widget.winfo_width()
                height = target_widget.winfo_height()
                hwnd = ctypes.windll.user32.GetParent(target_widget.winfo_id())
                if hwnd == 0: hwnd = target_widget.winfo_id()
                region = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, width, height, 16, 16)
                ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
            except Exception: pass

    def make_draggable(self, window):
        def start_drag(event):
            window._drag_x = event.x_root - window.winfo_x()
            window._drag_y = event.y_root - window.winfo_y()

        def do_drag(event):
            x = event.x_root - window._drag_x
            y = event.y_root - window._drag_y
            window.geometry(f"+{x}+{y}")
            
        def bind_recursive(w):
            if isinstance(w, (tk.Frame, tk.Label, tk.Canvas, tk.Toplevel)):
                w.bind("<ButtonPress-1>", start_drag, add="+")
                w.bind("<B1-Motion>", do_drag, add="+")
            for child in w.winfo_children():
                bind_recursive(child)
                
        bind_recursive(window)

    def start_move(self, event):
        self.drag_x = event.x_root - self.root.winfo_x()
        self.drag_y = event.y_root - self.root.winfo_y()

    def do_move(self, event):
        x = event.x_root - self.drag_x
        y = event.y_root - self.drag_y
        self.root.geometry(f"+{x}+{y}")

    def save_win_state(self):
        try: dpi.save_window(self._max_geo or self.root.geometry(), bool(self._max_geo))
        except Exception: pass

    def check_monitor_change(self):
        """다른 해상도의 모니터로 옮겨졌으면 그 모니터 기준으로 UI 배율과 창 크기를 즉시 조절"""
        try:
            if self._max_geo or getattr(self, "_scaling", False): return
            nf = dpi.needs_rescale(self.root.winfo_x() + 80, self.root.winfo_y() + 20)
            if nf: self.apply_scale(nf)
        except Exception: pass

    def apply_scale(self, nf):
        self._scaling = True
        try:
            old = dpi.F; r = nf / old
            for w in self.root.winfo_children():
                if isinstance(w, tk.Toplevel): w.destroy()
            x, y, cw, ch = self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_width(), self.root.winfo_height()
            dpi.set_scale(nf, self.root)
            dpi.rescale_tree(self.root, r)
            l, t, rr, b = dpi.work_rect(x + 80, y + 20)
            W = max(S(1280), min(int(cw * r), rr - l)); H = max(S(760), min(int(ch * r), b - t))
            nx = min(max(l, x), max(l, rr - W)); ny = min(max(t, y), max(t, b - H))
            self.root.minsize(S(1280), S(760))
            self.root.geometry(f"{W}x{H}+{nx}+{ny}")
            try:
                img = Image.open(core.asset("흑정령.webp")).resize((S(38), S(38)), Image.Resampling.LANCZOS)
                self.images = {"bs_main": ImageTk.PhotoImage(img)}
                if getattr(self, "_bs_icon_lbl", None): self._bs_icon_lbl.config(image=self.images["bs_main"])
            except Exception: self.images = {}
            self.root.update_idletasks()
            try:
                self.fig.dpi = 100 * nf
                tw = self.canvas.get_tk_widget()
                ev = type("E", (), {})(); ev.width = tw.winfo_width(); ev.height = tw.winfo_height()
                self.canvas.resize(ev); self.draw_chart()
            except Exception: pass
            try: self.ticker_canvas.coords(self.ticker_text, self.ticker_x, int(self.ticker_canvas.winfo_height() / 2))
            except Exception: pass
            self.rebuild_list_keep()
            self.root.after(120, lambda: self.apply_rounded_corners(self.root))
            self.save_win_state()
        finally:
            self.root.after(400, lambda: setattr(self, "_scaling", False))

    def close_app(self):
        self.save_win_state()
        self.root.destroy()

    def minimize_app(self):
        self.root.overrideredirect(False)
        self.root.iconify()

    def on_window_map(self, event):
        if event.widget == self.root and self.root.state() == 'normal' and not self._fixing:
            self.root.overrideredirect(True)
            self.root.after(50, self._apply_appwindow)

    def _apply_appwindow(self):
        """테두리 없는 창도 작업표시줄에 아이콘이 뜨도록 APPWINDOW 속성 지정"""
        if platform.system() != 'Windows' or self._fixing: return
        try:
            u = ctypes.windll.user32
            hwnd = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            st = u.GetWindowLongW(hwnd, -20)
            if (st & 0x40000) and not (st & 0x80): return
            u.SetWindowLongW(hwnd, -20, (st & ~0x80) | 0x40000)
            self._fixing = True; self.root.withdraw()
            self.root.after(40, self._reshow)
        except Exception as e: core.log(f"작업표시줄 속성 실패: {e!r}")

    def _reshow(self):
        self.root.deiconify(); self.root.after(200, lambda: setattr(self, "_fixing", False))

    # ==========================================
    # ==========================================
    # 데이터 (공용 코어 사용 - 백그라운드 수집기와 같은 DB를 안전하게 공유)
    # ==========================================
    def reload_db(self):
        self.local_db = core.load_db()
        self.db_seen = core.db_mtime()

    def rec(self, name=None):
        return self.local_db.get(name or self.current_item, {})

    def display_items(self):
        items = core.get_watch_items()
        shown = list(items)
        shown += [n for n, r in self.local_db.items() if isinstance(r, dict) and n not in shown and r.get("qty", 0) > 0]   # 보유 중인 종목은 항상 표시
        return shown

    def shown_items(self):
        return self.apply_filter(self.display_items())

    SORTS = [("기본", "def"), ("이름", "name"), ("현재가", "price"), ("24시간", "d1"), ("7일", "d7"), ("재고", "stock"), ("일 거래대금", "value")]

    def metric(self, n, k):
        rec = self.rec(n); hp = [x for x in rec.get("history_price", []) if x]
        pr = hp[-1] if hp else (rec.get("live") or {}).get("price")
        if k == "price": return pr
        if k == "d1": return (hp[-1] / hp[-2] - 1) * 100 if len(hp) >= 2 else None
        if k == "d7":
            base = hp[-8] if len(hp) >= 8 else (hp[0] if len(hp) >= 2 else None)
            return (hp[-1] / base - 1) * 100 if base else None
        if k == "stock":
            hs = rec.get("history_stock", []); return hs[-1] if hs else (rec.get("live") or {}).get("stock")
        if k == "value":
            hs = rec.get("history_sales", []); return pr * hs[-1] if hs and pr else None
        return None

    @staticmethod
    def _big(v):
        return f"{v / 1e8:,.0f}억" if v >= 1e11 else f"{v / 1e8:,.1f}억" if v >= 1e8 else f"{v / 1e4:,.0f}만" if v >= 1e4 else f"{v:,.0f}"

    def apply_filter(self, items):
        q = self.f_q.get().strip().lower()
        out = [n for n in items if q in n.lower()] if q else list(items)
        if self.f_hold: out = [n for n in out if self.rec(n).get("qty", 0) > 0]
        for k, (lo, hi) in self.f_rng.items():
            def ok(n):
                v = self.metric(n, k)
                if v is None: return False
                if k == "value": v = v / 1e8
                return (lo is None or v >= lo) and (hi is None or v <= hi)
            out = [n for n in out if ok(n)]
        k = self.f_sort
        if k == "name": out.sort(key=lambda n: n, reverse=not self.f_desc)
        elif k != "def":
            have = [n for n in out if self.metric(n, k) is not None]; none = [n for n in out if self.metric(n, k) is None]
            have.sort(key=lambda n: self.metric(n, k), reverse=self.f_desc); out = have + none
        return out

    def _filt_later(self):
        if self._f_job: self.root.after_cancel(self._f_job)
        self._f_job = self.root.after(200, self.rebuild_list_keep)

    def _sync_filter_ui(self):
        nm = dict((v, l) for l, v in self.SORTS)[self.f_sort]
        self.f_sort_btn.config(text=f"{nm} ▾")
        self.f_dir_btn.config(text="↓" if self.f_desc else "↑")
        self.f_rng_btn.config(fg="#a78bfa" if self.f_rng else BDO_GOLD_LIGHT, text=f"조건{'●' if self.f_rng else ''}")
        self.f_hold_btn.config(fg="#a78bfa" if self.f_hold else BDO_GOLD_LIGHT, text=f"보유{'●' if self.f_hold else ''}")

    def sort_menu(self):
        m = tk.Menu(self.root, tearoff=0, bg="#1e1c24", fg=BDO_TEXT, activebackground="#8b5cf6", activeforeground="white", bd=0, font=("Malgun Gothic", 10))
        for l, v in self.SORTS: m.add_command(label=l, command=lambda v=v: self.set_sort(v))
        b = self.f_sort_btn; m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def set_sort(self, v):
        self.f_sort = v; self._sync_filter_ui(); self.rebuild_list_keep()

    def toggle_hold(self):
        self.f_hold = not self.f_hold; self._sync_filter_ui(); self.rebuild_list_keep()

    def hold_stats(self):
        """보유 종목 집계: 투자금(평단×수량), 평가액(현재가×수량, 세후 매도 가정), 실현손익"""
        tm = self.calculate_tax_multiplier(); rows = []; inv = val = real = 0
        for n, r in self.local_db.items():
            if n.startswith("_") or not isinstance(r, dict): continue
            real += sum(int(t.get("profit") or 0) for t in r.get("trade_log", []) if t.get("type") == "sell")
            q = int(r.get("qty", 0) or 0)
            if q <= 0: continue
            avg = int(r.get("avg_price", 0) or 0); p = self.metric(n, "price") or 0
            cost = avg * q; v = int(p * q * tm); inv += cost; val += v
            rows.append((n, q, avg, p, v - cost, (v - cost) / cost * 100 if cost else 0))
        return rows, inv, val, real

    def update_hold_summary(self):
        rows, inv, val, real = self.hold_stats()
        if not rows: self.f_sum.pack_forget(); return
        pct = (val - inv) / inv * 100 if inv else 0
        self.f_sum.config(text=f"보유 {len(rows)}종 {self._big(inv)}→{self._big(val)} ({pct:+.1f}%) ▸", fg=C_UP if pct > 0 else C_DN if pct < 0 else BDO_TEXT)
        if not self.f_sum.winfo_ismapped(): self.f_sum.pack(fill="x", pady=(5, 0))

    def show_portfolio(self):
        import bdo_marketui
        rows, inv, val, real = self.hold_stats()
        win, inner = self.popup(940, 200 + 34 * max(3, min(len(rows), 12)), "◆ 내 보유 현황 ◆")
        pnl = val - inv; pct = pnl / inv * 100 if inv else 0
        top = tk.Frame(inner, bg="#17161d"); top.pack(fill="x", padx=18, pady=(6, 8))
        def card(parent, title, text, col=BDO_TEXT):
            f = tk.Frame(parent, bg="#1e1c24"); f.pack(side="left", expand=True, fill="x", padx=3)
            tk.Label(f, text=title, font=("Malgun Gothic", 9), bg="#1e1c24", fg="#8d8a99").pack(anchor="w", padx=10, pady=(6, 0))
            tk.Label(f, text=text, font=("Malgun Gothic", 12, "bold"), bg="#1e1c24", fg=col).pack(anchor="w", padx=10, pady=(0, 6))
        c = lambda v: C_UP if v > 0 else C_DN if v < 0 else BDO_TEXT
        card(top, "총 투자금", f"{inv:,}"); card(top, "평가액(세후)", f"{val:,}")
        card(top, "평가손익", f"{pnl:+,} ({pct:+.1f}%)", c(pnl)); card(top, "실현손익(누적)", f"{real:+,}", c(real))
        box = tk.Frame(inner, bg="#1c1916"); box.pack(fill="both", expand=True, padx=18, pady=(0, 6))
        cv = tk.Canvas(box, bg="#1c1916", highlightthickness=0, bd=0)
        sb = bdo_marketui.DarkScroll(box, cv.yview); cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(0, 2), pady=4); cv.pack(side="left", fill="both", expand=True)
        g = tk.Frame(cv, bg="#1c1916"); wid = cv.create_window(0, 0, window=g, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(wid, width=e.width))
        g.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 * (e.delta // 120), "units"))
        FN = ("Malgun Gothic", 12); FH = ("Malgun Gothic", 11, "bold")
        heads = [("종목", "w", 3), ("수량", "e", 1), ("평단", "e", 2), ("손익분기", "e", 2), ("현재가", "e", 2), ("평가손익", "e", 2), ("수익률", "e", 1)]
        for ci, (h, a, wt) in enumerate(heads):
            g.grid_columnconfigure(ci, weight=wt, uniform="pf")
            tk.Label(g, text=h, font=FH, bg="#1c1916", fg=BDO_GOLD_LIGHT, anchor=a).grid(row=0, column=ci, sticky="ew", padx=10, pady=(8, 6))
        if not rows: tk.Label(g, text="보유 중인 종목이 없습니다.", font=FN, bg="#1c1916", fg="#8d8a99").grid(row=1, column=0, columnspan=7, pady=24)
        for ri, (n, q, avg, p, pl, pc) in enumerate(sorted(rows, key=lambda r: -abs(r[4])), 1):
            col = C_UP if pl > 0 else C_DN if pl < 0 else BDO_TEXT
            vals = [(n, "w", BDO_TEXT), (f"{q:,}", "e", BDO_TEXT), (f"{avg:,}", "e", BDO_TEXT), (f"{self.breakeven(avg):,}", "e", "#d6ad5e"), (f"{p:,}", "e", BDO_TEXT), (f"{pl:+,}", "e", col), (f"{pc:+.1f}%", "e", col)]
            for ci, (t, a, fg) in enumerate(vals):
                tk.Label(g, text=t, font=FN, bg="#1c1916", fg=fg, anchor=a).grid(row=ri, column=ci, sticky="ew", padx=10, pady=4)

    def toggle_dir(self):
        self.f_desc = not self.f_desc; self._sync_filter_ui(); self.rebuild_list_keep()

    def range_dialog(self):
        rows = [("price", "현재가 (원)"), ("d1", "24시간 (%)"), ("d7", "7일 (%)"), ("stock", "재고 (개)"), ("value", "일 거래대금 (억)")]
        w = tk.Toplevel(self.root); w.title("관심종목 조건"); w.configure(bg=BDO_PANEL_BG); w.transient(self.root); w.resizable(False, False)
        w.geometry(f"+{self.root.winfo_x() + 120}+{self.root.winfo_y() + 220}")
        tk.Label(w, text="비워 두면 제한 없음", font=("Malgun Gothic", 9), bg=BDO_PANEL_BG, fg="#8d8a99").grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 4))
        ev = {}
        for i, (k, l) in enumerate(rows, 1):
            tk.Label(w, text=l, font=("Malgun Gothic", 10), bg=BDO_PANEL_BG, fg=BDO_TEXT, width=14, anchor="w").grid(row=i, column=0, padx=(14, 6), pady=3)
            lo, hi = self.f_rng.get(k, (None, None)); pair = []
            for j, val in enumerate((lo, hi)):
                e = tk.Entry(w, width=11, font=("Malgun Gothic", 10), bg="#17161d", fg=BDO_TEXT, insertbackground=BDO_TEXT, relief="flat", bd=4, highlightthickness=1, highlightbackground="#2f2c38", highlightcolor="#8b5cf6")
                e.grid(row=i, column=1 + j, padx=(0, 10 if j else 4), pady=3)
                if val is not None: e.insert(0, f"{val:g}")
                pair.append(e)
            ev[k] = pair
        tk.Label(w, text="최소                         최대", font=("Malgun Gothic", 8), bg=BDO_PANEL_BG, fg="#8d8a99").grid(row=len(rows) + 1, column=1, columnspan=2, sticky="w")
        def num(e):
            t = e.get().replace(",", "").strip()
            try: return float(t) if t else None
            except ValueError: return None
        def apply():
            self.f_rng = {k: (num(a), num(b)) for k, (a, b) in ev.items() if num(a) is not None or num(b) is not None}
            self._sync_filter_ui(); self.rebuild_list_keep(); w.destroy()
        def reset():
            self.f_rng = {}; self.f_q.set(""); self.f_sort = "def"; self.f_desc = True; self._sync_filter_ui(); self.rebuild_list_keep(); w.destroy()
        bf = tk.Frame(w, bg=BDO_PANEL_BG); bf.grid(row=len(rows) + 2, column=0, columnspan=3, pady=(8, 12))
        tk.Button(bf, text="적용", command=apply, bg="#8b5cf6", fg="white", relief="flat", font=("Malgun Gothic", 10, "bold"), padx=16, cursor="hand2").pack(side="left", padx=4)
        tk.Button(bf, text="초기화", command=reset, bg="#2a2832", fg=BDO_GOLD_LIGHT, relief="flat", font=("Malgun Gothic", 10), padx=12, cursor="hand2").pack(side="left", padx=4)

    def show_ai_reco(self):
        if self._reco_busy: return
        import bdo_market as mk, bdo_ai, bdo_marketui as mu
        self._reco_busy = True; self.bs_quote_label.config(text="히히! 네 관심종목이랑 시장을 살펴보는 중이야...")
        watch = list(self.display_items())
        wl = []
        for n in watch:
            p, c1, c7 = self.metric(n, "price"), self.metric(n, "d1"), self.metric(n, "d7")
            if p: wl.append(f"- {n}: {p:,}" + (f" (24h {c1:+.1f}%" if c1 is not None else " (24h -") + (f", 7일 {c7:+.1f}%)" if c7 is not None else ", 7일 -)"))
        def bg():
            try:
                cands = mk.reco_candidates(set(watch))
                if not cands: raise RuntimeError("후보 시세 데이터가 아직 없습니다. 잠시 뒤 다시 시도해 주세요.")
                txt, prov = bdo_ai.recommend(mk.reco_text(cands), "\n".join(wl))
                byname = {r["name"]: r for r in cands}; picks = []
                for ln in txt.split("\n"):
                    if "|" not in ln: continue
                    nm, why = ln.split("|", 1); nm = re.sub(r"^[\s\-\*\d\.\)]+", "", nm).strip().strip("*[]")
                    if nm in byname: picks.append((byname[nm], why.strip()))
                note = next((l.strip() for l in txt.split("\n") if l.strip().startswith("※")), "※ 투자 권유가 아닌 참고 의견")
                self.root.after(0, lambda: self._reco_window(picks, note, prov, mu))
            except Exception as e:
                m = str(e)[:120]; self.root.after(0, lambda: (self.bs_quote_label.config(text=f"AI 추천 실패: {m}"), setattr(self, "_reco_busy", False)))
        threading.Thread(target=bg, daemon=True).start()

    def show_convert(self):
        """가치변환: 원재료(응축된 벨의 마력 등)를 사서 변환했을 때 추가 재료비까지 뺀 이익 계산"""
        import bdo_convert as bc, bdo_market as mk
        rows = {r["id"]: r for r in mk.rows_for(bc.all_ids())}
        P = {i: (r["price"], r["stock"]) for i, r in rows.items()}
        tm = self.calculate_tax_multiplier()
        win, inner = self.popup(780, 860, "◆ 가치변환 ◆")
        top = tk.Frame(inner, bg="#17161d"); top.pack(fill="x", padx=18, pady=(4, 2))
        tk.Label(top, text="변환 횟수", font=("Malgun Gothic", 10), bg="#17161d", fg="#8d8a99").pack(side="left")
        ent = tk.Entry(top, width=7, font=("Malgun Gothic", 11, "bold"), bg="#1e1c24", fg="white", insertbackground="white", relief="flat", justify="center")
        ent.insert(0, "1"); ent.pack(side="left", padx=8, ipady=2)
        tk.Label(top, text=f"수수료 반영률 {tm:.5f} · 시세는 거래소 최근 수집값", font=("Malgun Gothic", 9), bg="#17161d", fg="#8d8a99").pack(side="right")
        body = tk.Frame(inner, bg="#17161d"); body.pack(fill="both", expand=True, padx=18, pady=4)
        FN = ("Malgun Gothic", 10); FB = ("Malgun Gothic", 10, "bold")
        def render(*_):
            for w in body.winfo_children(): w.destroy()
            try: n = max(1, min(int(ent.get().replace(",", "") or 1), 100000))
            except ValueError: n = 1
            for c in bc.CONVERSIONS:
                hold = None
                rec = self.local_db.get(bc.NAMES[c["base"][0]]) if isinstance(self.local_db, dict) else None
                if isinstance(rec, dict) and rec.get("qty", 0) > 0: hold = (int(rec["qty"]), int(rec.get("avg_price", 0) or 0))
                r = bc.compute(c, P, tm, n, hold)
                card = tk.Frame(body, bg="#1c1916"); card.pack(fill="x", pady=5)
                tk.Label(card, text=f"{c['name']}   ({c['how']})", font=("Malgun Gothic", 12, "bold"), bg="#1c1916", fg=BDO_GOLD_LIGHT).pack(anchor="w", padx=12, pady=(8, 2))
                g = tk.Frame(card, bg="#1c1916"); g.pack(fill="x", padx=12)
                g.grid_columnconfigure(0, weight=1)
                def line(ri, a, b, fg=BDO_TEXT, font=FN):
                    tk.Label(g, text=a, font=font, bg="#1c1916", fg=fg, anchor="w").grid(row=ri, column=0, sticky="ew", pady=1)
                    tk.Label(g, text=b, font=font, bg="#1c1916", fg=fg, anchor="e").grid(row=ri, column=1, sticky="e", pady=1, padx=(10, 0))
                ri = 0
                for x in r["rows"]:
                    warn = x["id"] in r["short"]
                    st = "" if x["stock"] is None else f"  (재고 {x['stock']:,}{' · 부족!' if warn else ''})"
                    nm = "시세 없음" if not x["price"] else f"{x['price']:,} × {x['qty']:,} = {x['sub']:,}"
                    line(ri, f"{x['kind']}: {x['name']}{st}", nm, "#ff8b6b" if warn or not x["price"] else BDO_TEXT); ri += 1
                line(ri, "총 원가", f"{r['total']:,}", font=FB); ri += 1
                line(ri, f"결과: {r['out_name']} 판매가 × {n:,}", f"{r['out_price']:,} × {n:,} = {r['gross']:,}"); ri += 1
                line(ri, "세후 판매액(수수료 반영)", f"{r['net']:,}"); ri += 1
                line(ri, "가치 상승 (결과 − 원재료, 세전)", f"{r['gain']:+,}", C_UP if r["gain"] > 0 else C_DN); ri += 1
                line(ri, "추가 재료비 차감 후 순이익 (세전)", f"{r['profit_gross']:+,}", C_UP if r["profit_gross"] > 0 else C_DN); ri += 1
                line(ri, f"순이익 (세후)  수익률 {r['roi']:+.1f}%", f"{r['profit']:+,}", C_UP if r["profit"] > 0 else C_DN, FB); ri += 1
                line(ri, "손익분기 판매가 (결과 1개당, 세후)", f"{r['be']:,}", "#d6ad5e"); ri += 1
                if r["own"]: line(ri, f"내 보유 원재료 평단({r['own']['avg']:,}) 기준 순이익 (세후)", f"{r['own']['profit']:+,}", C_UP if r["own"]["profit"] > 0 else C_DN); ri += 1
                if r["missing"]: tk.Label(card, text="⚠ 일부 시세가 없어 계산이 정확하지 않습니다.", font=("Malgun Gothic", 9), bg="#1c1916", fg="#ff8b6b").pack(anchor="w", padx=12)
                tk.Frame(card, bg="#1c1916", height=8).pack()
        tk.Button(top, text="계산", command=render, bg="#8b5cf6", fg="white", relief="flat", font=("Malgun Gothic", 10, "bold"), padx=12, cursor="hand2").pack(side="left")
        ent.bind("<Return>", render); render()

    def show_ai_plan(self):
        """관심종목 매매 제안: 3개월 추이 + 보유 + (저장된) 연구소 소식 -> 무엇을/얼마나/얼마에"""
        if getattr(self, "_plan_busy", False): return
        import bdo_plan as bp, bdo_ai, bdo_marketui as mu
        from tkinter import simpledialog
        cfg = core.load_cfg(); last = cfg.get("ai_budget")
        ans = simpledialog.askstring("AI 매매 제안", "이번에 쓸 수 있는 투자 예산을 입력하세요.\n(예: 5억, 3000만, 1.5억)", initialvalue=bp.short(last).replace("-", "") if last else "", parent=self.root)
        if ans is None: return
        budget = bp.parse_money(ans)
        if not budget: messagebox.showinfo("AI 매매 제안", "예산을 이해하지 못했습니다. 예: 5억, 3000만"); return
        core.mutate_cfg(lambda c: c.__setitem__("ai_budget", budget))
        self._plan_busy = True; self.bs_quote_label.config(text="히히! 3개월 시세를 훑어보는 중이야...")
        tm = self.calculate_tax_multiplier(); items = []
        for n in self.display_items():
            rec = self.rec(n); cur = self.metric(n, "price")
            if not cur: continue
            sl = [x for x in rec.get("history_sales", [])[-7:] if x]
            items.append({"name": n, "cur": cur, "d1": self.metric(n, "d1"), "d7": self.metric(n, "d7"), "tr": bp.trend(rec.get("history_price", []), cur),
                          "stock": self.metric(n, "stock"), "sales": sum(sl) / len(sl) if sl else None,
                          "qty": int(rec.get("qty", 0) or 0), "avg": int(rec.get("avg_price", 0) or 0)})
        research = (cfg.get("ai_cache") or {}).get("result", "")
        used = {}
        def mk(t):
            sy, us, mx, use = bp.build(items, research, budget, tm, t); used["items"] = use; return sy, us, mx
        def bg():
            try:
                if not items: raise RuntimeError("시세가 있는 관심종목이 없습니다.")
                txt, prov, _t = bdo_ai.ask_tiered(mk, 3, temp=0.6)
                plans, note = bp.parse(txt, used["items"], budget, tm)
                self.root.after(0, lambda: self._plan_window(plans, note, prov, budget, mu))
            except Exception as e:
                m = str(e)[:120]; self.root.after(0, lambda: (self.bs_quote_label.config(text=f"AI 매매 제안 실패: {m}"), setattr(self, "_plan_busy", False)))
        threading.Thread(target=bg, daemon=True).start()

    def _plan_window(self, plans, note, prov, budget, mu):
        self._plan_busy = False
        self.bs_quote_label.config(text=f"히히! 매매 제안 {len(plans)}건 가져왔어! ({prov})")
        if not plans: messagebox.showinfo("AI 매매 제안", "제안을 만들지 못했습니다. 잠시 뒤 다시 시도해 주세요."); return
        spend = sum(p["cost"] for p in plans)
        win, b, _ = mu.shell(self.root, 620, 170 + 112 * len(plans), "✦ AI 매매 제안")
        tk.Label(b, text=f"예산 {budget:,} 중 매수 합계 {spend:,} 은화", font=("Malgun Gothic", 10, "bold"), bg=mu.BG, fg=mu.GOLD).pack(pady=(4, 2))
        col = {"매수": "#2e7d5b", "매도": "#a8452f", "관망": "#4b4a55"}
        for p in plans:
            fr = tk.Frame(b, bg=mu.SURF); fr.pack(fill="x", padx=16, pady=4)
            top = tk.Frame(fr, bg=mu.SURF); top.pack(fill="x", padx=12, pady=(8, 0))
            tk.Label(top, text=p["name"], font=("Malgun Gothic", 12, "bold"), bg=mu.SURF, fg=mu.GOLD).pack(side="left")
            tk.Label(top, text=f" {p['act']} ", font=("Malgun Gothic", 10, "bold"), bg=col[p["act"]], fg="white").pack(side="left", padx=10)
            if p["act"] != "관망":
                d = (p["price"] / p["cur"] - 1) * 100 if p["cur"] else 0
                tk.Label(fr, text=f"{p['qty']:,}개 × {p['price']:,}  (현재가 {p['cur']:,} 대비 {d:+.1f}%)  = {p['qty'] * p['price']:,}", font=("Malgun Gothic", 10), bg=mu.SURF, fg=mu.TEXT, anchor="w").pack(fill="x", padx=12, pady=(2, 0))
            if p["loss"]: tk.Label(fr, text=f"⚠ 손익분기({p['be']:,}) 아래 매도 = 손절", font=("Malgun Gothic", 9, "bold"), bg=mu.SURF, fg="#ff8b6b", anchor="w").pack(fill="x", padx=12)
            tk.Label(fr, text=p["why"], font=("Malgun Gothic", 10), bg=mu.SURF, fg=mu.MUT, wraplength=540, justify="left", anchor="w").pack(fill="x", padx=12, pady=(2, 8))
        tk.Label(b, text=note + " · 거래량·예산·보유수량은 코드로 한 번 더 걸러낸 값입니다.", font=("Malgun Gothic", 9), bg=mu.BG, fg=mu.MUT, wraplength=560).pack(pady=(6, 0))

    def _reco_window(self, picks, note, prov, mu):
        self._reco_busy = False
        self.bs_quote_label.config(text=f"히히! 추천 {len(picks)}개 골라 왔어! ({prov})")
        if not picks: messagebox.showinfo("AI 추천", "추천할 만한 후보를 고르지 못했습니다. 잠시 뒤 다시 시도해 주세요."); return
        win, b, _ = mu.shell(self.root, 560, 120 + 92 * len(picks), "✦ AI 관심종목 추천")
        for r, why in picks:
            fr = tk.Frame(b, bg=mu.SURF); fr.pack(fill="x", padx=16, pady=4)
            top = tk.Frame(fr, bg=mu.SURF); top.pack(fill="x", padx=12, pady=(8, 0))
            tk.Label(top, text=r["name"], font=("Malgun Gothic", 12, "bold"), bg=mu.SURF, fg=mu.GOLD).pack(side="left")
            c1 = f"24h {r['ch1']:+.1f}%" if r["ch1"] is not None else ""
            tk.Label(top, text=f"{r['price']:,}  {c1}", font=("Malgun Gothic", 9), bg=mu.SURF, fg=mu.MUT).pack(side="left", padx=10)
            btn = tk.Label(top, text="＋ 추가", font=("Malgun Gothic", 9, "bold"), bg="#8b5cf6", fg="white", cursor="hand2", padx=10, pady=2); btn.pack(side="right")
            def add(e, r=r, btn=btn):
                if btn.cget("text") != "＋ 추가": return
                btn.config(text="추가 중...", bg="#2a2832")
                def job():
                    ok, msg = self.add_watch_item(r["id"], r["name"])
                    self.root.after(0, lambda: btn.config(text="추가됨" if ok else "실패", bg="#2a2832", cursor="arrow"))
                threading.Thread(target=job, daemon=True).start()
            btn.bind("<Button-1>", add)
            tk.Label(fr, text=why, font=("Malgun Gothic", 10), bg=mu.SURF, fg=mu.TEXT, wraplength=490, justify="left", anchor="w").pack(fill="x", padx=12, pady=(2, 8))
        tk.Label(b, text=note, font=("Malgun Gothic", 9), bg=mu.BG, fg=mu.MUT).pack(pady=(6, 0))

    def rebuild_list_keep(self):
        self.build_item_list(self.shown_items(), keep=self.current_item)
        self.update_ticker(); self.update_hold_summary()

    def init_market_data(self):
        self.reload_db()
        self.rebuild_list_keep()          # 저장된 데이터로 즉시 화면 표시
        self.update_status()
        self.refresh_market()             # 이후 백그라운드에서 최신화
        self.root.after(5000, self.sync_watch_loop)

    def refresh_market(self):
        if self.refreshing: return
        self.refreshing = True
        self.status_lbl.config(text="📡 시세 갱신 중...", fg="#ffff44")
        def job():
            try: ok, fail = core.run_update()
            except Exception as e:
                core.log(f"앱 갱신 예외: {e!r}"); ok, fail = 0, [str(e)[:60]]
            self.root.after(0, lambda: self.after_refresh(ok, fail))
        threading.Thread(target=job, daemon=True).start()

    def after_refresh(self, ok, fail):
        self.refreshing = False
        self.reload_db(); self.rebuild_list_keep(); self.update_status()
        self.root.after(600000, self.refresh_market)      # 앱이 켜져 있는 동안 10분마다 자체 갱신

    def sync_watch_loop(self):
        """웹앱 등 다른 기기에서 바꾼 관심종목을 1분마다 가져온다"""
        def job():
            if core.watch_pull() and not self.refreshing:
                self.root.after(0, self.refresh_market)
            if core.trades_sync(): self.root.after(0, self.after_trades_sync)
        threading.Thread(target=job, daemon=True).start()
        self.root.after(60000, self.sync_watch_loop)

    def after_trades_sync(self):
        """다른 기기의 거래가 합쳐졌을 때 화면 갱신"""
        self.reload_db(); self.rebuild_list_keep(); self.update_info_panel()

    def after_trades_sync_ui(self):
        self.root.after(0, self.after_trades_sync)

    def watch_db(self):
        """백그라운드 수집기가 DB를 갱신하면 화면에 자동 반영"""
        try:
            if not self.refreshing and core.db_mtime() != self.db_seen:
                self.reload_db(); self.rebuild_list_keep(); self.update_status()
        except Exception: pass
        self.root.after(30000, self.watch_db)

    def update_status(self):
        m = self.local_db.get("_meta", {})
        try:
            dt = datetime.fromisoformat(m.get("last_fetch", "")); age = (datetime.now() - dt).total_seconds() / 3600
            ts = dt.strftime("%m-%d %H:%M")
        except Exception: age, ts = 999, "없음"
        if age > 26: txt, col = f"🔴 자동수집 중단 의심 (마지막 {ts})", "#ff4444"
        elif m.get("last_fail"): txt, col = f"🟡 일부 실패 {len(m['last_fail'])}종 · 마지막 {ts}", "#ffcc44"
        else: txt, col = f"🟢 자동수집 정상 · 마지막 {ts}", "#44ff44"
        self.status_lbl.config(text=txt, fg=col)

    def update_ticker(self):
        parts = []
        for n in self.display_items():
            hp = [p for p in self.rec(n).get("history_price", []) if p]
            if len(hp) >= 2 and hp[-2]:
                c = (hp[-1] - hp[-2]) / hp[-2] * 100
                parts.append(f"{n} {hp[-1]:,} ({'▲' if c > 0 else '▼' if c < 0 else '-'}{abs(c):.1f}%)")
        self.ticker_canvas.itemconfig(self.ticker_text, text="📈 " + "   |   ".join(parts) if parts else "📡 시세 데이터 수집 중...")

    # UI 빌드 (디자인 100% 동일)
    # ==========================================
    def setup_ui(self):
        self.validate_comma_cmd = (self.root.register(self.validate_comma_input), '%P', '%W')

        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Dark.TCombobox", 
                        fieldbackground="#17161d", background="#2f2c38", foreground="white", 
                        arrowcolor=BDO_GOLD_LIGHT, bordercolor=BDO_BORDER, lightcolor=BDO_BORDER, darkcolor=BDO_BORDER)
        style.map("Dark.TCombobox",
                  fieldbackground=[('readonly', '#11100f')], background=[('readonly', '#3a3126')],
                  foreground=[('readonly', 'white')], selectbackground=[('readonly', '#11100f')],
                  selectforeground=[('readonly', 'white')])
        
        self.root.option_add('*TCombobox*Listbox.background', '#1c1916')
        self.root.option_add('*TCombobox*Listbox.foreground', BDO_GOLD_LIGHT)
        self.root.option_add('*TCombobox*Listbox.selectBackground', '#3a3126')
        self.root.option_add('*TCombobox*Listbox.selectForeground', 'white')

        self.title_bar = tk.Frame(self.main_container, bg="#111016", relief="flat", bd=0)
        self.title_bar.pack(side="top", fill="x")

        self.title_label = tk.Label(self.title_bar, text=" ◆ BDO 흑정령의 암시장", font=("Malgun Gothic", 12, "bold"), bg="#111016", fg=BDO_GOLD_LIGHT)
        self.title_label.pack(side="left", pady=5, padx=10)
        
        self.api_frame = tk.Frame(self.title_bar, bg="#111016")
        self.api_frame.pack(side="left", fill="x", expand=True, padx=20)
        
        self.status_lbl = tk.Label(self.api_frame, text="📡 시스템 로드 중...", font=("Malgun Gothic", 10, "bold"), bg="#111016", fg="#aaaaaa")
        self.status_lbl.pack(side="right", padx=10)

        self.close_btn = tk.Button(self.title_bar, text=" ✕ ", bg="#111016", fg=BDO_GOLD_LIGHT, font=("Malgun Gothic", 12, "bold"), bd=0, activebackground="#ff3b3b", activeforeground="white", cursor="hand2", command=self.close_app)
        self.close_btn.pack(side="right", padx=5, pady=2)
        self.max_btn = tk.Button(self.title_bar, text=" □ ", bg="#111016", fg=BDO_GOLD_LIGHT, font=("Malgun Gothic", 12, "bold"), bd=0, activebackground=BDO_BORDER, activeforeground="white", cursor="hand2", command=self.toggle_maximize)
        self.max_btn.pack(side="right", padx=2, pady=2)
        self.min_btn = tk.Button(self.title_bar, text=" ─ ", bg="#111016", fg=BDO_GOLD_LIGHT, font=("Malgun Gothic", 12, "bold"), bd=0, activebackground=BDO_BORDER, activeforeground="white", cursor="hand2", command=self.minimize_app)
        self.min_btn.pack(side="right", padx=2, pady=2)

        for w in [self.title_bar, self.title_label, self.api_frame]:
            w.bind("<ButtonPress-1>", self.start_move)
            w.bind("<B1-Motion>", self.do_move)

        self.ticker_canvas = tk.Canvas(self.main_container, height=28, bg="#111016", highlightthickness=0)
        self.ticker_canvas.pack(side="bottom", fill="x", pady=0)
        self.ticker_text = self.ticker_canvas.create_text(1450, 14, text="📡 시세 불러오는 중...", fill=BDO_GOLD_LIGHT, font=("Malgun Gothic", 11, "bold"), anchor="w", tags="ticker")
        self.ticker_x = 1450
        self.scroll_ticker()

        _rc = RCard(self.main_container, BDO_PANEL_BG, BDO_BG, 14); _rc.pack(side="top", fill="x", padx=10, pady=(8, 4))
        self.top_panel = _rc.inner
        
        self.bs_dialog_frame = tk.Frame(self.top_panel, bg=BDO_PANEL_BG)
        self.bs_dialog_frame.pack(fill="x", padx=10, pady=6)
        try:
            img = Image.open(core.asset("흑정령.webp")).resize((S(38), S(38)), Image.Resampling.LANCZOS)
            self.images['bs_main'] = ImageTk.PhotoImage(img)
            self._bs_icon_lbl = tk.Label(self.bs_dialog_frame, image=self.images['bs_main'], bg=BDO_PANEL_BG); self._bs_icon_lbl.pack(side="left", padx=(0, 15))
        except:
            tk.Label(self.bs_dialog_frame, text="🔮", font=("Malgun Gothic", 28), bg=BDO_PANEL_BG, fg=BDO_PURPLE).pack(side="left")

        self.bs_quote_label = tk.Label(self.bs_dialog_frame, text="히히! 파트너, 나만의 암시장에 온 걸 환영해!", font=("Malgun Gothic", 12, "bold"), bg=BDO_PANEL_BG, fg=BDO_PURPLE, justify="left", wraplength=700)
        self.bs_quote_label.pack(side="left")

        self.analyze_btn = tk.Button(self.bs_dialog_frame, text=" ✦ 최신 연구소 소식 분석 ", font=("Malgun Gothic", 12, "bold"), bg="#000000", fg=BDO_GOLD_LIGHT, activebackground=BDO_BORDER, activeforeground="white", relief="flat", cursor="hand2", command=self.start_manual_analysis)
        self.analyze_btn.pack(side="right", padx=(2, 10))
        tk.Button(self.bs_dialog_frame, text=" ↻ ", font=("Malgun Gothic", 12, "bold"), bg="#000000", fg=BDO_GOLD_LIGHT, activebackground=BDO_BORDER, activeforeground="white", relief="flat", cursor="hand2", command=lambda: self.start_manual_analysis(True)).pack(side="right")

        self.result_container = tk.Frame(self.top_panel, bg=BDO_PANEL_BG)
        self.result_container.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.bottom_frame = tk.Frame(self.main_container, bg=BDO_BG)
        self.bottom_frame.pack(side="top", fill="both", expand=True, padx=10, pady=(0, 5))

        _rc = RCard(self.bottom_frame, BDO_PANEL_BG, BDO_BG, 14, width=330); _rc.pack(side="left", fill="y", padx=(0, 10))
        self.list_panel = _rc.inner
        tk.Label(self.list_panel, text="◆ 감시 종목 리스트", font=("Malgun Gothic", 14, "bold"), bg=BDO_PANEL_BG, fg=BDO_GOLD_LIGHT).pack(anchor="w", padx=15, pady=(8, 6))
        _rcb = RCard(self.list_panel, "#8b5cf6", BDO_PANEL_BG, 12); _rcb.pack(fill="x", padx=12, pady=(0, 8))
        _ab = _rcb.inner; _ab.config(cursor="hand2")
        _t1 = tk.Label(_ab, text="＋  관심종목 추가하기", font=("Malgun Gothic", 12, "bold"), bg="#8b5cf6", fg="white", cursor="hand2"); _t1.pack(pady=(9, 0))
        _t2 = tk.Label(_ab, text="검색하거나 골라서 담아보세요", font=("Malgun Gothic", 9), bg="#8b5cf6", fg="#e6d9ff", cursor="hand2"); _t2.pack(pady=(0, 9))
        for _w in (_ab, _t1, _t2):
            _w.bind("<Button-1>", lambda e: self.show_market_window("browse"))
            _w.bind("<Enter>", lambda e: ([x.config(bg="#a78bfa") for x in (_ab, _t1, _t2)], _rcb._cv.itemconfigure("rr", fill="#a78bfa"))); _w.bind("<Leave>", lambda e: ([x.config(bg="#8b5cf6") for x in (_ab, _t1, _t2)], _rcb._cv.itemconfigure("rr", fill="#8b5cf6")))

        # ---- 관심종목 검색/정렬/조건 필터 + AI 추천
        self.f_sort, self.f_desc, self.f_rng, self._f_job, self._reco_busy, self.f_hold = "def", True, {}, None, False, False
        self.f_q = tk.StringVar(value="")
        _fb = tk.Frame(self.list_panel, bg=BDO_PANEL_BG); _fb.pack(fill="x", padx=12, pady=(0, 6))
        _eb = tk.Frame(_fb, bg="#17161d", highlightthickness=1, highlightbackground=BDO_BORDER, highlightcolor="#8b5cf6"); _eb.pack(fill="x")
        tk.Label(_eb, text="🔍", font=("Malgun Gothic", 9), bg="#17161d", fg="#8d8a99").pack(side="left", padx=(6, 0))
        tk.Entry(_eb, textvariable=self.f_q, font=("Malgun Gothic", 10), bg="#17161d", fg=BDO_TEXT, insertbackground=BDO_TEXT, relief="flat", bd=0).pack(side="left", fill="x", expand=True, padx=4, pady=4)
        self.f_q.trace_add("write", lambda *a: self._filt_later())
        _fr = tk.Frame(_fb, bg=BDO_PANEL_BG); _fr.pack(fill="x", pady=(5, 0))
        def _fbtn(txt, cmd, side="left"):
            b = tk.Label(_fr, text=txt, font=("Malgun Gothic", 9, "bold"), bg="#2a2832", fg=BDO_GOLD_LIGHT, cursor="hand2", padx=6, pady=3)
            b.pack(side=side, padx=(0, 3)); b.bind("<Button-1>", lambda e: cmd())
            b.bind("<Enter>", lambda e: b.config(bg="#3a3745")); b.bind("<Leave>", lambda e: b.config(bg="#2a2832")); return b
        self.f_sort_btn = _fbtn("기본 ▾", self.sort_menu)
        self.f_dir_btn = _fbtn("↓", self.toggle_dir)
        self.f_rng_btn = _fbtn("조건", self.range_dialog)
        self.f_hold_btn = _fbtn("보유", self.toggle_hold)
        _fbtn("✦ AI", self.show_ai_reco, "right")
        _fbtn("✦ 매매", self.show_ai_plan, "right")
        _fbtn("⇄ 가치변환", self.show_convert, "right")
        self.f_sum = tk.Label(_fb, text="", font=("Malgun Gothic", 9, "bold"), bg=BDO_PANEL_BG, fg="#8d8a99", anchor="w", cursor="hand2")
        self.f_sum.bind("<Button-1>", lambda e: self.show_portfolio())

        tk.Frame(self.list_panel, bg=BDO_BORDER, height=1).pack(fill="x", padx=5)

        _lw = tk.Frame(self.list_panel, bg=BDO_PANEL_BG); _lw.pack(fill="both", expand=True)
        self.list_canvas = tk.Canvas(_lw, bg=BDO_PANEL_BG, highlightthickness=0, bd=0)
        _sb = tk.Scrollbar(_lw, orient="vertical", command=self.list_canvas.yview, bg=BDO_BORDER, troughcolor=BDO_PANEL_BG, activebackground="#8b5cf6", relief="flat", bd=0, width=8, elementborderwidth=0)
        self.list_canvas.configure(yscrollcommand=_sb.set); _sb.pack(side="right", fill="y"); self.list_canvas.pack(side="left", fill="both", expand=True)
        self.list_container = tk.Frame(self.list_canvas, bg=BDO_PANEL_BG)
        _win = self.list_canvas.create_window((0, 0), window=self.list_container, anchor="nw")
        self.list_canvas.bind("<Configure>", lambda e: self.list_canvas.itemconfigure(_win, width=e.width))
        self.list_container.bind("<Configure>", lambda e: (self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all")), _sb.pack(side="right", fill="y") if self.list_container.winfo_reqheight() > self.list_canvas.winfo_height() else _sb.pack_forget()))
        def _wheel(e):
            if self.list_container.winfo_reqheight() > self.list_canvas.winfo_height(): self.list_canvas.yview_scroll(-1 * (e.delta // 120), "units")
        self.list_panel.bind("<Enter>", lambda e: self.root.bind_all("<MouseWheel>", _wheel))
        self.list_panel.bind("<Leave>", lambda e: self.root.unbind_all("<MouseWheel>"))
        self.item_widgets = [] 

        self.chart_area = tk.Frame(self.bottom_frame, bg=BDO_BG)
        self.chart_area.pack(side="right", fill="both", expand=True)

        self.info_panel = tk.Frame(self.chart_area, bg=BDO_BG)
        self.info_panel.pack(side="top", fill="x", pady=(0, 8))
        
        def create_info_tab(parent, title, show=True):
            _c = RCard(parent, "#25222d", BDO_BG, 12)
            if show: _c.pack(side="left", fill="both", expand=True, padx=(0, 8))
            frame = tk.Frame(_c.inner, bg="#25222d", padx=12, pady=6); frame.pack(fill="both", expand=True)
            tk.Label(frame, text=title, font=("Malgun Gothic", 10), bg="#25222d", fg="#8d8a99").pack(anchor="w")
            value_lbl = tk.Label(frame, text="-", font=("Malgun Gothic", 15, "bold"), bg="#25222d", fg="white")
            value_lbl.pack(anchor="w", pady=(2, 0))
            return value_lbl

        self.lbl_info_curr = create_info_tab(self.info_panel, "현재 가격")
        self.lbl_info_stock = create_info_tab(self.info_panel, "거래소 재고")
        self.lbl_info_last = create_info_tab(self.info_panel, "최근 거래가", show=False)
        self.lbl_info_week = create_info_tab(self.info_panel, "주간 변동(%)")
        self.lbl_info_month = create_info_tab(self.info_panel, "월간 변동(%)")

        _rc = RCard(self.chart_area, BDO_PANEL_BG, BDO_BG, 14); _rc.pack(side="bottom", fill="both", expand=True)
        self.chart_panel = _rc.inner
        
        self.chart_header = tk.Frame(self.chart_panel, bg=BDO_PANEL_BG)
        self.chart_header.pack(fill="x", padx=10, pady=8)
        
        tk.Label(self.chart_header, text="◆ 암시장 차트", font=("Malgun Gothic", 13, "bold"), bg=BDO_PANEL_BG, fg=BDO_GOLD_LIGHT).pack(side="left")
        self.lbl_my_portfolio = tk.Label(self.chart_header, text="[보유 평단: 0 은화 | 수량: 0 개]", font=("Malgun Gothic", 11, "bold"), bg=BDO_PANEL_BG, fg=C_SALES)
        self.lbl_my_portfolio.pack(side="left", padx=15)

        P = BDO_PANEL_BG; C2 = "#25222d"; MUTC = "#8d8a99"
        # 헤더 오른쪽: 시장 순위 / 거래내역 (+ 새 버전 알림)
        self.hdr_actions = tk.Frame(self.chart_header, bg=P); self.hdr_actions.pack(side="right", before=self.chart_header.winfo_children()[0])
        def pill(parent, text, cmd, bg="#2a2832", fg=BDO_GOLD_LIGHT):
            rc = RCard(parent, bg, P, 8); rc.pack(side="left", padx=(6, 0))
            l = tk.Label(rc.inner, text=text, font=("Malgun Gothic", 10, "bold"), bg=bg, fg=fg, padx=12, pady=5, cursor="hand2"); l.pack(); l.bind("<Button-1>", lambda e: cmd()); return l
        self.chart_days = 120
        _tabs = tk.Frame(self.hdr_actions, bg="#2a2832"); _tabs.pack(side="left", padx=(0, 6)); self._tab_lbls = {}
        def set_days(d):
            self.chart_days = d
            for k, l in self._tab_lbls.items(): l.config(bg="#8b5cf6" if k == d else "#2a2832", fg="white" if k == d else "#8d8a99")
            self.draw_chart()
        for _d in (30, 60, 120):
            _l = tk.Label(_tabs, text=f"{_d}일", font=("Malgun Gothic", 10, "bold"), padx=10, pady=5, cursor="hand2"); _l.pack(side="left"); _l.bind("<Button-1>", lambda e, d=_d: set_days(d)); self._tab_lbls[_d] = _l
        set_days_init = lambda: [l.config(bg="#8b5cf6" if k == 120 else "#2a2832", fg="white" if k == 120 else "#8d8a99") for k, l in self._tab_lbls.items()]
        set_days_init()
        pill(self.hdr_actions, "시장 순위", self.show_market_window)
        pill(self.hdr_actions, "거래내역", self.show_trade_log)
        # 컨트롤 카드 3개: 넓으면 가로 3칸, 좁으면 세로로 쌓임
        _tg = tk.Label(self.chart_panel, text="▸  거래 도구 (밸류 · 매수/매도 · 가격 알림)", font=("Malgun Gothic", 10, "bold"), bg=P, fg="#8d8a99", cursor="hand2", anchor="w")
        _tg.pack(fill="x", padx=14, pady=(0, 6))
        card = tk.Frame(self.chart_panel, bg=P); secs = []
        def toggle_tools(e=None):
            if card.winfo_manager(): card.pack_forget(); _tg.config(text="▸  거래 도구 (밸류 · 매수/매도 · 가격 알림)", fg="#8d8a99")
            else: card.pack(fill="x", padx=10, pady=(0, 8), after=_tg); _tg.config(text="▾  거래 도구 (밸류 · 매수/매도 · 가격 알림)", fg=BDO_GOLD_LIGHT)
        _tg.bind("<Button-1>", toggle_tools)
        def sec(title):
            f = tk.Frame(card, bg=C2, highlightbackground=BDO_BORDER, highlightthickness=1)
            tk.Label(f, text=title, font=("Malgun Gothic", 9, "bold"), bg=C2, fg=MUTC).pack(anchor="w", padx=12, pady=(7, 0))
            r = tk.Frame(f, bg=C2); r.pack(fill="x", padx=12, pady=(3, 9)); secs.append(f); return r
        def relayout(e=None):
            W = card.winfo_width()
            if W < 50: return
            n = 3 if W >= 1250 else 2 if W >= 820 else 1
            for f in secs: f.grid_forget()
            for i, f in enumerate(secs):
                rr_, cc = i // n, i % n
                f.grid(row=rr_, column=cc, columnspan=2 if (n == 2 and i == 2) else 1, sticky="nsew", padx=(0 if cc == 0 else 8, 0), pady=(0 if rr_ == 0 else 8, 0))
            for c in range(3): card.grid_columnconfigure(c, weight=1 if c < n else 0, uniform="cc" if n == 3 else "")
        card.bind("<Configure>", relayout)
        def ent(parent, var, w, font=11):
            e = tk.Entry(parent, textvariable=var, width=w, bg="#17161d", fg=BDO_GOLD_LIGHT, font=("Malgun Gothic", font, "bold"), insertbackground="white", relief="flat", highlightbackground=BDO_BORDER, highlightthickness=1)
            return e
        def btn(parent, text, cmd, bg, fg="white"):
            l = tk.Label(parent, text=text, font=("Malgun Gothic", 10, "bold"), bg=bg, fg=fg, padx=14, pady=4, cursor="hand2"); l.bind("<Button-1>", lambda e: cmd()); return l
        r = sec("밸류 패키지")
        tk.Checkbutton(r, text="적용", variable=self.vp_var, bg=C2, fg=BDO_TEXT, selectcolor="#17161d", activebackground=C2, activeforeground="white", font=("Malgun Gothic", 10)).pack(side="left", padx=(0, 8))
        tk.Label(r, text="명성", font=("Malgun Gothic", 10), bg=C2, fg=BDO_TEXT).pack(side="left", padx=(0, 4))
        self.fame_combo = ttk.Combobox(r, textvariable=self.fame_var, values=["1000 미만", "1000~3999", "4000~6999", "7000 이상"], state="readonly", width=10, style="Dark.TCombobox", font=("Malgun Gothic", 10))
        self.fame_combo.pack(side="left")
        r = sec("내 거래 기록")
        tk.Label(r, text="매수가", font=("Malgun Gothic", 10), bg=C2, fg=BDO_TEXT).pack(side="left")
        self.entry_price = ent(r, self.price_var, 11); self.entry_price.pack(side="left", padx=(4, 8), ipady=2)
        tk.Label(r, text="수량", font=("Malgun Gothic", 10), bg=C2, fg=BDO_TEXT).pack(side="left")
        self.entry_qty = ent(r, self.qty_var, 6); self.entry_qty.pack(side="left", padx=(4, 10), ipady=2)
        btn(r, "매수", self.apply_purchase, "#2f2c38").pack(side="left", padx=(0, 4)); btn(r, "매도", self.show_sell_confirm_dialog, "#5c2e2e").pack(side="left")
        r = sec("가격 알림")
        self.lbl_alert = tk.Label(r, text="🔔 알림 없음", font=("Malgun Gothic", 10, "bold"), bg=C2, fg="#666666"); self.lbl_alert.pack(side="left", padx=(0, 8))
        self.alert_price_var = tk.StringVar(); self.alert_op_var = tk.StringVar(value="이상")
        ent(r, self.alert_price_var, 11, 10).pack(side="left", ipady=2)
        ttk.Combobox(r, textvariable=self.alert_op_var, values=["이상", "이하"], state="readonly", width=4, style="Dark.TCombobox", font=("Malgun Gothic", 10)).pack(side="left", padx=(4, 8))
        btn(r, "설정", self.set_alert, "#2f2c38").pack(side="left", padx=(0, 4)); btn(r, "해제", self.clear_alert, "#2a2832", BDO_TEXT).pack(side="left")
        tk.Frame(self.chart_panel, bg=BDO_BORDER, height=1).pack(fill="x", padx=5)

        self.fig, (self.ax_price, self.ax_stock, self.ax_sales) = plt.subplots(
            nrows=3, ncols=1, figsize=(8, 7), facecolor=BDO_PANEL_BG, sharex=True,
            gridspec_kw={'height_ratios': [3, 1, 1]}
        )
        
        for ax in [self.ax_price, self.ax_stock, self.ax_sales]:
            ax.set_facecolor('#11100f')
            ax.tick_params(colors=BDO_TEXT, labelsize=9)
            for spine in ax.spines.values(): spine.set_visible(False)
            ax.grid(True, color='#2a2a2a', linestyle=':', linewidth=0.5)
        
        plt.setp(self.ax_price.get_xticklabels(), visible=False)
        plt.setp(self.ax_stock.get_xticklabels(), visible=False)
        self.fig.subplots_adjust(hspace=0.15, left=0.08, right=0.98, top=0.95, bottom=0.08) 
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_panel)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=5)

        self.vlines = [ax.axvline(x=0, color='#aaaaaa', linestyle='-', linewidth=0.8, alpha=0) for ax in [self.ax_price, self.ax_stock, self.ax_sales]]
        self.hline_p = self.ax_price.axhline(y=0, color='#aaaaaa', linestyle='-', linewidth=0.8, alpha=0)
        self.annot = self.ax_price.annotate("", xy=(0,0), xytext=(0,0), textcoords="offset points", bbox=dict(boxstyle="round4,pad=0.6", fc="#151311", ec=BDO_GOLD_DARK, lw=1, alpha=0.95), color="white", fontname="Malgun Gothic", fontsize=11, zorder=100)
        self.annot.set_visible(False)
        
        self.fig.canvas.mpl_connect("motion_notify_event", self.on_graph_hover)
        self.init_window_extras()

    def scroll_ticker(self):
        self.ticker_x -= 1.5 * dpi.F
        bb = self.ticker_canvas.bbox(self.ticker_text)
        if bb and bb[2] < 0: self.ticker_x = max(self.ticker_canvas.winfo_width(), 800)
        self.ticker_canvas.coords(self.ticker_text, self.ticker_x, max(14, int(self.ticker_canvas.winfo_height() / 2)))
        self.root.after(20, self.scroll_ticker)

    def format_price(self, *args):
        val = self.price_var.get().replace(',', ''); self.price_var.set(f"{int(val):,}" if val.isdigit() else (self.price_var.get()[:-1] if val else ""))
    def format_qty(self, *args):
        val = self.qty_var.get().replace(',', ''); self.qty_var.set(f"{int(val):,}" if val.isdigit() else (self.qty_var.get()[:-1] if val else ""))
    def validate_comma_input(self, p, w): return True 

    def num_formatter(self, x, pos):
        if x >= 100000000: return f"{x/100000000:.1f}억"
        elif x >= 10000: return f"{int(x/10000)}만"
        elif x >= 1000: return f"{int(x/1000)}K"
        else: return f"{int(x)}"

    def update_info_panel(self):
        db_rec = self.rec()
        h_p = db_rec.get("history_price", [])
        lv = db_rec.get("live", {})
        curr_p = lv.get("price") or (h_p[-1] if h_p else 0)
        hs = [s for s in db_rec.get("history_stock", []) if s is not None]
        curr_s = lv["stock"] if "stock" in lv else (hs[-1] if hs else 0)
        curr_l = lv.get("last_sold", 0)

        def set_val(lbl, val, unit=" 은화", color="white"): lbl.config(text=f"{val}{unit}", fg=color)

        if curr_p > 0: set_val(self.lbl_info_curr, f"{curr_p:,}", color=BDO_GOLD_LIGHT)
        else: set_val(self.lbl_info_curr, "데이터 없음", unit="", color="#555555")
        set_val(self.lbl_info_stock, f"{curr_s:,}", unit=" 개")
        set_val(self.lbl_info_last, f"{curr_l:,}" if curr_l > 0 else "-")

        def calc_change(days):
            if len(h_p) < days + 1 or not h_p[-(days + 1)] or not curr_p: return "N/A", BDO_TEXT
            past_price = h_p[-(days + 1)]
            change = ((curr_p - past_price) / past_price) * 100
            color = C_UP if change > 0 else (C_DN if change < 0 else BDO_TEXT)
            return f"{'+' if change > 0 else ''}{change:.2f}%", color

        v, c = calc_change(7); set_val(self.lbl_info_week, v, unit="", color=c)
        v, c = calc_change(30); set_val(self.lbl_info_month, v, unit="", color=c)

        avg = db_rec.get("avg_price", 0); qty = db_rec.get("qty", 0)
        if qty > 0:
            pnl = int(curr_p * qty * self.calculate_tax_multiplier()) - avg * qty if curr_p else 0   # 수수료(세후) 반영
            self.lbl_my_portfolio.config(text=f"[보유 평단: {avg:,} 은화 | 손익분기: {self.breakeven(avg):,} | 수량: {qty:,} 개 | 평가손익(세후): {'+' if pnl > 0 else ''}{int(pnl):,}]",
                                         fg="#ffff44" if pnl >= 0 else "#8b5cf6")
        else:
            self.lbl_my_portfolio.config(text="[보유 평단: 0 은화 | 수량: 0 개]", fg="#555555")
        self.refresh_alert_label()

    def build_item_list(self, items, keep=None):
        for widget in self.list_container.winfo_children(): widget.destroy()
        self.item_widgets.clear()
        if not items: tk.Label(self.list_container, text="조건에 맞는 종목이 없습니다", font=("Malgun Gothic", 10), bg=BDO_PANEL_BG, fg="#8d8a99").pack(pady=20)
        for item_name in items:
            row_frame = tk.Frame(self.list_container, bg="#1a1a1a", cursor="hand2")
            row_frame.pack(fill="x", padx=10, pady=2)
            try:
                p = core.asset(f"{item_name}.webp")
                img = Image.open(p).resize((S(28), S(28)), Image.Resampling.LANCZOS)
                self.images[item_name] = ImageTk.PhotoImage(img)
                icon_lbl = tk.Label(row_frame, image=self.images[item_name], bg="#1a1a1a")
            except Exception:
                icon_lbl = tk.Label(row_frame, text="▪", font=("Malgun Gothic", 14), bg="#1a1a1a", fg=BDO_GOLD_DARK)
            icon_lbl.pack(side="left", padx=(10, 5), pady=5)
            rec = self.rec(item_name)
            text_lbl = tk.Label(row_frame, text=("● " if rec.get("qty", 0) > 0 else "") + item_name, font=("Malgun Gothic", 12, "bold"), bg="#1a1a1a", fg=BDO_TEXT)
            text_lbl.pack(side="left")
            hp = [x for x in rec.get("history_price", []) if x]
            chg_txt, chg_col = "", BDO_TEXT
            if len(hp) >= 2 and hp[-2]:
                c = (hp[-1] - hp[-2]) / hp[-2] * 100
                chg_txt, chg_col = f"{c:+.1f}%", (C_UP if c > 0 else C_DN if c < 0 else BDO_TEXT)
            if self.f_sort in ("price", "stock", "value", "d7"):
                _v = self.metric(item_name, self.f_sort)
                if _v is not None:
                    if self.f_sort == "d7": chg_txt, chg_col = f"{_v:+.1f}%", (C_UP if _v > 0 else C_DN if _v < 0 else BDO_TEXT)
                    else: chg_txt, chg_col = self._big(_v), BDO_TEXT
            chg_lbl = tk.Label(row_frame, text=chg_txt, font=("Malgun Gothic", 10, "bold"), bg="#1a1a1a", fg=chg_col)
            chg_lbl.pack(side="right", padx=8)
            text_lbl.pack_forget(); text_lbl.config(anchor="w"); text_lbl.pack(side="left", fill="x", expand=True)      # 값이 항상 보이도록 이름이 남는 공간만 쓴다
            for w in (row_frame, icon_lbl, text_lbl, chg_lbl):
                w.bind("<Button-1>", lambda e, n=item_name: self.select_item(n))
                w.bind("<Button-3>", lambda e, n=item_name: self.item_context_menu(e, n))
            self.item_widgets.append((item_name, row_frame, icon_lbl, text_lbl, chg_lbl))
        if items: self.select_item(keep if keep in items else items[0])

    def apply_purchase(self):
        try:
            new_p = int(self.price_var.get().replace(",", "") or 0); new_q = int(self.qty_var.get().replace(",", "") or 0)
        except ValueError: return
        if new_p <= 0 or new_q <= 0: return
        name = self.current_item; res = {}
        def f(db):
            r = db.setdefault(name, core.new_rec()); core._fix_rec(r)
            tq = r["qty"] + new_q
            r["avg_price"] = int(((r["avg_price"] * r["qty"]) + (new_p * new_q)) / tq); r["qty"] = tq
            r["trade_log"].append({"t": datetime.now().isoformat(timespec="seconds"), "type": "buy", "qty": new_q, "price": new_p, "id": core.new_trade_id(), "iid": core._name_to_id(name)})
            res["avg"], res["q"] = r["avg_price"], tq
        self.local_db = core.mutate_db(f); self.db_seen = core.db_mtime(); core.trades_sync_async(self.after_trades_sync_ui)
        self.bs_quote_label.config(text=f"히히! [{name}] 매수 완료! (새 평단가: {res['avg']:,} / 총 {res['q']:,}개)")
        self.entry_price.delete(0, tk.END); self.entry_qty.delete(0, tk.END)
        self.update_info_panel(); self.draw_chart(); self.update_hold_summary()

    def _tax_changed(self):
        try: self.update_info_panel(); self.update_hold_summary()
        except Exception: pass

    def breakeven(self, avg):
        """세후(수수료 반영) 손익분기 매도가 = 평단 / 수수료 배수"""
        import math
        return math.ceil(avg / self.calculate_tax_multiplier()) if avg else 0

    def calculate_tax_multiplier(self):
        base_rate = 0.65
        bonus = 0.0
        if self.vp_var.get(): bonus += 0.30
        fame = self.fame_var.get()
        if fame == "1000~3999": bonus += 0.005
        elif fame == "4000~6999": bonus += 0.010
        elif fame == "7000 이상": bonus += 0.015
        return base_rate * (1 + bonus)

    def show_sell_confirm_dialog(self):
        db_rec = self.rec()
        held = db_rec.get("qty", 0)
        qty = held
        if self.qty_var.get().strip():
            try: qty = min(held, int(self.qty_var.get().replace(",", "")))
            except ValueError: qty = held
        if qty <= 0:
            self.bs_quote_label.config(text="파트너, 팔 물건이 하나도 없는데? 장난치지 마!")
            return

        curr_price = db_rec.get("live", {}).get("price", 0)
        if curr_price == 0:
            h_p = db_rec.get("history_price", [0])
            curr_price = h_p[-1] if h_p else 0

        confirm_win = tk.Toplevel(self.root)
        confirm_win.title("매도 확인")
        confirm_win.geometry(f"{S(400)}x{S(260)}")
        confirm_win.configure(bg="#000000") 
        confirm_win.overrideredirect(True)
        
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - (S(400) // 2)
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - (S(260) // 2)
        confirm_win.geometry(f"+{x}+{y}")
        
        inner = tk.Frame(confirm_win, bg="#17161d")
        inner.pack(fill="both", expand=True, padx=1, pady=1) 
        
        header_f = tk.Frame(inner, bg="#111016")
        header_f.pack(fill="x")
        tk.Label(header_f, text="◆ 거래소 매도 확인 ◆", font=("Malgun Gothic", 13, "bold"), bg="#111016", fg=BDO_GOLD_LIGHT).pack(pady=10)
        tk.Frame(inner, bg=BDO_BORDER, height=1).pack(fill="x", padx=15)

        msg = f"현재가 {curr_price:,} 은화에\n보유하신 [{self.current_item}] {qty:,}개를\n{'모두' if qty >= held else '(보유 ' + format(held, ',') + '개 중 일부)'} 매도하시겠습니까?"
        tk.Label(inner, text=msg, font=("Malgun Gothic", 12, "bold"), bg="#17161d", fg="white", justify="center").pack(pady=20)

        btn_frame = tk.Frame(inner, bg="#17161d")
        btn_frame.pack(pady=10)

        def on_yes():
            confirm_win.destroy()
            self.process_sell(curr_price, qty)

        tk.Button(btn_frame, text="✔ 매도", font=("Malgun Gothic", 11, "bold"), bg="#782828", fg="white", activebackground="#9b3333", activeforeground="white", width=12, relief="flat", cursor="hand2", command=on_yes).pack(side="left", padx=10)
        tk.Button(btn_frame, text="✕ 취소", font=("Malgun Gothic", 11, "bold"), bg="#2a2832", fg=BDO_TEXT, activebackground="#2f2c38", activeforeground="white", width=12, relief="flat", cursor="hand2", command=confirm_win.destroy).pack(side="left", padx=10)
        
        self.apply_rounded_corners(confirm_win)
        self.make_draggable(confirm_win)
        
        confirm_win.bind("<Escape>", lambda e: confirm_win.destroy())
        confirm_win.focus_force() 
        confirm_win.grab_set()

    def process_sell(self, curr_price, qty):
        db_rec = self.rec()
        avg_price = db_rec.get("avg_price", 0)
        
        gross_revenue = curr_price * qty
        tax_mult = self.calculate_tax_multiplier()
        net_revenue = int(gross_revenue * tax_mult) 
        
        cost = avg_price * qty
        profit = net_revenue - cost
        profit_pct = (profit / cost * 100) if cost > 0 else 0

        name = self.current_item
        def _sell(db):
            r = db[name]; r["qty"] = max(0, r["qty"] - qty)
            if r["qty"] == 0: r["avg_price"] = 0
            r["trade_log"].append({"t": datetime.now().isoformat(timespec="seconds"), "type": "sell", "qty": qty, "price": curr_price, "profit": int(profit), "id": core.new_trade_id(), "iid": core._name_to_id(name)})
        self.local_db = core.mutate_db(_sell); self.db_seen = core.db_mtime(); core.trades_sync_async(self.after_trades_sync_ui)
        self.entry_qty.delete(0, tk.END)
        self.update_info_panel() 
        self.draw_chart(); self.update_hold_summary()
        
        if profit > 0: self.bs_quote_label.config(text="킥킥... 팔았어! 달달한 수익 정산서를 확인해봐!")
        else: self.bs_quote_label.config(text="앗... 적자 매도라니. 파트너, 이번 투자는 실패야...")

        receipt_win = tk.Toplevel(self.root)
        receipt_win.title("정산 영수증")
        rw, rh = S(450), S(620)
        receipt_win.geometry(f"{rw}x{rh}")
        receipt_win.overrideredirect(True)
        
        bg_col = "#17161d" 
        receipt_win.configure(bg=bg_col)
        
        x = self.root.winfo_x() + (self.root.winfo_width() // 2) - (rw // 2)
        y = self.root.winfo_y() + (self.root.winfo_height() // 2) - (rh // 2)
        receipt_win.geometry(f"+{x}+{y}")
        
        canvas = tk.Canvas(receipt_win, bg=bg_col, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        
        paper_col = "#1a1815" 
        bd_col = "#2f2c38"    
        
        teeth = 35
        tooth_w = rw / teeth
        tooth_h = S(8)
        
        points = []
        for i in range(teeth + 1):
            x_p = i * tooth_w
            y_p = tooth_h if i % 2 == 0 else 0
            points.append((x_p, y_p))
            
        points.append((rw - 1, rh - tooth_h))
        
        for i in range(teeth, -1, -1):
            x_p = i * tooth_w
            y_p = rh - 1 if i % 2 == 0 else rh - tooth_h - 1
            points.append((x_p, y_p))
            
        points.append((0, tooth_h))
        
        canvas.create_polygon(points, fill=paper_col, outline=bd_col, width=1)

        inner = tk.Frame(canvas, bg=paper_col)
        canvas.create_window(rw//2, rh//2, window=inner, anchor="center")

        tk.Label(inner, text="🧾 거 래 소 정 산 내 역", font=("Malgun Gothic", 16, "bold"), bg=paper_col, fg=BDO_GOLD_LIGHT).pack(pady=(10, 5))
        tk.Label(inner, text=f"품목: {self.current_item}", font=("Malgun Gothic", 12), bg=paper_col, fg=BDO_PURPLE).pack()
        tk.Label(inner, text="="*40, font=("Courier", 12), bg=paper_col, fg="#555555").pack(pady=5)

        def add_row(parent, label, value, color="white", bold=False):
            f = tk.Frame(parent, bg=paper_col)
            f.pack(fill="x", padx=30, pady=4)
            font_w = "bold" if bold else "normal"
            tk.Label(f, text=label, font=("Malgun Gothic", 11), bg=paper_col, fg="#aaaaaa").pack(side="left")
            tk.Label(f, text=value, font=("Malgun Gothic", 12, font_w), bg=paper_col, fg=color).pack(side="right")

        add_row(inner, "매도 수량", f"{qty:,} 개")
        add_row(inner, "매도 단가", f"{curr_price:,} 은화")
        add_row(inner, "나의 평단가", f"{avg_price:,} 은화", color=BDO_TEXT)
        tk.Label(inner, text="-"*45, font=("Courier", 12), bg=paper_col, fg="#555555").pack(pady=5)
        
        add_row(inner, "매수 원금", f"{cost:,} 은화")
        add_row(inner, "총 판매액 (세전)", f"{gross_revenue:,} 은화")
        
        tax_str = "적용" if self.vp_var.get() else "미적용"
        add_row(inner, f"세금 적용률 (밸류 {tax_str})", f"{tax_mult*100:.2f} %", color=BDO_GOLD_DARK)
        add_row(inner, "실 수령액 (세후)", f"{net_revenue:,} 은화", color=BDO_GOLD_LIGHT, bold=True)
        tk.Label(inner, text="="*40, font=("Courier", 12), bg=paper_col, fg="#555555").pack(pady=5)

        p_color = C_UP if profit > 0 else C_DN
        sign = "+" if profit > 0 else ""
        add_row(inner, "최종 순손익", f"{sign}{profit:,} 은화", color=p_color, bold=True)
        add_row(inner, "수익률", f"{sign}{profit_pct:.2f} %", color=p_color, bold=True)

        tk.Frame(inner, bg=paper_col, height=30).pack()

        esc_hint_lbl = tk.Label(inner, text="※ ESC 키를 누르면 영수증이 닫힙니다.", font=("Malgun Gothic", 10, "bold"), bg=paper_col, fg="#888888")
        esc_hint_lbl.pack(side="bottom", pady=(20, 10))

        self.apply_rounded_corners(receipt_win)
        self.make_draggable(receipt_win) 
        self.make_draggable(canvas)
        self.make_draggable(inner)
        
        receipt_win.bind("<Escape>", lambda e: receipt_win.destroy())
        receipt_win.focus_force() 
        receipt_win.grab_set()

    def select_item(self, selected_item):
        self.current_item = selected_item
        for name, frame, icon, text, chg in self.item_widgets:
            bg_color = BDO_BORDER if name == selected_item else "#1a1a1a"
            frame.config(bg=bg_color); icon.config(bg=bg_color); chg.config(bg=bg_color)
            text.config(bg=bg_color, fg="white" if name == selected_item else BDO_TEXT)
        self.entry_price.delete(0, tk.END); self.entry_qty.delete(0, tk.END)
        self.update_info_panel()
        self.draw_chart()

    def draw_chart(self):
        db_rec = self.rec()
        dates = db_rec.get("history_dates", [])
        f = lambda a: np.array([0 if v is None else v for v in a], dtype=float)
        h_price, h_stock, h_sales = f(db_rec.get("history_price", [])), f(db_rec.get("history_stock", [])), f(db_rec.get("history_sales", []))
        my_price = db_rec.get("avg_price", 0) if db_rec.get("qty", 0) > 0 else 0
        alert = db_rec.get("alert") or {}

        for ax in [self.ax_price, self.ax_stock, self.ax_sales]: ax.clear(); ax.set_facecolor('#11100f'); ax.grid(True, color='#2a2a2a', linestyle=':', linewidth=0.5)

        if len(h_price) == 0:
            self.ax_price.text(0.5, 0.5, "시세 데이터가 아직 없습니다.\n(자동 수집 대기 중이거나 거래소 미등록 품목)", color="#ff9944", fontsize=13, ha='center', va='center', transform=self.ax_price.transAxes)
            self.vlines = []; self.hline_p = self.ax_price.axhline(y=0, alpha=0)
            self.annot = self.ax_price.annotate("", xy=(0, 0)); self.annot.set_visible(False)
            self.canvas.draw(); return

        n = len(h_price); x_dates = np.arange(1, n + 1)
        self.ax_price.plot(x_dates, h_price, color=C_PRICE, linewidth=2, marker='o', markersize=2)
        lo = max(0, n - getattr(self, "chart_days", 120))
        y_min, y_max = h_price[lo:].min(), h_price[lo:].max()
        if alert.get("price"): y_min, y_max = min(y_min, alert["price"]), max(y_max, alert["price"])
        if my_price: y_min, y_max = min(y_min, my_price), max(y_max, my_price)
        y_range = y_max - y_min if y_max > y_min else y_min * 0.1
        self.ax_price.set_ylim(y_min - y_range * 0.2, y_max + y_range * 0.2)
        self.ax_price.fill_between(x_dates, h_price, y_min - y_range, color=C_PRICE, alpha=0.05)
        if my_price: self.ax_price.axhline(y=my_price, color=BDO_TEXT, linestyle='--', linewidth=1, alpha=0.8, zorder=5)
        if alert.get("price"): self.ax_price.axhline(y=alert["price"], color="#ff9944", linestyle=':', linewidth=1.2, alpha=0.9, zorder=5)

        self.ax_stock.bar(x_dates, h_stock, color=C_STOCK, width=0.8, alpha=0.9)
        self.ax_stock.text(0.01, 0.85, "● 거래소 재고 (수집 시작일부터 기록)", color="white", fontsize=10, transform=self.ax_stock.transAxes, fontweight="bold")
        self.ax_sales.bar(x_dates, h_sales, color=C_SALES, width=0.8, alpha=0.9)
        self.ax_sales.text(0.01, 0.85, "● 일 판매량 (수집 시작일부터 기록)", color="white", fontsize=10, transform=self.ax_sales.transAxes, fontweight="bold")
        self.ax_price.text(0.01, 0.85, "● 가격", color=C_PRICE, fontsize=10, transform=self.ax_price.transAxes, fontweight="bold")

        step = max(1, (n - lo) // 8); pos = list(range(lo + 1, n + 1, step))
        self.ax_stock.set_ylim(0, max(1, h_stock[lo:].max()) * 1.15); self.ax_sales.set_ylim(0, max(1, h_sales[lo:].max()) * 1.15)
        for ax in [self.ax_price, self.ax_stock, self.ax_sales]:
            ax.set_xlim(lo + 0.5, max(2, n) + 0.5)
            ax.yaxis.set_major_formatter(ticker.FuncFormatter(self.num_formatter))
            ax.tick_params(colors=BDO_TEXT, labelsize=9)
            for sp in ax.spines.values(): sp.set_visible(False)
            ax.spines['bottom'].set_visible(True); ax.spines['bottom'].set_color(BDO_BORDER)
            ax.spines['left'].set_visible(True); ax.spines['left'].set_color(BDO_BORDER)
        self.ax_sales.set_xticks(pos); self.ax_sales.set_xticklabels([dates[p - 1][5:] for p in pos])
        self.ax_price.tick_params(labelbottom=False); self.ax_stock.tick_params(labelbottom=False)
        self.ax_sales.tick_params(labelbottom=True)

        self.vlines = [ax.axvline(x=0, color='#aaaaaa', linestyle='-', linewidth=0.8, alpha=0) for ax in [self.ax_price, self.ax_stock, self.ax_sales]]
        self.hline_p = self.ax_price.axhline(y=0, color='#aaaaaa', linestyle='-', linewidth=0.8, alpha=0)
        self.annot = self.ax_price.annotate("", xy=(0, 0), xytext=(0, 0), textcoords="offset points", bbox=dict(boxstyle="round4,pad=0.6", fc="#151311", ec=BDO_GOLD_DARK, lw=1, alpha=0.95), color="white", fontname="Malgun Gothic", fontsize=11, zorder=100)
        self.annot.set_visible(False)
        self.canvas.draw()

    def on_graph_hover(self, event):
        db_rec = self.rec(); history = db_rec.get("history_price", [])
        if not event.inaxes or len(history) < 1 or not self.vlines:
            for vl in self.vlines: vl.set_alpha(0)
            self.hline_p.set_alpha(0); self.annot.set_visible(False)
            self.fig.canvas.draw_idle()
            return
        if event.xdata is None: return
        idx = max(0, min(int(round(event.xdata)) - 1, len(history) - 1))
        x_c = idx + 1
        y_p = history[idx]
        hs, ha = db_rec.get("history_stock", []), db_rec.get("history_sales", [])
        y_st = hs[idx] if idx < len(hs) else None
        y_sa = ha[idx] if idx < len(ha) else None
        day = db_rec.get("history_dates", [""] * len(history))[idx]

        for vl in self.vlines: vl.set_xdata([x_c, x_c]); vl.set_alpha(1)
        if event.inaxes == self.ax_price: self.hline_p.set_ydata([y_p, y_p]); self.hline_p.set_alpha(1)
        else: self.hline_p.set_alpha(0)

        fmt = lambda v: f"{v:,}" if v is not None else "미수집"
        txt = f"■ {day} (D-{len(history) - x_c})\n가격: {y_p:,}\n재고: {fmt(y_st)}\n판매: {fmt(y_sa)}"
        mp, mq = db_rec.get("avg_price", 0), db_rec.get("qty", 0)
        edge_color = BDO_GOLD_DARK
        if mp > 0 and mq > 0:
            profit = int(y_p * mq * self.calculate_tax_multiplier()) - mp * mq   # 수수료(세후) 반영
            txt += f"\n\n평단: {mp:,}\n손익분기: {self.breakeven(mp):,}\n손익(세후): {'+' if profit > 0 else ''}{int(profit):,}"
            edge_color = "#d6ad5e" if profit > 0 else "#8b5cf6"

        self.annot.xy = (x_c, y_p)
        self.annot.set_text(txt)
        self.annot.get_bbox_patch().set_edgecolor(edge_color)
        # 툴팁이 차트 밖으로 넘치지 않게: 점이 오른쪽/위쪽에 가까우면 반대 방향(왼쪽/아래)으로 펼친다
        fx, fy = self.ax_price.transAxes.inverted().transform(self.ax_price.transData.transform((x_c, y_p)))
        right = fx > 0.55; up = fy > 0.5
        self.annot.set_ha("right" if right else "left"); self.annot.set_va("top" if up else "bottom")
        self.annot.xyann = (-16 if right else 16, -16 if up else 16)
        self.annot.set_visible(True)
        self.fig.canvas.draw_idle()

    # ==========================================
    # 흑정령 AI (연구소 패치노트 분석)
    # ==========================================
    def start_manual_analysis(self, force=False):
        user_key = ""
        if not (core.load_cfg().get("ai_proxy_url") or ver.AI_PROXY_URL or core.load_cfg().get("gemini_key")):
            messagebox.showwarning("AI 설정 없음", "AI 서버 주소가 설정되지 않았습니다. 관리자에게 문의하세요."); return
        self.analyze_btn.config(state=tk.DISABLED, text=" 기운 모으는 중... ")
        for w in self.result_container.winfo_children(): w.destroy()
        tk.Label(self.result_container, text="[시스템] 흑정령이 연구소를 터는 중...", bg=BDO_PANEL_BG, fg=BDO_TEXT, font=("Malgun Gothic", 12)).pack(pady=10)
        threading.Thread(target=self.run_analysis, args=(user_key, force), daemon=True).start()

    def extract_relevant(self, text, limit=9000):
        """패치노트 전문에서 거래소/아이템/수익 관련 줄만 (앞뒤 1줄 포함) 추려 토큰 절약 + 뒤쪽 내용 누락 방지"""
        kws = ["거래소", "은화", "아이템", "재료", "드롭", "획득", "보상", "사냥터", "제작", "가공", "블랙스톤", "결정",
               "파편", "카프라스", "흑결정", "기억", "수수료", "판매", "구매", "교환", "상자", "주화", "경험치",
               "요리", "연금", "조합", "삭제", "제거", "변경", "의뢰", "지급", "거래", "레시피", "숙련도", "공식 서버"]
        names = list(core.get_watch_items())
        lines = [l.strip() for l in text.split("\n") if l.strip() and re.search("[가-힣]", l)]   # 영문 중복 문단 제외
        keep = set()
        for i, l in enumerate(lines):
            if any(k in l for k in kws) or any(n in l for n in names):
                keep.update(range(max(0, i - 1), min(len(lines), i + 2)))
        out, total = [], 0
        for i in sorted(keep):
            if total + len(lines[i]) > limit: break
            out.append(lines[i]); total += len(lines[i]) + 1
        return "\n".join(out) or text[:limit]

    def market_context(self):
        rows = []
        for n in self.display_items():
            hp = [p for p in self.rec(n).get("history_price", []) if p]
            if not hp: continue
            chg = f"{(hp[-1] - hp[-8]) / hp[-8] * 100:+.1f}%" if len(hp) > 7 and hp[-8] else "N/A"
            rows.append(f"- {n}: 현재가 {hp[-1]:,}, 7일 {chg}")
        return "\n".join(rows)

    def run_analysis(self, user_key, force=False):
        base = "https://www.global-lab.playblackdesert.com"
        try:
            html = core.http_get(base + "/ko-KR/News/Notice?boardType=2", timeout=12, headers={"Referer": base + "/"}).decode("utf-8", "ignore")
            soup = BeautifulSoup(html, "html.parser")
            cands = []
            for a in soup.find_all("a", href=re.compile(r"Notice/Detail")):
                if "업데이트" in a.get_text():
                    m = re.search(r"_boardNo=(\d+)", a["href"])
                    cands.append((int(m.group(1)) if m else 0, a["href"], " ".join(a.get_text().split())))
            if not cands: raise RuntimeError("업데이트 공지를 찾지 못했습니다 (게시판 구조 변경 가능)")
            cands.sort(reverse=True)
            _, href, src_title = cands[0]
            link = href if href.startswith("http") else base + href

            cache = core.load_cfg().get("ai_cache", {})
            cached = (not force) and cache.get("url") == link and cache.get("v") == 4 and cache.get("result")
            if cached:
                resp_text = cache["result"]
            else:
                detail = core.http_get(link, timeout=12, headers={"Referer": base + "/"}).decode("utf-8", "ignore")
                dsoup = BeautifulSoup(detail, "html.parser")
                area = dsoup.select_one(".board_view_body") or dsoup.select_one(".wrap_news_content") or dsoup.select_one(".content") or dsoup.body
                text = area.get_text("\n", strip=True) if area else ""
                if len(text) < 100: raise RuntimeError("패치노트 본문을 읽지 못했습니다")
                patch = self.extract_relevant(text)

                import bdo_digest, bdo_ai
                wl = list(core.get_watch_items())
                try:
                    import bdo_recipe
                    names = [n for n, _ in bdo_recipe.mentioned(text, 60)]
                except Exception as e:
                    core.log(f"품목 탐색 실패: {e!r}"); bdo_recipe = None; names = []
                def ctx_fn(ex):
                    try: return bdo_recipe.context(ex, maxn=12, limit=4000) if bdo_recipe else ""
                    except Exception as e: core.log(f"레시피 조회 실패: {e!r}"); return ""
                def watch_fn(ex):
                    rows = [r for r in self.market_context().split("\n") if any(w in ex for w in wl if w in r)]
                    return "\n".join(rows[:8])
                built = {}
                def build(t):
                    sp, up, mx, ex = bdo_digest.build(text, t, names, wl, ctx_fn, watch_fn); built[t] = (up, ex); return sp, up, mx
                local = False
                try:
                    resp_text, prov, tier = bdo_ai.ask_tiered(build); core.log(f"AI 분석 완료: {prov} (단계{tier}, 입력≈{bdo_digest.est_tokens(built[tier][0])}토큰)")
                except RuntimeError as e:
                    if not bdo_ai.too_large(e): raise
                    last = built[max(built)]; resp_text = bdo_digest.local_digest(last[1], ctx_fn(last[1])); local = True
                    core.log("AI 한도 초과 → 자체 요약")
                if "NO_ITEM" in resp_text and "|" not in resp_text:
                    resp_text = "히히! 파트너, 이번 업데이트는 돈 냄새가 하나도 안 나! 사냥이나 하러 가자!|거래소 시세나 수익에 영향을 주는 아이템 패치가 없습니다."
                (None if local else core.mutate_cfg(lambda c: c.__setitem__("ai_cache", {"url": link, "result": resp_text, "title": src_title, "v": 4})))
            self.root.after(0, self.build_news_ui, resp_text, src_title + ("  (저장된 분석 · ↻로 다시 분석)" if cached else "  (AI 한도 초과 · 자체 요약 · ↻로 재시도)" if local else ""))
            self.root.after(0, lambda: self.bs_quote_label.config(text="히히! 분석 끝났어! 아래 글자를 눌러봐!"))
        except Exception as e:
            core.log(f"AI 분석 실패: {e!r}")
            self.root.after(0, self.build_news_ui, f"앗, 파트너! 기운 부족!|{type(e).__name__}: {str(e)[:200]}", "")
            self.root.after(0, lambda: self.bs_quote_label.config(text="킥킥... 통신 중에 방해꾼을 만났어!"))
        finally:
            self.root.after(0, lambda: self.analyze_btn.config(state=tk.NORMAL, text=" ✦ 최신 연구소 소식 분석 "))

    def build_news_ui(self, raw, src=""):
        for w in self.result_container.winfo_children(): w.destroy()
        if src: tk.Label(self.result_container, text=f"📰 {src}", font=("Malgun Gothic", 10), bg=BDO_PANEL_BG, fg="#888888", anchor="w").pack(fill="x", pady=(0, 3))
        n = 0
        for line in raw.split('\n'):
            if '|' not in line: continue
            t, c = line.split('|', 1)
            t = re.sub(r"^[\s\-\*\d\.\)•·]+", "", t).replace("**", "").strip()
            c = c.replace("**", "").strip()
            if t and c: NewsAccordionItem(self.result_container, t, c).pack(fill="x", pady=2); n += 1
        if n == 0:
            tk.Label(self.result_container, text=raw[:400], font=("Malgun Gothic", 11), bg=BDO_PANEL_BG, fg=BDO_TEXT, justify="left", wraplength=1000).pack(anchor="w")

    # ==========================================
    # 알림 / 종목 관리 / 거래내역 / 창 크기
    # ==========================================
    def refresh_alert_label(self):
        al = self.rec().get("alert") or {}
        if al.get("price"):
            self.lbl_alert.config(text=f"🔔 {'≥' if al.get('op') == '>=' else '≤'} {al['price']:,}", fg="#ff9944")
        else: self.lbl_alert.config(text="🔔 알림 없음", fg="#666666")

    def set_alert(self):
        try: p = int(self.alert_price_var.get().replace(",", "").strip())
        except ValueError: self.bs_quote_label.config(text="알림 가격을 숫자로 입력해줘, 파트너!"); return
        if p <= 0: return
        op = ">=" if self.alert_op_var.get() == "이상" else "<="; name = self.current_item
        def f(db): db.setdefault(name, core.new_rec())["alert"] = {"op": op, "price": p, "fired": ""}
        self.local_db = core.mutate_db(f); self.db_seen = core.db_mtime()
        self.alert_price_var.set(""); self.refresh_alert_label(); self.draw_chart()
        self.bs_quote_label.config(text=f"킥킥, [{name}] {p:,} 은화 {self.alert_op_var.get()}이면 앱이 꺼져 있어도 PC에서 알려줄게!")

    def clear_alert(self):
        name = self.current_item
        def f(db):
            if name in db: db[name]["alert"] = None
        self.local_db = core.mutate_db(f); self.db_seen = core.db_mtime()
        self.refresh_alert_label(); self.draw_chart()

    def popup(self, w, h, title):
        w, h = S(w), S(h)
        win = tk.Toplevel(self.root); win.overrideredirect(True); win.configure(bg="#000000")
        x = self.root.winfo_x() + (self.root.winfo_width() - w) // 2; y = self.root.winfo_y() + (self.root.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{x}+{y}")
        inner = tk.Frame(win, bg="#17161d"); inner.pack(fill="both", expand=True, padx=1, pady=1)
        hf = tk.Frame(inner, bg="#111016"); hf.pack(fill="x")
        tk.Label(hf, text=title, font=("Malgun Gothic", 13, "bold"), bg="#111016", fg=BDO_GOLD_LIGHT).pack(pady=8)
        tk.Label(inner, text="※ ESC 키로 닫기", font=("Malgun Gothic", 9), bg="#17161d", fg="#777777").pack(side="bottom", pady=4)
        self.apply_rounded_corners(win); self.make_draggable(win)
        win.bind("<Escape>", lambda e: win.destroy()); win.focus_force(); win.grab_set()
        return win, inner

    def add_watch_item(self, iid, nm):
        """시장 순위 창/검색에서 호출(백그라운드 스레드): 거래소 등록 확인 후 감시 목록에 추가 → (성공여부, 메시지)"""
        try: live = core.fetch_item(iid)
        except Exception as e: return False, f"확인 실패: {str(e)[:80]}"
        if not live: return False, "거래소에 등록되지 않은(가격 0) 품목입니다."
        name = nm if not nm.startswith("ID ") else (live.get("name") or nm)
        core.watch_add(name, iid)
        def done():
            self.current_item = name; self.refreshing = False; self.refresh_market()
            self.bs_quote_label.config(text=f"히히! [{name}] 감시 종목에 추가했어!")
        self.root.after(0, done)
        return True, f"[{name}] 감시 종목에 추가했습니다."

    def check_update_async(self):
        def bg():
            try:
                import bdo_update
                info = bdo_update.check()
            except Exception as e:
                core.log(f"업데이트 확인 실패: {str(e)[:100]}"); return
            if info: self.root.after(0, lambda: self.show_update_btn(info))
        threading.Thread(target=bg, daemon=True).start()

    def show_update_btn(self, info):
        import bdo_update
        def go():
            if not messagebox.askyesno("업데이트", f"새 버전 {info['version']} 이(가) 있습니다.\n지금 설치하고 다시 시작할까요?"): return
            b.config(text="다운로드 중...", state=tk.DISABLED)
            def bg():
                try: path = bdo_update.download(info)
                except Exception as e:
                    msg = str(e)[:100]; self.root.after(0, lambda: (b.config(text="업데이트 실패", state=tk.NORMAL), messagebox.showerror("업데이트 실패", msg))); return
                self.root.after(0, lambda: bdo_update.install_and_exit(path, self.root))
            threading.Thread(target=bg, daemon=True).start()
        b = tk.Button(self.hdr_actions, text=f"새 버전 {info['version']}", font=("Malgun Gothic", 9, "bold"), bg="#8b5cf6", fg="white", relief="flat", cursor="hand2", command=go)
        _k = self.hdr_actions.winfo_children()
        if _k: b.pack(side="left", padx=(0, 6), before=_k[0])
        else: b.pack(side="left")

    def show_market_window(self, tab="up1"):
        import bdo_marketui
        bdo_marketui.open_market_window(self, self.add_watch_item, self.remove_watch_item, tab)

    def show_add_dialog(self):
        win, inner = self.popup(440, 470, "◆ 감시 종목 추가 ◆")
        tk.Label(inner, text="아이템 이름 또는 ID를 입력하고 Enter", font=("Malgun Gothic", 10), bg="#17161d", fg=BDO_TEXT).pack(pady=(10, 2))
        ent = tk.Entry(inner, bg="#1c1916", fg="white", insertbackground="white", relief="flat", font=("Malgun Gothic", 12), highlightbackground=BDO_BORDER, highlightthickness=1)
        ent.pack(fill="x", padx=20, pady=4); ent.focus_set()
        lb = tk.Listbox(inner, bg="#1c1916", fg=BDO_GOLD_LIGHT, selectbackground="#2f2c38", selectforeground="white", height=10, relief="flat", font=("Malgun Gothic", 11), highlightthickness=0)
        lb.pack(fill="both", expand=True, padx=20, pady=6)
        info = tk.Label(inner, text="", font=("Malgun Gothic", 10), bg="#17161d", fg="#aaaaaa", wraplength=390, justify="left"); info.pack(padx=20, anchor="w")
        res = []
        def alive(): return win.winfo_exists()
        def show(rows):
            if not alive(): return
            res[:] = rows; lb.delete(0, tk.END)
            for i, n in rows: lb.insert(tk.END, f"{n}   (ID {i})")
            info.config(text=f"{len(rows)}건" if rows else "검색 결과가 없습니다.")
        def do_search(*_):
            q = ent.get().strip()
            if not q: return
            if q.isdigit(): show([(int(q), f"ID {q}")]); return
            info.config(text="검색 중...")
            def bg():
                try: rows = core.search_items(q)
                except Exception as e:
                    msg = f"검색 실패: {str(e)[:80]}"; win.after(0, lambda: alive() and info.config(text=msg)); return
                win.after(0, lambda: show(rows))
            threading.Thread(target=bg, daemon=True).start()
        def do_add():
            sel = lb.curselection()
            if not sel: info.config(text="목록에서 종목을 선택하세요."); return
            iid, nm = res[sel[0]]; info.config(text="거래소 확인 중...")
            def bg():
                try: live = core.fetch_item(iid)
                except Exception as e:
                    msg = f"확인 실패: {str(e)[:80]}"; win.after(0, lambda: alive() and info.config(text=msg)); return
                if not live: win.after(0, lambda: alive() and info.config(text="거래소에 등록되지 않은(가격 0) 품목입니다.")); return
                name = nm if not nm.startswith("ID ") else (live.get("name") or nm)
                core.watch_add(name, iid)
                def done():
                    if alive(): win.destroy()
                    self.current_item = name; self.refreshing = False; self.refresh_market()
                    self.bs_quote_label.config(text=f"히히! [{name}] 감시 종목에 추가했어!")
                win.after(0, done)
            threading.Thread(target=bg, daemon=True).start()
        ent.bind("<Return>", do_search); lb.bind("<Double-Button-1>", lambda e: do_add())
        bf = tk.Frame(inner, bg="#17161d"); bf.pack(pady=6)
        tk.Button(bf, text="검색", font=("Malgun Gothic", 10, "bold"), bg="#2f2c38", fg="white", relief="flat", width=8, cursor="hand2", command=do_search).pack(side="left", padx=6)
        tk.Button(bf, text="＋ 추가", font=("Malgun Gothic", 10, "bold"), bg="#782828", fg="white", relief="flat", width=8, cursor="hand2", command=do_add).pack(side="left", padx=6)

    def item_context_menu(self, event, name):
        m = tk.Menu(self.root, tearoff=0, bg="#1c1916", fg=BDO_GOLD_LIGHT, activebackground="#2f2c38", activeforeground="white")
        m.add_command(label=f"'{name}' 목록에서 삭제", command=lambda: self.remove_item(name))
        m.tk_popup(event.x_root, event.y_root)

    def remove_watch_item(self, name):
        """관심 종목 해제 -> (성공여부, 메시지). 보유 중이거나 마지막 1개면 거부."""
        items = core.get_watch_items()
        if name not in items: return False, "관심 종목이 아닙니다."
        if self.rec(name).get("qty", 0) > 0: return False, "보유 중인 종목입니다. 먼저 매도하세요."
        if len(items) <= 1: return False, "관심 종목은 최소 1개가 필요합니다."
        core.watch_remove(name)
        def done():
            if self.current_item == name:
                rest = self.display_items(); self.current_item = rest[0] if rest else self.current_item
            self.rebuild_list_keep()
        self.root.after(0, done)
        return True, f"[{name}] 관심 종목에서 뺐습니다."

    def remove_item(self, name):
        ok, msg = self.remove_watch_item(name)
        if not ok: self.bs_quote_label.config(text=msg)

    def show_trade_log(self):
        win, inner = self.popup(560, 460, f"◆ 거래 내역 - {self.current_item} ◆")
        txt = tk.Text(inner, bg="#1c1916", fg=BDO_TEXT, relief="flat", font=("Malgun Gothic", 11), height=14, highlightthickness=0, wrap="none")
        txt.pack(fill="both", expand=True, padx=15, pady=8)
        logs = list(reversed(self.rec().get("trade_log", [])))[:60]
        if not logs: txt.insert(tk.END, "거래 내역이 없습니다.")
        for t in logs:
            if t.get("type") == "buy": txt.insert(tk.END, f"{t['t'].replace('T', ' ')}  매수  {t['qty']:,}개 @ {t['price']:,}\n")
            elif t.get("type") == "open": txt.insert(tk.END, f"{t['t'].replace('T', ' ')}  이월 보유  {t['qty']:,}개 @ {t['price']:,}\n")
            else:
                pf = t.get("profit", 0); txt.insert(tk.END, f"{t['t'].replace('T', ' ')}  매도  {t['qty']:,}개 @ {t['price']:,}  손익 {'+' if pf > 0 else ''}{pf:,}\n")
        txt.config(state="disabled")

    def init_window_extras(self):
        self.root.minsize(S(1280), S(760))
        self.root.after(4000, self.check_update_async)
        self.grip = tk.Label(self.root, text="◢", bg=BDO_BG, fg="#6b5a3a", cursor="size_nw_se", font=("Malgun Gothic", 11))
        self.grip.place(relx=1.0, rely=1.0, anchor="se"); self.grip.lift()
        self.grip.bind("<ButtonPress-1>", lambda e: setattr(self, "_rs", (e.x_root, e.y_root, self.root.winfo_width(), self.root.winfo_height())))
        def do_resize(e):
            x0, y0, w0, h0 = self._rs
            self.root.geometry(f"{max(S(1280), w0 + e.x_root - x0)}x{max(S(760), h0 + e.y_root - y0)}")
        self.grip.bind("<B1-Motion>", do_resize)
        self.grip.bind("<ButtonRelease-1>", lambda e: self.apply_rounded_corners(self.root))
        self._rc_size = (0, 0); self._rc_job = None
        def on_cfg(e):                                   # 크기가 바뀔 때마다 둥근 모서리 영역을 새 크기로 다시 적용(안 하면 옛 크기에서 잘림)
            if e.widget is not self.root: return
            if (e.width, e.height) == self._rc_size: return
            self._rc_size = (e.width, e.height)
            if self._rc_job: self.root.after_cancel(self._rc_job)
            self._rc_job = self.root.after(60, lambda: self.apply_rounded_corners(self.root))
        self.root.bind("<Configure>", on_cfg, add="+")
        self._ws_job = None; self._mon_job = None
        def on_move(e):
            if e.widget is not self.root: return
            if self._ws_job: self.root.after_cancel(self._ws_job)
            self._ws_job = self.root.after(1500, self.save_win_state)
            if self._mon_job: self.root.after_cancel(self._mon_job)
            self._mon_job = self.root.after(2200, self.check_monitor_change)
        self.root.bind("<Configure>", on_move, add="+")
        if getattr(self, "_start_max", False): self.root.after(400, self.toggle_maximize)
        self.root.after(30000, self.watch_db)

    def toggle_maximize(self):
        if self._max_geo:
            self.root.geometry(self._max_geo); self._max_geo = None
        else:
            self._max_geo = self.root.geometry()
            l, t, r, b = dpi.work_rect(self.root.winfo_x() + 80, self.root.winfo_y() + 20); self.root.geometry(f"{r - l}x{b - t}+{l}+{t}")
        self.root.after(120, lambda: self.apply_rounded_corners(self.root))


if __name__ == "__main__":
    root = tk.Tk()
    app = BDOTerminalApp(root)
    root.mainloop()
# -*- coding: utf-8 -*-
"""시장 순위 창: 급등/급락/거래대금/거래량 + 카테고리/이름 검색. 더블클릭 = 감시 종목 추가."""
import threading, tkinter as tk
from tkinter import ttk
import bdo_market as mk
import bdo_core as core

BG = "#11100f"; PANEL = "#1c1916"; BORDER = "#3a3126"; GOLD = "#e8d0a9"; UP = "#ff3b3b"; DN = "#3b8cff"
TABS = [("mine", "★ 내 관심종목"), ("browse", "전체 탐색"), ("up1", "24h 급등"), ("dn1", "24h 급락"), ("up7", "7일 상승"), ("dn7", "7일 하락"), ("value", "거래대금"), ("volume", "거래량"), ("search", "검색")]

def fmt_pct(v): return "-" if v is None else f"{v:+.1f}%"
def fmt_big(v):
    if v is None: return "-"
    return f"{v/1e8:,.1f}억" if v >= 1e8 else f"{v/1e4:,.0f}만" if v >= 1e4 else f"{v:,.0f}"

def open_market_window(app, on_add, on_remove=None, tab="up1"):
    """app: 메인 앱(root, popup 사용), on_add(item_id, name): 감시 종목 추가 콜백"""
    win = tk.Toplevel(app.root); win.title("시장 순위"); win.configure(bg=BG); win.geometry("860x640"); win.minsize(700, 480)
    st = ttk.Style(win); st.theme_use("clam")
    st.configure("M.Treeview", background=PANEL, fieldbackground=PANEL, foreground=GOLD, rowheight=26, borderwidth=0, font=("Malgun Gothic", 10))
    st.configure("M.Treeview.Heading", background=BORDER, foreground=GOLD, relief="flat", font=("Malgun Gothic", 10, "bold"))
    st.map("M.Treeview", background=[("selected", "#3a3126")], foreground=[("selected", "white")])
    st.configure("M.TCombobox", fieldbackground=PANEL, background=BORDER, foreground=GOLD)
    top = tk.Frame(win, bg=BG); top.pack(fill="x", padx=12, pady=(10, 4))
    state = {"kind": "up1"}; btns = {}
    def pick(k):
        state["kind"] = k
        for kk, b in btns.items(): b.config(bg="#8c52ff" if kk == k else BORDER, fg="white" if kk == k else GOLD)
        reload()
    for k, t in TABS:
        b = tk.Button(top, text=t, font=("Malgun Gothic", 10, "bold"), bg=BORDER, fg=GOLD, relief="flat", cursor="hand2", padx=10, command=lambda k=k: pick(k))
        b.pack(side="left", padx=2); btns[k] = b
    bar = tk.Frame(win, bg=BG); bar.pack(fill="x", padx=12, pady=4)
    tk.Label(bar, text="분류", bg=BG, fg=GOLD, font=("Malgun Gothic", 10)).pack(side="left")
    cats = ["전체"] + [f"{n}" for n in mk.CATEGORIES.values()]
    cb = ttk.Combobox(bar, values=cats, state="readonly", width=12, style="M.TCombobox"); cb.set("전체"); cb.pack(side="left", padx=6)
    tk.Label(bar, text="이름", bg=BG, fg=GOLD, font=("Malgun Gothic", 10)).pack(side="left", padx=(10, 0))
    q = tk.Entry(bar, bg=PANEL, fg="white", insertbackground="white", relief="flat", font=("Malgun Gothic", 11), highlightbackground=BORDER, highlightthickness=1, width=22)
    q.pack(side="left", padx=6)
    minp = tk.StringVar(value="10만")
    tk.Label(bar, text="최소가", bg=BG, fg=GOLD, font=("Malgun Gothic", 10)).pack(side="left", padx=(10, 0))
    mc = ttk.Combobox(bar, textvariable=minp, values=["없음", "1만", "10만", "100만", "1000만"], state="readonly", width=7, style="M.TCombobox"); mc.pack(side="left", padx=6)
    status = tk.Label(win, text="", bg=BG, fg="#aaaaaa", font=("Malgun Gothic", 9), anchor="w"); status.pack(fill="x", padx=12)
    mid = tk.Frame(win, bg=BG); mid.pack(fill="both", expand=True, padx=12, pady=6)
    cols = ("star", "name", "price", "ch1", "ch7", "stock", "value")
    tv = ttk.Treeview(mid, columns=cols, show="headings", style="M.Treeview", selectmode="extended")
    for c, t, w, a in (("star", "★", 36, "center"), ("name", "아이템", 240, "w"), ("price", "현재가", 110, "e"), ("ch1", "24h", 80, "e"), ("ch7", "7일", 80, "e"), ("stock", "재고", 90, "e"), ("value", "일 거래대금", 110, "e")):
        tv.heading(c, text=t); tv.column(c, width=w, anchor=a)
    sb = tk.Scrollbar(mid, orient="vertical", command=tv.yview, bg=BORDER, troughcolor=BG, activebackground="#8c52ff", relief="flat", bd=0, width=9, elementborderwidth=0)
    tv.configure(yscrollcommand=sb.set); tv.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
    tv.tag_configure("up", foreground=UP); tv.tag_configure("dn", foreground=DN)
    rows_by_iid = {}
    def ai_comment():
        status.config(text="AI 시황 해설 중...")
        def bg():
            try:
                import bdo_ai
                txt, prov = bdo_ai.market_commentary(mk.summary_text())
                win.after(0, lambda: show_ai(txt, prov))
            except Exception as e:
                m = f"AI 실패: {str(e)[:100]}"; win.after(0, lambda: status.config(text=m))
        threading.Thread(target=bg, daemon=True).start()
    def show_ai(txt, prov):
        if not win.winfo_exists(): return
        status.config(text=f"AI 해설 완료 ({prov})")
        w = tk.Toplevel(win); w.title("AI 시황 해설"); w.configure(bg=BG); w.geometry("620x420")
        t = tk.Text(w, bg=PANEL, fg=GOLD, font=("Malgun Gothic", 11), wrap="word", relief="flat", padx=12, pady=10)
        t.pack(fill="both", expand=True, padx=10, pady=10)
        t.insert("1.0", "\n\n".join(l.replace("|", "\n   ", 1) for l in txt.split("\n") if l.strip())); t.config(state="disabled")
    tk.Button(bar, text="AI 시황 해설", font=("Malgun Gothic", 9, "bold"), bg="#8c52ff", fg="white", relief="flat", cursor="hand2", command=ai_comment).pack(side="right")
    btnbar = tk.Frame(win, bg=BG); btnbar.pack(fill="x", padx=12, pady=(0, 4))
    tk.Button(btnbar, text="★ 선택 항목 관심 추가", font=("Malgun Gothic", 10, "bold"), bg="#8c52ff", fg="white", relief="flat", cursor="hand2", command=lambda: act("add")).pack(side="left", padx=2)
    tk.Button(btnbar, text="선택 항목 관심 해제", font=("Malgun Gothic", 10, "bold"), bg="#5c2e2e", fg="white", relief="flat", cursor="hand2", command=lambda: act("remove")).pack(side="left", padx=2)
    hint = tk.Label(win, text="더블클릭 = 관심 종목 추가/해제 (추가 시 거래소 등록 확인)", bg=BG, fg="#888888", font=("Malgun Gothic", 9)); hint.pack(pady=(0, 8))

    def watch_ids(): return set(core.get_watch_items().values())
    def catkey():
        n = cb.get()
        for k, v in mk.CATEGORIES.items():
            if v == n: return k
    def minval():
        return {"없음": 0, "1만": 10000, "10만": 100000, "100만": 1000000, "1000만": 10000000}.get(minp.get(), 100000)
    def fill(rows, msg):
        if not win.winfo_exists(): return
        tv.delete(*tv.get_children()); rows_by_iid.clear()
        for r in rows:
            tag = "up" if (r.get("ch1") or 0) > 0 else "dn" if (r.get("ch1") or 0) < 0 else ""
            iid = tv.insert("", "end", values=("★" if r["id"] in watch_ids() else "", r["name"], (f"{r['price']:,}" if r["price"] else "-"), fmt_pct(r.get("ch1")), fmt_pct(r.get("ch7")),
                                               f"{r['stock']:,}" if r.get("stock") is not None else "-", fmt_big(r.get("value"))), tags=(tag,))
            rows_by_iid[iid] = r
        status.config(text=msg)
    def reload(*_):
        kind = state["kind"]
        def bg():
            try:
                if kind in ("mine", "browse"):
                    if kind == "mine": rows = mk.rows_for(list(core.get_watch_items().values()))
                    else: rows = mk.browse(catkey(), q.get().strip(), 400)
                    msg = f"{len(rows)}건 · 관심 {len(core.get_watch_items())}개" + (" · 더블클릭 = 추가/해제, 여러 개 선택 후 아래 버튼" if kind == "browse" else "")
                    win.after(0, lambda: fill(rows, msg)); return
                if kind == "search":
                    text = q.get().strip()
                    found = mk.search(text, 100) if text else []
                    rows = [{"id": i, "name": n, "price": 0, "stock": None} for i, n in found]
                    msg = f"검색 {len(rows)}건" if text else "이름을 입력하세요."
                    win.after(0, lambda: fill(rows, msg)); return
                rows = mk.rankings(kind, cat=catkey(), min_price=minval(), limit=300)
                s = mk.status()
                msg = f"{len(rows)}건 · 최근 수집 {s['last'].replace('T', ' ')} · 누적 {s['run_days']}일"
                if kind in ("value", "volume") and not rows: msg = "거래량은 수집이 3시간 이상 간격으로 2회 쌓이면 표시됩니다."
                elif not rows: msg = "데이터가 부족합니다(과거 가격 채우는 중)."
                win.after(0, lambda: fill(rows, msg))
            except Exception as e:
                m = f"조회 실패: {str(e)[:80]}"; win.after(0, lambda: status.config(text=m))
        status.config(text="조회 중...")
        threading.Thread(target=bg, daemon=True).start()
    def act(mode):
        sel = tv.selection()
        if not sel: status.config(text="항목을 선택하세요."); return
        picked = [rows_by_iid[i] for i in sel]; status.config(text="처리 중...")
        def bg():
            ids = watch_ids(); done = 0; last = ""
            for r in picked:
                want_add = (r["id"] not in ids) if mode == "toggle" else (mode == "add")
                if want_add and r["id"] in ids: continue
                if not want_add and r["id"] not in ids: continue
                ok, last = (on_add(r["id"], r["name"]) if want_add else on_remove(r["name"]))
                done += 1 if ok else 0
            msg = last if len(picked) == 1 else f"{done}/{len(picked)}개 처리 완료"
            def fin():
                if not win.winfo_exists(): return
                reload(); status.config(text=msg)
            win.after(0, fin)
        threading.Thread(target=bg, daemon=True).start()
    def add(_=None): act("toggle")
    tv.bind("<Double-1>", add)
    cb.bind("<<ComboboxSelected>>", reload); mc.bind("<<ComboboxSelected>>", reload)
    q.bind("<Return>", lambda e: (reload() if state["kind"] in ("browse", "mine") else pick("search")))
    pick(tab)
    return win

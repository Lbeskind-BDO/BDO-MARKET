# -*- coding: utf-8 -*-
"""모니터 해상도에 맞춘 UI 배율 + 창 위치/크기 기억.
 - 기준: 세로 1440px(2K) = 배율 1.0. 4K(2160) = 1.5, FHD(1080) = 0.75. 어느 모니터에서든 화면 대비 같은 크기로 보인다.
 - 설정(bdo_config.json)의 ui_scale 로 직접 지정할 수 있다(예: 1.2). 비우면 자동.
"""
import os, re, sys, ctypes, platform
import tkinter as tk

F = 1.0
MON = (0, 0, 2560, 1440)   # 사용할 모니터 영역(px)
WORK = MON
_WIN = {}
_FIXED = False
_ON = platform.system() == "Windows"

def S(n):
    return int(round(n * F))

class _RECT(ctypes.Structure): _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
class _MI(ctypes.Structure): _fields_ = [("cb", ctypes.c_ulong), ("mon", _RECT), ("work", _RECT), ("flags", ctypes.c_ulong)]
class _PT(ctypes.Structure): _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def _aware():
    if not _ON: return
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)): return   # Per-Monitor V2
    except Exception: pass
    try: ctypes.windll.shcore.SetProcessDpiAwareness(2); return
    except Exception: pass
    try: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass

def monitor_rects(x, y, must_contain=False):
    """(x,y)가 있는 모니터의 (전체영역, 작업영역). must_contain=True 이면 어느 모니터에도 없을 때 None."""
    if not _ON: return None
    try:
        u = ctypes.windll.user32
        u.MonitorFromPoint.restype = ctypes.c_void_p; u.MonitorFromPoint.argtypes = [_PT, ctypes.c_ulong]
        h = u.MonitorFromPoint(_PT(int(x), int(y)), 0 if must_contain else 2)
        if not h: return None
        mi = _MI(); mi.cb = ctypes.sizeof(_MI)
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MI)]
        if not u.GetMonitorInfoW(h, ctypes.byref(mi)): return None
        return (mi.mon.l, mi.mon.t, mi.mon.r, mi.mon.b), (mi.work.l, mi.work.t, mi.work.r, mi.work.b)
    except Exception:
        return None

def work_rect(x, y):
    r = monitor_rects(x, y)
    return r[1] if r else WORK

def init():
    """DPI 인식 켜기 -> 저장된 창 위치의 모니터 기준 배율 계산 -> tkinter/matplotlib 보정."""
    global F, MON, WORK, _WIN
    _aware()
    try:
        import bdo_core as core
        cfg = core.load_cfg()
    except Exception:
        cfg = {}
    _WIN = cfg.get("win") or {}
    px, py = int(_WIN.get("x", 60)) + 60, int(_WIN.get("y", 60)) + 60
    r = monitor_rects(px, py, must_contain=True) or monitor_rects(0, 0)
    if r: MON, WORK = r
    try: f = float(os.environ.get("BDO_UI_SCALE") or cfg.get("ui_scale") or 0)
    except Exception: f = 0
    global _FIXED; _FIXED = bool(f)
    if not f: f = (MON[3] - MON[1]) / 1440.0
    F = max(0.7, min(2.0, round(f * 20) / 20))
    _patch_tk()
    try:   # matplotlib(TkAgg)의 자체 배율 보정은 끄고(이중 적용/1 미만에서 흰 여백 방지) 차트 dpi를 직접 지정
        import matplotlib; matplotlib.rcParams["figure.dpi"] = 100 * F
        import matplotlib.backends._backend_tk as _bt
        _bt.FigureCanvasTk._update_device_pixel_ratio = lambda self, event=None: None
    except Exception: pass

def saved_geometry():
    """저장된 창 (w, h, x, y, 최대화여부). 모니터가 바뀌어도 크기는 배율을 곱해 같은 비율로 복원."""
    W, H = S(1450), S(960)
    mw, mh = MON[2] - MON[0], MON[3] - MON[1]
    x = y = None; mx = False
    if _WIN.get("w") and _WIN.get("h"):
        W, H = int(_WIN["w"] * F), int(_WIN["h"] * F); mx = bool(_WIN.get("max"))
    W = max(S(1280), min(W, int(mw * 0.98))); H = max(S(760), min(H, int(mh * 0.95)))
    if "x" in _WIN and "y" in _WIN and monitor_rects(int(_WIN["x"]) + 80, int(_WIN["y"]) + 20, must_contain=True):
        x, y = int(_WIN["x"]), int(_WIN["y"])
    else:
        x = MON[0] + (mw - W) // 2; y = MON[1] + max(0, (mh - H) // 2 - S(20))
    return W, H, x, y, mx

def parse_geo(g):
    m = re.match(r"(\d+)x(\d+)([+-])(-?\d+)([+-])(-?\d+)", g or "")
    if not m: return None
    x = int(m.group(4)) * (1 if m.group(3) == "+" else -1); y = int(m.group(6)) * (1 if m.group(5) == "+" else -1)
    return int(m.group(1)), int(m.group(2)), x, y

def save_window(geo, maximized):
    p = parse_geo(geo)
    if not p: return
    w, h, x, y = p
    try:
        import bdo_core as core
        core.mutate_cfg(lambda c: c.__setitem__("win", {"w": round(w / F, 1), "h": round(h / F, 1), "x": x, "y": y, "max": bool(maximized)}))
    except Exception: pass

# ---------------------------------------------------------------- tkinter 보정 (글꼴은 tk scaling, 여백/크기는 아래에서 배율 적용)
_patched = False
_RAW = {}
def _sv(v):
    if isinstance(v, bool): return v
    if isinstance(v, (int, float)): return int(round(v * F))
    if isinstance(v, (tuple, list)): return type(v)(_sv(i) for i in v)
    return v

def _wrap_cfg(orig, keys):
    def f(self, cnf={}, **kw):
        kw = dict(cnf, **kw)
        for k in keys:
            if k in kw: kw[k] = _sv(kw[k])
        return orig(self, **kw)
    return f

def _patch_tk():
    global _patched
    if _patched: return
    _patched = True
    P = ("padx", "pady", "ipadx", "ipady")
    _RAW.update(pack=tk.Pack.pack_configure, grid=tk.Grid.grid_configure, place=tk.Place.place_configure)
    tk.Pack.pack_configure = tk.Pack.pack = _wrap_cfg(tk.Pack.pack_configure, P)
    tk.Grid.grid_configure = tk.Grid.grid = _wrap_cfg(tk.Grid.grid_configure, P)
    tk.Place.place_configure = tk.Place.place = _wrap_cfg(tk.Place.place_configure, ("x", "y", "width", "height"))
    _bw = tk.BaseWidget.__init__
    _SZ = {"frame", "toplevel", "canvas", "labelframe"}
    def bw(self, master, widgetName, cnf={}, kw={}, extra=()):
        if not str(widgetName).startswith("ttk::"):
            kw = dict(kw); cnf = dict(cnf)
            for d in (cnf, kw):
                for k in ("padx", "pady", "wraplength"):
                    if k in d: d[k] = _sv(d[k])
                if widgetName in _SZ:
                    for k in ("width", "height"):
                        if k in d: d[k] = _sv(d[k])
                elif widgetName == "scrollbar" and "width" in d: d["width"] = _sv(d["width"])
        _bw(self, master, widgetName, cnf, kw, extra)
    tk.BaseWidget.__init__ = bw
    _ti = tk.Tk.__init__
    def ti(self, *a, **k):
        _ti(self, *a, **k)
        try: self.tk.call("tk", "scaling", 96 / 72 * F)
        except Exception: pass
    tk.Tk.__init__ = ti


def scale_for(x, y):
    """창 위치 (x,y)가 있는 모니터 기준 배율."""
    r = monitor_rects(x, y)
    if not r: return F
    return max(0.7, min(2.0, round((r[0][3] - r[0][1]) / 1440.0 * 20) / 20))

def needs_rescale(x, y):
    """창이 다른 해상도의 모니터로 옮겨졌으면 새 배율, 아니면 None (자동 배율일 때만)."""
    if _FIXED: return None
    nf = scale_for(x, y)
    return nf if abs(nf - F) > 0.04 else None

def set_scale(nf, root=None):
    global F
    F = nf
    try:
        if root is not None: root.tk.call("tk", "scaling", 96 / 72 * F)
    except Exception: pass
    try:
        import matplotlib; matplotlib.rcParams["figure.dpi"] = 100 * F
    except Exception: pass

def _pads(v):
    if isinstance(v, (int, float)): return [int(v)]
    return [int(float(i)) for i in str(v).replace("{", " ").replace("}", " ").split()]

def _rp(v, r):
    p = [int(round(i * r)) for i in _pads(v)]
    return p[0] if len(p) == 1 else tuple(p)

def _refont(spec, r):
    """글꼴 지정('가족 크기 [스타일..]')을 새 배율에 맞춘 픽셀 크기로 바꾼 튜플. (Tk는 이미 만든 글꼴의 크기를 scaling 변경으로 갱신하지 않는다)"""
    try:
        import tkinter as _tk
        parts = _tk._default_root.tk.splitlist(spec) if _tk._default_root else str(spec).split()
        if len(parts) < 2: return None
        fam, size, styles = parts[0], int(float(parts[1])), list(parts[2:])
        px = round(size * 96 / 72 * F) if size > 0 else -round(abs(size) * r)
        return (fam, -abs(px) if px else -1, *styles)
    except Exception:
        return None

def rescale_tree(w, r):
    """이미 만들어진 위젯들의 여백/크기(px)를 r배로 바꾼다. (글꼴은 tk scaling 이 처리)"""
    for c in w.winfo_children():
        try:
            m = c.winfo_manager()
            if m in ("pack", "grid"):
                info = c.pack_info() if m == "pack" else c.grid_info()
                kw = {k: _rp(info[k], r) for k in ("padx", "pady", "ipadx", "ipady") if k in info and _pads(info[k]) != [0]}
                if kw: _RAW[m](c, **kw)
            elif m == "place":
                info = c.place_info()
                kw = {k: int(round(float(info[k]) * r)) for k in ("x", "y", "width", "height") if info.get(k) not in (None, "")}
                if kw: _RAW["place"](c, **kw)
        except Exception: pass
        cls = c.winfo_class()
        opts = ["padx", "pady", "wraplength"]
        if cls in ("Frame", "Canvas", "Toplevel", "Labelframe"): opts += ["width", "height"]
        elif cls == "Scrollbar": opts += ["width"]
        for o in opts:
            try:
                v = int(float(str(c.cget(o))))
                if v > 0: c.configure(**{o: int(round(v * r))})
            except Exception: pass
        try:
            nf = _refont(c.cget("font"), r)
            if nf: c.configure(font=nf)
        except Exception: pass
        if cls == "Canvas":
            try:
                for it in c.find_all():
                    if c.type(it) == "text":
                        nf = _refont(c.itemcget(it, "font"), r)
                        if nf: c.itemconfigure(it, font=nf)
            except Exception: pass
        rescale_tree(c, r)


def place_px(w, **kw):
    """배율을 다시 곱하지 않고(이미 px로 계산된 좌표) 그대로 place."""
    (_RAW.get("place") or tk.Place.place_configure)(w, **kw)

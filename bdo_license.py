# -*- coding: utf-8 -*-
"""초대코드 + 기기 인증. 기기 ID는 Windows MachineGuid(해시)라 재설치/재다운로드해도 같은 값 -> 초대코드 자리를 더 쓰지 않음."""
import hashlib, json, os, platform, socket, time, urllib.request, urllib.error
import bdo_core as core
import bdo_version as ver
from bdo_dpi import S

LIC_PATH = os.path.join(core.DATA_DIR, "license.json")
GRACE_DAYS = 14                                     # 서버에 못 닿아도 마지막 인증 후 이 기간은 사용 허용

def device_id():
    raw = ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            raw = winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception: pass
    if not raw:                                     # 비 Windows/실패 시: 사용자 폴더에 저장한 랜덤 ID
        p = os.path.join(core.DATA_DIR, "device.id")
        if os.path.exists(p): raw = open(p).read().strip()
        else:
            raw = hashlib.sha256(os.urandom(32)).hexdigest(); open(p, "w").write(raw)
    return hashlib.sha256(("bdo-market|" + raw).encode()).hexdigest()[:40]

def _api():
    return (core.load_cfg().get("api_base") or ver.API_BASE).rstrip("/")

class LimitError(PermissionError):
    """기기 한도 초과(서버 409)"""

TG_USER = "lunarhaloLIB"

def _post(path, payload, headers=None, timeout=15):
    req = urllib.request.Request(_api() + path, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", "User-Agent": "BDOMarket/" + ver.VERSION, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read().decode()).get("error", "")
        except Exception: msg = ""
        raise (LimitError if e.code == 409 else PermissionError)(msg or f"HTTP {e.code}")

def load():
    try: return json.load(open(LIC_PATH, encoding="utf-8"))
    except Exception: return None

def _save(d):
    tmp = LIC_PATH + ".tmp"; json.dump(d, open(tmp, "w", encoding="utf-8")); os.replace(tmp, LIC_PATH)

def activate(code):
    """성공 시 저장하고 dict 반환. 실패 시 PermissionError(메시지) / OSError(네트워크)"""
    dev = device_id()
    r = _post("/activate", {"code": code, "device": dev, "name": (platform.node() or socket.gethostname())[:40]})
    d = {"code": code.strip().upper(), "token": r["token"], "device": dev, "ok_ts": time.time(), "used": r.get("used"), "max": r.get("max")}
    _save(d); return d

def headers():
    """AI 프록시 호출용 인증 헤더"""
    d = load() or {}
    return {"X-Code": d.get("code", ""), "X-Device": d.get("device", ""), "X-Token": d.get("token", "")}

def is_activated():
    d = load()
    return bool(d and d.get("token") and d.get("device") == device_id())

def verify_online():
    """True=유효, False=해제/폐기됨, None=서버에 못 닿음(유예기간 내에서만 허용)"""
    d = load()
    if not d: return False
    try: _post("/check", {"code": d["code"], "device": d["device"], "token": d["token"]})
    except PermissionError: return False
    except Exception: return None if time.time() - d.get("ok_ts", 0) < GRACE_DAYS * 86400 else False
    d["ok_ts"] = time.time(); _save(d); return True

def deactivate():
    try: os.remove(LIC_PATH)
    except Exception: pass

def gate(root_factory=None):
    """GUI 시작 전 호출. 인증되면 True. 아니면 코드 입력창을 띄우고, 취소하면 False."""
    if is_activated():
        v = verify_online()
        if v is not False: return True
        deactivate()
    return _ask_code()

def _ask_code():
    import tkinter as tk
    BG, PANEL, GOLD, PURPLE = "#11100f", "#1c1916", "#e8d0a9", "#8c52ff"
    win = tk.Tk(); win.title("BDO 흑정령의 암시장 - 초대코드"); win.configure(bg="#2a2832"); win.geometry(f"{S(440)}x{S(290)}"); win.resizable(False, False)
    win.eval("tk::PlaceWindow . center"); win.overrideredirect(True)          # 앱 본체와 같은 프레임리스 둥근 창
    outer = tk.Frame(win, bg=BG); outer.pack(fill="both", expand=True, padx=1, pady=1)
    bar = tk.Frame(outer, bg=BG); bar.pack(fill="x")
    tk.Label(bar, text="BDO 흑정령의 암시장", font=("Malgun Gothic", 9), bg=BG, fg="#8d8a99").pack(side="left", padx=12, pady=8)
    xb = tk.Label(bar, text="✕", font=("Malgun Gothic", 11), bg=BG, fg="#8d8a99", cursor="hand2", padx=12); xb.pack(side="right")
    xb.bind("<Button-1>", lambda e: win.destroy()); xb.bind("<Enter>", lambda e: xb.config(fg="white")); xb.bind("<Leave>", lambda e: xb.config(fg="#8d8a99"))
    _d = {}
    bar.bind("<ButtonPress-1>", lambda e: _d.update(x=e.x_root - win.winfo_x(), y=e.y_root - win.winfo_y()))
    bar.bind("<B1-Motion>", lambda e: win.geometry(f"+{e.x_root - _d['x']}+{e.y_root - _d['y']}"))
    body = outer
    result = {"ok": False}
    tk.Label(body, text="◆ 초대코드 입력", font=("Malgun Gothic", 15, "bold"), bg=BG, fg=GOLD).pack(pady=(22, 4))
    tk.Label(body, text="받으신 초대코드를 입력하세요.\n같은 기기에서는 다시 설치해도 횟수가 줄지 않습니다.", font=("Malgun Gothic", 10), bg=BG, fg="#aaaaaa", justify="center").pack()
    def _rnd():
        try:
            import ctypes
            win.update_idletasks(); h = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
            rg = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, win.winfo_width() + 1, win.winfo_height() + 1, S(24), S(24)); ctypes.windll.user32.SetWindowRgn(h, rg, True)
        except Exception: pass
    win.after(50, _rnd)
    ent = tk.Entry(body, font=("Consolas", 16, "bold"), justify="center", bg=PANEL, fg="white", insertbackground="white", relief="flat", highlightbackground="#3a3126", highlightthickness=1, width=16)
    ent.pack(pady=14, ipady=4); win.after(150, ent.focus_force)
    msg = tk.Label(body, text="", font=("Malgun Gothic", 10), bg=BG, fg="#ff6b6b", wraplength=380); msg.pack()
    btn = tk.Button(body, text="인증", font=("Malgun Gothic", 11, "bold"), bg=PURPLE, fg="white", relief="flat", width=12, cursor="hand2"); btn.pack(pady=8)
    tgb = []
    def go(*_):
        code = ent.get().strip()
        if not code: return
        btn.config(state="disabled", text="확인 중..."); msg.config(text="", fg="#aaaaaa"); win.update_idletasks()
        try:
            activate(code); result["ok"] = True; win.destroy()
        except LimitError as e:
            msg.config(text=str(e) + "\n한도를 늘리려면 텔레그램으로 요청해 주세요.", fg="#ff6b6b"); btn.config(state="normal", text="인증")
            if not tgb:
                import urllib.parse, webbrowser
                def _tg():
                    t = urllib.parse.quote(f"[BDO 암시장] 기기 한도 상향 요청\n초대코드: {code}\n기기: {(platform.node() or socket.gethostname())[:40]}")
                    webbrowser.open(f"https://t.me/{TG_USER}?text={t}")
                tgb.append(tk.Button(body, text="텔레그램으로 한도 상향 요청", font=("Malgun Gothic", 10, "bold"), bg="#2a6fb0", fg="white", relief="flat", cursor="hand2", command=_tg)); tgb[0].pack(pady=2)
                win.geometry(f"{S(440)}x{S(360)}"); win.after(30, _rnd)
        except PermissionError as e: msg.config(text=str(e), fg="#ff6b6b"); btn.config(state="normal", text="인증")
        except Exception: msg.config(text="서버에 연결하지 못했습니다. 인터넷을 확인하세요.", fg="#ff6b6b"); btn.config(state="normal", text="인증")
    btn.config(command=go); ent.bind("<Return>", go)
    win.mainloop()
    return result["ok"]

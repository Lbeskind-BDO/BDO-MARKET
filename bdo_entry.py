# -*- coding: utf-8 -*-
import sys
def _trace(m):
    try:
        import os, time
        with open(os.path.join(os.environ.get("TEMP", "."), "bdo_trace.txt"), "a", encoding="utf-8") as f: f.write(f"{time.strftime('%m-%d %H:%M:%S')} pid={os.getpid()} {m}\n")
    except Exception: pass
_trace("entry argv=" + " ".join(sys.argv[1:]))
if "--fetch" in sys.argv:                 # 작업 스케줄러/시작프로그램: 창 없이 수집만 (인증된 기기에서만)
    try:
        import bdo_core as _core, bdo_license
        _trace("imports ok")
        _core.log("[자동수집] 시작")
        _act = bdo_license.is_activated(); _trace(f"activated={_act}")
        if not _act: _core.log("[자동수집] 인증 정보 없음/기기 불일치 - 종료"); sys.exit(0)
        import auto_fetcher
        _rc = auto_fetcher.main(); _trace(f"main rc={_rc}"); _core.log(f"[자동수집] 종료 코드 {_rc}"); sys.exit(_rc)
    except SystemExit: raise
    except BaseException as _e:
        import traceback; _trace("ERR " + traceback.format_exc()[-500:]); sys.exit(1)
import tkinter as tk
import bdo_main
if __name__ == "__main__":
    import bdo_license
    if not bdo_license.gate(): sys.exit(0)
    root = tk.Tk()
    app = bdo_main.BDOTerminalApp(root)
    root.mainloop()

# -*- coding: utf-8 -*-
import sys
if "--fetch" in sys.argv:                 # 작업 스케줄러/시작프로그램: 창 없이 수집만 (인증된 기기에서만)
    import bdo_core as _core, bdo_license
    try:
        _core.log("[자동수집] 시작")
        if not bdo_license.is_activated(): _core.log("[자동수집] 인증 정보 없음/기기 불일치 - 종료"); sys.exit(0)
        import auto_fetcher
        _rc = auto_fetcher.main(); _core.log(f"[자동수집] 종료 코드 {_rc}"); sys.exit(_rc)
    except SystemExit: raise
    except BaseException as _e:
        import traceback; _core.log("[자동수집] 오류: " + traceback.format_exc()[-600:]); sys.exit(1)
import tkinter as tk
import bdo_main
if __name__ == "__main__":
    import bdo_license
    if not bdo_license.gate(): sys.exit(0)
    root = tk.Tk()
    app = bdo_main.BDOTerminalApp(root)
    root.mainloop()

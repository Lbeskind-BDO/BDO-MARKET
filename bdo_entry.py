# -*- coding: utf-8 -*-
import sys
if "--fetch" in sys.argv:                 # 작업 스케줄러/시작프로그램: 창 없이 수집만 (인증된 기기에서만)
    import bdo_license
    if not bdo_license.is_activated(): sys.exit(0)
    import auto_fetcher
    sys.exit(auto_fetcher.main())
import tkinter as tk
import bdo_main
if __name__ == "__main__":
    import bdo_license
    if not bdo_license.gate(): sys.exit(0)
    root = tk.Tk()
    app = bdo_main.BDOTerminalApp(root)
    root.mainloop()

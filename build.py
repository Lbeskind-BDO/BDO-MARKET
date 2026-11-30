# -*- coding: utf-8 -*-
"""빌드: python build.py  ->  dist/BDOMarket/ (PyInstaller) + dist/BDOMarket-Setup-<ver>.exe (Inno Setup, 있을 때)"""
import glob, os, shutil, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
sys.path.insert(0, here)
import bdo_version as ver
stage = os.path.join(here, "build_stage"); shutil.rmtree(stage, ignore_errors=True); os.makedirs(os.path.join(stage, "assets"))
src = next(p for p in glob.glob("*.PY") + glob.glob("*.py") if p.lower().startswith("bdo 주식") or p.lower() == "bdo_main.py")
for f in ("bdo_core.py", "bdo_market.py", "bdo_marketui.py", "bdo_ai.py", "bdo_update.py", "bdo_license.py", "bdo_recipe.py", "bdo_dpi.py", "bdo_digest.py", "bdo_plan.py", "bdo_convert.py", "bdo_version.py", "auto_fetcher.py", "bdo_entry.py"):
    shutil.copy(f, stage)
shutil.copy(src, os.path.join(stage, "bdo_main.py"))
for w in glob.glob("*.webp"): shutil.copy(w, os.path.join(stage, "assets"))
ico = os.path.join(stage, "app.ico")
try:
    from PIL import Image
    Image.open("흑정령.webp").convert("RGBA").save(ico, sizes=[(256, 256), (64, 64), (32, 32), (16, 16)])
except Exception as e: print("ico 생성 실패:", e); ico = None       # 설정 파일(bdo_config.json)은 절대 포함하지 않는다
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed", "--name", "BDOMarket",
       "--distpath", "dist", "--workpath", os.path.join(stage, "work"), "--specpath", stage,
       "--paths", stage, "--add-data", f"{os.path.join(stage, 'assets')}{os.pathsep}assets",
       "--hidden-import", "PIL._tkinter_finder", "--hidden-import", "bdo_recipe", "--hidden-import", "bdo_dpi", "--hidden-import", "bdo_digest", "--hidden-import", "bdo_plan", "--hidden-import", "bdo_convert", "--hidden-import", "xml.etree.ElementTree", "--collect-submodules", "matplotlib.backends"]
if ico: cmd += ["--icon", ico]
cmd.append(os.path.join(stage, "bdo_entry.py"))
subprocess.check_call(cmd)
iscc = next((p for p in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"), r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", shutil.which("iscc") or "") if p and os.path.exists(p)), None)
if iscc:
    subprocess.check_call([iscc, f"/DAppVer={ver.VERSION}", os.path.join("installer", "BDOMarket.iss")])
    import hashlib
    setup = os.path.join("dist", f"BDOMarket-Setup-{ver.VERSION}.exe")
    h = hashlib.sha256(open(setup, "rb").read()).hexdigest()
    open(setup + ".sha256", "w").write(f"{h}  {os.path.basename(setup)}\n"); print("SHA256", h)
else: print("Inno Setup 없음: 설치 파일 생략")

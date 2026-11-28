# -*- coding: utf-8 -*-
"""GitHub Releases 기반 자동 업데이트. 최신 릴리스 태그(vX.Y.Z)와 비교 -> Setup 다운로드 -> SHA256 검증 -> 무인 설치."""
import hashlib, json, os, re, subprocess, sys, tempfile, urllib.request
import bdo_version as ver

API = f"https://api.github.com/repos/{ver.UPDATE_REPO}/releases/latest"

def _vt(s):
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3]) or (0,)

def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "BDOMarket/" + ver.VERSION, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()

def check():
    """새 버전이 있으면 {'version','url','sha256','notes'}, 없거나 릴리스가 아직 없으면 None"""
    try: d = json.loads(_get(API).decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise
    tag = d.get("tag_name", "")
    if _vt(tag) <= _vt(ver.VERSION): return None
    asset = next((a for a in d.get("assets", []) if re.search(r"Setup.*\.exe$", a["name"], re.I)), None)
    if not asset: return None
    sha = ""
    m = re.search(r"SHA256[:\s]+([0-9a-fA-F]{64})", d.get("body") or "")
    if m: sha = m.group(1).lower()
    else:
        for a in d.get("assets", []):
            if a["name"].lower().endswith(".sha256"):
                sha = _get(a["browser_download_url"]).decode().split()[0].lower()
    if not sha: return None                               # 무결성 정보가 없는 릴리스는 설치하지 않는다
    return {"version": tag.lstrip("vV"), "url": asset["browser_download_url"], "sha256": sha, "notes": (d.get("body") or "")[:500]}

def download(info):
    path = os.path.join(tempfile.gettempdir(), f"BDOMarket-Setup-{info['version']}.exe")
    h = hashlib.sha256()
    req = urllib.request.Request(info["url"], headers={"User-Agent": "BDOMarket/" + ver.VERSION})
    with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            h.update(b); f.write(b)
    if h.hexdigest().lower() != info["sha256"]:
        os.remove(path); raise RuntimeError("다운로드 파일의 SHA256이 일치하지 않습니다(변조/손상 가능)")
    return path

def install_and_exit(path, root=None):
    """무인 설치 실행(앱 종료 -> 설치 -> 재시작은 설치 프로그램이 처리)"""
    subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS", "/NORESTART"], close_fds=True)
    if root is not None:
        try: root.destroy()
        except Exception: pass
    os._exit(0)

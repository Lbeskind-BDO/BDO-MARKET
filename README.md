# BDO 흑정령의 암시장

BDO 거래소 시세 감시/분석 데스크톱 앱 (Tkinter). 릴리스의 Setup.exe 로 설치하며 새 버전은 앱이 자동으로 확인합니다.

- 빌드: `python build.py` (PyInstaller + Inno Setup)
- 릴리스: 태그 `vX.Y.Z` 푸시 -> GitHub Actions 가 Setup 빌드/게시
- AI 키는 Cloudflare Worker(`worker/`) 비밀값에만 존재

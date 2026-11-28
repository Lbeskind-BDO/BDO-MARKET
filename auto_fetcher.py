# -*- coding: utf-8 -*-
"""백그라운드 자동 수집기 (작업 스케줄러에서 pythonw로 실행). 어디서 실행하든 이 파일 위치 기준으로 동작."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bdo_core as core

RUN_LOCK = os.path.join(core.BASE, "bdo_fetcher_run")

def main():
    try:
        with core.FileLock(RUN_LOCK, timeout=1, stale=300):      # 중복 실행 방지
            for attempt in range(1, 6):                            # 부팅 직후 네트워크 미준비 대비 재시도
                try:
                    ok, fail = core.run_update()
                    if ok: return 0
                    core.log(f"성공 0건 (시도 {attempt}/5)")
                except Exception as e:
                    core.log(f"수집 예외 (시도 {attempt}/5): {e!r}")
                time.sleep(30 * attempt)
            return 1
    except TimeoutError:
        core.log("이미 다른 수집이 실행 중 - 건너뜀"); return 0

if __name__ == "__main__":
    sys.exit(main())

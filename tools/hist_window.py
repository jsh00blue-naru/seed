"""과거분(history)이 쓸 수 있는 시간(분) — 다음 매일 수집이 시작되기 전에 끝나도록.

12-01: 13:00 history 예약이 19:46 에 늦게 시작해 5시간 동안 메리츠 실행 줄(concurrency meritz)을 잡고 있으면
21:00 국내 수집이 뒤로 밀린다. 그래서 시작할 때 다음 보호 시각까지 남은 시간만 쓰고, 너무 적으면 건너뛴다.
보호 시각(한국): 국내 수집 월~금 21:00 · 미국 수집 화~토 06:20 · 미국 애프터 화~토 18:10. 여유 15분.
출력: 남은 분(정수). 사용: python3 tools/hist_window.py [--now 2026-12-01T19:46]
"""
import argparse
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
MARGIN = 15
# (요일 0=월, 시, 분)
STARTS = [(d, 21, 0) for d in range(0, 5)] + [(d, 6, 20) for d in range(1, 6)] + [(d, 18, 10) for d in range(1, 6)]


def minutes_left(now):
    best = None
    for k in range(0, 8):
        day = (now + timedelta(days=k)).date()
        for wd, h, m in STARTS:
            if day.weekday() != wd:
                continue
            t = datetime(day.year, day.month, day.day, h, m, tzinfo=KST)
            if t > now and (best is None or t < best):
                best = t
        if best:
            break
    return max(0, int((best - now).total_seconds() // 60) - MARGIN)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", default="")
    a = ap.parse_args(argv)
    now = datetime.fromisoformat(a.now).replace(tzinfo=KST) if a.now else datetime.now(KST)
    print(minutes_left(now))


if __name__ == "__main__":
    main()

import importlib.util, os
from datetime import datetime
spec = importlib.util.spec_from_file_location("hw", os.path.join(os.path.dirname(__file__), "..", "tools", "hist_window.py"))
hw = importlib.util.module_from_spec(spec); spec.loader.exec_module(hw)
T = lambda s: datetime.fromisoformat(s).replace(tzinfo=hw.KST)


def test_late_start_before_kr():
    assert hw.minutes_left(T("2026-12-01T19:46")) == 59           # 화 19:46 → 21:00 까지 74분 − 15
    assert hw.minutes_left(T("2026-12-01T20:50")) == 0


def test_normal_slots():
    assert hw.minutes_left(T("2026-12-01T13:00")) == 5 * 60 - 5    # 화 13:00 → 18:10 미국 애프터
    assert hw.minutes_left(T("2026-12-02T00:30")) == 5 * 60 + 35   # 수 00:30 → 06:20
    assert hw.minutes_left(T("2026-12-06T13:00")) > 24 * 60        # 일요일 → 월 21:00

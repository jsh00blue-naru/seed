import importlib.util, os
from datetime import datetime
spec = importlib.util.spec_from_file_location("guard", os.path.join(os.path.dirname(__file__), "..", "tools", "guard.py"))
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
T = lambda s: datetime.fromisoformat(s).replace(tzinfo=g.KST)
row = lambda at, job, m, res: {"시각": at, "작업": job, "시장": m, "결과": res}


def test_kr_missing_then_prep_waits():
    todo = g.decide(T("2026-11-30T21:47"), [], [], [], set())
    assert ("daily.yml", {"market": "KR", "limit": "0"}) in todo
    todo = g.decide(T("2026-11-30T23:43"), [], [], [], set())
    assert all(w != "report.yml" for w, _ in todo)  # 국내 수집 전엔 준비 안 함


def test_kr_done_prep():
    rows = [row("2026-11-30 21:12:00", "매일", "KR", "정상")]
    todo = g.decide(T("2026-11-30T23:43"), rows, [], [], set())
    assert todo == [("report.yml", {"mode": "prep", "date": "2026-12-01"})]
    assert g.decide(T("2026-11-30T23:43"), rows, [], ["벼리_분석"], set()) == []


def test_two_fails_stop():
    rows = [row("2026-11-30 21:12:00", "매일", "KR", "실패"), row("2026-11-30 22:00:00", "매일", "KR", "실패")]
    assert g.decide(T("2026-11-30T22:41"), rows, [], ["x"], set()) == []


def test_us_and_send():
    todo = g.decide(T("2026-12-01T08:43"), [], ["벼리_분석", "가람_보고서"], [], set())
    assert ("daily.yml", {"market": "US", "limit": "0"}) in todo
    assert ("report.yml", {"mode": "merge", "date": "2026-12-01"}) in todo
    assert ("report.yml", {"mode": "send", "date": "2026-12-01"}) in todo
    rows = [row("2026-12-01 06:40:00", "매일", "US", "정상")]
    assert g.decide(T("2026-12-01T08:43"), rows, ["합본", "발송완료.txt"], [], set()) == []


def test_active_and_sunday():
    assert g.decide(T("2026-12-01T08:43"), [row("2026-12-01 06:40:00", "매일", "US", "정상")], ["a"], [], {"report.yml"}) == []
    # 일요일 밤: 월요일 준비(국내 수집 조건 없음)
    assert g.decide(T("2026-12-06T23:43"), [], [], [], set()) == [("report.yml", {"mode": "prep", "date": "2026-12-07"})]
    # 토요일 밤: 일요일 보고서 없음
    assert g.decide(T("2026-12-05T23:43"), [], [], [], set()) == []
    # 토요일 아침 미국 수집(뉴욕 금요일)
    assert ("daily.yml", {"market": "US", "limit": "0"}) in g.decide(T("2026-12-05T07:47"), [], ["a"], [], set())


def test_no_resend_after_logged_send():
    rows = [row("2026-12-01 06:40:00", "매일", "US", "정상"), row("2026-12-01 08:41:28", "보고서발송", "", "실패")]
    assert g.decide(T("2026-12-01T09:27"), rows, ["합본"], [], set()) == []


def test_us_window_opens_0630():
    """12-01: 미국 수집 구조는 06:30부터(전엔 06:45라 06:58 에야 시작 → 요약이 07:37 에 나옴)"""
    assert ("daily.yml", {"market": "US", "limit": "0"}) in g.decide(T("2026-12-02T06:33"), [], ["a"], [], set())
    assert ("daily.yml", {"market": "US", "limit": "0"}) not in g.decide(T("2026-12-02T06:25"), [], ["a"], [], set())
    # 06:20 예약이 이미 돌고 있으면 겹쳐 걸지 않음
    assert g.decide(T("2026-12-02T06:33"), [], ["a"], [], {"daily.yml"}) == []


def test_intraday_kr_row_not_done():
    """12-01: 장중 10:12 에 남은 국내 '정상' 기록은 밤 수집을 끝난 것으로 보지 않는다"""
    rows = [row("2026-12-01 10:12:33", "매일", "KR", "정상")]
    assert ("daily.yml", {"market": "KR", "limit": "0"}) in g.decide(T("2026-12-01T21:47"), rows, ["a"], [], set())
    rows2 = rows + [row("2026-12-01 21:31:00", "매일", "KR", "정상")]
    assert ("daily.yml", {"market": "KR", "limit": "0"}) not in g.decide(T("2026-12-01T21:47"), rows2, ["a"], [], set())

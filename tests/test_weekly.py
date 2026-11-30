from seed import weekly as w


def test_week_days_and_change():
    assert w.week_days("2026-11-27") == ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"]
    assert w.week_days("2026-12-02") == ["2026-11-30", "2026-12-01", "2026-12-02"]
    # 월 100(+0%), 금 110 → +10%
    assert abs(w.week_change({"p": "100", "전일대비율": "0"}, {"p": "110"}, "p") - 10) < 1e-9
    # 월 종가 105 가 +5% → 기준 100, 금 99 → -1%
    assert abs(w.week_change({"p": "105", "전일대비율": "5"}, {"p": "99"}, "p") + 1) < 1e-9

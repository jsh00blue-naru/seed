from datetime import datetime, timedelta, timezone
from seed import daily

KST = timezone(timedelta(hours=9))
NY = timezone(timedelta(hours=-5))


def test_too_early():
    assert daily.too_early("KR", datetime(2026, 12, 1, 10, 12, tzinfo=KST))      # 장중
    assert daily.too_early("KR", datetime(2026, 12, 1, 15, 39, tzinfo=KST))
    assert not daily.too_early("KR", datetime(2026, 12, 1, 15, 40, tzinfo=KST))
    assert not daily.too_early("KR", datetime(2026, 12, 1, 21, 0, tzinfo=KST))
    assert daily.too_early("US", datetime(2026, 12, 1, 10, 0, tzinfo=NY))         # 뉴욕 장중
    assert not daily.too_early("US", datetime(2026, 12, 1, 16, 30, tzinfo=NY))    # 한국 06:30 = 뉴욕 16:30

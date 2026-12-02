import pandas as pd
from seed import quant as q


def test_merge_recent_rescales_on_split():
    old = pd.DataFrame({"date": ["2026-11-01", "2026-11-02"], "close": [1000.0, 1000.0], "frg": [10.0, 10.0]})
    new = pd.DataFrame({"date": ["2026-11-02", "2026-11-03"], "close": [500.0, 510.0], "frg": [20.0, 5.0]})
    m = q.merge_recent(old, new)
    assert list(m["date"]) == ["2026-11-01", "2026-11-02", "2026-11-03"]
    assert m["close"].tolist() == [500.0, 500.0, 510.0]
    assert m["frg"].iloc[0] == 20.0


def test_sign_format():
    assert q.sg(1.234) == "+1.2%" and q.sg(-2.0) == "−2.0%" and q.sg(float("nan")) == "—"

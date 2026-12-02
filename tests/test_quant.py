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


def test_holdings_entry_exit():
    import numpy as np, pandas as pd
    from seed import quant as q
    idx = [f"2026-01-{i:02d}" for i in range(1, 31)]
    C = pd.DataFrame({c: np.linspace(100, 110, 30) for c in "ABCD"}, index=idx)
    log = pd.DataFrame({"date": ["2026-01-02", "2026-01-02", "2026-01-25"], "code": ["A", "B", "B"],
                        "kind": ["pick", "pick", "exit"]})
    sc = pd.Series({"A": 0.9, "B": 0.5, "C": 0.8, "D": 0.1})
    picks = sc.sort_values(ascending=False).head(2)
    new, exits, keep = q.holdings(log, C, sc, idx[-1], picks)
    assert new == ["C"]                       # A 는 이미 보유
    assert [x[0] for x in exits] == ["A"] and exits[0][4].endswith("경과")  # 20거래일 넘김
    assert keep == []                         # B 는 이미 청산 기록

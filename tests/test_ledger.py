import os
from seed import ledger as l


def w(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8-sig").write(t)


def test_ledger_flow(tmp_path):
    t = str(tmp_path)
    st = "종목코드,종목명,종류,시장,주식현재가\n006400,삼성SDI,ST,KOSPI,{p}\n036930,주성엔지니어링,ST,KOSDAQ,{q}\n"
    ix = "지수코드,한글종목명,현재지수\nKGG01P,코스피,{a}\nQGG01P,코스닥,{b}\n"
    # 보고서(11-30) 받은 날 = 기준일, 그날 시가(없으면 종가)가 기준가. 수익률은 다음 거래일(12-01)부터
    w(f"{t}/d1/01_그날상태/KR/2026/2026-11-30_국내_상태.csv", st.format(p=100, q=200))
    w(f"{t}/d1/05_시장/지수/2026/2026-11-30_국내지수.csv", ix.format(a=1000, b=500))
    w(f"{t}/prev/가람_보고서.txt", "## 7. 주목 종목\n- 삼성SDI(006400) [벼리·나루·가람]: 강함\n- 주성엔지니어링(036930) [나루]: x\n## 8. 위험\n")
    w(f"{t}/prev/보고서날짜.txt", "2026-11-30")
    rows, added, filled = l.update(f"{t}/led.csv", "KR", "2026-11-30", f"{t}/d1", f"{t}/prev", ["2026-11-27"], "")
    assert added == 2 and filled == 0
    w(f"{t}/d2/01_그날상태/KR/2026/2026-12-01_국내_상태.csv", st.format(p=110, q=190))
    w(f"{t}/d2/05_시장/지수/2026/2026-12-01_국내지수.csv", ix.format(a=1010, b=500))
    rows, added, filled = l.update(f"{t}/led.csv", "KR", "2026-12-01", f"{t}/d2", f"{t}/prev", ["2026-11-27", "2026-11-30"], "")
    assert added == 0 and filled == 2
    r = {x["종목코드"]: x for x in rows}
    assert r["006400"]["1일_수익률%"] == "10.00" and r["006400"]["1일_지수대비%"] == "9.00"
    assert r["036930"]["1일_수익률%"] == "-5.00" and r["036930"]["1일_지수대비%"] == "-5.00"  # 코스닥 지수 기준
    assert r["036930"]["고른AI"] == "나루"
    rows, added, filled = l.update(f"{t}/led.csv", "KR", "2026-12-01", f"{t}/d2", f"{t}/prev", ["2026-11-27", "2026-11-30"], "")
    assert added == 0 and filled == 0 and len(rows) == 2
    sb = "\n".join(l.scoreboard(rows, "KR"))
    assert "| 나루 | 2 |" in sb and "| 벼리·가람 일치 | 1 |" in sb

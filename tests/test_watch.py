import os
from seed import watch as w
from seed import ledger as l


def wr(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8-sig").write(t)


ST = "종목코드,종목명,종류,시장,주식현재가\n006400,삼성SDI,ST,KOSPI,{a}\n036930,주성엔지니어링,ST,KOSDAQ,{b}\n068270,셀트리온,ST,KOSPI,{c}\n"
IX = "지수코드,한글종목명,현재지수\nKGG01P,코스피,1000\nQGG01P,코스닥,500\n"
REP = """## 3. 관찰 목록 판단
| 시장 | 종목 | 코드 | 판단 | 고른AI | 이유 |
|---|---|---|---|---|---|
| 국내 | 삼성SDI | 006400 | 편입 | 나루·가람 | 외·기 동시 |
| 국내 | 주성엔지니어링 | 036930 | 편입 | 가람 | 대금 |
| 미국 | 마이크론 | MU | 편입 | 나루 | 메모리 |
## 4. AI 의견 비교
"""


def setup(t, day, a, b, c):
    wr(f"{t}/{day}/01_그날상태/KR/2026/{day}_국내_상태.csv", ST.format(a=a, b=b, c=c))
    wr(f"{t}/{day}/05_시장/지수/2026/{day}_국내지수.csv", IX)


def test_table_parse_tabs():
    rows = w.judge_rows("## 관찰 목록 판단\n시장\t종목\t코드\t판단\t고른AI\t이유\n국내\t삼성SDI\t006400\t유지\t나루\tx\n## 다음")
    assert rows and rows[0]["판단"] == "유지" and rows[0]["코드"] == "006400"


def test_watch_flow(tmp_path):
    t = str(tmp_path)
    setup(t, "2026-11-30", 100, 100, 100)     # 보고서 받은 날 = 편입가
    setup(t, "2026-12-01", 105, 89, 100)      # 주성 −11% → 손절
    f = f"{t}/watch.csv"
    rows, log = w.update(f, "KR", "2026-11-30", f"{t}/2026-11-30", REP, "2026-11-30", ["2026-11-27"], "")
    assert {r["종목명"] for r in rows} == {"삼성SDI", "주성엔지니어링"}   # 미국 줄은 KR 에서 안 받음
    rows, log = w.update(f, "KR", "2026-12-01", f"{t}/2026-12-01", REP, "2026-11-30", ["2026-11-27", "2026-11-30"], "")
    st = {r["종목명"]: r for r in rows}
    assert st["삼성SDI"]["상태"] == "관찰" and st["삼성SDI"]["수익률%"] == "5.00" and st["삼성SDI"]["고른AI"] == "나루·가람"
    assert st["주성엔지니어링"]["상태"] == "편출" and "손절" in st["주성엔지니어링"]["편출사유"]
    # 다음 보고서(12-01): 삼성SDI 빼기(AI 둘), 주성 다시 편입(편출 뒤 새 줄)
    rep2 = REP.replace("| 국내 | 삼성SDI | 006400 | 편입 | 나루·가람 |", "| 국내 | 삼성SDI | 006400 | 빼기 | 나루·가람 |")
    rows, log = w.update(f, "KR", "2026-12-01", f"{t}/2026-12-01", rep2, "2026-12-01", ["2026-11-27", "2026-11-30"], "")
    sdi = [r for r in rows if r["종목명"] == "삼성SDI"]
    assert sdi[0]["상태"] == "편출" and sdi[0]["편출사유"] == "AI 빼기"
    assert sum(1 for r in rows if r["종목명"] == "주성엔지니어링") == 2
    assert "<svg" in w.spark_svg(["100", "105", "103"])


def test_ledger_takes_only_new(tmp_path):
    t = str(tmp_path)
    setup(t, "2026-11-30", 110, 100, 100)
    wr(f"{t}/prev/가람_보고서.txt", REP)
    wr(f"{t}/prev/보고서날짜.txt", "2026-11-30")
    rows, added, filled = l.update(f"{t}/led.csv", "KR", "2026-11-30", f"{t}/2026-11-30", f"{t}/prev", ["2026-11-27"], f"{t}/2026-11-27")
    assert added == 2 and {r["고른AI"] for r in rows} == {"나루·가람", "가람"}

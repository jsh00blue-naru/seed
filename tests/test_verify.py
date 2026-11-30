import os
from seed import verify as v


def _data(tmp):
    def w(rel, text):
        p = os.path.join(tmp, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(text)
    w("01_그날상태/KR/2026/2026-11-27_국내_상태.csv",
      "종목코드,종목명,종류,주식현재가,전일대비율,누적거래대금\n005930,삼성전자,ST,179500,4.79,2518100000000\n")
    w("01_그날상태/US/2026/2026-11-27_미국_상태.csv",
      "종목코드,종목명,현재가,누적거래량,전일대비율,ETF여부,레버리지\nMU,MICRON,646.95,26905000,7.60,N,\nUVIX,2X LONG VIX FUTURES ETF,10,1000,-15.21,Y,2.0\n")
    w("05_시장/지수/2026/2026-11-27_국내지수.csv", "지수코드,한글종목명,현재지수,전일대비율,상승종목수,하락종목수\nKGG01P,코스피,4915.68,4.34,783,109\n")
    w("05_시장/순위/2026/2026-11-27_기관.csv", "단축종목코드,전일대비율,기관순매수거래대금\n005930,4.73,27640\n")
    w("07_공시/KR/2026/2026-11-27_공시.csv", "접수일자,접수번호,회사명,종목코드,보고서명\n2026-11-27,20261126000966,KS인더스트리,101000,주요사항보고서(유상증자결정)\n")


def test_verify(tmp_path):
    _data(str(tmp_path))
    D = v.Data(str(tmp_path))
    text = ("코스피 4,915.68(+4.34%, 상승 783/하락 109). 삼성전자(25,181억, +4.79%) 두 종목이 약 28.7% 차지.\n"
            "MU 646.95(+7.06%). 인버스 ETF(UVIX -15.21%) 급락. 기관 삼성전자 +4.73%/27,640.\n"
            "- KS인더스트리(101000): 주요사항보고서(유상증자결정, 접수번호상 11-26)\n")
    ok, wrong, unknown, disc, basis = v.check(text, D)
    ws = " ".join(c for c, _ in wrong)
    assert "MU +7.06%" in ws and "UVIX" in ws
    assert "코스피" not in ws and "28.7" not in ws
    assert any("101000" in c for s, c, _ in disc if s == "틀림")
    assert any("삼성전자 +4.73%" in c for c, _ in basis)


def test_verify_score_and_form_names_not_unknown(tmp_path):
    """12-01: '삼성전자 | 005930 | 편입 | 5점 양매수' 의 점수·'6-K' 같은 서식 이름은 값이 아님 → 확인 못 함에 안 올라감"""
    _data(str(tmp_path))
    D = v.Data(str(tmp_path))
    text = "| 국내 | 삼성전자 | 005930 | 편입 | 나루 | 5점 양매수 +4.79% |\n삼성전자 6-K 제출\n"
    ok, wrong, unknown, disc, basis = v.check(text, D)
    assert not unknown and not wrong
    assert any("삼성전자 +4.79%" in c for c, _ in ok)

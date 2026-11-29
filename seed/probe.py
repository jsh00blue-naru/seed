"""자료마다 몇 년 전까지 받을 수 있는지 재는 실측 도구.

로그에는 건수·날짜 범위·오류 코드만 남긴다(시세 값은 찍지 않는다).
실행: python3 -m seed.probe
"""
import os
import sys
import time

from .meritz import Meritz, MeritzError, TransportError

DATE_KEYS = ("date", "korea_date", "fnaf_yymm", "stck_bsop_date", "bsop_date")


def _dates(rows):
    ds = []
    for r in rows:
        for k in DATE_KEYS:
            v = str(r.get(k) or "").strip()
            if v:
                ds.append(v)
                break
    return ds


def call(c, path, params, pages=1):
    """(건수, 최소일, 최대일, 페이지수, 오류) 를 돌려준다."""
    try:
        if pages > 1:
            n = {"p": 0}

            def stop(_):
                n["p"] += 1
                return False
            rows = c.get_pages(path, params, max_pages=pages, stop=stop)
            np = n["p"]
        else:
            d = c.request("GET", path, params)
            rows = d.get("data") or []
            if isinstance(rows, dict):
                rows = [rows]
            np = 1
    except (MeritzError, TransportError) as e:
        return 0, "", "", 0, getattr(e, "code", type(e).__name__)
    ds = _dates(rows)
    return len(rows), min(ds) if ds else "", max(ds) if ds else "", np, ""


def year_scan(c, label, path, base, years, out):
    """해마다 from/to 를 1년씩 넣어 자료가 있는 첫 해를 찾는다."""
    first, total, errs = None, 0, {}
    for y in years:
        n, lo, hi, _, err = call(c, path, dict(base, **{"from": f"{y}0101", "to": f"{y}1231"}))
        if err:
            errs[err] = errs.get(err, 0) + 1
        if n and first is None:
            first = (y, lo)
        total += n
    out(f"{label}: 첫 자료 {first[1] if first else '없음'} · 합계 {total}건 · 오류 {errs or '없음'}")


def page_scan(c, label, path, params, pages, out):
    n, lo, hi, np, err = call(c, path, params, pages=pages)
    out(f"{label}: {n}건 · {lo} ~ {hi} · {np}페이지{'(상한)' if np >= pages else ''} · 오류 {err or '없음'}")


def main():
    key, secret = os.environ.get("MERITZ_APP_KEY", ""), os.environ.get("MERITZ_APP_SECRET", "")
    if not key or not secret:
        raise SystemExit("MERITZ_APP_KEY / MERITZ_APP_SECRET 가 없습니다")
    c = Meritz(key, secret, os.environ.get("MERITZ_MAC") or "D6501F6181DD", min_interval=0.11)
    c.token()
    out = lambda s: print(s, flush=True)  # noqa: E731
    t0 = time.time()
    old = range(1975, 2027)
    kr = "/market/v1/candles/days"
    us = "/market/v1/overseas/candles/days"

    out("== 국내 일봉")
    year_scan(c, "삼성전자 KRX 수정", kr, {"mrkt_div_code": "J", "iscd": "005930", "mod_stpr_cls_code": "0"}, old, out)
    year_scan(c, "삼성전자 KRX 원주가", kr, {"mrkt_div_code": "J", "iscd": "005930", "mod_stpr_cls_code": "1"}, old, out)
    year_scan(c, "삼성전자 통합(TJ)", kr, {"mrkt_div_code": "TJ", "iscd": "005930", "exch_use_yn": "Y"}, range(2015, 2027), out)
    year_scan(c, "삼성전자 NXT(NJ)", kr, {"mrkt_div_code": "NJ", "iscd": "005930"}, range(2023, 2027), out)
    year_scan(c, "KODEX200 KRX", kr, {"mrkt_div_code": "J", "iscd": "069500"}, range(2000, 2027), out)

    out("== 미국 일봉")
    for sym, ex in (("IBM", "NY"), ("AAPL", "OQ"), ("SPY", "AX")):
        year_scan(c, f"{sym} 수정", us, {"mrkt_div_code": "OV", "mrkt_cls_code": ex, "iscd": sym,
                                        "dely_rltm_cls_code": "0", "mod_stpr_cls_code": "0"}, old, out)
    year_scan(c, "AAPL 원주가", us, {"mrkt_div_code": "OV", "mrkt_cls_code": "OQ", "iscd": "AAPL",
                                    "dely_rltm_cls_code": "0", "mod_stpr_cls_code": "1"}, old, out)

    out("== 국내 투자자·프로그램")
    year_scan(c, "투자자 동향", "/market/v1/investors", {"mrkt_div_code": "J", "iscd": "005930"}, range(1995, 2027), out)
    year_scan(c, "투자자 동향 상세", "/market/v1/investors/detail", {"mrkt_div_code": "J", "iscd": "005930"}, range(2005, 2027), out)
    year_scan(c, "프로그램 매매", "/market/v1/program-trading/days", {"mrkt_div_code": "J", "iscd": "005930"}, range(1995, 2027), out)
    n, lo, hi, _, err = call(c, "/market/v1/investors", {"mrkt_div_code": "J", "iscd": "005930", "from": "20250101", "to": "20251231"})
    out(f"투자자 동향 1년 한 번에: {n}건 · {lo}~{hi} · 오류 {err or '없음'}")

    out("== 국내 재무")
    for j, nm in (("1", "연간"), ("2", "분기")):
        page_scan(c, f"재무 요약 {nm}", "/market/v1/financials/summary", {"shrn_iscd": "A005930", "job_cls_code": j}, 1, out)

    out("== 지수")
    page_scan(c, "코스피 지수 일봉", "/market/v1/index/candles/days", {"iscd": "KGG01P", "period_cls_code": "D"}, 400, out)
    year_scan(c, "나스닥 지수 일봉", "/market/v1/overseas/index/candles/days", {"iscd": "NAS@IXIC", "period_cls_code": "D"}, old, out)

    out("== 분봉 (필요할 때 받기용 참고)")
    page_scan(c, "삼성전자 1분봉", "/market/v1/candles/minutes", {"mrkt_div_code": "J", "iscd": "005930", "hour_cls_code": "60"}, 300, out)
    page_scan(c, "AAPL 1분봉", "/market/v1/overseas/candles/minutes", {"mrkt_div_code": "OV", "mrkt_cls_code": "OQ", "iscd": "AAPL",
                                                                     "dely_rltm_cls_code": "0", "hour_cls_code": "60"}, 300, out)

    out("== 시장일·환율·원자재")
    page_scan(c, "거래일 정보", "/reference/v1/market-days", {}, 1, out)
    page_scan(c, "원달러", "/market/v1/overseas/fx/prices", {"iscd": "USDKRWSMBS"}, 1, out)
    page_scan(c, "금", "/market/v1/overseas/commodities/prices", {"mrkt_div_code": "FN", "iscd": "COM@GC"}, 1, out)

    out(f"끝: {time.time() - t0:.0f}초, 호출 {c.calls}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

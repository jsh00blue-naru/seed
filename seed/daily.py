"""매일 수집 — 그날 안 받으면 다시 못 받는 자료를 사람이 읽는 한글 CSV 로 out/ 아래에 만든다.
out/ 의 폴더 구조는 구글 드라이브 seed자료/ 와 같다(워크플로가 그대로 올린다).

국내(밤 9시): 전 종목 상태 · 국내 지수 · 투자자/프로그램 순위 · VI 종목 · 종목 목록
미국(아침 6시 20분): 전 종목 상태 · 해외 지수 · 환율 · 원자재 · 종목 목록

휴장일: 대표 지수의 최종거래일이 오늘(국내는 한국 날짜, 미국은 뉴욕 날짜)이 아니면 받지 않는다.
실행: python3 -m seed.daily KR|US [--out out] [--limit N] [--force]
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import master
from .meritz import Meritz, MeritzError, TransportError
from .snapshot import collect, download, targets
from .table import Table

KST = timezone(timedelta(hours=9))
NY = ZoneInfo("America/New_York")

KR_INDEX = ["KGG01P", "QGG01P", "K2G01P", "XGG01P"] + [f"KGS{i:02d}P" for i in range(1, 23)] + \
           [f"QGS{i:02d}P" for i in range(1, 94)]
US_INDEX = ["NAS@IXIC", "DJI@DJI", "SPI@SPX", "NAS@SOX", "NII@NI225", "HSI@HSI", "SHS@000001"]
FX = ["USDKRWSMBS", "JPYKRWCOMP", "CNYKRWCOMP", "EURKRWCOMP", "EURUSDCOMP", "USDJPYCOMP", "EURJPYCOMP",
      "GBPUSDCOMP", "USDCHFCOMP", "USDCADCOMP", "AUDUSDCOMP", "USDHKDCOMP", "USDSGDCOMP"]
COMMODITY = [("FN", c) for c in (
    "COM@GC COM@SI NYM@PL NYM@PA COM@HG LME@CDA LME@ADY LME@NAA LME@ZDY LME@ZDA LME@NDY LME@NDA LME@SDY "
    "LME@SDA LME@PDY LME@PDA NYM@CL IPE@EB SPT@DU CBT$ZC CBT$ZW CBT$ZS CBT$ZM CBT$ZL CBT$ZO NYB@KC NYB@CC "
    "NYB@SB NYB@CT CME@ES CME@NQ").split()] + [("N", "ETC@DXY00")]
PERIOD_KIND = {"000": "외국인", "001": "기관합계", "011": "연기금"}  # 기간 순매수 API 는 코드 체계가 다름
INVESTOR_KIND = {"0": "기관합계", "9": "증권", "3": "보험", "1": "투신", "4": "종금", "2": "은행",
                 "5": "연기금", "10": "사모펀드", "11": "기타법인"}


def _rows(d):
    x = d.get("data")
    if isinstance(x, dict):
        return [x]
    return x or []


def pmap(fn, xs, n=6):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(fn, xs))


def safe(client, path, params, log):
    try:
        return _rows(client.request("GET", path, params))
    except (MeritzError, TransportError) as e:
        log(f"  건너뜀 {path} {params.get('iscd', '')}: {getattr(e, 'code', type(e).__name__)}")
        return []


def trade_date(client, market):
    """대표 지수(코스피·나스닥) 일봉의 가장 최근 일자 YYYYMMDD = 마지막 거래일."""
    if market == "KR":
        r = _rows(client.request("GET", "/market/v1/index/candles/days", {"iscd": "KGG01P", "period_cls_code": "D"}))
    else:
        r = _rows(client.request("GET", "/market/v1/overseas/index/candles/days",
                                 {"iscd": "NAS@IXIC", "period_cls_code": "D"}))
    ds = [str(x.get("date") or "").strip() for x in r]
    ds = [d for d in ds if d.isdigit() and d != "00000000"]
    return max(ds) if ds else ""


def ymd(s):
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def state_table(client, market, items, collected_at, log):
    api = "/market/v1/prices" if market == "KR" else "/market/v1/overseas/prices"
    rows, _ = collect(client, market, items, threads=8, log=log)
    t = Table(api)
    for it, r in zip(items, rows):
        if r:
            t.add([("수집시각", collected_at), ("종목코드", it[0]), ("종목명", it[1]), ("종류", it[2]),
                   ("시장", it[3])], r)
    return t


def index_table(client, market, collected_at, log):
    api = "/market/v1/index/prices" if market == "KR" else "/market/v1/overseas/index/prices"
    t = Table(api)
    codes = KR_INDEX if market == "KR" else US_INDEX
    for code, rows in zip(codes, pmap(lambda c: safe(client, api, {"iscd": c}, log), codes)):
        for r in rows:
            if str(r.get("kor_isnm") or "").strip():  # 없는 코드는 빈 값으로 온다
                t.add([("수집시각", collected_at), ("지수코드", code)], r)
    return t


def fx_tables(client, collected_at, log):
    fx = Table("/market/v1/overseas/fx/prices")
    for code, rows in zip(FX, pmap(lambda c: safe(client, "/market/v1/overseas/fx/prices", {"iscd": c}, log), FX)):
        for r in rows:
            fx.add([("수집시각", collected_at), ("코드", code)], r)
    cm = Table("/market/v1/overseas/commodities/prices")
    res = pmap(lambda dc: safe(client, "/market/v1/overseas/commodities/prices",
                                {"mrkt_div_code": dc[0], "iscd": dc[1]}, log), COMMODITY)
    for (div, code), rows in zip(COMMODITY, res):
        for r in rows:
            cm.add([("수집시각", collected_at), ("코드", code)], r)
    return fx, cm


def ranking_tables(client, date, collected_at, log):
    """국내 순위: API 마다 열이 달라 API 별로 표 하나씩."""
    out = {}

    def run(name, api, params_list):
        t = Table(api)
        res = pmap(lambda lp: safe(client, api, lp[1], log), params_list)
        for (label, _), rows in zip(params_list, res):
            for i, r in enumerate(rows, 1):
                t.add([("수집시각", collected_at), ("구분", label), ("순위", i)], r)
        out[name] = t

    sides = [("0", "순매수"), ("1", "순매도")]
    run("외국인", "/market/v1/investors/rankings/foreign",
        [(f"{s}·{u}", {"mrkt_div_code": "TV", "div_cls_code": uc, "rank_sort_cls_code": sc})
         for sc, s in sides for uc, u in (("0", "수량"), ("1", "금액"))])
    run("기관", "/market/v1/investors/rankings/institutions",
        [(f"{k}·{s}·금액", {"mrkt_div_code": "TV", "div_cls_code": "1", "rank_sort_cls_code": sc, "invr_cls_code": c})
         for c, k in INVESTOR_KIND.items() for sc, s in sides])
    run("외국계", "/market/v1/investors/rankings/foreign-firms",
        [(f"{s}·금액", {"mrkt_div_code": "TJ", "rank_sort_cls_code": sc, "div_cls_code": "2"})
         for sc, s in (("1", "순매수"), ("2", "순매도"))])
    run("프로그램매수", "/market/v1/rankings/program-buy",
        [(n, {"mrkt_cls_code": c}) for c, n in (("K", "코스피"), ("Q", "코스닥"))])
    run("VI발동", "/market/v1/vi-stocks",
        [("전체", {"input_date": date, "aply_cls_code": "0", "kind_code": "0", "exch_clcd": "AL"})])
    run("체결강도", "/market/v1/rankings/trade-strength", [("통합", {"mrkt_div_code": "TJ"})])
    run("신고가신저가", "/market/v1/rankings/new-high-low",
        [(f"{hn}·{dn}·돌파유지", {"mrkt_div_code": "TJ", "blng_cls_code": h, "div_cls_code": "2", "cnt1": c})
         for h, hn in (("1", "신고가"), ("2", "신저가")) for c, dn in (("20", "20일"), ("60", "60일"), ("250", "250일"), ("0", "연중"))])
    run("상하한가이탈", "/market/v1/rankings/limit-breakaway",
        [(n, {"rank_sort_cls_code": "1", "sctn_cls_code": c}) for c, n in (("0", "상한가후하락"), ("1", "하한가후상승"))])
    run("호가잔량", "/market/v1/rankings/orderbook-volume",
        [(n, {"rank_sort_cls_code": c}) for c, n in (("13", "순매수잔량"), ("14", "순매도잔량"), ("15", "매수잔량비율"), ("16", "매도잔량비율"))])
    run("시총구성비", "/market/v1/rankings/market-cap-weight",
        [(n, {"iscd": c, "rank_sort_cls_code": "0"}) for c, n in (("KGG01P", "코스피"), ("QGG01P", "코스닥"), ("K2G01P", "코스피200"))])
    run("신고가신저가근접", "/market/v1/rankings/near-high-low",
        [(f"{n}·250일·5%", {"cnt1": "250", "blng_cls_code": c, "nmix_prc1": "5"}) for c, n in (("0", "신고가근접"), ("1", "신저가근접"))])
    run("예상체결등락", "/market/v1/rankings/expected-price-change",
        [(f"장마감·{n}", {"rank_sort_cls_code": c, "blng_cls_code": "0", "mkop_cls_code": "1"}) for c, n in (("1", "상승률"), ("4", "하락률"), ("6", "체결량"))])
    run("등락률", "/market/v1/rankings/price-change",
        [(n, {"mrkt_div_code": "TJ", "div_cls_code": d, "rank_sort_cls_code": r}) for d, r, n in (
            ("7", "0", "상승률"), ("8", "0", "하락률"), ("0", "0", "상한가"), ("4", "0", "하한가"),
            ("1", "1", "연속상승"), ("3", "1", "연속하락"))])
    run("대량체결", "/market/v1/rankings/block-trade-count", [("전체", {})])
    # 기관·외국인 기간 순매수(5일·20일, 금액) — 연속·누적 수급(2026-11-30 사용자)
    run("기간순매수", "/market/v1/investors/rankings/period",
        [(f"{k}·{n}일·{s}", {"mrkt_div_code": "TV", "invr_cls_code": c, "day_week_month_yr": "D", "cnt1": n,
                             "rank_sort_cls_code": "1", "div_cls_code": sc})
         for c, k in PERIOD_KIND.items() for n in ("5", "20") for sc, s in sides])
    return out


def us_ranking_tables(client, collected_at, log):
    out = {}
    base = {"dely_rltm_cls_code": "0", "ntnl_code": "US"}

    def run(name, api, params_list):
        t = Table(api)
        res = pmap(lambda lp: safe(client, api, dict(base, **lp[1]), log), params_list)
        for (label, _), rows in zip(params_list, res):
            for i, r in enumerate(rows, 1):
                t.add([("수집시각", collected_at), ("구분", label), ("순위", i)], r)
        out[name] = t

    run("거래량급증", "/market/v1/overseas/rankings/volume-surge", [("5일대비", {"blng_cls_code": "1", "date1": "5"})])
    run("신고가신저가근접", "/market/v1/overseas/rankings/near-high-low",
        [(f"{n}·90일·1%", {"blng_cls_code": c, "date1": "90", "optn1": "1"}) for c, n in (("0", "신고가근접"), ("1", "신저가근접"))])
    run("신고가신저가", "/market/v1/overseas/rankings/new-high-low",
        [(f"{n}·60일·돌파유지", {"blng_cls_code": c, "date1": "60", "optn1": "1"}) for c, n in (("0", "신고가"), ("1", "신저가"))])
    run("거래량", "/market/v1/overseas/rankings/volume", [("당일", {"date1": "0"})])
    run("거래대금", "/market/v1/overseas/rankings/trade-value", [("당일", {"date1": "0"})])
    run("기간등락률", "/market/v1/overseas/rankings/indicators",
        [(f"{d}일·{n}", {"date1": d, "rank_sort_cls_code": "0", "rank_sort_cls_code4": c})
         for d in ("5", "20") for c, n in (("0", "상위"), ("1", "하위"))])
    return out


def after_table(client, items, collected_at, log):
    """국내 시간외 단일가(16~18시) — 전 종목."""
    api = "/market/v1/prices/after"
    t = Table(api)
    res = pmap(lambda it: safe(client, api, {"mrkt_div_code": "J", "iscd": it[0]}, log), items, n=8)
    for it, rows in zip(items, res):
        for r in rows:
            if str(r.get("shrn_iscd") or "").strip():
                t.add([("수집시각", collected_at), ("종목코드", it[0]), ("종목명", it[1])], r)
    return t


def master_table(market, collected_at):
    """메리츠 종목정보 파일의 모든 칸(국내는 알려진 칸 + 원본 줄)."""
    t = Table("")
    if market == "KR":
        for name, mk in (("kospi", "코스피"), ("kosdaq", "코스닥")):
            for r in master.kr_rows(download(name)):
                t.add([("수집시각", collected_at), ("시장", mk)], r)
    else:
        for r in master.us_rows(download("exst")):
            t.add([("수집시각", collected_at)], r)
    return t


def write_summary(rec):
    """작업 결과 한 줄 — 워크플로가 드라이브 00_안내/수집일지.csv 에 덧붙인다."""
    with open(os.path.join(os.getcwd(), "SUMMARY.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False)


def check(m, n_items, counts, test=False):
    """평소보다 크게 모자라면 경고 목록을 돌려준다."""
    w = []
    if counts["상태"] < n_items * 0.95:
        w.append(f"상태 {counts['상태']}/{n_items}")
    if counts["지수"] == 0:
        w.append("지수 0")
    if not test and counts["종목목록"] < (2000 if m == "KR" else 8000):
        w.append(f"종목목록 {counts['종목목록']}")
    if counts.get("순위", 1) == 0:
        w.append("순위 0")
    if m == "KR" and counts.get("시간외", 0) < n_items * 0.8:
        w.append(f"시간외 {counts.get('시간외', 0)}/{n_items}")
    if m == "US" and counts.get("환율", 0) < 10:
        w.append(f"환율 {counts.get('환율', 0)}")
    if m == "US" and counts.get("원자재", 0) < 25:
        w.append(f"원자재 {counts.get('원자재', 0)}")
    return w


def too_early(m, now):
    """장이 아직 안 끝났나 — 국내 15:40(한국) 전, 미국 16:20(뉴욕) 전. 2026-12-01 10:12 에 늦게 돈 21:00 예약이 장중 값을 '정상'으로 남김"""
    t = now.hour * 60 + now.minute
    return t < (15 * 60 + 40 if m == "KR" else 16 * 60 + 20)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("market", choices=["KR", "US"])
    ap.add_argument("--out", default="out")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="휴장일이어도 받기(시험용)")
    a = ap.parse_args(argv)
    key, secret = os.environ.get("MERITZ_APP_KEY", ""), os.environ.get("MERITZ_APP_SECRET", "")
    if not key or not secret:
        raise SystemExit("MERITZ_APP_KEY / MERITZ_APP_SECRET 가 없습니다")
    log = lambda s: print(s, flush=True)  # noqa: E731
    c = Meritz(key, secret, os.environ.get("MERITZ_MAC") or "D6501F6181DD", min_interval=0.11)
    c.token()
    m = a.market
    today = datetime.now(KST if m == "KR" else NY).strftime("%Y%m%d")
    td = trade_date(c, m)
    log(f"{m}: 오늘 {today}, 최종거래일 {td}")
    at = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
    rec = {"시각": at, "작업": "매일", "시장": m, "거래일": ymd(td) if td else "", "결과": "", "걸린초": 0,
           "호출": 0, "내용": ""}
    if td == today and not a.force and too_early(m, datetime.now(KST if m == "KR" else NY)):
        # 12-01: GitHub 예약이 13시간 늦게 돌아 장중(10:12)에 받아 '정상'으로 남김 → 마감 전에는 받지 않는다(수집일지에도 '장중'으로)
        log(f"{m}: 장이 아직 안 끝나 받지 않음(오늘 {today}) — 마감 뒤에 받는다")
        open(os.path.join(os.getcwd(), "HOLIDAY"), "w").close()
        rec.update(결과="장중", 호출=c.calls, 내용=f"장 마감 전이라 받지 않음 {at}")
        write_summary(rec)
        return 0
    if td != today and not a.force:
        log(f"{m}: 휴장일이라 받지 않음")
        open(os.path.join(os.getcwd(), "HOLIDAY"), "w").close()
        rec.update(결과="휴장", 호출=c.calls, 내용=f"오늘 {ymd(today)}, 마지막 거래일 {ymd(td) if td else '?'}")
        write_summary(rec)
        return 0
    d = td or today
    day, yy = ymd(d), d[:4]
    tag = "" if not a.limit else f"_시험{a.limit}"
    kn = "국내" if m == "KR" else "미국"
    o = a.out
    t0 = time.time()

    items = targets(m)
    if a.limit:
        items = items[: a.limit]
    log(f"{m}: 대상 {len(items)}종목")
    st = state_table(c, m, items, at, log)
    st.save(f"{o}/01_그날상태/{m}/{yy}/{day}_{kn}_상태{tag}.csv")
    counts = {"상태": len(st)}
    if len(st) < len(items) * 0.5:
        rec.update(결과="실패", 호출=c.calls, 걸린초=round(time.time() - t0), 내용=f"상태 {len(st)}/{len(items)} — 절반도 못 받음")
        write_summary(rec)
        raise SystemExit(f"{m}: 절반도 못 받음({len(st)}/{len(items)})")

    it = index_table(c, m, at, log)
    it.save(f"{o}/05_시장/지수/{yy}/{day}_{kn}지수{tag}.csv")
    counts["지수"] = len(it)
    if m == "KR":
        counts["순위"] = 0
        for name, t in ranking_tables(c, d, at, log).items():
            counts["순위"] += len(t)
            if len(t):
                t.save(f"{o}/05_시장/순위/{yy}/{day}_{name}{tag}.csv")
        af = after_table(c, items, at, log)
        af.save(f"{o}/01_그날상태/KR/{yy}/{day}_국내_시간외{tag}.csv")
        counts["시간외"] = len(af)
    else:
        counts["순위"] = 0
        for name, t in us_ranking_tables(c, at, log).items():
            counts["순위"] += len(t)
            if len(t):
                t.save(f"{o}/05_시장/순위/{yy}/{day}_미국_{name}{tag}.csv")
        fx, cm = fx_tables(c, at, log)
        fx.save(f"{o}/05_시장/환율/{yy}/{day}_환율{tag}.csv")
        cm.save(f"{o}/05_시장/원자재/{yy}/{day}_원자재{tag}.csv")
        counts["환율"], counts["원자재"] = len(fx), len(cm)
    mt = master_table(m, at)
    mt.save(f"{o}/06_종목목록/{m}/{yy}/{day}_{kn}_종목목록{tag}.csv")
    counts["종목목록"] = len(mt)
    secs = round(time.time() - t0)
    log(f"{m}: 끝 {secs}초, 호출 {c.calls}, 한도걸림 {c.rate_limited}, {counts}")
    warn = check(m, len(items), counts, test=bool(a.limit))
    rec.update(결과="경고" if warn else "정상", 걸린초=secs, 호출=c.calls,
               내용=" · ".join(f"{k} {v}" for k, v in counts.items()) + (f" / 경고: {', '.join(warn)}" if warn else ""))
    if a.limit:
        rec["결과"] += "(시험)"
    write_summary(rec)
    with open(os.path.join(os.getcwd(), "TRADE_DATE"), "w") as f:
        f.write(day)
    return 0


if __name__ == "__main__":
    sys.exit(main())

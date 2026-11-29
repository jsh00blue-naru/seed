"""미국 애프터장·주간거래 시세 — 한국 시각 18시 10분에, 전날 뉴욕 애프터장(끝남)과 오늘 한국 낮 주간거래(끝남)를 받는다.
대상: 가장 최근 미국 '그날 상태' 파일에서 거래대금 상위 N 종목(기본 1,000). 전 종목은 하루 40분 넘게 걸려 줄였다.
결과: 01_그날상태/US/{연}/{한국날짜}_미국_애프터·주간.csv
실행: python3 -m seed.us_extra 최근상태파일.csv [--top 1000] [--out out]
"""
import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from .daily import pmap, safe
from .meritz import Meritz
from .table import Table

KST = timezone(timedelta(hours=9))


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return 0.0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("state_csv")
    ap.add_argument("--top", type=int, default=1000)
    ap.add_argument("--out", default="out")
    a = ap.parse_args(argv)
    log = lambda s: print(s, flush=True)  # noqa: E731
    with open(a.state_csv, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    rows.sort(key=lambda r: -num(r.get("현재가", 0)) * num(r.get("누적거래량", 0)))  # 거래대금 = 현재가 × 거래량
    items = [(r["종목코드"], r["종목명"], r["시장"]) for r in rows[: a.top]]
    log(f"미국 애프터·주간: 대상 {len(items)} (기준 파일 {os.path.basename(a.state_csv)})")
    c = Meritz(os.environ["MERITZ_APP_KEY"], os.environ["MERITZ_APP_SECRET"],
               os.environ.get("MERITZ_MAC") or "D6501F6181DD", min_interval=0.105)
    c.token()
    at = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
    t0 = time.time()
    t = Table(["/market/v1/overseas/prices/after", "/market/v1/overseas/prices/daytime"])

    def one(it):
        p = {"mrkt_div_code": "OV", "mrkt_cls_code": it[2], "iscd": it[0], "dely_rltm_cls_code": "0"}
        d = {}
        for api in ("/market/v1/overseas/prices/after", "/market/v1/overseas/prices/daytime"):
            for r in safe(c, api, p, log):
                d.update({k: v for k, v in r.items() if k != "iscd"})
        return d

    res = pmap(one, items, n=8)
    for it, d in zip(items, res):
        if d:
            t.add([("수집시각", at), ("종목코드", it[0]), ("종목명", it[1]), ("시장", it[2])], d)
    day = datetime.now(KST).strftime("%Y-%m-%d")
    t.save(f"{a.out}/01_그날상태/US/{day[:4]}/{day}_미국_애프터·주간.csv")
    secs = round(time.time() - t0)
    log(f"미국 애프터·주간: {len(t)}종목, {secs}초, 호출 {c.calls}")
    warn = len(t) < len(items) * 0.8
    json.dump({"시각": at, "작업": "애프터·주간", "시장": "US", "거래일": "", "결과": "경고" if warn else "정상",
               "걸린초": secs, "호출": c.calls, "내용": f"{len(t)}/{len(items)}종목"},
              open("SUMMARY.json", "w", encoding="utf-8"), ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())

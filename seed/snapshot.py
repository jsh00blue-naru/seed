"""그날의 상태 기록기 — 그날 안 받으면 다시 못 받는 '현재가 상태'를 종목마다 하루 한 번 저장한다.

- 국내: /market/v1/prices (시가총액, PER·PBR, 외국인 보유·소진율, 공매도, 신용잔고, 52주 고저, 업종, 투자유의 등)
- 미국: /market/v1/overseas/prices (시가총액, PER·PBR·EPS, 업종 대·중·소, ETF 유형·레버리지 등)
- 종목 목록은 메리츠 종목정보 파일(코스피·코스닥·해외)을 그때그때 받아서 쓴다.
- 결과: CSV(gzip) 한 파일. 열 = 기본 열 + 응답 필드 전부. 계좌·키 정보는 들어가지 않는다.

실행: python3 -m seed.snapshot KR|US 출력경로 [--limit N] [--threads N]
"""
import argparse
import csv
import gzip
import io
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import master
from .meritz import Meritz, MeritzError, TransportError

KST = timezone(timedelta(hours=9))
MASTER_BASE = "https://openapi.imeritz.com/stock-info/download/"
UA = "Mozilla/5.0 (seed snapshot)"
US_EXCH = ("OQ", "NY", "AX")


def download(name, timeout=60):
    req = urllib.request.Request(MASTER_BASE + name, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def targets(market, fetch=download):
    """[(코드, 이름, 구분, 거래소/시장)]"""
    if market == "KR":
        out = []
        for name, mk in (("kospi", "KOSPI"), ("kosdaq", "KOSDAQ")):
            for it in master.parse_kr(fetch(name), mk):
                out.append((it.code, it.name, it.kind, it.market))
        return out
    out = []
    for it in master.parse_overseas(fetch("exst")):
        if it.exch in US_EXCH:
            out.append((it.symbol, it.name, "ETF" if it.is_etf else "STOCK", it.exch))
    return out


def fetch_one(client, market, item):
    code, _, _, exch = item
    if market == "KR":
        d = client.request("GET", "/market/v1/prices", {"mrkt_div_code": "J", "iscd": code})
    else:
        d = client.request("GET", "/market/v1/overseas/prices",
                           {"mrkt_div_code": "OV", "mrkt_cls_code": exch, "iscd": code, "dely_rltm_cls_code": "0"})
    data = d.get("data")
    if isinstance(data, list):
        data = data[0] if data else {}
    return data or {}


def collect(client, market, items, threads=3, log=print, abort_after=30):
    """종목마다 상태를 받는다. 처음부터 연속 실패가 abort_after 번이면 멈춘다(접속 차단 등)."""
    rows, fails, state = [None] * len(items), {}, {"ok": 0, "streak": 0, "stop": False}

    def work(i):
        if state["stop"]:
            return
        try:
            rows[i] = fetch_one(client, market, items[i])
            state["ok"] += 1
            state["streak"] = 0
        except (MeritzError, TransportError) as e:
            code = getattr(e, "code", type(e).__name__)
            fails[code] = fails.get(code, 0) + 1
            state["streak"] += 1
            if state["ok"] == 0 and state["streak"] >= abort_after:
                state["stop"] = True

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=threads) as ex:
        list(ex.map(work, range(len(items))))
    log(f"{market}: 성공 {state['ok']}/{len(items)}, 실패 {sum(fails.values())} {fails}, "
        f"{time.time() - t0:.0f}초, 호출 {client.calls}, 한도걸림 {getattr(client, 'rate_limited', 0)}")
    if state["stop"]:
        raise SystemExit(f"{market}: 처음부터 {abort_after}번 연속 실패로 중단 {fails}")
    return rows, fails


BASE_COLS = ["collected_at", "market", "code", "name", "kind", "exch"]


def to_csv_gz(market, items, rows, collected_at):
    keys = sorted({k for r in rows if r for k in r})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(BASE_COLS + keys)
    for it, r in zip(items, rows):
        if not r:
            continue
        w.writerow([collected_at, market, it[0], it[1], it[2], it[3]] + [r.get(k, "") for k in keys])
    return gzip.compress(buf.getvalue().encode("utf-8"), mtime=0)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("market", choices=["KR", "US"])
    ap.add_argument("out")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--interval", type=float, default=0.11)
    a = ap.parse_args(argv)
    key, secret = os.environ.get("MERITZ_APP_KEY", ""), os.environ.get("MERITZ_APP_SECRET", "")
    if not key or not secret:
        raise SystemExit("MERITZ_APP_KEY / MERITZ_APP_SECRET 가 없습니다")
    mac = (os.environ.get("MERITZ_MAC") or "D6501F6181DD").replace(":", "").replace("-", "").upper()
    client = Meritz(key, secret, mac, min_interval=a.interval)
    items = targets(a.market)
    if a.limit:
        items = items[: a.limit]
    print(f"{a.market}: 대상 {len(items)}종목")
    client.token()  # 스레드 시작 전에 한 번 받는다
    collected_at = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")
    rows, _ = collect(client, a.market, items, threads=a.threads)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(to_csv_gz(a.market, items, rows, collected_at))
    got = sum(1 for r in rows if r)
    print(f"저장 {a.out} ({got}행)")
    if got < len(items) * 0.5:
        raise SystemExit(f"{a.market}: 절반도 못 받음({got}/{len(items)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

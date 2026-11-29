"""미국 SEC EDGAR 공시 목록 수집 — 날짜마다 한 파일(한글 CSV)로 07_공시/US/{연}/{날짜}_공시.csv.

대상은 현재 티커가 있는 회사(SEC company_tickers_exchange.json)의 모든 서식(10-K·10-Q·8-K·4·13D·S-1 등).
daily    최근 7일의 일별 색인(daily-index/master.YYYYMMDD.idx)을 받아 날짜별 파일을 덮어쓴다.
backfill 분기별 전체 색인(full-index/YYYY/QTRn/master)을 이번 분기부터 1994년까지. 끝낸 분기는
         드라이브 00_안내/진행/sec_v1.txt. 시간 예산(--budget-min)을 넘기면 멈추고 다음 실행에서 이어감.

SEC 규칙: 초당 10건 이하, User-Agent 에 연락처. 연락처는 비밀값 SEC_USER_AGENT(사용자가 넣음)로만 받는다.
실행: python3 -m seed.sec daily|backfill [--out out] [--budget-min 40] [--dest seed:seed자료]
"""
import argparse
import csv
import gzip
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

NY = timezone(timedelta(hours=-5))
BASE = "https://www.sec.gov/Archives/"
COLS = ["제출일", "회사명", "티커", "거래소", "서식", "CIK", "접수번호", "공시링크"]
_last = [0.0]
UA = [""]


def fetch(url, tries=4, missing=(404,)):
    for i in range(tries):
        wait = _last[0] + 0.15 - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA[0], "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw
        except urllib.error.HTTPError as e:
            if e.code in missing:
                return None
            if i == tries - 1:
                raise
        except OSError:
            if i == tries - 1:
                raise
        time.sleep(3 * (i + 1))


def tickers():
    d = json.loads(fetch("https://www.sec.gov/files/company_tickers_exchange.json"))
    f = d["fields"]
    out = {}
    for row in d["data"]:
        r = dict(zip(f, row))
        out.setdefault(int(r["cik"]), []).append((r.get("ticker") or "", r.get("exchange") or ""))
    return out


def parse_master(text, tk):
    """master 색인 → [(YYYYMMDD, 회사, 티커, 거래소, 서식, cik, 접수번호, 링크)] (티커 있는 회사만)."""
    out, started = [], False
    for ln in text.splitlines():
        if not started:
            started = ln.startswith("-----")
            continue
        p = ln.split("|")
        if len(p) != 5 or not p[0].strip().isdigit():
            continue
        cik = int(p[0])
        if cik not in tk:
            continue
        d = p[3].replace("-", "").strip()
        acc = p[4].strip().rsplit("/", 1)[-1].replace(".txt", "")
        link = f"{BASE}edgar/data/{cik}/{acc.replace('-', '')}/{acc}-index.htm"
        t = tk[cik]
        out.append((d, p[1].strip(), "/".join(x[0] for x in t), "/".join(sorted({x[1] for x in t if x[1]})),
                    p[2].strip(), str(cik), acc, link))
    return out


def save_days(rows, out, only=None):
    by = {}
    for r in rows:
        by.setdefault(r[0], []).append(r)
    n = 0
    for d, rs in by.items():
        if only and d not in only:
            continue
        day = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(COLS)
        for r in sorted(rs, key=lambda x: (x[2], x[6])):
            w.writerow([day] + list(r[1:]))
        p = os.path.join(out, "07_공시", "US", d[:4], f"{day}_공시.csv")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(("﻿" + buf.getvalue()).encode("utf-8"))
        n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["daily", "backfill"])
    ap.add_argument("--out", default="out")
    ap.add_argument("--budget-min", type=float, default=40)
    ap.add_argument("--dest", default="seed:seed자료")
    a = ap.parse_args(argv)
    UA[0] = os.environ.get("SEC_USER_AGENT", "").strip()
    if not UA[0]:
        print("SEC_USER_AGENT 없음 — 미국 공시는 건너뜀")
        return 0
    log = lambda s: print(time.strftime("%H:%M:%S ") + s, flush=True)  # noqa: E731
    t0 = time.time()
    tk = tickers()
    log(f"SEC: 티커 있는 회사 {len(tk)}")
    today = datetime.now(NY).date()

    if a.mode == "daily":
        rows, days = [], set()
        for i in range(7):
            d = today - timedelta(days=i)
            q = (d.month - 1) // 3 + 1
            # SEC 보관소는 없는 파일(주말·휴일)에 403 을 준다 → 없는 것으로 친다
            raw = fetch(f"{BASE}edgar/daily-index/{d.year}/QTR{q}/master.{d:%Y%m%d}.idx", missing=(403, 404))
            if raw:
                rows += parse_master(raw.decode("latin-1"), tk)
                days.add(f"{d:%Y%m%d}")
        n = save_days(rows, a.out, only=days)
        log(f"SEC: 최근 7일 {len(rows)}건, {n}개 날짜 파일")
        if not days:
            raise SystemExit("SEC: 7일 모두 색인을 못 받음(접속 차단 의심)")
        with open("SEC_COUNT", "w") as f:
            f.write(str(len(rows)))
        return 0

    prog_remote = f"{a.dest}/00_안내/진행/sec_v1.txt"
    prog_local = os.path.join(a.out, "00_안내", "진행", "sec_v1.txt")
    r = subprocess.run(["rclone", "cat", prog_remote], capture_output=True, text=True)
    done = {x.strip() for x in r.stdout.splitlines() if x.strip()} if r.returncode == 0 else set()
    cur = f"{today.year}Q{(today.month - 1) // 3 + 1}"
    qs, (y, q) = [], (today.year, (today.month - 1) // 3 + 1)
    while y >= 1994:
        qs.append(f"{y}Q{q}")
        y, q = (y, q - 1) if q > 1 else (y - 1, 4)
    todo = [x for x in qs if x not in done and x != cur]  # 이번 분기는 daily 몫
    log(f"SEC 과거분: 끝낸 분기 {len(done)}, 남은 분기 {len(todo)}")
    total = 0
    for yq in todo:
        if time.time() - t0 > a.budget_min * 60:
            log("  시간 예산에 닿아 멈춤 — 다음 실행에서 이어감")
            break
        yy, qq = yq.split("Q")
        raw = fetch(f"{BASE}edgar/full-index/{yy}/QTR{qq}/master.gz", missing=(403, 404))
        text = gzip.decompress(raw).decode("latin-1") if raw else None
        if text is None:
            raw = fetch(f"{BASE}edgar/full-index/{yy}/QTR{qq}/master.idx", missing=(403, 404))
            text = raw.decode("latin-1") if raw else ""
        rows = parse_master(text, tk)
        save_days(rows, a.out)
        done.add(yq)
        total += len(rows)
        log(f"  {yq}: {len(rows)}건")
    os.makedirs(os.path.dirname(prog_local), exist_ok=True)
    with open(prog_local, "w") as f:
        f.write("\n".join(sorted(done)) + "\n")
    left = len([x for x in qs if x not in done and x != cur])
    with open("SEC_LEFT", "w") as f:
        f.write(str(left))
    log(f"SEC 과거분: 이번 {total}건, 남은 분기 {left}, {time.time() - t0:.0f}초")
    return 0


if __name__ == "__main__":
    sys.exit(main())

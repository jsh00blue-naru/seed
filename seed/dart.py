"""금융감독원 DART 공시 목록 수집 — 날짜마다 한 파일(한글 CSV)로 07_공시/KR/{연}/{날짜}_공시.csv.

daily    최근 7일을 다시 받아 날짜별 파일을 덮어쓴다(늦게 올라온 공시·주말 공시도 채워짐).
backfill 이번 달부터 한 달씩 과거로(1999년까지). 끝낸 달은 드라이브 00_안내/진행/dart_v1.txt.
         한 번에 쓸 호출 수(--max-calls)를 넘기지 않는다(DART 하루 한도 약 2만 건).

실행: python3 -m seed.dart daily|backfill [--out out] [--max-calls 6000] [--dest seed:seed자료]
키: 환경변수 DART_API_KEY (로그에 찍지 않는다)
"""
import argparse
import calendar
import csv
import io
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
URL = "https://opendart.fss.or.kr/api/list.json"
CLS = {"Y": "유가증권", "K": "코스닥", "N": "코넥스", "E": "기타"}
COLS = ["접수일자", "접수번호", "회사명", "종목코드", "법인구분", "보고서명", "제출인", "비고", "고유번호", "공시링크"]


class Dart:
    def __init__(self, key, gap=0.2, max_calls=0):
        self.key, self.gap, self.max_calls = key, gap, max_calls
        self.calls, self._last = 0, 0.0

    def get(self, params):
        if self.max_calls and self.calls >= self.max_calls:
            raise StopIteration("호출 한도")
        wait = self._last + self.gap - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        self.calls += 1
        q = urllib.parse.urlencode(dict(params, crtfc_key=self.key))
        for attempt in range(4):
            try:
                with urllib.request.urlopen(URL + "?" + q, timeout=30) as r:
                    d = json.loads(r.read().decode("utf-8"))
                break
            except (OSError, ValueError):
                if attempt == 3:
                    raise
                time.sleep(2 * (attempt + 1))
        st = str(d.get("status", ""))
        if st == "013":
            return []
        if st != "000":
            raise RuntimeError(f"DART {st} {str(d.get('message', ''))[:60]}")
        return d.get("list") or [], int(d.get("total_page") or 1)

    def period(self, bgn, end):
        """bgn~end(YYYYMMDD, 3개월 이내) 공시 전부."""
        rows, page = [], 1
        while True:
            r = self.get({"bgn_de": bgn, "end_de": end, "page_no": page, "page_count": 100})
            if not r:
                return rows
            lst, total = r
            rows += lst
            if page >= total:
                return rows
            page += 1


def ymd(s):
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def save_days(rows, out, days):
    """접수일자별로 나눠 저장. days 에 든 날짜는 공시가 없어도 빈 파일 대신 건너뛴다."""
    by = {}
    for r in rows:
        by.setdefault(r.get("rcept_dt", ""), []).append(r)
    n = 0
    for d in sorted(by):
        if d not in days:
            continue
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(COLS)
        for r in sorted(by[d], key=lambda x: x.get("rcept_no", "")):
            no = r.get("rcept_no", "")
            w.writerow([ymd(d), no, r.get("corp_name", ""), r.get("stock_code", "").strip(),
                        CLS.get(r.get("corp_cls", ""), r.get("corp_cls", "")), r.get("report_nm", "").strip(),
                        r.get("flr_nm", ""), r.get("rm", ""), r.get("corp_code", ""),
                        f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={no}"])
        p = os.path.join(out, "07_공시", "KR", d[:4], f"{ymd(d)}_공시.csv")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(("﻿" + buf.getvalue()).encode("utf-8"))
        n += 1
    return n


def days_between(a, b):
    d, out = a, set()
    while d <= b:
        out.add(d.strftime("%Y%m%d"))
        d += timedelta(days=1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["daily", "backfill"])
    ap.add_argument("--out", default="out")
    ap.add_argument("--max-calls", type=int, default=6000)
    ap.add_argument("--dest", default="seed:seed자료")
    a = ap.parse_args(argv)
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        print("DART_API_KEY 없음 — 공시는 건너뜀")
        return 0
    log = lambda s: print(time.strftime("%H:%M:%S ") + s, flush=True)  # noqa: E731
    d = Dart(key, max_calls=a.max_calls)
    today = datetime.now(KST).date()
    t0 = time.time()

    if a.mode == "daily":
        bgn = today - timedelta(days=6)
        rows = d.period(bgn.strftime("%Y%m%d"), today.strftime("%Y%m%d"))
        n = save_days(rows, a.out, days_between(bgn, today))
        log(f"공시: 최근 7일 {len(rows)}건, {n}개 날짜 파일, 호출 {d.calls}")
        with open("DART_COUNT", "w") as f:
            f.write(str(len(rows)))
        return 0

    # backfill
    prog_remote = f"{a.dest}/00_안내/진행/dart_v1.txt"
    prog_local = os.path.join(a.out, "00_안내", "진행", "dart_v1.txt")
    r = subprocess.run(["rclone", "cat", prog_remote], capture_output=True, text=True)
    done = {x.strip() for x in r.stdout.splitlines() if x.strip()} if r.returncode == 0 else set()
    y, m = today.year, today.month
    months = []
    while (y, m) >= (1999, 1):
        months.append(f"{y:04d}{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    todo = [x for x in months if x not in done and x != today.strftime("%Y%m")]  # 이번 달은 daily 몫
    log(f"공시 과거분: 끝낸 달 {len(done)}, 남은 달 {len(todo)}")
    total = 0
    try:
        for ym in todo:
            yy, mm = int(ym[:4]), int(ym[4:])
            last = calendar.monthrange(yy, mm)[1]
            a0, a1 = date(yy, mm, 1), date(yy, mm, last)
            rows = d.period(a0.strftime("%Y%m%d"), a1.strftime("%Y%m%d"))
            save_days(rows, a.out, days_between(a0, a1))
            done.add(ym)
            total += len(rows)
            log(f"  {ym}: {len(rows)}건 (호출 누계 {d.calls})")
    except StopIteration:
        log("  이번 실행 호출 한도에 닿아 멈춤 — 다음 실행에서 이어감")
    os.makedirs(os.path.dirname(prog_local), exist_ok=True)
    with open(prog_local, "w") as f:
        f.write("\n".join(sorted(done)) + "\n")
    left = len([x for x in months if x not in done]) - 1
    log(f"공시 과거분: 이번 {total}건, 호출 {d.calls}, 남은 달 {max(left, 0)}, {time.time() - t0:.0f}초")
    with open("DART_LEFT", "w") as f:
        f.write(str(max(left, 0)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

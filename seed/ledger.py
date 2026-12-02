"""주목 종목 장부 — 보고서 7절(주목 종목)에 나온 종목을 쌓고, 1·5·10·20거래일 뒤 수익률을 매일 채운다(모의 매매, 주문 없음).

장부: 드라이브 seed자료/11_장부/주목종목_장부.csv (한 줄 = 보고서 하루의 종목 하나)
  보고서날짜, 시장, 종목코드, 종목명, 고른AI(벼리·나루·가람 중), 기준일(보고서를 받은 날 = 그 시장 첫 거래일), 기준가(그날 시가 = 실제로 살 수 있었던 가격), 기준지수(그날 지수 시가),
  1일_날짜·1일_가격·1일_수익률%·1일_지수대비%, 5일_…, 20일_…
'n일' = 기준일 뒤 n번째 거래일(그 시장 상태 파일이 있는 날). 수집이 빠져 n번째 날을 지나치면 처음 만난 날 값으로 채움(날짜 칸에 실제 날짜).
지수대비 = 종목 수익률 − 같은 기간 지수 수익률(국내: 코스피(코스닥 종목은 코스닥), 미국: S&P 500).

매일 수집 뒤(그 시장 차례) 실행:
  python3 -m seed.ledger KR|US 거래일 --out out --prev prev --ledger led/주목종목_장부.csv --dates dates.txt --base base
  prev  = summary_prev.sh 결과(가람_보고서.txt·보고서날짜.txt)
  dates = 그 시장 상태 파일 날짜 목록(줄마다), base = 보고서 기준일의 상태·지수 파일을 받아 둔 폴더(드라이브 구조)
"""
import argparse
import csv
import os
import re
import sys

from seed.brief import section7

H = (1, 5, 10, 20)
COLS = ["보고서날짜", "시장", "종목코드", "종목명", "고른AI", "기준일", "기준가", "기준지수"] + \
    [f"{h}일_{c}" for h in H for c in ("날짜", "가격", "수익률%", "지수대비%")]
AIS = ("벼리", "나루", "가람")


def read(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return None


def state_path(root, market, day):
    kn = "국내" if market == "KR" else "미국"
    return os.path.join(root, f"01_그날상태/{market}/{day[:4]}/{day}_{kn}_상태.csv")


def index_path(root, market, day):
    kn = "국내지수" if market == "KR" else "미국지수"
    return os.path.join(root, f"05_시장/지수/{day[:4]}/{day}_{kn}.csv")


def price_of(row, market):
    return num((row or {}).get("주식현재가" if market == "KR" else "현재가"))


def bench_code(market, srow):
    if market == "US":
        return "SPI@SPX"
    return "QGG01P" if (srow or {}).get("시장", "").startswith(("코스닥", "KOSDAQ", "Q")) else "KGG01P"


def bench_value(root, market, day, code, field="현재지수"):
    for r in read(index_path(root, market, day)):
        if r.get("지수코드") == code:
            return num(r.get(field)) or num(r.get("현재지수"))
    return None


def entry(out, market, day, rday):
    """편입 기준(2026-11-30 나루 의견 — 실제로 살 수 있었던 가격): 보고서를 받은 날(그 시장 첫 거래일)의 시가.
    → (기준일, {코드: 행}, 가격 고르는 함수). 보고서 날보다 이른 자료면 아직 기준을 못 잡음."""
    if not rday or day < rday:
        return "", {}, None
    st = read(state_path(out, market, day))
    if market == "KR":
        st = [r for r in st if r.get("종류") in ("ST", "EF", "EN")]
    pick = lambda r: (r or {}).get("시가") if num((r or {}).get("시가")) else (r or {}).get("주식현재가" if market == "KR" else "현재가", "")
    return day, {r.get("종목코드"): r for r in st}, pick


def parse_picks(text, market, stocks):
    """7절 줄마다 → [(코드, 이름, 고른AI)]"""
    sec = section7(text)
    if not sec:
        return []
    by_code = {r.get("종목코드"): r for r in stocks}
    by_name = {r.get("종목명"): r for r in stocks} if market == "KR" else {}
    names = sorted((n for n in by_name if n and len(n) >= 2), key=len, reverse=True)
    rx = re.compile("|".join(map(re.escape, names))) if names else None
    out, seen = [], set()
    for ln in sec.splitlines():
        if not ln.strip():
            continue
        tag = re.search(r"\[([^\]]+)\]", ln)
        who = "·".join(a for a in AIS if tag and a in tag.group(1)) or "?"
        found = None
        if market == "KR":
            m = re.search(r"\(([0-9A-Z]{6})\)", ln)
            if m and m.group(1) in by_code:
                found = by_code[m.group(1)]
            elif rx:
                mm = rx.search(ln)
                found = by_name.get(mm.group(0)) if mm else None
        else:
            # 줄 앞쪽(첫 콜론 전)에 나온 티커만 — 근거 문장 속 비교 티커는 제외
            headp = ln.split(":")[0]
            for tk in re.findall(r"(?<![A-Za-z])([A-Z]{2,5})(?![A-Za-z])", headp):
                if tk in by_code:
                    found = by_code[tk]
                    break
        if found and found.get("종목코드") not in seen:
            seen.add(found.get("종목코드"))
            out.append((found.get("종목코드"), found.get("종목명") or found.get("종목코드"), who))
    return out


def update(led, market, day, out, prev, dates, base_root):
    rows = read(led)
    for r in rows:   # 칸이 늘어난 경우(예: 10일 추가) 빈 칸으로
        for c in COLS:
            r.setdefault(c, "")
    added = 0
    # 1) 새 보고서의 주목 종목 추가
    text = open(os.path.join(prev, "가람_보고서.txt"), encoding="utf-8-sig").read() \
        if prev and os.path.exists(os.path.join(prev, "가람_보고서.txt")) else ""
    rday = open(os.path.join(prev, "보고서날짜.txt"), encoding="utf-8-sig").read().strip() \
        if prev and os.path.exists(os.path.join(prev, "보고서날짜.txt")) else ""
    if text and rday and not any(r["보고서날짜"] == rday and r["시장"] == market for r in rows):
        bday, by, pick = entry(out, market, day, rday)
        if by:
            from seed.watch import picks_from_report
            for code, name, who in [(c, n, w) for c, n, j, w, _ in picks_from_report(text, market, list(by.values())) if j == "편입"]:
                s = by.get(code)
                r = {c: "" for c in COLS}
                r.update({"보고서날짜": rday, "시장": market, "종목코드": code, "종목명": name, "고른AI": who,
                          "기준일": bday, "기준가": pick(s),
                          "기준지수": bench_value(out, market, bday, bench_code(market, s), "시가") or ""})
                rows.append(r)
                added += 1
    # 2) 오늘 가격으로 수익률 채우기
    today = {r.get("종목코드"): r for r in read(state_path(out, market, day))}
    filled = 0
    all_dates = sorted(set(dates) | {day})
    for r in rows:
        if r["시장"] != market or not r["기준일"] or day <= r["기준일"]:
            continue
        k = sum(1 for d in all_dates if r["기준일"] < d <= day)
        s = today.get(r["종목코드"])
        p0, p1 = num(r["기준가"]), price_of(s, market) if s else None
        for h in H:
            if k >= h and not r[f"{h}일_날짜"] and p0 and p1:
                ret = (p1 / p0 - 1) * 100
                b0, b1 = num(r["기준지수"]), bench_value(out, market, day, bench_code(market, s))
                r[f"{h}일_날짜"], r[f"{h}일_가격"], r[f"{h}일_수익률%"] = day, s.get("주식현재가" if market == "KR" else "현재가"), f"{ret:.2f}"
                r[f"{h}일_지수대비%"] = f"{ret - (b1 / b0 - 1) * 100:.2f}" if b0 and b1 else ""
                filled += 1
    os.makedirs(os.path.dirname(led) or ".", exist_ok=True)
    with open(led, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    return rows, added, filled


def scoreboard(rows, market=None):
    """AI별·기간별 성적 → 마크다운 줄들"""
    rs = [r for r in rows if market is None or r["시장"] == market]
    L = []
    # 2026-12-02 2인 체제: 핵심 성적은 '벼리·가람 일치'(둘 다 고른 종목). 나루는 옛 기록이 있을 때만 줄을 보임
    ais = [a for a in AIS if a != "나루" or any("나루" in r["고른AI"] for r in rs)]
    groups = [("전체", rs)] + [(a, [r for r in rs if a in r["고른AI"]]) for a in ais] + \
        [("벼리·가람 일치", [r for r in rs if "벼리" in r["고른AI"] and "가람" in r["고른AI"]])]
    head = "| 누가 | 종목 수 | " + " | ".join(f"{h}일 평균% | {h}일 지수대비% | {h}일 이긴 비율" for h in H) + " |"
    L += [head, "|" + "---|" * (2 + 3 * len(H))]
    for name, g in groups:
        cells = [name, str(len(g))]
        for h in H:
            v = [num(r.get(f"{h}일_수익률%")) for r in g if r.get(f"{h}일_수익률%", "") != ""]
            x = [num(r.get(f"{h}일_지수대비%")) for r in g if r.get(f"{h}일_지수대비%", "") != ""]
            cells += [f"{sum(v) / len(v):+.2f} ({len(v)})" if v else "-",
                      f"{sum(x) / len(x):+.2f}" if x else "-",
                      f"{sum(1 for y in x if y > 0) / len(x) * 100:.0f}%" if x else "-"]
        L.append("| " + " | ".join(cells) + " |")
    return L


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("market", choices=["KR", "US"])
    ap.add_argument("day")
    ap.add_argument("--out", default="out")
    ap.add_argument("--prev", default="prev")
    ap.add_argument("--ledger", default="led/주목종목_장부.csv")
    ap.add_argument("--dates", default="dates.txt")
    ap.add_argument("--base", default="base")
    a = ap.parse_args(argv)
    dates = [x.strip()[:10] for x in open(a.dates, encoding="utf-8")] if os.path.exists(a.dates) else []
    dates = sorted({d for d in dates if re.match(r"\d{4}-\d{2}-\d{2}$", d)})
    rows, added, filled = update(a.ledger, a.market, a.day, a.out, a.prev, dates, a.base)
    print(f"장부: {len(rows)}줄 · 새 종목 {added} · 수익률 채움 {filled}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

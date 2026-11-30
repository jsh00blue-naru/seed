"""주간 요약 — 그 주(월~금) 매일 자료로 한 주 흐름을 정리한다. 토요일 주간 보고서·벼리 주간 메모가 읽는다.

  09_요약/{KR,US}/연/주간/{주 마지막 거래일}_{국내|미국}_주간요약.md
  국내: 주간 지수 · 주간 상승/하락 상위 · 주간 거래대금 상위 · 업종 지수 주간 등락 · 외국인·기관 5일 누적 순매수(기간순매수) · 요일별 시장 폭 · 주요 공시 건수
  미국: 주간 지수 · 주간 상승/하락 상위 · 주간 거래대금 상위 · 업종 대분류 주간(시총가중) · 요일별 시장 폭 · 매크로 주간 변화
주간 등락률 = 마지막 날 종가 ÷ (첫날 종가 ÷ (1+첫날 등락률)) − 1. 그 주에 자료가 있는 날만 쓴다(휴장일 자동 제외).
실행: python3 -m seed.weekly KR|US 주마지막날짜 --data wk --out out
"""
import argparse
import glob
import os
import sys
from datetime import datetime, timedelta

from seed.summary import fmt, group_rows, num, read, table

KEY_DISC = ("실적", "유상증자", "무상증자", "자기주식", "최대주주", "합병", "분할", "공급계약", "전환사채", "감자")


def week_days(day):
    d = datetime.strptime(day, "%Y-%m-%d")
    mon = d - timedelta(days=d.weekday())
    return [(mon + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(5) if mon + timedelta(days=i) <= d]


def files(data, rel_fmt, days):
    out = {}
    for d in days:
        rows = read(os.path.join(data, rel_fmt.format(y=d[:4], d=d)))
        if rows:
            out[d] = rows
    return out


def week_change(first, last, price_key, pct_key="전일대비율"):
    p0, c0 = num(first.get(price_key)), num(first.get(pct_key))
    base = p0 / (1 + c0 / 100) if p0 else 0
    p1 = num(last.get(price_key))
    return (p1 / base - 1) * 100 if base and p1 else None


def stock_weekly(days_rows, key, price_key, val):
    """종목별 (첫날 행, 마지막 날 행, 주간 등락률, 주간 거래대금 합)"""
    ds = sorted(days_rows)
    first = {r.get(key): r for r in days_rows[ds[0]]}
    acc = {}
    for d in ds:
        for r in days_rows[d]:
            acc[r.get(key)] = acc.get(r.get(key), 0) + val(r)
    res = []
    for r in days_rows[ds[-1]]:
        k = r.get(key)
        if k in first:
            res.append((first[k], r, week_change(first[k], r, price_key), acc.get(k, 0)))
    return [x for x in res if x[2] is not None]


def breadth_rows(days_rows, filt=lambda r: True):
    out = []
    for d in sorted(days_rows):
        rs = [r for r in days_rows[d] if filt(r)]
        out.append([d, sum(num(r.get("전일대비율")) > 0 for r in rs), sum(num(r.get("전일대비율")) < 0 for r in rs)])
    return out


def kr_weekly(data, day):
    days = week_days(day)
    st = files(data, "01_그날상태/KR/{y}/{d}_국내_상태.csv", days)
    if not st:
        return None
    ds = sorted(st)
    L = [f"# {ds[0]} ~ {ds[-1]} 국내 주간 요약", "", f"자료 있는 거래일: {', '.join(ds)} ({len(ds)}일)", ""]
    idx = files(data, "05_시장/지수/{y}/{d}_국내지수.csv", ds)
    if idx:
        i0 = {r.get("지수코드"): r for r in idx[min(idx)]}
        i1 = {r.get("지수코드"): r for r in idx[max(idx)]}
        main = [c for c in ("KGG01P", "QGG01P", "K2G01P", "XGG01P") if c in i0 and c in i1]
        L += table("지수 주간", ["지수", "주말 종가", "주간 등락률%"],
                   [[i1[c].get("한글종목명"), i1[c].get("현재지수"), fmt(week_change(i0[c], i1[c], "현재지수") or 0, 2)] for c in main])
        lab = lambda c, n: n if n.startswith(("코스피", "코스닥")) else ("코스피 " if c.startswith("K") else "코스닥 ") + n
        sec = [(lab(c, i1[c].get("한글종목명") or ""), week_change(i0[c], i1[c], "현재지수")) for c in i1
               if c in i0 and (c.startswith("KGS") or c.startswith("QGS")) and num(i1[c].get("현재지수"))]
        sec = sorted([x for x in sec if x[1] is not None], key=lambda x: -x[1])
        L += table("업종 지수 주간 — 강한 10", ["업종 지수", "주간 등락률%"], [[n, fmt(v, 2)] for n, v in sec[:10]])
        L += table("업종 지수 주간 — 약한 10", ["업종 지수", "주간 등락률%"], [[n, fmt(v, 2)] for n, v in sec[::-1][:10]])
    stocks = {d: [r for r in rs if r.get("종류") == "ST"] for d, rs in st.items()}
    w = stock_weekly(stocks, "종목코드", "주식현재가", lambda r: num(r.get("누적거래대금")) / 1e8)
    liquid = [x for x in w if x[3] / len(ds) >= 10]  # 하루 평균 거래대금 10억↑
    head = ["종목", "코드", "주말 종가", "주간 등락률%", "주간 거래대금(억)"]
    rw = lambda x: [x[1].get("종목명"), x[1].get("종목코드"), x[1].get("주식현재가"), fmt(x[2], 2), fmt(x[3])]
    L += table("주간 상승 상위 15 (하루 평균 거래대금 10억↑)", head, [rw(x) for x in sorted(liquid, key=lambda x: -x[2])[:15]])
    L += table("주간 하락 상위 15 (하루 평균 거래대금 10억↑)", head, [rw(x) for x in sorted(liquid, key=lambda x: x[2])[:15]])
    L += table("주간 거래대금 상위 15", head, [rw(x) for x in sorted(w, key=lambda x: -x[3])[:15]])
    per = read(os.path.join(data, f"05_시장/순위/{ds[-1][:4]}/{ds[-1]}_기간순매수.csv"))
    for who in ("외국인", "기관합계"):
        rs = [r for r in per if r.get("구분") == f"{who}·5일·순매수"][:15]
        L += table(f"{who} 5일 누적 순매수 상위 15 (주 마지막 날 기준)", ["종목", "코드", "5일 순매수대금(메리츠 단위)"],
                   [[r.get("한글종목명"), r.get("단축종목코드"), r.get("순매수거래대금")] for r in rs],
                   "" if per else "기간순매수 자료 없음(2026-12-01 수집 시작)")
    L += table("요일별 시장 폭(주식)", ["날짜", "상승", "하락"], breadth_rows(stocks))
    disc = []
    for f in glob.glob(os.path.join(data, "07_공시/KR/*/*_공시.csv")):
        if os.path.basename(f)[:10] in days:
            disc += [r for r in read(f) if r.get("종목코드")]
    cnt = {k: sum(k in r.get("보고서명", "") for r in disc) for k in KEY_DISC}
    L += table(f"이번 주 상장사 공시 {len(disc):,}건 — 종류별", ["종류", "건수"], [[k, v] for k, v in cnt.items() if v])
    return L


def us_weekly(data, day):
    days = week_days(day)
    st = files(data, "01_그날상태/US/{y}/{d}_미국_상태.csv", days)
    if not st:
        return None
    ds = sorted(st)
    for rs in st.values():
        for r in rs:
            r["_val"] = num(r.get("현재가")) * num(r.get("누적거래량")) / 1e6
            r["_cap"] = num(r.get("시가총액"))
    L = [f"# {ds[0]} ~ {ds[-1]} 미국 주간 요약 (뉴욕 날짜)", "", f"자료 있는 거래일: {', '.join(ds)} ({len(ds)}일)", ""]
    idx = files(data, "05_시장/지수/{y}/{d}_미국지수.csv", ds)
    if idx:
        i0 = {r.get("지수코드"): r for r in idx[min(idx)]}
        i1 = {r.get("지수코드"): r for r in idx[max(idx)]}
        L += table("지수 주간", ["지수", "주말 종가", "주간 등락률%"],
                   [[i1[c].get("한글종목명"), i1[c].get("현재지수"), fmt(week_change(i0[c], i1[c], "현재지수") or 0, 2)]
                    for c in i1 if c in i0])
    w = stock_weekly(st, "종목코드", "현재가", lambda r: r["_val"])
    liquid = [x for x in w if x[3] / len(ds) >= 20]  # 하루 평균 2천만$↑
    head = ["종목", "티커", "주말 종가", "주간 등락률%", "주간 거래대금(백만$)", "업종"]
    rw = lambda x: [(x[1].get("종목명") or "")[:30], x[1].get("종목코드"), x[1].get("현재가"), fmt(x[2], 2), fmt(x[3], 1),
                    x[1].get("업종대분류명", "")]
    L += table("주간 상승 상위 15 (하루 평균 거래대금 2천만$↑)", head, [rw(x) for x in sorted(liquid, key=lambda x: -x[2])[:15]])
    L += table("주간 하락 상위 15 (하루 평균 거래대금 2천만$↑)", head, [rw(x) for x in sorted(liquid, key=lambda x: x[2])[:15]])
    L += table("주간 거래대금 상위 15", head, [rw(x) for x in sorted(w, key=lambda x: -x[3])[:15]])
    grp = {}
    for x in w:
        b = x[1].get("업종대분류명") or "미분류"
        if b not in ("미분류", "기타"):
            grp.setdefault(b, []).append(x)
    sec = sorted(group_rows(grp, lambda x: x[3], lambda x: x[2], lambda x: x[1]["_cap"], lambda x: x[1].get("종목코드")),
                 key=lambda r: -r[5])
    L += table("업종 대분류 주간 (시총가중)", ["업종", "주간 시총가중%", "종목수", "상승", "하락", "주간 거래대금(백만$)", "거래대금 1위"],
               [[r[0], fmt(r[5], 2), r[1], r[2], r[3], fmt(r[4]), r[6]] for r in sec])
    L += table("요일별 시장 폭", ["날짜", "상승", "하락"], breadth_rows(st))
    for kind, fn in (("환율", "환율"), ("원자재", "원자재")):
        m = files(data, "05_시장/" + kind + "/{y}/{d}_" + fn + ".csv", ds)
        if m:
            a = {(r.get("종목코드") or r.get("코드")): r for r in m[min(m)]}
            b = {(r.get("종목코드") or r.get("코드")): r for r in m[max(m)]}
            rows = [[b[c].get("종목명"), b[c].get("현재가"), fmt(week_change(a[c], b[c], "현재가") or 0, 2)] for c in b if c in a]
            rows.sort(key=lambda r: -abs(num(r[2])))
            L += table(f"매크로 주간 — {kind}", ["품목", "주말 값", "주간 변화%"], rows[:15])
    return L


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("market", choices=["KR", "US"])
    ap.add_argument("day", help="주 마지막 거래일 YYYY-MM-DD")
    ap.add_argument("--data", default="wk")
    ap.add_argument("--out", default="out")
    a = ap.parse_args(argv)
    lines = kr_weekly(a.data, a.day) if a.market == "KR" else us_weekly(a.data, a.day)
    if not lines:
        print("주간 요약: 자료 없음 — 건너뜀")
        return 0
    kn = "국내" if a.market == "KR" else "미국"
    p = f"{a.out}/09_요약/{a.market}/{a.day[:4]}/주간/{a.day}_{kn}_주간요약.md"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"주간 요약: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

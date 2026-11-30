"""자동 숫자 브리핑 — 09_요약 맨 위 '한눈에'와 여러 날을 엮는 표. AI 가 숫자를 다시 세지 않아도 되게 한다.

  한눈에          지수·시장 폭·거래 쏠림·수급 1위·강한/약한 업종을 다섯 줄로
  연속 순매수      외국인·기관 순매수 상위 30 에 며칠 연속 들었나(이전 순위 파일 필요)
  급증 + 공시      거래량 급증 종목 중 최근 7일 공시가 있는 것
  어제 주목 종목   직전 가람 보고서 7절(주목 종목)에 나온 종목이 이번 거래일에 어떻게 됐나
"""
import csv
import glob
import os
import re


def read(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


# ---------- 연속 순매수 ----------
def rank_files(dirs, who):
    """날짜 → 상위 코드 목록(순서대로). who: 외국인/기관"""
    kind = "순매수·금액" if who == "외국인" else "기관합계·순매수·금액"
    out = {}
    for d in dirs:
        for f in glob.glob(os.path.join(d, f"05_시장/순위/*/*_{who}.csv")):
            day = os.path.basename(f)[:10]
            rows = [r for r in read(f) if r.get("구분") == kind]
            if rows:
                out[day] = rows
    return out


def streaks(dirs, day, who, top=30):
    files = rank_files(dirs, who)
    days = sorted(d for d in files if d <= day)
    if not days or days[-1] != day:
        return [], 0
    sets = {d: {r.get("단축종목코드") for r in files[d][:top]} for d in days}
    res = []
    amt_col = "외국인순매수거래대금" if who == "외국인" else "기관순매수거래대금"
    for r in files[day][:top]:
        code, n = r.get("단축종목코드"), 0
        for d in reversed(days):
            if code in sets[d]:
                n += 1
            else:
                break
        res.append((n, r.get("한글종목명"), code, r.get(amt_col)))
    res.sort(key=lambda x: (-x[0], -num(x[3])))
    return res, len(days)


# ---------- 급증 + 공시 ----------
def disclosures(out, market="KR"):
    rows = []
    for f in glob.glob(os.path.join(out, f"07_공시/{market}/*/*_공시.csv")):
        rows += read(f)
    return rows


# ---------- 어제 주목 종목 ----------
def section7(text):
    t = text.replace("\\", "").replace("*", "")
    m = re.search(r"관찰 목록 판단(.*?)(?:\n\s*#+\s|\Z)", t, re.S) or \
        re.search(r"7\.\s*주목 종목(.*?)(?:\n\s*#*\s*8\.|\Z)", t, re.S)
    return m.group(1) if m else ""


def picked_kr(text, stocks):
    sec = section7(text)
    if not sec:
        return []
    names = sorted({r.get("종목명") for r in stocks if len(r.get("종목명") or "") >= 2}, key=len, reverse=True)
    found, seen = [], set()
    for code in re.findall(r"\((\d{6}|[0-9A-Z]{6})\)", sec):
        if code not in seen:
            seen.add(code)
            found.append(("code", code))
    if not found and names:
        for m in re.finditer("|".join(map(re.escape, names)), sec):
            if m.group(0) not in seen:
                seen.add(m.group(0))
                found.append(("name", m.group(0)))
    by_code = {r.get("종목코드"): r for r in stocks}
    by_name = {r.get("종목명"): r for r in stocks}
    return [by_code.get(v) if k == "code" else by_name.get(v) for k, v in found if (by_code if k == "code" else by_name).get(v)]


def picked_us(text, st):
    sec = section7(text)
    by = {r.get("종목코드"): r for r in st}
    out, seen = [], set()
    for tk in re.findall(r"(?<![A-Za-z])([A-Z]{1,5})(?![A-Za-z])", sec):
        if tk in by and tk not in seen and len(tk) >= 2:
            seen.add(tk)
            out.append(by[tk])
    return out


def last_report(prev):
    p = os.path.join(prev or "", "가람_보고서.txt")
    if prev and os.path.exists(p):
        name = open(os.path.join(prev, "보고서날짜.txt"), encoding="utf-8-sig").read().strip() \
            if os.path.exists(os.path.join(prev, "보고서날짜.txt")) else ""
        return open(p, encoding="utf-8-sig").read(), name
    return "", ""

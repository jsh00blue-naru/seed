"""자동 숫자 검증 — 가람 보고서의 숫자를 seed 원자료와 기계적으로 대조한다(AI 사용량 없음).

보는 것
  1) 종목·지수 이름 바로 뒤의 숫자: 등락률(%) · 가격/지수 · 거래대금(억, 백만$) · 순매수대금 · 상승/하락 종목 수
  2) '인버스'라고 묶은 미국 종목이 정말 인버스(레버리지 < 0)인지
  3) 공시: 보고서에 적은 회사 코드·접수번호가 공시 목록에 있는지, 같이 적은 날짜(MM-DD)가 접수일자와 같은지
못 보는 것: 해석·인과·뉴스·전망 — 그건 AI(나루) 몫. 이름 뒤에 단위 없는 숫자가 어디에도 안 맞으면 '틀림'이 아니라 '확인 못 함'.

입력 --data 는 드라이브와 같은 폴더 구조(01_그날상태/, 05_시장/, 07_공시/). 가장 최근 국내·미국 상태 파일 날짜를 기준으로 한다.
실행: python3 -m seed.verify --report 가람_보고서.txt --data data --out 자동검증.md
"""
import argparse
import csv
import glob
import os
import re
import sys

STOP = {"ETF", "AI", "ADS", "ADR", "KRX", "NXT", "SEC", "DART", "US", "KR", "PDF", "VIX", "CSV", "IT", "CEO", "IPO",
        "GDP", "CPI", "PER", "PBR", "EPS", "OK", "A", "I", "AM", "PM", "KST", "MD", "NO", "ON", "SK", "LG", "GS", "CJ",
        "HD", "KT", "LS", "DB"}
NUM = r"[+\-−–]?\d[\d,]*(?:\.\d+)?"


def read(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def num(x):
    try:
        return float(str(x).replace(",", "").replace("−", "-").replace("–", "-").strip())
    except ValueError:
        return None


def latest(data, pattern):
    fs = sorted(glob.glob(os.path.join(data, pattern)))
    return fs[-1] if fs else None


def clean(text):
    """구글 문서 내보내기의 마크다운 흔적(*, \\, **)을 걷어 낸다."""
    t = text.replace("\\", "").replace("**", "").replace("*", "")
    return re.sub(r"[ \t]+", " ", t)


class Data:
    def __init__(self, data):
        self.ents = {}      # 이름 → (종류, 행, 추가 후보 숫자들)
        self.dates = {}
        self.alt_pct = {}   # 국내 순위 자료(통합 KRX+NXT)의 등락률
        kr = latest(data, "01_그날상태/KR/*/*_국내_상태.csv")
        us = latest(data, "01_그날상태/US/*/*_미국_상태.csv")
        self.kr_rows, self.us_rows = read(kr), read(us)
        if kr:
            d = os.path.basename(kr)[:10]
            self.dates["국내"] = d
            extra = {}
            for f in glob.glob(os.path.join(data, f"05_시장/순위/*/{d}_*.csv")):
                for r in read(f):
                    code = r.get("단축종목코드")
                    if not code:
                        continue
                    p = num(r.get("전일대비율"))
                    if p is not None:
                        self.alt_pct.setdefault(code, set()).add(p)
                    for k, v in r.items():
                        if "순매수" in k or "거래대금" in k:
                            n = num(v)
                            if n:
                                extra.setdefault(code, set()).add(n)
            for r in self.kr_rows:
                if r.get("종류") not in ("ST", "EF", "EN"):
                    continue
                name = (r.get("종목명") or "").strip()
                if len(name) < 2:
                    continue
                c = {num(r.get("주식현재가")), num(r.get("누적거래대금"))}
                tv = num(r.get("누적거래대금"))
                if tv:
                    c.add(round(tv / 1e8))
                c |= extra.get(r.get("종목코드"), set())
                self.ents[name] = ("KR", r, {x for x in c if x})
            for r in read(latest(data, f"05_시장/지수/*/{d}_국내지수.csv")):
                c = {num(r.get(k)) for k in ("현재지수", "상승종목수", "하락종목수")}
                self.ents.setdefault((r.get("한글종목명") or "").strip(), ("IDX", r, {x for x in c if x}))
        if us:
            d = os.path.basename(us)[:10]
            self.dates["미국"] = d
            for r in self.us_rows:
                t = (r.get("종목코드") or "").strip()
                if not t or t in STOP:
                    continue
                p, v = num(r.get("현재가")) or 0, num(r.get("누적거래량")) or 0
                self.ents.setdefault(t, ("US", r, {x for x in (p, round(p * v / 1e6, 1)) if x}))
            for r in read(latest(data, f"05_시장/지수/*/{d}_미국지수.csv")):
                c = {num(r.get("현재지수"))}
                self.ents.setdefault((r.get("한글종목명") or "").strip(), ("IDX", r, {x for x in c if x}))
        self.ents.pop("", None)
        self.disc_kr = []
        for f in glob.glob(os.path.join(data, "07_공시/KR/*/*_공시.csv")):
            self.disc_kr += read(f)
        names = sorted(self.ents, key=len, reverse=True)  # 긴 이름 먼저: 'SKHY' 가 'SK' 보다, 'SK하이닉스' 가 'SK' 보다 먼저
        parts = [(r"(?<![A-Za-z0-9.])" + re.escape(n) + r"(?![A-Za-z0-9])") if self.ents[n][0] == "US" else re.escape(n)
                 for n in names]
        self.rx = re.compile("|".join(parts)) if parts else None


def pct_of(row):
    return num(row.get("전일대비율"))


def close(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


def matches(x, cands):
    return any(abs(x - c) <= max(0.011, abs(c) * 0.0015) for c in cands)


def expect(kind, row, unit):
    """단위로 보아 이 숫자가 무엇이어야 하나 → (값, 이름)"""
    if kind == "KR":
        if unit == "억":
            tv = num(row.get("누적거래대금"))
            return (round(tv / 1e8) if tv else None), "거래대금(억)"
        return num(row.get("주식현재가")), "종가"
    if kind == "US":
        p, v = num(row.get("현재가")) or 0, num(row.get("누적거래량")) or 0
        if unit == "백만$":
            return round(p * v / 1e6, 1), "거래대금(백만$)"
        return p or None, "종가"
    return num(row.get("현재지수")), "지수"


def check(text, D):
    t = clean(text)
    ok, wrong, unknown, basis = [], [], [], []
    hits = list(D.rx.finditer(t)) if D.rx else []
    for i, m in enumerate(hits):
        name = m.group(0)
        kind, row, cands = D.ents[name]
        end = hits[i + 1].start() if i + 1 < len(hits) else len(t)
        win = t[m.end():min(end, m.end() + 70)].split("\n")[0]
        win = re.sub(r"^\(\s*[0-9A-Z]{6}\s*\)", "", win)  # 이름(종목코드) — 코드 괄호는 빼고 뒤를 읽음
        win = re.sub(r"\|\s*[0-9A-Z]{6}\s*(?=\|)", "|", win)  # 표의 코드 칸
        if m.start() > 0 and t[m.start() - 1] == "(":
            win = win.split(")")[0]            # 'SKHY(SK하이닉스 ADS)' 같은 괄호 속 별칭
        elif win.startswith("("):
            win = win[1:].split(")")[0]        # 이름(숫자들) — 괄호 안만
        win = re.split(r"[;—]|\.\s|\s[·/]\s|와 |과 |및 |, 이어", win)[0]
        if kind == "US" and not re.match(r"\s*\(?\s*[+\-−]?\d", win):
            continue  # 미국 티커는 바로 뒤에 숫자가 올 때만(일반 영어 단어와 구분)
        win = re.sub(r"[\d,]+\s*위", "", win)        # 순위
        win = re.sub(r"\d+(\.\d+)?\s*점", "", win)  # 12-01 자동 후보 점수(4점·5점)는 값이 아님
        win = re.sub(r"\b\d+-[A-Z]\b", "", win)    # 12-01 공시 서식 이름(6-K·8-K)
        win = re.sub(r"\d+(\.\d+)?(\s*~\s*\d+(\.\d+)?)?\s*배", "", win)  # 배수
        win = re.sub(r"\d{1,2}-\d{1,2}", "", win)   # 날짜
        win = re.sub(r"[\d,]+\s*(종목|개|일|건)", "", win)
        for nm in re.finditer(NUM + r"\s*(%|억|백만\$)?", win):
            x, unit = num(nm.group(0).rstrip("%억백만$ ")), (nm.group(1) or "")
            if x is None:
                continue
            ctx = f"{name} {nm.group(0).strip()}"
            if unit == "%":
                p = pct_of(row)
                if kind == "IDX" and p is None:
                    continue
                if close(x, p, 0.011):
                    ok.append((ctx, ""))
                elif kind == "KR" and any(close(x, q, 0.011) for q in D.alt_pct.get(row.get("종목코드"), ())):
                    basis.append((ctx, f"통합(KRX+NXT) 순위표 값 — KRX 종가 기준은 {p:+.2f}%"))
                else:
                    wrong.append((ctx, f"원자료 등락률 {p:+.2f}%" if p is not None else "원자료 없음"))
            elif matches(x, cands):
                ok.append((ctx, ""))
            else:
                exp, what = expect(kind, row, unit)
                if exp and (unit or 0.7 < x / exp < 1.3):
                    wrong.append((ctx, f"원자료 {what} " + (f"{exp:,.0f}" if float(exp).is_integer() else f"{exp:,.2f}")))
                else:
                    unknown.append((ctx, "이 이름의 원자료 숫자 어디에도 안 맞음"))
    # 인버스 묶음 확인
    for m in re.finditer(r"인버스", t):
        seg = t[m.end():m.end() + 90].split(")")[0]
        for tm in re.finditer(r"(?<![A-Za-z])([A-Z]{2,5})(?![A-Za-z])", seg):
            e = D.ents.get(tm.group(1))
            if e and e[0] == "US":
                lv = num(e[1].get("레버리지"))
                if lv is not None and lv > 0:
                    wrong.append((f"인버스로 쓴 {tm.group(1)}",
                                  f"원자료 레버리지 {lv:+.1f} — 인버스 아님({(e[1].get('종목명') or '')[:40]})"))
    # 공시
    disc = []
    by_no = {r.get("접수번호"): r for r in D.disc_kr}
    for ln in t.splitlines():
        for no in re.findall(r"\b(20\d{12})\b", ln):
            if no not in by_no:
                disc.append(("틀림", f"접수번호 {no}", "공시 목록에 없음"))
        for code in re.findall(r"\((\d{6})\)", ln):
            if not re.search(r"공시|보고서|결정|취득|증자|계약|주주|감자|합병|분할", ln):
                continue
            rs = [r for r in D.disc_kr if r.get("종목코드") == code]
            if not rs:
                disc.append(("확인 못 함", f"({code})", "최근 공시 목록에 이 종목 공시 없음"))
                continue
            for md in re.findall(r"(?<!\d)(\d{1,2})-(\d{1,2})(?!\d)", ln):
                mmdd = f"{int(md[0]):02d}-{int(md[1]):02d}"
                kw = [r for r in rs if any(k in ln and k in r.get("보고서명", "") for k in
                                           ("유상증자", "무상증자", "자기주식", "합병", "분할", "감자", "전환사채", "공급계약"))] or rs
                if "정정" not in ln:
                    kw = [r for r in kw if "정정" not in r.get("보고서명", "")] or kw
                if not any((r.get("접수일자") or "")[5:] == mmdd for r in kw):
                    days = sorted({(r.get("접수일자") or "")[5:] for r in kw})
                    disc.append(("틀림", f"({code}) 날짜 {mmdd}", f"공시 접수일자는 {', '.join(days)}"))
    return ok, wrong, unknown, disc, basis


def render(ok, wrong, unknown, disc, basis, dates):
    dd = " · ".join(f"{k} {v}" for k, v in dates.items()) or "원자료 없음"
    nw = len(wrong) + sum(1 for s, *_ in disc if s == "틀림")
    L = [f"## 자동 숫자 검증 (GitHub, 원자료 기준일 {dd})", "",
         f"대조 {len(ok) + len(wrong) + len(basis)}건(일치 {len(ok)} · 틀림 {len(wrong)} · 기준 차이 {len(basis)}) · "
         f"공시 틀림 {sum(1 for s, *_ in disc if s == '틀림')} · **틀림 합계 {nw}** · 확인 못 함 {len(unknown) + sum(1 for s, *_ in disc if s != '틀림')}", ""]
    if not (ok or wrong or basis):
        L += ["⚠ 대조 0건 = 이름 뒤에 숫자가 붙은 곳을 못 찾았다는 뜻(오류 없음이 아님). 보고서 형식·자료 날짜를 확인할 것.", ""]
    if wrong or any(s == "틀림" for s, *_ in disc):
        L += ["### 틀림", ""]
        L += [f"- {c} → {why}" for c, why in wrong]
        L += [f"- 공시 {c} → {why}" for s, c, why in disc if s == "틀림"]
        L.append("")
    else:
        L += ["틀린 숫자 없음.", ""]
    if basis:
        L += ["### 기준 차이 (숫자는 맞지만 다른 표 기준)", ""] + [f"- {c} — {why}" for c, why in basis] + [""]
    unk = [f"- {c} — {why}" for c, why in unknown[:15]] + [f"- 공시 {c} — {why}" for s, c, why in disc if s != "틀림"]
    if unk:
        L += ["### 확인 못 함 (틀렸다는 뜻 아님)", ""] + unk + [""]
    L += ["※ 이름 바로 뒤 숫자만 기계적으로 대조. 해석·전망·뉴스는 대상 아님.", ""]
    return "\n".join(L), nw


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    text = open(a.report, encoding="utf-8-sig").read() if os.path.exists(a.report) else ""
    D = Data(a.data)
    md, nw = render(*check(text, D), D.dates)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

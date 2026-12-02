"""관찰 목록 — 보고서 '관찰 목록 판단' 표(옛 보고서는 7절 주목 종목)로 편입하고, 매일 종가로 관찰하다가 규칙에 맞으면 편출한다.
모의 관리이며 주문은 없다(사용자 2026-11-30: 손절 −10%, 목표 +20%, 20거래일, AI 둘 이상 '빼기', 최대 15종목).

편입가 = 보고서를 받은 날(그 시장 첫 거래일)의 시가 — 실제로 살 수 있었던 가격(2026-11-30 나루 의견). 수익률은 다음 거래일부터.
파일: 드라이브 seed자료/11_장부/관찰목록.csv — 한 줄 = 한 번의 편입(편출 뒤 다시 들어오면 새 줄)
  상태(관찰/편출), 시장, 종목코드, 종목명, 고른AI, 이유, 편입보고서, 기준일, 편입가, 기준지수,
  최근일, 최근가, 수익률%, 지수대비%, 최고%, 최저%, 경과일, 흐름(편입 뒤 종가; 로 이음), 최근판단, 편출일, 편출사유
"""
import csv
import os
import re

from seed.ledger import (bench_code, bench_value, entry, num, price_of, read, state_path)

STOP, TARGET, DAYS, MAXN = -10.0, 20.0, 20, 15
COLS = ["상태", "시장", "종목코드", "종목명", "고른AI", "이유", "편입보고서", "기준일", "편입가", "기준지수",
        "최근일", "최근가", "수익률%", "지수대비%", "최고%", "최저%", "경과일", "흐름", "최근판단", "편출일", "편출사유"]
AIS = ("벼리", "나루", "가람")   # 나루는 12-02 전 옛 기록 읽기용


def plain(t):
    return t.replace("\\", "").replace("**", "").replace("*", "")


def judge_rows(text):
    """보고서의 '관찰 목록 판단' 표 → [{시장, 종목, 코드, 판단, 고른AI, 이유}] (없으면 빈 목록)"""
    t = plain(text)
    # 구역 끝: 다음 '# 제목' 또는 '#' 없이 낱말만 있는 제목 줄(Studio 는 **굵게** 제목으로 줌 → plain 에서 낱말만 남음)
    m = re.search(r"관찰 목록 판단(.*?)(?:\n\s*#+\s|\n\s*(?:\d+\.\s*)?(?:근거|뉴스|미검증|공시|의견 비교|오늘 볼 것|로또)[^\n|:]{0,14}\n|\Z)", t, re.S)
    if not m:
        return []
    out, head = [], None
    for ln in m.group(1).splitlines():
        ln = ln.strip()
        # Gemini 가 표 대신 글머리표로 줄 때: "- 국내 에이피알 (278470): 편입 (이유)" (12-02 시험에서 실제로 이렇게 나옴)
        mb = re.match(r"^[-•·]?\s*(국내|미국)\s+(.+?)\s*[(（]\s*([0-9A-Za-z]{1,7})\s*[)）]\s*[:：]\s*(편입|유지|빼기|보류)\s*(?:[(（](.*)[)）])?\s*$", ln)
        if mb:
            out.append({"시장": mb.group(1), "종목": mb.group(2).strip(), "코드": mb.group(3), "판단": mb.group(4),
                        "고른AI": "", "이유": (mb.group(5) or "").strip()})
            continue
        if "\t" in ln and not ln.startswith("|"):   # 구글 문서 진짜 표를 txt 로 내보내면 칸이 탭으로 옴
            ln = "| " + " | ".join(c.strip() for c in ln.split("\t")) + " |"
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) or not c for c in cells):
            continue
        if head is None:
            head = cells
            continue
        row = dict(zip(head, cells))
        get = lambda *ks: next((row[k] for k in row if any(x in k for x in ks)), "")
        out.append({"시장": get("시장"), "종목": get("종목", "이름"), "코드": get("코드", "티커"),
                    "판단": get("판단"), "고른AI": get("고른", "AI", "누가"), "이유": get("이유", "근거")})
    return out


def picks_from_report(text, market, stocks):
    """→ [(코드, 이름, 판단, 고른AI, 이유)]. 새 표가 없으면 옛 7절 주목 종목을 모두 '편입'으로."""
    by_code = {r.get("종목코드"): r for r in stocks}
    by_name = {r.get("종목명"): r for r in stocks if r.get("종목명")}
    want = "KR" if market == "KR" else "US"
    rows = judge_rows(text)
    out = []
    if rows:
        for r in rows:
            mk = r["시장"]
            is_kr = ("국내" in mk or "KR" in mk.upper() or "한국" in mk) if mk else bool(re.fullmatch(r"[0-9A-Z]{6}", r["코드"]))
            if (want == "KR") != is_kr:
                continue
            code = r["코드"].upper() if want == "US" else r["코드"]
            s = by_code.get(code) or by_name.get(r["종목"])
            if not s:
                continue
            j = "빼기" if "빼" in r["판단"] else ("유지" if "유지" in r["판단"] else ("보류" if "보류" in r["판단"] else "편입"))
            who = "·".join(a for a in AIS if a in r["고른AI"]) or "?"
            out.append((s.get("종목코드"), s.get("종목명") or code, j, who, r["이유"][:40]))
        return out
    # 표가 아니면 줄마다: 종목(코드·이름·티커) + 판단 낱말 + AI 이름
    from seed.brief import section7
    sec = section7(text)
    names = sorted((n for n in by_name if len(n) >= 2), key=len, reverse=True) if want == "KR" else []
    rx = re.compile("|".join(map(re.escape, names))) if names else None
    seen = set()
    for ln in sec.splitlines():
        if not ln.strip() or ln.strip().startswith("※"):
            continue
        s = None
        if want == "KR":
            mm = re.search(r"(?<![0-9A-Z])([0-9][0-9A-Z]{5})(?![0-9A-Z])", ln)
            s = by_code.get(mm.group(1)) if mm else None
            if not s and rx:
                mn = rx.search(ln)
                s = by_name.get(mn.group(0)) if mn else None
        else:
            head = ln.split(":")[0]
            for tk in re.findall(r"(?<![A-Za-z])([A-Z]{2,5})(?![A-Za-z])", head):
                if tk in by_code:
                    s = by_code[tk]
                    break
        if not s or s.get("종목코드") in seen:
            continue
        seen.add(s.get("종목코드"))
        j = "빼기" if "빼기" in ln else ("유지" if "유지" in ln else "편입")
        who = "·".join(a for a in AIS if a in ln) or "?"
        out.append((s.get("종목코드"), s.get("종목명") or s.get("종목코드"), j, who, ""))
    return out


def update(path, market, day, out, text, rday, dates, base_root):
    rows = read(path)
    for r in rows:
        for c in COLS:
            r.setdefault(c, "")
    log = {"편입": [], "편출": []}
    live = lambda: [r for r in rows if r["상태"] == "관찰"]
    today = {r.get("종목코드"): r for r in read(state_path(out, market, day))}

    # 1) 보고서 판단 반영(그 보고서를 처음 볼 때 한 번)
    seen_report = any(r["편입보고서"] == rday and r["시장"] == market for r in rows) or \
        any(r["최근판단"].startswith(rday) and r["시장"] == market for r in rows)
    if text and rday and not seen_report:
        bday, by, pick = entry(out, market, day, rday)
        for code, name, j, who, why in (picks_from_report(text, market, list(by.values())) if by else []):
            cur = next((r for r in live() if r["시장"] == market and r["종목코드"] == code), None)
            if cur:
                cur["최근판단"] = f"{rday} {j}"
                if j == "빼기":
                    cur.update({"상태": "편출", "편출일": day, "편출사유": "AI 빼기"})
                    log["편출"].append((cur["종목명"], "AI 빼기", cur["수익률%"]))
                continue
            if j in ("빼기", "보류"):   # 보류 = 한 AI 만 편입(2026-12-02 일치 원칙) → 관찰 목록에 넣지 않음
                continue
            s = by.get(code)
            p0 = pick(s)
            if not p0:
                continue
            r = {c: "" for c in COLS}
            r.update({"상태": "관찰", "시장": market, "종목코드": code, "종목명": name, "고른AI": who, "이유": why,
                      "편입보고서": rday, "기준일": bday, "편입가": p0,
                      "기준지수": bench_value(out, market, bday, bench_code(market, s), "시가") or "",
                      "최근판단": f"{rday} 편입", "흐름": p0, "최고%": "0.00", "최저%": "0.00", "경과일": "0"})
            rows.append(r)
            log["편입"].append((name, who, why))

    # 2) 오늘 종가로 관찰 갱신 + 규칙 편출
    all_dates = sorted(set(dates) | {day})
    for r in live():
        if r["시장"] != market or day <= r["기준일"] or r["최근일"] == day:
            continue
        s = today.get(r["종목코드"])
        p0, p1 = num(r["편입가"]), price_of(s, market)
        if not (p0 and p1):
            continue
        ret = (p1 / p0 - 1) * 100
        b0, b1 = num(r["기준지수"]), bench_value(out, market, day, bench_code(market, s))
        k = sum(1 for d in all_dates if r["기준일"] < d <= day)
        flow = [x for x in r["흐름"].split(";") if x][-(DAYS + 1):] + [s.get("주식현재가" if market == "KR" else "현재가")]
        r.update({"최근일": day, "최근가": flow[-1], "수익률%": f"{ret:.2f}",
                  "지수대비%": f"{ret - (b1 / b0 - 1) * 100:.2f}" if b0 and b1 else "",
                  "최고%": f"{max(num(r['최고%']) or 0, ret):.2f}", "최저%": f"{min(num(r['최저%']) or 0, ret):.2f}",
                  "경과일": str(k), "흐름": ";".join(flow)})
        why = "손절 −10%" if ret <= STOP else "목표 +20%" if ret >= TARGET else f"{DAYS}거래일" if k >= DAYS else ""
        if why:
            r.update({"상태": "편출", "편출일": day, "편출사유": why})
            log["편출"].append((r["종목명"], why, r["수익률%"]))

    # 3) 최대 15종목(두 시장 합) — 넘치면 수익률 낮은 것부터
    lv = live()
    if len(lv) > MAXN:
        for r in sorted(lv, key=lambda r: num(r["수익률%"]) if r["수익률%"] else 0)[:len(lv) - MAXN]:
            r.update({"상태": "편출", "편출일": day, "편출사유": "자리 정리(15종목)"})
            log["편출"].append((r["종목명"], "자리 정리", r["수익률%"]))

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    return rows, log


def status_mark(r):
    v = num(r["수익률%"]) if r["수익률%"] else None
    if r["상태"] == "편출":
        return "✕ 편출"
    if v is not None and v <= STOP * 0.7:
        return "⚠ 손절선 근접"
    if v is not None and v >= TARGET * 0.7:
        return "★ 목표 근접"
    return "● 관찰"


def spark_svg(flow, w=90, h=22):
    """흐름(종가 목록) → 작은 선그래프 SVG. 마지막 값이 첫 값보다 높으면 빨강, 낮으면 파랑(한국식)"""
    v = [num(x) for x in flow if num(x)]
    if len(v) < 2:
        return f"<svg width='{w}' height='{h}'><line x1='0' y1='{h / 2}' x2='{w}' y2='{h / 2}' stroke='#bbb' stroke-dasharray='2,2'/></svg>"
    lo, hi = min(v), max(v)
    rng = (hi - lo) or 1
    pts = " ".join(f"{i * (w - 4) / (len(v) - 1) + 2:.1f},{h - 3 - (x - lo) / rng * (h - 6):.1f}" for i, x in enumerate(v))
    col = "#d33" if v[-1] >= v[0] else "#2463d1"
    base_y = h - 3 - (v[0] - lo) / rng * (h - 6)
    return (f"<svg width='{w}' height='{h}' xmlns='http://www.w3.org/2000/svg'>"
            f"<line x1='0' y1='{base_y:.1f}' x2='{w}' y2='{base_y:.1f}' stroke='#ccc' stroke-dasharray='2,2'/>"
            f"<polyline fill='none' stroke='{col}' stroke-width='1.6' points='{pts}'/></svg>")


def main(argv=None):
    import argparse
    import json
    import sys
    ap = argparse.ArgumentParser()
    ap.add_argument("market", choices=["KR", "US"])
    ap.add_argument("day")
    ap.add_argument("--out", default="out")
    ap.add_argument("--prev", default="prev")
    ap.add_argument("--file", default="led/관찰목록.csv")
    ap.add_argument("--dates", default="dates.txt")
    ap.add_argument("--base", default="base")
    a = ap.parse_args(argv)
    dates = sorted({x.strip()[:10] for x in open(a.dates, encoding="utf-8")}) if os.path.exists(a.dates) else []
    p = os.path.join(a.prev, "가람_보고서.txt")
    text = open(p, encoding="utf-8-sig").read() if os.path.exists(p) else ""
    q = os.path.join(a.prev, "보고서날짜.txt")
    rday = open(q, encoding="utf-8-sig").read().strip() if os.path.exists(q) else ""
    rows, log = update(a.file, a.market, a.day, a.out, text, rday, dates, a.base)
    with open(os.path.splitext(a.file)[0] + f"_오늘_{a.market}.json", "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False)
    print(f"관찰 목록: 관찰 {sum(r['상태'] == '관찰' for r in rows)} · 오늘 편입 {len(log['편입'])} · 편출 {len(log['편출'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""보고서 PDF 4쪽 — 그림은 코드가 그린다(2026-11-30 사용자: 표·차트·기호로 보기 쉽게).

  1쪽 오늘의 시장 : 지수·매크로 카드(▲▼), 시장 폭 막대, 업종 강약 막대, 한 줄 결론, 정정 상자, 오늘 볼 것
  2쪽 관찰 목록   : 관찰 종목 표(상태 기호·편입 뒤 흐름 선그래프·경과 막대), 오늘 판단, 자동 후보, 외국인·기관 수급 막대
  3쪽 AI 의견     : 의견 비교표(◆ = 갈린 점), 뉴스, 공시 해석
  4쪽 성적·검증   : AI별 성적 막대(1·5·20거래일, 지수 대비), 검증 요약, 미검증, 작성 상태
색: 오름 빨강 / 내림 파랑(한국식). 흑백 출력 대비로 ▲▼ 기호와 +/− 부호를 늘 같이 쓴다.
재료: 가람_보고서(표 중심 새 틀; 옛 틀이면 3쪽에 통째로), 09_요약 국내·미국 .json(seed/summary.py DASH)
"""
import html
import re

from seed import report as R
from seed.watch import spark_svg

CSS2 = R.CSS + """
.cards { display: flex; flex-wrap: wrap; gap: 4pt; margin: 4pt 0 6pt; }
.card { border: 1px solid #ccc; border-radius: 4pt; padding: 2pt 5pt; width: 15.8%; box-sizing: border-box; line-height: 1.3; }
.card .n { font-size: 7pt; color: #555; white-space: nowrap; } .card .v { font-size: 9.5pt; font-weight: bold; } .card span { font-size: 7.5pt; }
.up { color: #c62828; } .dn { color: #1e5bc6; } .eq { color: #666; }
.bar { height: 8pt; display: inline-block; vertical-align: middle; }
.bup { background: #e57373; } .bdn { background: #6f9be6; }
.row { display: flex; align-items: center; font-size: 7.5pt; margin: 0; line-height: 1.25; }
.row .l { width: 32%; text-align: right; padding-right: 4pt; white-space: nowrap; overflow: hidden; }
.row .neg { width: 22%; text-align: right; } .row .pos { width: 22%; } .row .val { width: 24%; padding-left: 3pt; white-space: nowrap; }
.two { display: flex; gap: 18pt; } .two > div { flex: 1; min-width: 0; } .two > div + div { border-left: 1px dashed #ccc; padding-left: 10pt; }
.sec { font-size: 10pt; font-weight: bold; margin: 8pt 0 3pt; border-left: 4pt solid #555; padding-left: 5pt; }
.ptitle { font-size: 13pt; font-weight: bold; border-bottom: 2px solid #333; margin: 0 0 6pt; padding-bottom: 2pt; }
.prog { display: inline-block; width: 40pt; height: 5pt; background: #eee; vertical-align: middle; }
.prog i { display: block; height: 5pt; background: #888; }
.concl { border: 2px solid #333; padding: 5pt 8pt; font-size: 10.5pt; font-weight: bold; margin: 6pt 0; }
td.num { text-align: right; white-space: nowrap; }
table { font-size: 8.3pt; } td, th { padding: 1.5pt 3pt; }
body { font-size: 10pt; }
"""


def esc(x):
    return html.escape(str(x if x is not None else ""))


def arrow(v, nd=2, pct=True, unit=None):
    if v is None:
        return "<span class='eq'>–</span>"
    s = unit if unit is not None else ("%" if pct else "")
    if v > 0:
        return f"<span class='up'>▲ +{v:,.{nd}f}{s}</span>"
    if v < 0:
        return f"<span class='dn'>▼ −{abs(v):,.{nd}f}{s}</span>"
    return f"<span class='eq'>– 0{s}</span>"


def cards(dk, du):
    out = []
    for d in (dk, du):
        for n, v, p in (d or {}).get("cards", []):
            out.append((n, v, p))
    for n, v, p in (du or {}).get("macro", []):
        out.append((n, v, p))
    if not out:
        return ""
    note = ("<div class='meta'>※ 미 국채 ETF 는 금리 대신: ETF ▼ = 금리 ▲</div>" if any("국채" in n for n, _, _ in out) else "")
    return note + "<div class='cards'>" + "".join(
        f"<div class='card'><div class='n'>{esc(n)}</div><div class='v'>{v:,.2f}</div>{arrow(p)}</div>" for n, v, p in out) + "</div>"


def breadth(d, label):
    b = (d or {}).get("breadth")
    if not b:
        return ""
    up, dn, hi, lo = b
    tot = (up + dn) or 1
    return (f"<div class='row'><div class='l' style='width:15%'>{esc(label)}</div>"
            f"<div style='width:45%'><span class='bar bup' style='width:{up / tot * 100:.0f}%'></span>"
            f"<span class='bar bdn' style='width:{dn / tot * 100:.0f}%'></span></div>"
            f"<div style='width:40%;padding-left:4pt;white-space:nowrap'><span class='up'>▲{up:,}</span> / <span class='dn'>▼{dn:,}</span>"
            f" · 신고 {hi} / 신저 {lo}</div></div>")


def diverge(items, unit="%", nd=2, width=None, u=None):
    """[[이름, 값]] → 가운데 0 기준 좌우 막대"""
    if not items:
        return "<p class='meta'>(자료 없음)</p>"
    m = width or max(abs(v) for _, v in items if v is not None) or 1
    rows = []
    for n, v in items:
        if v is None:
            continue
        w = min(abs(v) / m * 100, 100)
        neg = f"<span class='bar bdn' style='width:{w:.0f}%'></span>" if v < 0 else ""
        pos = f"<span class='bar bup' style='width:{w:.0f}%'></span>" if v > 0 else ""
        rows.append(f"<div class='row'><div class='l'>{esc(n)}</div><div class='neg'>{neg}</div>"
                    f"<div class='pos'>{pos}</div><div class='val'>{arrow(v, nd, unit == '%', u)}</div></div>")
    return "".join(rows)


def sectors(d, n=4):
    s = (d or {}).get("sectors") or []
    if not s:
        return "<p class='meta'>(자료 없음)</p>"
    s = sorted(s, key=lambda x: -x[1])
    pick = s if len(s) <= 2 * n else s[:n] + s[-n:]
    return diverge(pick)


def flows(d):
    f = (d or {}).get("flows") or {}
    if not f:
        return ""
    out = ["<div class='two'>"]
    for who in ("외국인", "기관"):
        buy = [[n, v] for n, v in f.get(f"{who} 순매수", [])[:5]]
        sell = [[n, v] for n, v in f.get(f"{who} 순매도", [])[:5]]
        m = max([abs(v) for _, v in buy + sell if v] or [1])
        out.append(f"<div><div class='sec'>{who} — 산 것 ▲ / 판 것 ▼ (메리츠 단위)</div>"
                   + diverge(buy + sell, unit="", nd=0, width=m) + "</div>")
    out.append("</div>")
    return "".join(out)


def watch_table(dk, du):
    rows = []
    for mk, d in (("국내", dk), ("미국", du)):
        for w in (d or {}).get("watch", []):
            rows.append((mk, w))
    if not rows:
        return "<p class='meta'>관찰 목록 없음 — 보고서 '관찰 목록 판단'의 편입 종목이 다음 수집 때 들어옵니다(국내 그날 밤, 미국 다음 날 새벽).</p>"
    h = ["<table><tr><th>상태</th><th>시장</th><th>종목</th><th>편입일</th><th>편입가 → 현재가</th><th>편입 뒤</th><th>흐름</th>"
         "<th>지수 대비</th><th>경과</th><th>고른 AI</th></tr>"]
    for mk, w in rows:
        k = int(w.get("경과") or 0)
        prog = f"<span style='white-space:nowrap'><span class='prog'><i style='width:{min(k / 20 * 100, 100):.0f}%'></i></span> {k}/20</span>"
        st = esc(w["상태"].split(" ")[0]) + (f"<br><span class='meta'>{esc(w['사유'])}</span>" if w.get("사유") else "")
        h.append(f"<tr><td>{st}</td><td style='white-space:nowrap'>{mk}</td><td style='white-space:nowrap'>{esc(str(w['종목'])[:10])}</td><td class='num'>{esc(w['편입'][5:])}</td>"
                 f"<td class='num'>{esc(w.get('편입가', ''))} → {esc(w.get('현재가', ''))}</td>"
                 f"<td class='num'>{arrow(w['수익률'])}</td><td>{spark_svg(w.get('흐름', []))}</td>"
                 f"<td class='num'>{arrow(w.get('지수대비'), unit='%p')}</td><td>{prog}</td><td style='white-space:nowrap'>{esc(w['AI'])}</td></tr>")
    h.append("</table><p class='meta'>이 표 = 어젯밤까지 수집한 종가 기준. 아래 '오늘 판단'의 편입은 오늘 밤(국내)·내일 새벽(미국) 수집 때 이 표에 들어옵니다.<br>● 관찰 · ★ 목표(+20%) 근접 · ⚠ 손절(−10%) 근접 · ✕ 편출. 20거래일이 지나거나 AI 둘 이상이 빼자고 하면 편출. 모의 관리(주문 없음)</p>")
    return "".join(h)


def cand_table(d, title, us=False):
    c = (d or {}).get("cand") or []
    if not c:
        return ""
    name = (lambda n, code: f"<b>{code}</b> <span class='meta'>{esc(str(n).split()[0].title() if n else '')}</span>") if us else (lambda n, code: esc(n))
    return (f"<div class='sec'>{esc(title)}</div><table><tr><th>종목</th><th>등락</th><th>점수</th><th>이유</th></tr>"
            + "".join(f"<tr><td>{name(n, code)}</td><td class='num'>{arrow(p)}</td><td class='num'>{'■' * int(s)}</td>"
                      f"<td>{esc(t)}</td></tr>" for n, code, p, s, t in c[:8]) + "</table>")


def scoreboard(dk, du):
    out = []
    for mk, d in (("국내", dk), ("미국", du)):
        sc = (d or {}).get("score") or {}
        if not sc:
            continue
        part = []
        for h in ("1", "5", "10", "20"):
            items = [[f"{who} ({sc[who][h][1]}건, 이긴 {sc[who][h][2]:.0f}%)" if len(sc[who][h]) > 2 else f"{who} ({sc[who][h][1]})",
                      sc[who][h][0]] for who in sc if sc[who].get(h)]
            if items:
                part.append(f"<div class='meta'><b>{h}거래일 뒤</b></div>" + diverge(items, u="%p"))
        if part:
            out.append(f"<div class='sec'>{mk} — 보고서가 고른 종목, 지수보다 얼마나 더 갔나 (평균 %p · 건수 · 지수를 이긴 비율)</div>" + "".join(part))
    return "".join(out) or "<p class='meta'>성적 자료가 아직 없습니다(편입 다음 거래일부터 쌓임).</p>"


HEAD_WORDS = ("결론", "오늘 볼 것", "관찰 목록 판단", "의견 비교", "뉴스", "공시", "미검증", "로또", "근거", "일치 표")


def _as_heading(ln):
    """'**1. 한 줄 결론**'·'1. 한 줄 결론'처럼 # 없이 온 제목(Studio·구글 문서 내보내기)을 '## ' 제목으로.
    짧고 알려진 제목 낱말이 있을 때만(본문 번호 목록을 제목으로 잘못 보지 않게)."""
    m = re.fullmatch(r"\s*\*{0,2}\s*(\d+\.\s*)?([^*|:]{2,24}?)\s*\*{0,2}\s*", ln)
    if m and (m.group(1) or ln.strip().startswith("**")) and any(w in m.group(2) for w in HEAD_WORDS):
        return "## " + (m.group(1) or "") + m.group(2).strip()
    return ln


def sections(text):
    """가람 보고서를 '## n. 제목' 단위로 → {제목 낱말: 본문}"""
    t = "\n".join(_as_heading(ln) for ln in R.tidy(R.body(text)).splitlines())
    parts = re.split(r"^#+\s*(?:\d+\.\s*)?(.+?)\s*$", t, flags=re.M)
    out = {}
    for i in range(1, len(parts) - 1, 2):
        out[parts[i].strip()] = parts[i + 1].strip()
    return out


def pick(secs, *keys):
    for k, v in secs.items():
        if any(x in k for x in keys):
            return v
    return ""


def impact(md_text):
    """공시 영향 칸 → 기호"""
    rep = {"긍정": "▲ 긍정", "부정": "▼ 부정", "중립": "● 중립", "유보": "? 유보", "+": "▲ 긍정", "−": "▼ 부정", "-": "▼ 부정", "?": "? 유보"}
    out = []
    for ln in md_text.splitlines():
        if ln.strip().startswith("|") and not re.match(r"^\s*\|[\s|:\-]*\|\s*$", ln):
            cells = ln.strip().strip("|").split("|")
            if len(cells) >= 3 and cells[2].strip() in rep:
                cells[2] = " " + rep[cells[2].strip()] + " "
            ln = "|" + "|".join(cells) + "|"
        out.append(ln)
    return "\n".join(out)


def memo_boxes(d, k):
    """AI별 메모의 결론·근거를 나란히(가람 보고서 비교표보다 자세히)"""
    cols = []
    for m, who in (("벼리_분석", "벼리"), ("가람_분석", "가람")):
        t = R.read(d, m)
        if not (R.is_done(t) and R.has_content(t)) or "평일 벼리 메모 없음" in t:
            continue
        sx = sections(t)
        part = [f"<b>{who}</b>"]
        for key, lab in (("결론", "결론"), ("근거", "근거·반대")):
            v = pick(sx, key)
            if v:
                lines = [x for x in v.splitlines() if x.strip()][:5]
                part.append(f"<div class='meta'>{lab}</div>" + R.md("\n".join(lines)))
        cols.append("<div class='box'>" + "".join(part) + "</div>")
    if not cols:
        return ""
    return "<div class='sec'>AI별 메모 — 왜 그렇게 봤나</div><div class='two'>" + "".join(f"<div>{c}</div>" for c in cols) + "</div>"


def mark_split(md_text):
    """◆ 표시를 강조"""
    return md_text.replace("◆", "<b style='color:#c62828'>◆</b>")


def build(day, trial, edition, d, summaries, dk, du, preview=False):
    k = R.kind_of(day) or "매일"
    orig_rep = R.read(d, "가람_보고서")
    st = {n: R.status(R.read(d, n)) for n in R.DOCS}
    dates = " · ".join(f"{m} {esc(v)}" for m, v in summaries.get("dates", {}).items()) or "요약 없음"
    # 최종본: 가람 보고서가 쓸 만하면(report_ok) 그것 + GitHub 일치 표, 아니면 자동 정리판(A안). 2026-12-02 빈 보고서도 자동 정리판으로.
    from seed import fallback
    rep, who, ok = fallback.build(d)
    auto_used = None if ok else who
    secs = sections(rep)
    new_fmt = bool(pick(secs, "관찰 목록 판단", "의견 비교"))
    fix = R.corrections(d)
    h = [f"<html><head><meta charset='utf-8'><style>{CSS2}</style></head><body>"]
    if preview:
        h.append("<div class='box fix'><b>미리보기</b> — 모양 확인용. 관찰 목록·성적·검증 숫자는 시험 값일 수 있습니다.</div>")

    # ── 1쪽
    if auto_used is not None:
        h.append("<div class='box fix'><b>가람 정리 없음 → GitHub 자동 정리판</b> — "
                 + (f"{'·'.join(auto_used)} 메모로 채웠습니다(칸마다 출처 표시)." if auto_used else
                    "AI 메모가 하나도 없어 자동 요약·검증 자료로만 만들었습니다.") + "</div>")
    h.append(f"<div class='ptitle'>seed {k} 보고서 — {esc(R.label(day))} "
             f"{'<span class=tag>시범</span>' if trial else ''}</div>")
    dd = summaries.get("dates", {})
    h.append(f"<div class='meta'>판본 {edition} · 숫자·그림: GitHub 자동 · 작성: 벼리·가람 · 정리: 가람 · 일치 판정·검증: GitHub 자동</div>")
    h.append("<div class='meta'><b>자료 기준</b>: " + (" · ".join(f"{m} {esc(v)} 마감" for m, v in dd.items()) or "요약 없음")
             + f" (보고서 날짜 {esc(day)} 아침 전 마지막 거래일). 뉴스는 그 뒤 ~ 오늘 아침.</div>")
    h.append(cards(dk, du))
    concl = pick(secs, "한 줄 결론", "결론")
    if concl:
        h.append("<div class='concl'>" + R.md(concl) + "</div>")
    if fix:
        h.append("<div class='box fix'><b>⚠ 정정 사항 — 본문보다 이것이 맞습니다</b>" + R.md("\n".join(fix)) + "</div>")
    h.append("<div class='sec'>시장 폭 (상승 ▲ / 하락 ▼ 종목 수)</div>" + breadth(dk, "국내 주식") + breadth(du, "미국"))
    h.append("<div class='two'><div><div class='sec'>국내 업종 — 위 4 / 아래 4</div>" + sectors(dk)
             + "</div><div><div class='sec'>미국 업종(대분류) — 위 4 / 아래 4</div>" + sectors(du, 4) + "</div></div>")
    today = pick(secs, "오늘 볼 것")
    if today:
        h.append("<div class='sec'>오늘 볼 것</div>" + R.md(today))

    # ── 2쪽
    h.append("<div class='page'></div><div class='ptitle'>관찰 목록 · 수급</div>")
    h.append(watch_table(dk, du))
    jd = pick(secs, "관찰 목록 판단")
    if jd:
        jd = re.sub(r"(편입)", r"<b>○ \1</b>", jd)
        jd = re.sub(r"(빼기)", r"<b>✕ \1</b>", jd)
        jd = re.sub(r"(보류)", r"<b>△ \1</b>", jd)
        h.append("<div class='sec'>오늘 판단 — 벼리·가람 일치 (○ 편입 = 둘 다 · △ 보류 = 한쪽만 · 유지 · ✕ 빼기)</div>" + R.md(jd))
    h.append("<div class='two'><div>" + cand_table(dk, "자동 후보 — 국내") + "</div><div>"
             + cand_table(du, "자동 후보 — 미국", us=True) + "</div></div>"
             + "<p class='meta'>점수(■) = 해당하는 조건 수. 국내: 외=외국인 순매수 상위30 · 기=기관 상위30 · 5일=5일 누적 순매수 상위 · "
               "대금=거래대금 상위30 · 신고=52주 신고가 (외·기 동시면 +1, 상한가 제외). 미국: 시총 상위500·ETF 제외 중 대금 · 신고 · 상승=상승률 상위30</p>")
    h.append(flows(dk))

    # ── 3쪽
    h.append("<div class='page'></div><div class='ptitle'>AI 의견 · 뉴스 · 공시</div>")
    if new_fmt:
        for title, keys in (("의견 비교 (◆ = 의견이 갈린 곳)", ("의견 비교",)), ("뉴스", ("뉴스",)), ("공시 해석", ("공시",))):
            v = pick(secs, *keys)
            if v:
                if "공시" in title:
                    v = impact(v)
                    title += " (▲ 긍정 · ▼ 부정 · ● 중립 · ? 유보 = 본문 미확인)"
                h.append(f"<div class='sec'>{title}</div>" + mark_split(R.md(v)))
        h.append(memo_boxes(d, k))
        if k == "주간":
            v = pick(secs, "로또")
            if v:
                h.append("<div class='sec'>로또 (오락용)</div>" + R.md(v))
    else:
        h.append("<p class='meta'>AI 의견 없음 — 1·2·4쪽의 자동 요약·검증만 참고하세요.</p>")

    # ── 4쪽
    h.append("<div class='page'></div><div class='ptitle'>성적 · 검증</div>")
    h.append(scoreboard(dk, du))
    auto = R.read(d, "자동검증")
    head = next((ln for ln in auto.splitlines() if ln.startswith("대조 ")), "")
    n_auto = sum("(자동 대조)" in x for x in fix)
    h.append("<div class='sec'>검증 — 가람 보고서의 숫자가 원자료와 맞나</div>")
    h.append(f"<p class='meta'>※ 위 '성적'은 관찰 종목의 수익률이고, 여기 '검증'은 보고서 글 속 숫자 대조입니다(서로 다른 것). "
             f"1쪽 정정 상자 = 자동 대조 {n_auto}건.</p>")
    h.append(R.md(f"- 자동 대조(GitHub): {head.replace('**', '')}" if head else "- 자동 대조: 아직 없음(가람 보고서가 완료되면 만들어짐)"))
    un = pick(secs, "미검증")
    if un:
        h.append("<div class='sec'>미검증 — 아직 확인 못 한 것</div>" + R.md(un))
    def mk(n, v):
        if n == "합본" and not R.is_done(R.read(d, n)) and R.is_done(orig_rep):
            return "– 합본 — 없음(가람이 메모를 직접 읽어 정리 · 정상)"
        if n == "가람_보고서" and auto_used is not None:
            why = "내용 없음" if R.is_done(orig_rep) else esc(v)
            return f"✕ 가람_보고서 — {why} → GitHub 자동 정리판으로 대신함"
        return f"{'✔' if R.is_done(R.read(d, n)) else '✕'} {esc(n)} — {esc(v)}"
    h.append("<div class='sec'>작성 상태</div><table>" + "".join(f"<tr><td style='white-space:nowrap'>{mk(n, v)}</td></tr>" for n, v in st.items()) + "</table>")
    h.append("<p class='meta'>원문·전문: 드라이브 seed자료/10_분석/(날짜) · 관찰 목록·장부: 11_장부</p>")
    h.append("<div class='foot'>투자 판단은 사용자가 합니다. 종목 추천이 아니라 근거와 선택지입니다. "
             "시세 자료는 메리츠증권 이용 조건상 본인 투자 목적 전용(외부 공개 금지).</div></body></html>")
    return "\n".join(h), st

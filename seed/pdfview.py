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
.two { display: flex; gap: 10pt; } .two > div { flex: 1; min-width: 0; }
.sec { font-size: 10pt; font-weight: bold; margin: 8pt 0 3pt; border-left: 4pt solid #555; padding-left: 5pt; }
.ptitle { font-size: 13pt; font-weight: bold; border-bottom: 2px solid #333; margin: 0 0 6pt; padding-bottom: 2pt; }
.prog { display: inline-block; width: 40pt; height: 5pt; background: #eee; vertical-align: middle; }
.prog i { display: block; height: 5pt; background: #888; }
.concl { border: 2px solid #333; padding: 5pt 8pt; font-size: 10.5pt; font-weight: bold; margin: 6pt 0; }
td.num { text-align: right; white-space: nowrap; }
table { font-size: 7.8pt; } td, th { padding: 1pt 3pt; }
"""


def esc(x):
    return html.escape(str(x if x is not None else ""))


def arrow(v, nd=2, pct=True):
    if v is None:
        return "<span class='eq'>–</span>"
    s = "%" if pct else ""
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
    return "<div class='cards'>" + "".join(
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


def diverge(items, unit="%", nd=2, width=None):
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
                    f"<div class='pos'>{pos}</div><div class='val'>{arrow(v, nd, unit == '%')}</div></div>")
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
        return "<p class='meta'>관찰 목록 없음 — 보고서 '관찰 목록 판단'의 편입 종목이 다음 수집 때 들어옵니다.</p>"
    h = ["<table><tr><th>상태</th><th>시장</th><th>종목</th><th>편입</th><th>편입 뒤</th><th>흐름</th>"
         "<th>지수 대비</th><th>경과</th><th>고른 AI</th></tr>"]
    for mk, w in rows:
        k = int(w.get("경과") or 0)
        prog = f"<span class='prog'><i style='width:{min(k / 20 * 100, 100):.0f}%'></i></span> {k}/20"
        st = esc(w["상태"]) + (f"<br><span class='meta'>{esc(w['사유'])}</span>" if w.get("사유") else "")
        h.append(f"<tr><td>{st}</td><td>{mk}</td><td>{esc(w['종목'])}</td><td class='num'>{esc(w['편입'][5:])}</td>"
                 f"<td class='num'>{arrow(w['수익률'])}</td><td>{spark_svg(w.get('흐름', []))}</td>"
                 f"<td class='num'>{arrow(w.get('지수대비'))}</td><td>{prog}</td><td>{esc(w['AI'])}</td></tr>")
    h.append("</table><p class='meta'>● 관찰 · ★ 목표(+20%) 근접 · ⚠ 손절(−10%) 근접 · ✕ 편출. 20거래일이 지나거나 AI 둘 이상이 빼자고 하면 편출. 모의 관리(주문 없음)</p>")
    return "".join(h)


def cand_table(d, title):
    c = (d or {}).get("cand") or []
    if not c:
        return ""
    return (f"<div class='sec'>{esc(title)}</div><table><tr><th>종목</th><th>등락</th><th>점수</th><th>이유</th></tr>"
            + "".join(f"<tr><td>{esc(str(n)[:16])}</td><td class='num'>{arrow(p)}</td><td class='num'>{'■' * int(s)}</td>"
                      f"<td>{esc(t)}</td></tr>" for n, _, p, s, t in c[:8]) + "</table>")


def scoreboard(dk, du):
    out = []
    for mk, d in (("국내", dk), ("미국", du)):
        sc = (d or {}).get("score") or {}
        if not sc:
            continue
        part = []
        for h in ("1", "5", "20"):
            items = [[f"{who} ({sc[who][h][1]})", sc[who][h][0]] for who in sc if sc[who].get(h)]
            if items:
                part.append(f"<div class='meta'><b>{h}거래일 뒤</b></div>" + diverge(items))
        if part:
            out.append(f"<div class='sec'>{mk} — 보고서가 고른 종목, 지수보다 얼마나 더 갔나 (평균 %p, 괄호 = 건수)</div>" + "".join(part))
    return "".join(out) or "<p class='meta'>성적 자료가 아직 없습니다(편입 다음 거래일부터 쌓임).</p>"


def sections(text):
    """가람 보고서를 '## n. 제목' 단위로 → {제목 낱말: 본문}"""
    t = R.tidy(R.body(text))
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


def mark_split(md_text):
    """◆ 표시를 강조"""
    return md_text.replace("◆", "<b style='color:#c62828'>◆</b>")


def build(day, trial, edition, d, summaries, dk, du):
    k = R.kind_of(day) or "매일"
    rep, chk = R.read(d, "가람_보고서"), R.read(d, "나루_검증")
    st = {n: R.status(R.read(d, n)) for n in R.MEMOS + ["합본", "가람_보고서", "나루_검증"]}
    dates = " · ".join(f"{m} {esc(v)}" for m, v in summaries.get("dates", {}).items()) or "요약 없음"
    secs = sections(rep) if R.has_content(rep) else {}
    new_fmt = bool(pick(secs, "관찰 목록 판단", "의견 비교"))
    fix = R.corrections(d)
    h = [f"<html><head><meta charset='utf-8'><style>{CSS2}</style></head><body>"]

    # ── 1쪽
    h.append(f"<div class='ptitle'>seed {k} 보고서 — {esc(R.label(day))} "
             f"{'<span class=tag>시범</span>' if trial else ''}</div>")
    h.append(f"<div class='meta'>판본 {edition} · 자료 기준일: {dates} · 숫자·그림: GitHub 자동 · 정리: 가람 · 검증: 자동 대조 + 나루</div>")
    h.append(cards(dk, du))
    h.append("<div class='sec'>시장 폭 (상승 ▲ / 하락 ▼ 종목 수)</div>" + breadth(dk, "국내 주식") + breadth(du, "미국"))
    h.append("<div class='two'><div><div class='sec'>국내 업종 — 강한 4 / 약한 4</div>" + sectors(dk)
             + "</div><div><div class='sec'>미국 업종(대분류) — 강한 4 / 약한 4</div>" + sectors(du, 4) + "</div></div>")
    concl = pick(secs, "한 줄 결론", "결론")
    if concl:
        h.append("<div class='concl'>" + R.md(concl) + "</div>")
    elif not R.has_content(rep):
        h.append("<div class='box'><b>가람 정리 없음</b> — 3쪽에 메모 합본으로 대신합니다.</div>")
    if fix:
        h.append("<div class='box fix'><b>⚠ 정정 사항 — 본문보다 이것이 맞습니다</b>" + R.md("\n".join(fix)) + "</div>")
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
        h.append("<div class='sec'>오늘 판단 (○ 편입 · 유지 · ✕ 빼기)</div>" + R.md(jd))
    h.append("<div class='two'><div>" + cand_table(dk, "자동 후보 — 국내") + "</div><div>"
             + cand_table(du, "자동 후보 — 미국") + "</div></div>")
    h.append(flows(dk))

    # ── 3쪽
    h.append("<div class='page'></div><div class='ptitle'>AI 의견 · 뉴스 · 공시</div>")
    if new_fmt:
        for title, keys in (("의견 비교 (◆ = 의견이 갈린 곳)", ("의견 비교",)), ("뉴스", ("뉴스",)), ("공시 해석", ("공시",))):
            v = pick(secs, *keys)
            if v:
                h.append(f"<div class='sec'>{title}</div>" + mark_split(R.md(v)))
        if k == "주간":
            v = pick(secs, "로또")
            if v:
                h.append("<div class='sec'>로또 (오락용)</div>" + R.md(v))
    elif R.has_content(rep):
        r = R.tidy(re.sub(r"^#\s.*\n", "", R.body(rep), count=1))
        h.append(R.md(r))
    else:
        mer = R.read(d, "합본")
        h.append(R.md(R.tidy(R.body(mer))) if mer.strip() else "<p>합본도 없음.</p>")

    # ── 4쪽
    h.append("<div class='page'></div><div class='ptitle'>성적 · 검증</div>")
    h.append(scoreboard(dk, du))
    auto = R.read(d, "자동검증")
    head = next((ln for ln in auto.splitlines() if ln.startswith("대조 ")), "")
    h.append("<div class='sec'>검증</div>")
    h.append(R.md(f"- 자동 대조(GitHub): {head.replace('**', '')}" if head else "- 자동 대조: 없음"))
    h.append(R.md("- 나루 검증: " + ("✔ 완료 — 정정 사항은 1쪽 상자" if R.has_content(chk) else "✕ 미완료 — 자동 대조만 거친 수치")))
    un = pick(secs, "미검증")
    if un:
        h.append("<div class='sec'>미검증</div>" + R.md(un))
    marks = " · ".join(f"{esc(n)} {'✔' if R.is_done(R.read(d, n)) else '✕'} {esc(v)}" for n, v in st.items())
    h.append(f"<p class='meta'>작성 상태: {marks}</p>")
    h.append("<p class='meta'>원문·전문: 드라이브 seed자료/10_분석/(날짜) · 관찰 목록·장부: 11_장부</p>")
    h.append("<div class='foot'>투자 판단은 사용자가 합니다. 종목 추천이 아니라 근거와 선택지입니다. "
             "시세 자료는 메리츠증권 이용 조건상 본인 투자 목적 전용(외부 공개 금지).</div></body></html>")
    return "\n".join(h), st

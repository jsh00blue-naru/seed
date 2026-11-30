"""매일·주간 분석 보고서 — 준비(빈 문서) · 합본 · PDF 만들기 · 지메일 발송.

드라이브 seed자료/10_분석/{연}/{날짜}/ 아래 구글 문서를 쓴다(워크플로가 rclone 으로 내려받고 올린다).
  벼리_분석 · 나루_분석 · 가람_분석   각자 메모 (서로 안 봄)
  합본                               GitHub 가 정해진 시각에 세 메모를 묶은 스냅샷
  가람_보고서                         가람이 세 메모(벼리·나루·가람_분석)를 직접 읽고 정리한 보고서
  자동검증                            GitHub 가 가람 보고서 숫자를 원자료와 기계 대조(seed/verify.py)
  나루_검증                           나루가 보고서 숫자·근거를 대조한 검증
  발송완료                            보낸 기록(중복 발송 방지)
각 문서 첫 줄 '상태: 작성 전' → 쓴 AI 가 '상태: 완료 HH:MM' 으로 바꾼다(완료 표식).

실행: python3 -m seed.report prep|merge|send --dir work [--date YYYY-MM-DD] [--sample]
"""
import argparse
import html
import json
import os
import re
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

KST = timezone(timedelta(hours=9))
DAYS = "월화수목금토일"
MEMOS = ["벼리_분석", "나루_분석", "가람_분석"]
WHO = {"벼리_분석": "벼리", "나루_분석": "나루", "가람_분석": "가람", "가람_보고서": "가람", "나루_검증": "나루"}
FOCUS = {"벼리_분석": "가격·거래·수급 숫자(정량)", "나루_분석": "공시·기업 해석, 반대 의견", "가람_분석": "뉴스·거시 흐름"}


def kind_of(day):
    wd = datetime.strptime(day, "%Y-%m-%d").weekday()
    return None if wd == 6 else ("주간" if wd == 5 else "매일")


def label(day):
    wd = datetime.strptime(day, "%Y-%m-%d").weekday()
    return f"{day} ({DAYS[wd]})"


def templates(day):
    k = kind_of(day)
    lotto = ("\n- 토요일 주간 보고서: 맨 끝에 '로또: 번호 6개 / 고른 방식 한 줄'(오락용)."
             "\n- 주간 숫자는 seed자료/09_요약/KR·US/(연도)/주간/ 의 이번 주 '_주간요약.md'(주간 등락·업종·5일 누적 순매수)를 먼저 본다."
             if k == "주간" else "")
    t = {}
    for m in MEMOS:
        t[m] = (f"상태: 작성 전\n\n# {WHO[m]} {k} 분석 메모 — {label(day)}\n\n"
                f"(이 안내는 지우고 써도 됩니다) 초점: {FOCUS[m]}. 셋 모두 같은 핵심 자료를 보고 각자 결론을 냅니다.\n"
                "- 먼저 읽을 것: seed자료/09_요약 의 가장 최근 국내·미국 요약(맨 위 수집 상태 확인). 종목 파일은 종목당 2개까지.\n"
                "- 다른 AI 메모는 읽지 않습니다. 근거는 파일·열 이름으로 적습니다. 모르는 것은 '미검증'.\n"
                "- 숫자 표기: 등락률·변화·수익률·순매수는 오르면 +, 내리면 − 를 꼭 붙인다(출력물에 색이 없음). 예: +4.79%, −1.20%\n"
                "- 다 쓰면 첫 줄을 '상태: 완료 HH:MM' 으로 바꿉니다. 이미 완료면 다시 하지 않습니다." + lotto + "\n")
    # 가람 메모: 숫자 되풀이 대신 뉴스·거시를 직접 찾아 넣기(2026-11-30 사용자)
    t["가람_분석"] = t["가람_분석"].replace(
        "- 먼저 읽을 것:",
        "- 가람 몫은 뉴스다: 웹 검색으로 직전 거래일 장 마감 뒤 ~ 지금까지(월요일은 주말 포함)의 시장 뉴스를 직접 찾는다 — "
        "미국 연준·금리·물가 발표, 환율, 유가, 반도체·AI 업계 소식, 09_요약에 나온 주요 종목·업종의 기업 뉴스, 국내 정책·수급 이슈. "
        "뉴스마다 '한 줄 요약 + 출처 이름·링크 + 날짜'로 5~10건. 기사 문장은 옮기지 말고 자기 말로 요약.\n"
        "- 숫자(지수·등락·수급·업종)는 09_요약 맨 위 '한눈에(자동)'에 이미 있으니 되풀이하지 말고, 뉴스가 그 숫자를 설명하는지·반대인지만 짚는다. "
        "웹 검색을 못 했으면 그 사실을 첫 줄 아래에 적는다.\n"
        "- 먼저 읽을 것:", 1)
    if k == "매일":
        # 평일 벼리 메모는 없앰(2026-11-30 사용자) — 숫자는 09_요약 '한눈에(자동)'·자동검증이 맡는다. 가람 흐름이 그대로 되게 완료 표시로 둔다.
        t["벼리_분석"] = (f"상태: 완료 (평일 벼리 메모 없음)\n\n# 벼리 매일 분석 메모 — {label(day)}\n\n"
                       "평일에는 벼리 메모를 쓰지 않습니다. 숫자(지수·시장 폭·거래 쏠림·수급·업종·연속 순매수·급증+공시·주목 종목 성적표)는 "
                       "seed자료/09_요약 의 가장 최근 국내·미국 요약 맨 위 '한눈에(자동)'와 그 아래 표를 그대로 쓰세요. "
                       "가람 보고서의 숫자는 07:52 GitHub '자동검증'이 원자료와 대조합니다.\n")
    t["가람_보고서"] = (f"상태: 작성 전\n\n# seed {k} 분석 보고서 — {label(day)}\n\n"
                     "(숫자 표기: 등락률·변화·수익률·순매수는 오르면 +, 내리면 − 를 꼭 붙인다 — PDF 에 색이 없음)\n"
                     "(근거 표시는 짧게: [국내요약 거래대금표]·[미국요약 지수표]·[자동검증] 처럼. 긴 파일 이름을 되풀이하지 않는다. 1절 아래 정정 상자·맨 위 '한눈에'는 GitHub 가 PDF 에 자동으로 넣으니 쓰지 않는다)\n"
                     "(가람이 '합본' 문서를 보고 정리. 합본이 없으면 같은 폴더의 벼리_분석·나루_분석·가람_분석을 직접 읽고 정리. 완료 표시 없는 메모는 '(이름) 메모 없음')\n"
                     "## 1. 한 줄 결론\n## 2. 직전 거래일 미국(날짜 적기)\n## 3. 직전 거래일 국내(날짜 적기)\n## 4. 수급(외국인·기관)\n## 5. 매크로\n"
                     "## 6. 주요 공시\n## 7. 주목 종목 — 누가, 왜, 근거(파일·열)\n## 8. 위험·반대 의견·의견이 갈린 점·미검증\n"
                     "## 9. 오늘 볼 것\n" + ("## 10. 로또(셋의 번호와 방식)\n" if k == "주간" else "") +
                     "\n다 쓰면 첫 줄을 '상태: 완료 HH:MM' 으로.\n")
    t["나루_검증"] = (f"상태: 작성 전\n\n# 나루 검증 — {label(day)}\n\n"
                   "(가람_보고서의 숫자·근거를 seed자료 원자료와 대조. 틀린 수치는 '틀림: 문장 → 바른 값(근거)', 확인 못 한 것은 '미검증')\n"
                   "(같은 폴더 '자동검증' 문서 = GitHub 가 숫자를 기계 대조한 결과. 그 목록은 다시 세지 말고, 기계가 못 보는 것 — 해석·인과·공시 내용·빠진 위험 — 에 집중)\n"
                   "\n다 쓰면 첫 줄을 '상태: 완료 HH:MM' 으로.\n")
    return t


def read(d, name):
    for ext in (".txt", ".md"):
        p = os.path.join(d, name + ext)
        if os.path.exists(p):
            with open(p, encoding="utf-8-sig") as f:
                return f.read()
    return ""


def status(text):
    head = "\n".join(text.strip().splitlines()[:3])
    m = re.search(r"상태\s*[:：]\s*(\S.*)", head)
    return m.group(1).strip() if m else ("내용 있음" if text.strip() else "없음")


def is_done(text):
    return status(text).startswith(("완료", "합본 완료"))


def body(text):
    """상태 줄과 작성 안내 괄호 줄을 뺀 본문."""
    out = []
    for i, ln in enumerate(text.strip().splitlines()):
        if i < 3 and re.match(r"\s*상태\s*[:：]", ln):
            continue
        if re.match(r"\s*\((이 안내|가람이 '합본'|가람_보고서의 숫자|같은 폴더 '자동검증'|근거 표시는 짧게|숫자 표기)", ln):
            continue
        out.append(ln)
    return "\n".join(out).strip()


def has_content(text):
    b = re.sub(r"^#.*$", "", body(text), flags=re.M)
    b = re.sub(r"^- (먼저 읽을 것|다른 AI 메모|다 쓰면|토요일 주간|주간 숫자는|가람 몫은 뉴스다|숫자\(지수|숫자 표기).*$", "", b, flags=re.M)
    b = b.replace("다 쓰면 첫 줄을 '상태: 완료 HH:MM' 으로.", "")
    return len(b.strip()) > 20


def build_merge(d, now):
    parts = [f"상태: 합본 완료 {now} (이 시각 스냅샷)", ""]
    for m in MEMOS:
        t = read(d, m)
        st = status(t)
        parts.append(f"# {WHO[m]} 메모 — {st}")
        parts.append(body(t) if has_content(t) else "의견 없음(메모 없음 또는 미완료)")
        parts.append("")
    return "\n".join(parts)


CSS = """
@page { size: A4; margin: 16mm 15mm 18mm 15mm;
  @bottom-center { content: "seed 분석 보고서 · " counter(page) "/" counter(pages); font-size: 8pt; color: #888; } }
body { font-family: "Noto Sans CJK KR", "Noto Sans KR", sans-serif; font-size: 10pt; line-height: 1.55; color: #1a1a1a; }
h1 { font-size: 16pt; margin: 0 0 4pt; } h2 { font-size: 12pt; margin: 12pt 0 4pt; border-bottom: 1px solid #ccc; }
h3 { font-size: 10.5pt; margin: 8pt 0 2pt; }
table { border-collapse: collapse; width: 100%; font-size: 8.5pt; margin: 4pt 0; }
td, th { border: 1px solid #ccc; padding: 2pt 4pt; } th { background: #f2f2f2; }
.meta { font-size: 8.5pt; color: #444; } .tag { display: inline-block; padding: 0 5pt; border: 1px solid #c33; color: #c33; border-radius: 3pt; font-size: 8pt; }
.box { border: 1px solid #ddd; background: #fafafa; padding: 6pt 8pt; margin: 6pt 0; }
.foot { margin-top: 14pt; font-size: 8pt; color: #666; border-top: 1px solid #ddd; padding-top: 4pt; }
.page { page-break-before: always; }
.fix { border-color: #c33; background: #fff6f6; }
"""


def md(text):
    import markdown
    return markdown.markdown(text, extensions=["tables", "nl2br", "sane_lists"])


def summary_tables(summary_md, keep=("지수",)):
    """09_요약 마크다운에서 원하는 절만 뽑는다."""
    out, take = [], False
    for ln in summary_md.splitlines():
        if ln.startswith("## "):
            take = any(k in ln for k in keep)
        if take:
            out.append(ln)
    return "\n".join(out)


def tidy(text):
    """구글 문서 내보내기 흔적 정리: '* - 문장'·'  - \\- 문장' 같은 겹친 글머리표, '\\#' '\\-' '\\&' 이스케이프, 굵게 감싼 제목."""
    out = []
    for ln in text.splitlines():
        ln = re.sub(r"\\([#\-&*_\[\]~>.()])", r"\1", ln)
        ln = re.sub(r"^\*\*(#+\s.*?)\*\*\s*$", r"\1", ln.strip()) if ln.strip().startswith("**#") else ln
        m = re.match(r"^(\s*)([*\-•]\s+)+(.*)$", ln)
        if m:
            ln = m.group(1) + "- " + m.group(3)
        out.append(ln)
    return "\n".join(out)


def section(text, pat):
    """'## ...pat...' 제목부터 다음 '## ' 전까지"""
    m = re.search(r"^#+\s*[^\n]*(" + pat + r")[^\n]*\n(.*?)(?=^#+\s|\Z)", text, re.M | re.S)
    return m.group(2).strip() if m else ""


def corrections(d):
    """정정 상자: 자동검증 '틀림' + 나루 검증 '틀림/정정' 절"""
    items = []
    auto = read(d, "자동검증")
    a = section(auto, "틀림")
    if a:
        items += [f"{ln} <span class='meta'>(자동 대조)</span>" for ln in a.splitlines() if ln.startswith("- ")]
    chk = tidy(body(read(d, "나루_검증")))
    n = section(chk, "틀림|정정")
    if n:
        for ln in n.splitlines():
            ln = ln.strip()
            if re.match(r"^(\d+\.|-)\s", ln):
                items.append(re.sub(r"^(\d+\.|-)\s*", "- ", ln) + " <span class='meta'>(나루)</span>")
    return items


def build_html(day, trial, edition, d, summaries):
    k = kind_of(day) or "매일"
    rep, chk, mer = read(d, "가람_보고서"), read(d, "나루_검증"), read(d, "합본")
    st = {n: status(read(d, n)) for n in MEMOS + ["합본", "가람_보고서", "나루_검증"]}
    rows = "".join(f"<tr><td>{html.escape(n)}</td><td>{html.escape(v)}</td></tr>" for n, v in st.items())
    dates = " · ".join(f"{m} 요약 {html.escape(v)}" for m, v in summaries.get("dates", {}).items()) or "요약 없음"
    h = [f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>",
         f"<h1>seed {k} 분석 보고서 — {label(day)}</h1>",
         f"<div class='meta'>{'<span class=tag>시범</span> ' if trial else ''}판본 {edition} · 데이터: {dates} · "
         f"작성: 나루·가람(+토 벼리) · 정리: 가람 · 숫자: GitHub 자동 · 검증: 자동 대조 + 나루</div>"]
    # 1페이지 맨 위: 국내·미국 '한눈에(자동)' — 지수·시장 폭·쏠림·수급·매크로
    glance = [summary_tables(x, keep=("한눈에",)) for x in summaries.get("md", []) if x]
    glance = [g.replace("## 한눈에 (자동)", "") .strip() for g in glance if g.strip()]
    if glance:
        names = list(summaries.get("dates", {}).keys())
        h.append("<div class='box'><b>한눈에 (GitHub 자동)</b>")
        for i, g in enumerate(glance):
            h.append(f"<h3>{html.escape(names[i]) if i < len(names) else ''}</h3>" + md(g))
        h.append("</div>")
    fix = corrections(d)
    if has_content(rep):
        r = tidy(re.sub(r"^#\s.*\n", "", body(rep), count=1))
        # 정정 상자는 '1. 한 줄 결론' 바로 뒤(두 번째 절 앞)에
        m = re.search(r"^#+\s*2\.", r, re.M)
        box = ("<div class='box fix'><b>정정 사항 — 아래 본문보다 이것이 맞습니다</b>" + md("\n".join(fix)) + "</div>") if fix else ""
        if m and box:
            h.append(md(r[:m.start()]) + box + md(r[m.start():]))
        else:
            h.append(box + md(r))
    else:
        h.append("<div class='box'><b>가람 정리 없음</b> — 아래 합본(메모)으로 대신합니다.</div>")
        h.append(md(tidy(body(mer))) if mer.strip() else "<p>합본도 없음.</p>")
    # 검증: 요약만(전문은 드라이브)
    auto = read(d, "자동검증")
    h.append("<h2>검증 요약</h2>")
    head = next((ln for ln in auto.splitlines() if ln.startswith("대조 ")), "")
    h.append(md(f"- 자동 대조(GitHub): {head.replace('**', '')}" if head else "- 자동 대조: 없음"))
    c = tidy(body(chk))
    if has_content(chk):
        un = section(c, "미검증|확인 못")
        h.append(md("- 나루 검증: 완료 — 정정 사항은 위 상자에. " + (f"미검증 {len([x for x in un.splitlines() if x.strip().startswith(('-', '1', '2', '3', '4', '5'))])}건" if un else "")))
        if un:
            h.append(md("\n".join(un.splitlines()[:6])))
    else:
        h.append("<p>나루 검증 미완료 — 자동 대조만 거친 수치입니다.</p>")
    h.append("<p class='meta'>검증 전문: 드라이브 10_분석/(날짜)/자동검증 · 나루_검증</p>")
    h.append("<p class='meta'>작성 상태: " + " · ".join(f"{html.escape(n)} {html.escape(v)}" for n, v in st.items()) + "</p>")
    h.append("<div class='foot'>투자 판단은 사용자가 합니다. 이 보고서는 종목 추천이 아니라 근거와 선택지입니다. "
             "시세 자료는 메리츠증권 이용 조건상 본인 투자 목적 전용(외부 공개 금지).</div></body></html>")
    return "\n".join(h), st


def to_pdf(html_text, path):
    from weasyprint import HTML
    HTML(string=html_text).write_pdf(path)


def first_line_conclusion(d):
    t = body(read(d, "가람_보고서"))
    m = re.search(r"한 줄 결론[^\n]*\n+([^\n#]+)", t)
    # 가람 문서는 "  - \\- 문장" 처럼 글머리표가 겹쳐 내려옴 → 앞의 *, -, \\, 공백을 걷어 냄
    return re.sub(r"^[\s*\\\-•·]+", "", m.group(1)).strip() if m else ""


def auto_line(d):
    m = re.search(r"틀림\s*(\d+)", read(d, "자동검증"))
    return f"자동 숫자 검증: 틀림 {m.group(1)}건 (자세한 것은 PDF)\n\n" if m else ""


def send_mail(pdf, subject, text):
    user, pw = os.environ["GMAIL_ADDRESS"].strip(), os.environ["GMAIL_APP_PASSWORD"].replace(" ", "").strip()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = f"seed 보고서 <{user}>", user, subject
    msg.set_content(text)
    with open(pdf, "rb") as f:
        msg.add_attachment(f.read(), maintype="application", subtype="pdf", filename=os.path.basename(pdf))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(user, pw)
        s.send_message(msg)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["prep", "merge", "send", "sample"])
    ap.add_argument("--dir", default="work")
    ap.add_argument("--date", default=datetime.now(KST).strftime("%Y-%m-%d"))
    ap.add_argument("--trial", action="store_true")
    ap.add_argument("--summaries", default="", help="09_요약 md 파일들(쉼표)")
    ap.add_argument("--pdf", default="")
    ap.add_argument("--no-mail", action="store_true")
    ap.add_argument("--prev", default="", help="직전 발송완료.txt(빈 칸 연속 감시)")
    a = ap.parse_args(argv)
    d = a.dir
    os.makedirs(d, exist_ok=True)
    now = datetime.now(KST).strftime("%H:%M")
    if not kind_of(a.date) and a.mode != "sample":
        print("일요일 — 보고서 없음")
        return 0

    if a.mode == "prep":
        for name, text in templates(a.date).items():
            p = os.path.join(d, "new", name + ".txt")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
        print(f"준비: {a.date} 빈 문서 {len(templates(a.date))}개")
        return 0

    if a.mode == "merge":
        p = os.path.join(d, "new", "합본.txt")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(build_merge(d, now))
        print("합본:", {m: status(read(d, m)) for m in MEMOS})
        return 0

    # send / sample
    if os.path.exists(os.path.join(d, "발송완료.txt")) and a.mode == "send":
        print("이미 보냄 — 중복 발송 안 함")
        return 0
    sm = [open(x, encoding="utf-8").read() for x in a.summaries.split(",") if x and os.path.exists(x)]
    dates = {}
    for x in a.summaries.split(","):
        mm = re.search(r"(\d{4}-\d{2}-\d{2})_(국내|미국)_요약", x)
        if mm and os.path.exists(x):
            dates[mm.group(2)] = mm.group(1)
    edition = "1"
    html_text, st = build_html(a.date, a.trial, edition, d, {"md": sm, "dates": dates})
    k = kind_of(a.date) or "매일"
    pdf = a.pdf or os.path.join(d, f"seed_{k}보고서_{a.date}.pdf")
    to_pdf(html_text, pdf)
    print("PDF:", pdf)
    if a.no_mail:
        return 0
    concl = first_line_conclusion(d)
    subj = f"[seed] {label(a.date)} {k} 분석 보고서" + (" (시범)" if a.trial else "") + (" (샘플)" if a.mode == "sample" else "")
    text = (f"{label(a.date)} {k} 분석 보고서입니다(PDF 첨부).\n\n" + (f"한 줄 결론: {concl}\n\n" if concl else "")
            + auto_line(d)
            + "작성 상태:\n" + "\n".join(f"- {n}: {v}" for n, v in st.items())
            + "\n\n원문: 구글 드라이브 seed자료/10_분석/" + a.date[:4] + "/" + a.date + "/\n"
            "투자 판단은 사용자가 합니다. 종목 추천이 아닙니다.\n")
    send_mail(pdf, subj, text)
    os.makedirs(os.path.join(d, "sent"), exist_ok=True)
    with open(os.path.join(d, "sent", "발송완료.txt"), "w", encoding="utf-8") as f:  # 뒤에서 멈춰도 중복 발송 안 되게 먼저
        json.dump({"보낸시각": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "판본": edition, "상태": st}, f, ensure_ascii=False)
    # 빈 칸 감시: 같은 AI 메모가 2번 연속 없으면 경고(수집일지 → 메일)
    warn = []
    prev = {}
    if a.prev and os.path.isfile(a.prev):
        try:
            prev = json.load(open(a.prev, encoding="utf-8")).get("상태", {})
        except (ValueError, OSError):
            prev = {}
    for n in MEMOS + ["가람_보고서", "나루_검증"]:
        if not st.get(n, "").startswith("완료") and prev and not str(prev.get(n, "")).startswith("완료"):
            warn.append(f"{n} 2번 연속 없음")
    done = sum(st.get(n, "").startswith("완료") for n in MEMOS + ["가람_보고서", "나루_검증"])
    with open("SUMMARY.json", "w", encoding="utf-8") as f:
        json.dump({"시각": datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S"), "작업": f"{k}보고서", "시장": "", "거래일": a.date,
                   "결과": "경고" if warn else "정상", "걸린초": "", "호출": "",
                   "내용": f"발송 · AI 작성 {done}/5" + (" · 시범" if a.trial else "") + (f" / 경고: {', '.join(warn)}" if warn else "")},
                  f, ensure_ascii=False)
    os.makedirs(os.path.join(d, "sent"), exist_ok=True)
    with open(os.path.join(d, "sent", "발송완료.txt"), "w", encoding="utf-8") as f:
        json.dump({"보낸시각": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "판본": edition, "상태": st}, f, ensure_ascii=False)
    print("메일 보냄:", subj)
    return 0


if __name__ == "__main__":
    sys.exit(main())

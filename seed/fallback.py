"""보고서 최종본 — 가람 보고서가 쓸 만하면 그것을, 아니면 GitHub 가 메모로 대신 정리한다(A안, 2026-11-30).

2026-12-02 2인 체제(벼리·가람): 핵심 신호는 두 AI 의견 일치.
  관찰 판단   두 메모의 '관찰 목록 판단' 표를 GitHub 가 기계적으로 맞춰 본다(agreement) — 가람 보고서 표보다 이것이 우선.
              둘 다 편입 = 편입(후보) · 한쪽만 편입 = 보류(+이유) · 둘 다 빼기 = 빼기 · 나머지 = 유지
              메모가 하나뿐이면 일치를 잴 수 없어 편입은 모두 보류.
  결론·의견·뉴스·공시  가람 보고서가 쓸 만하면(report_ok) 그것, 아니면 메모에서(출처 표시)
결과는 '## n. 제목' 마크다운이라 PDF·관찰 목록(watch)·장부(ledger)가 그대로 읽는다.
실행(요약 전 관찰 목록용): python3 -m seed.fallback --dir 보고서폴더 --out prev/가람_보고서.txt
"""
import argparse
import os
import sys

from seed import report as R
from seed.watch import judge_rows

MEMO_OF = {"벼리": "벼리_분석", "가람": "가람_분석"}
ORDER = ("벼리", "가람")


def memos(d):
    """완료되고 내용 있는 메모만 {AI: 본문}"""
    out = {}
    for who, name in MEMO_OF.items():
        t = R.read(d, name)
        if R.is_done(t) and R.has_content(t) and "평일 벼리 메모 없음" not in t:
            out[who] = t
    return out


def agreement(ms):
    """→ [{시장, 종목, 코드, 판단, 고른AI, 이유}] — 두 메모 판단 맞춰 보기"""
    rows = {}
    for who in ORDER:
        if who not in ms:
            continue
        for r in judge_rows(ms[who]):
            if not (r["코드"] or r["종목"]):
                continue
            key = ((r["시장"] or "").strip(), (r["코드"] or r["종목"]).strip().upper())
            cur = rows.setdefault(key, {"시장": r["시장"], "종목": r["종목"], "코드": r["코드"], "by": {}, "이유": []})
            j = "빼기" if "빼" in r["판단"] else ("유지" if "유지" in r["판단"] else ("보류" if "보류" in r["판단"] else "편입"))
            cur["by"][who] = j
            if r["이유"]:
                cur["이유"].append(f"{who}: {r['이유'][:24]}")
    both = all(w in ms for w in ORDER)
    out = []
    for r in rows.values():
        js = r["by"]
        ins = [w for w, j in js.items() if j == "편입"]
        if both and len(ins) == 2:
            j, why = "편입", "일치 · " + " / ".join(r["이유"])
        elif ins:
            other = next((w for w in ORDER if w not in ins), "")
            j = "보류"
            why = (f"{ins[0]}만 편입" + (f"({other} {js[other]})" if other in js else (f"({other} 언급 없음)" if both else "(다른 메모 없음)"))
                   + (" · " + " / ".join(r["이유"]) if r["이유"] else ""))
        elif list(js.values()).count("빼기") == 2:
            j, why = "빼기", "일치 · " + " / ".join(r["이유"])
        else:
            j, why = "유지", " / ".join(r["이유"])
        out.append({"시장": r["시장"], "종목": r["종목"], "코드": r["코드"], "판단": j,
                    "고른AI": "·".join(w for w in ORDER if w in js), "이유": why})
    out.sort(key=lambda x: ("편입보류유지빼기".index(x["판단"]), x["시장"]))
    return out


def agreement_md(ms):
    rows = agreement(ms)
    if not rows:
        return "(두 메모에 관찰 목록 판단이 없음)" if ms else "(완료된 메모 없음)"
    L = ["| 시장 | 종목 | 코드 | 판단 | 고른AI | 이유 |", "|---|---|---|---|---|---|"]
    L += [f"| {r['시장']} | {r['종목']} | {r['코드']} | {r['판단']} | {r['고른AI']} | {r['이유'].replace('|', '/')} |" for r in rows]
    if len(ms) < 2:
        L.append("\n※ 메모가 하나뿐이라 일치를 잴 수 없음 — 편입은 모두 보류.")
    return "\n".join(L)


def build(d):
    """→ (마크다운, 쓴 메모 이름들, 가람 보고서를 썼나)"""
    from seed.pdfview import pick, sections
    ms = memos(d)
    sx = {w: sections(t) for w, t in ms.items()}
    rep = R.read(d, "가람_보고서")
    ok = R.report_ok(rep)
    rs = sections(rep) if ok else {}
    who = [w for w in ORDER if w in sx]
    head = "상태: 완료 (가람 보고서 + GitHub 일치 표)" if ok else "상태: 완료 (GitHub 자동 정리판 — 가람 보고서 없음 또는 빈 보고서)"
    L = [head, "", "# 보고서" if ok else "# 자동 정리판", ""]
    if ok:
        concl = pick(rs, "결론")
    else:
        c = next(((w, pick(sx[w], "결론")) for w in ORDER if w in sx and pick(sx[w], "결론")), None)
        concl = (c[1].strip() + f" ({c[0]} 메모)") if c else "AI 메모 없음 — 아래 자동 요약·검증만 참고."
    L += ["## 1. 한 줄 결론", concl, ""]
    if ok and pick(rs, "오늘 볼 것"):
        L += ["## 2. 오늘 볼 것", pick(rs, "오늘 볼 것"), ""]
    if ms:
        L += ["## 3. 관찰 목록 판단", agreement_md(ms), ""]
    if ok and R.filled_lines(pick(rs, "의견 비교")):
        L += ["## 4. AI 의견 비교", pick(rs, "의견 비교"), ""]
    elif who:
        L += ["## 4. AI 의견 비교", "| 항목 | " + " | ".join(who) + " |", "|---|" + "---|" * len(who)]
        for lab, key in (("결론", "결론"), ("근거·반대", "근거")):
            cells = []
            for w in who:
                v = " ".join(x.strip("-• ").strip() for x in pick(sx[w], key).splitlines() if x.strip())
                cells.append((v[:80] + "…") if len(v) > 80 else v)
            L.append(f"| {lab} | " + " | ".join(c.replace("|", "/") for c in cells) + " |")
        L.append("")
    for n, title, key, src in (("5", "뉴스", "뉴스", "가람"), ("6", "공시 해석", "공시", "벼리")):
        v = pick(rs, key) if ok else ""
        if R.filled_lines(v):
            L += [f"## {n}. {title}", v, ""]
        elif R.filled_lines(pick(sx.get(src, {}), key)):
            L += [f"## {n}. {title}", f"출처: {src} 메모", "", pick(sx[src], key), ""]
    if ok and pick(rs, "미검증"):
        L += ["## 7. 미검증", pick(rs, "미검증"), ""]
    else:
        un = [f"- {w}: " + " ".join(x.strip("-• ").strip() for x in pick(sx[w], "미검증").splitlines() if x.strip())
              for w in who if pick(sx[w], "미검증")]
        L += ["## 7. 미검증"] + (un or ["- (메모에 없음)"]) + [""]
    if ok and pick(rs, "로또"):
        L += ["## 8. 로또", pick(rs, "로또"), ""]
    return "\n".join(L), who, ok


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    text, who, ok = build(a.dir)
    if not who and not ok:
        print("최종 보고서: 메모·보고서 없음")
        return 1
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    print("최종 보고서:", "가람 보고서" if ok else "자동 정리판", "· 메모", ", ".join(who) or "없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())

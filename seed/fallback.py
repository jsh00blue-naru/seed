"""가람 보고서가 발송 직전까지 '완료'가 아니면 GitHub 가 있는 메모로 대신 정리한다(2026-11-30 A안 — 사용자·나루 동의).

  결론        나루 메모 → 가람 메모 → 벼리 메모 순으로 첫 번째 것 (출처 표시)
  관찰 판단   메모들의 '관찰 목록 판단' 표를 합침 — 같은 종목은 AI 이름을 모으고, 편입이 하나라도 있으면 편입,
              빼기는 둘 이상일 때만(아니면 유지)
  의견 비교   있는 메모의 결론·근거·반대를 나란히
  뉴스·공시   가람 메모의 뉴스, 나루 메모의 공시 해석
  미검증      메모들의 미검증
메모가 하나도 없으면 빈 보고서 → PDF 는 자동 요약·검증(1·2·4쪽)만으로 나간다.
결과는 가람 보고서와 같은 '## n. 제목' 마크다운이라 PDF·관찰 목록이 그대로 읽는다.
실행(요약 전 관찰 목록용): python3 -m seed.fallback --dir 보고서폴더 --out prev/가람_보고서.txt
"""
import argparse
import os
import sys

from seed import report as R
from seed.watch import judge_rows

MEMO_OF = {"나루": "나루_분석", "가람": "가람_분석", "벼리": "벼리_분석"}


def memos(d):
    """완료된 메모만 {AI: 본문}"""
    out = {}
    for who, name in MEMO_OF.items():
        t = R.read(d, name)
        if R.is_done(t) and R.has_content(t) and "평일 벼리 메모 없음" not in t:
            out[who] = t
    return out


def merged_judge(ms):
    rows = {}
    for who, t in ms.items():
        for r in judge_rows(t):
            key = (r["시장"] or "", (r["코드"] or r["종목"]).upper())
            cur = rows.setdefault(key, {"시장": r["시장"], "종목": r["종목"], "코드": r["코드"], "판단": [], "고른AI": [], "이유": []})
            j = "빼기" if "빼" in r["판단"] else ("유지" if "유지" in r["판단"] else "편입")
            cur["판단"].append(j)
            cur["고른AI"].append(who)
            if r["이유"]:
                cur["이유"].append(f"{who}: {r['이유'][:20]}")
    out = []
    for r in rows.values():
        j = "편입" if "편입" in r["판단"] else ("빼기" if r["판단"].count("빼기") >= 2 else "유지")
        out.append(f"| {r['시장']} | {r['종목']} | {r['코드']} | {j} | {'·'.join(r['고른AI'])} | {' / '.join(r['이유'])} |")
    return out


def build(d):
    """→ (마크다운, 쓴 메모 이름들)"""
    from seed.pdfview import pick, sections
    ms = memos(d)
    sx = {w: sections(t) for w, t in ms.items()}
    L = ["상태: 완료 (GitHub 자동 정리판 — 가람 보고서 없음)", "", "# 자동 정리판", ""]
    concl = next(((w, pick(sx[w], "결론")) for w in ("나루", "가람", "벼리") if w in sx and pick(sx[w], "결론")), None)
    L += ["## 1. 한 줄 결론", (concl[1].strip() + f" ({concl[0]} 메모)") if concl else "AI 메모 없음 — 아래 자동 요약·검증만 참고.", ""]
    jr = merged_judge(ms)
    if jr:
        L += ["## 3. 관찰 목록 판단", "| 시장 | 종목 | 코드 | 판단 | 고른AI | 이유 |", "|---|---|---|---|---|---|"] + jr + [""]
    who = [w for w in ("나루", "가람", "벼리") if w in sx]
    if who:
        L += ["## 4. AI 의견 비교", "| 항목 | " + " | ".join(who) + " |", "|---|" + "---|" * len(who)]
        for lab, key in (("결론", "결론"), ("근거·반대", "근거")):
            cells = []
            for w in who:
                v = " ".join(x.strip("-• ").strip() for x in pick(sx[w], key).splitlines() if x.strip())
                cells.append((v[:80] + "…") if len(v) > 80 else v)
            L.append(f"| {lab} | " + " | ".join(c.replace("|", "/") for c in cells) + " |")
        L.append("")
    news = pick(sx.get("가람", {}), "뉴스")
    if news:
        L += ["## 5. 뉴스", "출처: 가람 메모", "", news, ""]
    disc = pick(sx.get("나루", {}), "공시")
    if disc:
        L += ["## 6. 공시 해석", "출처: 나루 메모", "", disc, ""]
    un = [f"- {w}: " + " ".join(x.strip("-• ").strip() for x in pick(sx[w], "미검증").splitlines() if x.strip())
          for w in who if pick(sx[w], "미검증")]
    L += ["## 7. 미검증"] + (un or ["- (메모에 없음)"]) + [""]
    return "\n".join(L), who


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    text, who = build(a.dir)
    if not who:
        print("자동 정리판: 메모 없음")
        return 1
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"자동 정리판: {', '.join(who)} 메모로 만듦")
    return 0


if __name__ == "__main__":
    sys.exit(main())

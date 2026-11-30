from seed import pdfview as p


def test_arrow_and_sections():
    assert "▲ +4.34%" in p.arrow(4.34) and "▼ −1.20%" in p.arrow(-1.2) and "0%" in p.arrow(0)
    secs = p.sections("상태: 완료\n\n# 제목\n\n## 1. 한 줄 결론\n가\n\n## 3. 관찰 목록 판단\n| a |\n## 7. 미검증\n- x\n")
    assert p.pick(secs, "결론") == "가" and "| a |" in p.pick(secs, "관찰 목록 판단") and p.pick(secs, "미검증") == "- x"


def test_build_without_data(tmp_path):
    html, st = p.build("2026-12-01", True, "1", str(tmp_path), {"md": [], "dates": {}}, None, None)
    assert "관찰 목록" in html and "성적" in html


def test_impact_and_dedupe(tmp_path):
    t = p.impact("| 회사 | 공시 | 영향 | 한 줄 |\n|---|---|---|---|\n| A | 자사주 | 중립 | x |\n| B | 증자 | 유보 | y |")
    assert "● 중립" in t and "? 유보" in t
    d = str(tmp_path)
    open(f"{d}/자동검증.md", "w", encoding="utf-8").write("### 틀림\n\n- 인버스로 쓴 UVIX → 레버리지 +2.0\n- MU +7.06% → +7.60%\n")
    open(f"{d}/나루_검증.txt", "w", encoding="utf-8").write("상태: 완료\n\n## 틀림 / 정정 필요\n| 위치 | 틀린 것 | 바른 것 | 근거 |\n|---|---|---|---|\n| 2절 | UVIX 인버스 | 2배 롱 | 상태 |\n")
    from seed import report as R
    fx = R.corrections(d)
    assert sum("UVIX" in x for x in fx) == 1 and any("MU" in x for x in fx)

from seed import pdfview as p


def test_arrow_and_sections():
    assert "▲ +4.34%" in p.arrow(4.34) and "▼ −1.20%" in p.arrow(-1.2) and "0%" in p.arrow(0)
    secs = p.sections("상태: 완료\n\n# 제목\n\n## 1. 한 줄 결론\n가\n\n## 3. 관찰 목록 판단\n| a |\n## 7. 미검증\n- x\n")
    assert p.pick(secs, "결론") == "가" and "| a |" in p.pick(secs, "관찰 목록 판단") and p.pick(secs, "미검증") == "- x"


def test_build_without_data(tmp_path):
    html, st = p.build("2026-12-01", True, "1", str(tmp_path), {"md": [], "dates": {}}, None, None)
    assert "관찰 목록" in html and "성적" in html

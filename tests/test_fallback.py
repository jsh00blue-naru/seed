import os
from seed import fallback as f
from seed import pdfview as p


def w(d, n, t):
    open(os.path.join(d, n), "w", encoding="utf-8").write(t)


def test_fallback_merge(tmp_path):
    d = str(tmp_path)
    w(d, "가람_보고서.txt", "상태: 작성 전\n\n# x\n")
    w(d, "벼리_분석.txt", "상태: 완료 (평일 벼리 메모 없음)\n\n안내\n")
    tab = "## 관찰 목록 판단\n| 시장 | 종목 | 코드 | 판단 | 이유 |\n|---|---|---|---|---|\n"
    w(d, "나루_분석.txt", "상태: 완료 07:10\n\n## 결론\n이르다.\n\n" + tab + "| 국내 | 삼성SDI | 006400 | 빼기 | 약함 |\n| 미국 | 마이크론 | MU | 편입 | 메모리 |\n")
    w(d, "가람_분석.txt", "상태: 완료 07:10\n\n## 결론\n확산.\n\n" + tab + "| 국내 | 삼성SDI | 006400 | 유지 | 수급 |\n| 미국 | 마이크론 | MU | 편입 | 강세 |\n")
    text, who = f.build(d)
    assert who == ["나루", "가람"] and "(나루 메모)" in text
    assert "| 국내 | 삼성SDI | 006400 | 유지 | 나루·가람 |" in text      # 빼기 하나뿐 → 유지
    assert "| 미국 | 마이크론 | MU | 편입 | 나루·가람 |" in text
    html, st = p.build("2026-12-01", True, "1", d, {"md": [], "dates": {}}, None, None)
    assert "GitHub 자동 정리판" in html


def test_fallback_nothing(tmp_path):
    text, who = f.build(str(tmp_path))
    assert who == []
    html, st = p.build("2026-12-01", True, "1", str(tmp_path), {"md": [], "dates": {}}, None, None)
    assert "AI 메모가 하나도 없어" in html and "성적" in html

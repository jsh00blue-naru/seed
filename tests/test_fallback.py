import os
from seed import fallback as f
from seed import pdfview as p
from seed import report as R
from seed import watch as W

TAB = "## 관찰 목록 판단\n| 시장 | 종목 | 코드 | 판단 | 이유 |\n|---|---|---|---|---|\n"
SAMPLE = os.path.join(os.path.dirname(__file__), "sample")


def w(d, n, t):
    open(os.path.join(d, n), "w", encoding="utf-8").write(t)


def two_memos(d):
    w(d, "벼리_분석.txt", "상태: 완료 07:12\n\n## 결론\n이르다.\n\n" + TAB
      + "| 국내 | 삼성SDI | 006400 | 빼기 | 약함 |\n| 미국 | 마이크론 | MU | 편입 | 메모리 |\n| 국내 | 한미반도체 | 042700 | 편입 | 수급 |\n")
    w(d, "가람_분석.txt", "상태: 완료 07:10\n\n## 결론\n확산.\n\n" + TAB
      + "| 국내 | 삼성SDI | 006400 | 빼기 | 뉴스 |\n| 미국 | 마이크론 | MU | 편입 | 강세 |\n| 국내 | 한미반도체 | 042700 | 유지 | 과열 |\n")


def test_agreement_rules(tmp_path):
    d = str(tmp_path)
    two_memos(d)
    rows = {r["코드"]: r for r in f.agreement(f.memos(d))}
    assert rows["MU"]["판단"] == "편입" and rows["MU"]["고른AI"] == "벼리·가람"          # 둘 다 편입 = 후보
    assert rows["042700"]["판단"] == "보류" and "벼리만 편입" in rows["042700"]["이유"]   # 한쪽만 = 보류 + 이유
    assert rows["006400"]["판단"] == "빼기"                                              # 둘 다 빼기
    text, who, ok = f.build(d)
    assert who == ["벼리", "가람"] and not ok and "(벼리 메모)" in text
    # 관찰 목록은 보류를 넣지 않는다
    picks = W.judge_rows(text)
    assert {r["코드"]: r["판단"] for r in picks} == {"MU": "편입", "042700": "보류", "006400": "빼기"}


def test_one_memo_all_hold(tmp_path):
    d = str(tmp_path)
    two_memos(d)
    os.remove(os.path.join(d, "가람_분석.txt"))
    rows = f.agreement(f.memos(d))
    assert all(r["판단"] != "편입" for r in rows) and "보류" in {r["판단"] for r in rows}


def test_empty_garam_report_not_ok(tmp_path):
    """12-02: '완료'지만 '읽지 못함'·'정보 없음'뿐인 보고서는 완료로 치지 않고 자동 정리판"""
    d = str(tmp_path)
    empty = open(os.path.join(SAMPLE, "가람_보고서_빈.txt"), encoding="utf-8").read()
    assert R.is_done(empty) and R.has_content(empty) and not R.report_ok(empty)
    w(d, "가람_보고서.txt", empty)
    two_memos(d)
    html, st = p.build("2026-12-02", True, "1", d, {"md": [], "dates": {}}, None, None)
    assert "GitHub 자동 정리판" in html and "내용 없음" in html


def test_good_garam_report_uses_agreement(tmp_path):
    d = str(tmp_path)
    two_memos(d)
    rep = ("상태: 완료 08:02\n\n상태: 작성 전\n\n**seed 매일 분석 보고서**\n\n**1. 한 줄 결론**\n\n반도체 강세가 이어지나 과열 신호도 있다.\n\n"
           "**2. 오늘 볼 것**\n\n- 외국인 순매수 지속 여부\n\n**3. 관찰 목록 판단**\n\n| 시장 | 종목 | 코드 | 판단 | 고른AI | 이유 |\n|---|---|---|---|---|---|\n"
           "| 국내 | 한미반도체 | 042700 | 편입 | 가람 | 틀리게 옮김 |\n\n**5. 뉴스**\n\n| 날짜 | 한 줄 | 시장 영향 | 출처 |\n|---|---|---|---|\n| 12-02 | 메모리 가격 상승 | 반도체 + | 기사 |\n")
    w(d, "가람_보고서.txt", rep)
    assert R.report_ok(rep)
    text, who, ok = f.build(d)
    assert ok and "반도체 강세" in text and "| 보류 |" in text and "틀리게 옮김" not in text   # 판단은 GitHub 일치 표
    html, st = p.build("2026-12-02", True, "1", d, {"md": [], "dates": {}}, None, None)
    assert "자동 정리판" not in html and "메모리 가격 상승" in html


def test_merge_has_agreement(tmp_path):
    d = str(tmp_path)
    two_memos(d)
    m = R.build_merge(d, "07:40")
    assert "일치 표" in m and "| 미국 | 마이크론 | MU | 편입 | 벼리·가람 |" in m and "# 가람 메모" in m


def test_fallback_nothing(tmp_path):
    text, who, ok = f.build(str(tmp_path))
    assert who == [] and not ok
    html, st = p.build("2026-12-01", True, "1", str(tmp_path), {"md": [], "dates": {}}, None, None)
    assert "AI 메모가 하나도 없어" in html and "성적" in html


def test_bullet_judge_rows_from_studio(tmp_path):
    """12-02 시험: Gemini 는 판단을 표가 아니라 글머리표로, 제목은 **굵게**(# 없이)로 씀 → 그래도 읽어 일치 판정에 들어가야 함"""
    d = str(tmp_path)
    garam = ("상태: 완료 07:20\n\n상태: 작성 전\n\n**결론**\n\n수급 유입.\n\n**관찰 목록 판단**\n\n"
             "  - 국내 레인보우로보틱스 (277810): 편입 (외 기 5일 대금)\n  - 국내 에이피알 (278470): 편입 (외 기 5일 대금)\n"
             "  - 미국 마이크론 테크놀로지 (MU): 편입 (대금 상승)\n\n**근거·반대 의견**\n\n  - 국내 시장은 상승세(+1.21%)\n\n**뉴스**\n\n  - 웹 검색 못 함\n")
    w(d, "가람_분석.txt", garam)
    rows = W.judge_rows(garam)
    assert [(r["시장"], r["코드"], r["판단"]) for r in rows] == [("국내", "277810", "편입"), ("국내", "278470", "편입"), ("미국", "MU", "편입")]
    w(d, "벼리_분석.txt", "상태: 완료 07:12\n\n## 결론\nx 수급이 강하다.\n\n" + TAB
      + "| 국내 | 레인보우로보틱스 | 277810 | 편입 | 수급 |\n| 미국 | 마이크론 | MU | 편입 | 메모리 |\n| 국내 | 에이피알 | 278470 | 유지 | 과열 |\n")
    got = {r["코드"]: r["판단"] for r in f.agreement(f.memos(d))}
    assert got == {"277810": "편입", "MU": "편입", "278470": "보류"}

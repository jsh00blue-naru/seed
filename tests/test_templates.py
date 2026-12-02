import seed.report as R
import seed.pdfview as P
import seed.watch as W


def test_garam_templates_are_one_line():
    for day in ("2026-12-02", "2026-12-05"):  # 평일, 토요일(주간)
        t = R.templates(day)
        assert t["가람_분석"] == "상태: 작성 전\n"
        assert t["가람_보고서"] == "상태: 작성 전\n"
        # 2026-12-02 2인 체제: 나루 문서 없음, 벼리는 평일에도 메모 틀(공시 해석 포함)
        assert set(t) == {"벼리_분석", "가람_분석", "가람_보고서"}
        assert "## 공시 해석" in t["벼리_분석"] and t["벼리_분석"].startswith("상태: 작성 전")
        assert not R.is_done(t["가람_보고서"]) and not R.has_content(t["가람_분석"])
    assert "## 뉴스" in R.templates("2026-12-02", garam_oneline=False)["가람_분석"]


def test_studio_append_reads_cleanly():
    """Studio: 한 줄 틀 뒤에 완성본을 붙이고 첫 줄에 '상태: 완료'를 더한 문서 — 제목이 한 번씩만 있어 PDF·관찰 목록 모두 읽힘"""
    real = ("# seed 매일 분석 보고서 — 2026-12-02 (수)\n\n## 1. 한 줄 결론\n- 반도체 쏠림 속 코스피 +6.21% 급등.\n\n"
            "## 3. 관찰 목록 판단\n| 시장 | 종목 | 코드 | 판단 | 고른AI | 이유 |\n|---|---|---|---|---|---|\n"
            "| 국내 | 삼성전기 | 009150 | 편입 | 벼리·가람 | 5점 양매수 +11.33% |\n"
            "| 국내 | SK스퀘어 | 402340 | 편입 | 가람 | 5점 양매수 +13.25% |\n")
    doc = "상태: 완료 07:17\n" + R.templates("2026-12-02")["가람_보고서"] + "\n" + real
    assert R.status(doc) == "완료 07:17" and R.is_done(doc)
    assert "반도체 쏠림" in P.pick(P.sections(doc), "결론")
    assert [r["종목"] for r in W.judge_rows(doc)] == ["삼성전기", "SK스퀘어"]
    # 본문만 붙고 완료 줄이 아직 없으면(중간 실패) 미완료 — A안이 받침
    assert not R.is_done(R.templates("2026-12-02")["가람_보고서"] + "\n" + real)

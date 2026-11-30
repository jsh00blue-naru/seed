from seed import report as r


def test_tidy():
    t = r.tidy("\\#\\# 1. 한 줄 결론\n* \\- 직전 거래일\n  - \\- 하위\n1\\. 틀림: x")
    assert t.splitlines() == ["## 1. 한 줄 결론", "- 직전 거래일", "  - 하위", "1. 틀림: x"]


def test_corrections(tmp_path):
    d = str(tmp_path)
    open(f"{d}/자동검증.md", "w", encoding="utf-8").write("## 자동\n\n대조 3건\n\n### 틀림\n\n- MU +7.06% → +7.60%\n\n### 확인 못 함\n\n- x\n")
    open(f"{d}/나루_검증.txt", "w", encoding="utf-8").write("상태: 완료 08:10\n\n\\#\\# 틀림 / 정정 필요\n\n1\\. 틀림: UVIX 인버스 아님\n\n\\#\\# 이상 없음\n\n\\- 지수 맞음\n")
    fx = r.corrections(d)
    assert any("MU" in x and "자동" in x for x in fx) and any("UVIX" in x and "나루" in x for x in fx)
    assert not any("지수 맞음" in x for x in fx)

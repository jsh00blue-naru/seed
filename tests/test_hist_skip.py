import importlib.util, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from seed.history import unfetchable
from seed.meritz import MeritzError, TransportError


def test_fin_format_error_is_skipped():
    assert unfetchable("kr_fin", MeritzError("IGW50004", "요청 형식 오류"))


def test_other_streams_and_codes_are_retried():
    assert not unfetchable("kr_bars", MeritzError("IGW50004", "x"))      # 일봉은 일시 오류일 수 있어 다시
    assert not unfetchable("kr_flow", MeritzError("IGW50004", "x"))
    assert not unfetchable("kr_fin", MeritzError("IGW50002", "종목 없음"))  # 다른 오류 코드는 그대로
    assert not unfetchable("kr_fin", TransportError("끊김"))               # 통신 오류는 다시

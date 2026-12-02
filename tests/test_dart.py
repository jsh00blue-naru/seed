"""DART 과거분: 여러 달을 동시에 받아도 호출 간격·진행 기록·한도가 맞는지(가짜 응답, 네트워크 없음)."""
import io
import json
import os
import subprocess

from seed import dart


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(url, timeout=0):
    body = {"status": "000", "total_page": 1, "list": [
        {"rcept_dt": "20200102", "rcept_no": "1", "corp_name": "가", "stock_code": "000000",
         "corp_cls": "Y", "report_nm": "보고서", "flr_nm": "가", "rm": "", "corp_code": "1"}]}
    return FakeResp(json.dumps(body).encode())


def run(tmp_path, monkeypatch, extra):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DART_API_KEY", "x")
    monkeypatch.setattr(dart.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(dart.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", ""))
    monkeypatch.setattr(dart.time, "sleep", lambda s: None)
    out = str(tmp_path / "o")
    assert dart.main(["backfill", "--out", out] + extra) == 0
    prog = open(os.path.join(out, "00_안내", "진행", "dart_v1.txt")).read().split()
    return prog, int(open("DART_LEFT").read())


def test_workers_finish_all_months_once(tmp_path, monkeypatch):
    # 호출 한도 40 = 달 40개(달마다 호출 1번)
    prog, left = run(tmp_path, monkeypatch, ["--workers", "4", "--max-calls", "40"])
    assert len(prog) == 40 and len(set(prog)) == 40
    assert left > 0


def test_gap_shared_between_threads(monkeypatch):
    import threading
    import time
    monkeypatch.setattr(dart.urllib.request, "urlopen", fake_urlopen)
    d = dart.Dart("x", gap=0.05)
    t0 = time.time()
    ts = [threading.Thread(target=lambda: d.get({})) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert d.calls == 8
    assert time.time() - t0 >= 7 * 0.05 - 0.01  # 스레드가 8개여도 전체 간격 유지

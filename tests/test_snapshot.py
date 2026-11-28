import gzip
import unittest

from seed import snapshot
from seed.meritz import MeritzError


class FakeClient:
    def __init__(self, fail=()):
        self.fail, self.calls = set(fail), 0

    def request(self, method, path, params=None, **k):
        self.calls += 1
        code = params["iscd"]
        if code in self.fail:
            raise MeritzError("7936", "x", path)
        return {"rsp_cd": "0000", "data": {"stck_prpr": "100", "per": "9.5", "code_echo": code}}


def kr_line(code, name, kind):
    b = code.encode().ljust(9) + b"KR0000000000" + name.encode("cp949").ljust(40) + b" " * 19 + kind.encode()
    return b + b"\n"


class SnapshotTest(unittest.TestCase):
    def test_targets_kr_us(self):
        def fetch(name):
            if name == "kospi":
                return kr_line("005930", "삼성전자", "ST")
            if name == "kosdaq":
                return kr_line("091990", "셀트리온헬스", "ST")
            return "OQ`AAPL`애플`Apple`0`x`y`z`1\nHK`00700`텐센트`Tencent`0\nNY`SPY`S&P`SPDR`1`x`y`z`1\n".encode("cp949")
        kr = snapshot.targets("KR", fetch)
        self.assertEqual([k[0] for k in kr], ["005930", "091990"])
        self.assertEqual(kr[0][1], "삼성전자")
        us = snapshot.targets("US", fetch)
        self.assertEqual([(u[0], u[2], u[3]) for u in us], [("AAPL", "STOCK", "OQ"), ("SPY", "ETF", "NY")])

    def test_collect_and_csv(self):
        items = [("A", "a", "ST", "KOSPI"), ("B", "b", "ST", "KOSPI"), ("C", "c", "EF", "KOSPI")]
        c = FakeClient(fail={"B"})
        rows, fails = snapshot.collect(c, "KR", items, threads=2, log=lambda *a: None)
        self.assertEqual(fails, {"7936": 1})
        txt = gzip.decompress(snapshot.to_csv_gz("KR", items, rows, "2026-11-28 21:00:00")).decode()
        lines = txt.strip().splitlines()
        self.assertEqual(lines[0], "collected_at,market,code,name,kind,exch,code_echo,per,stck_prpr")
        self.assertEqual(len(lines), 3)
        self.assertIn("C,c,EF,KOSPI,C,9.5,100", lines[2])

    def test_abort_when_blocked(self):
        items = [(str(i), "n", "ST", "KOSPI") for i in range(40)]
        c = FakeClient(fail={str(i) for i in range(40)})
        with self.assertRaises(SystemExit):
            snapshot.collect(c, "KR", items, threads=1, log=lambda *a: None, abort_after=5)


if __name__ == "__main__":
    unittest.main()

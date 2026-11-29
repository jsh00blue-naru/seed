import os
import tempfile
import unittest

from seed.table import Table, merge_save, read_csv, titles


class TableTest(unittest.TestCase):
    def test_korean_header_and_date(self):
        t = Table("/market/v1/candles/days")
        t.add([("구분", "KRX·수정")], {"date": "20261127", "acml_vol": 1.0})
        text = t.to_bytes().decode("utf-8-sig").splitlines()
        self.assertTrue(text[0].startswith("구분,일자"))
        self.assertIn("2026-11-27", text[1])
        self.assertTrue(text[1].endswith(",1"))

    def test_zero_date_blank_and_unknown_key(self):
        t = Table("/market/v1/candles/days")
        t.add([], {"date": "00000000", "zz_new": "x"})
        h, rows = None, t.to_bytes().decode("utf-8-sig").splitlines()
        self.assertIn("zz_new", rows[0])
        self.assertTrue(rows[1].startswith(","))

    def test_duplicate_titles_get_key(self):
        self.assertEqual(titles("/nope", ["a", "b"]), ["a", "b"])

    def test_merge(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x", "a.csv")
            merge_save(p, ["일자", "값"], [["2026-01-02", "1"], ["2026-01-01", "1"]], ["일자"])
            n = merge_save(p, ["일자", "값", "새열"], [["2026-01-02", "2", "y"]], ["일자"])
            h, rows = read_csv(p)
            self.assertEqual(n, 2)
            self.assertEqual(h, ["일자", "값", "새열"])
            self.assertEqual(rows, [["2026-01-01", "1", ""], ["2026-01-02", "2", "y"]])


if __name__ == "__main__":
    unittest.main()

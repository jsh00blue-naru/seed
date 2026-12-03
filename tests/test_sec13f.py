import io
import json
import os
import zipfile

from seed import sec13f as m

NS = 'xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable"'
TABLE = f"""<?xml version="1.0"?><informationTable {NS}>
<infoTable><nameOfIssuer>APPLE INC</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>037833100</cusip><value>1000</value>
<shrsOrPrnAmt><sshPrnamt>10</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion></infoTable>
<infoTable><nameOfIssuer>X CORP</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>123</cusip><value>5</value>
<shrsOrPrnAmt><sshPrnamt>1</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><putCall>Put</putCall><investmentDiscretion>SOLE</investmentDiscretion></infoTable>
</informationTable>""".encode()


def make_zip():
    def tsv(head, rows):
        return "\t".join(head) + "\n" + "".join("\t".join(r) + "\n" for r in rows)
    sub = tsv(["ACCESSION_NUMBER", "FILING_DATE", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"],
              [["A1", "x", "13F-HR", "0001067983", "x"], ["A2", "x", "13F-HR", "5", "x"],
               ["A3", "x", "13F-HR/A", "7", "x"], ["A4", "x", "13F-HR", "9", "x"]])
    cov = tsv(["ACCESSION_NUMBER", "FILINGMANAGER_NAME"],
              [["A1", "BERKSHIRE HATHAWAY INC"], ["A2", "Small Fund LP"], ["A3", "Amended Co"], ["A4", "Big Pension Fund"]])
    summ = tsv(["ACCESSION_NUMBER", "TABLEVALUETOTAL"], [["A1", "300"], ["A2", "10"], ["A3", "999"], ["A4", "500"]])
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("SUBMISSION.tsv", sub)
        z.writestr("COVERPAGE.tsv", cov)
        z.writestr("SUMMARYPAGE.tsv", summ)
    return b.getvalue()


def test_load_and_pick():
    f = m.load_filers(make_zip())
    assert {x["cik"] for x in f} == {"1067983", "5", "9"}      # 수정본(A3)은 순위에서 제외
    lst, missing = m.pick_targets(f, 1, ["berkshire hathaway inc", "없는 기관"])
    assert [x["cik"] for x in lst] == ["9", "1067983"] and missing == ["없는 기관"]


def test_info_rows_and_csv():
    rows = m.info_rows(TABLE)
    assert rows[0][:4] == ["APPLE INC", "COM", "037833100", "1000"] and rows[1][6] == "Put"
    assert m.write_csv(rows).startswith(b"\xef\xbb\xbf")


def test_list_filings_filters(monkeypatch):
    rec = {"form": ["13F-HR", "13F-HR/A", "10-K", "13F-HR"], "accessionNumber": ["a", "b", "c", "d"],
           "filingDate": ["2026-08-01", "2026-09-01", "2026-09-02", "2020-01-01"],
           "reportDate": ["2026-06-30", "2026-06-30", "2026-06-30", "2019-12-31"]}
    monkeypatch.setattr(m.sec, "fetch", lambda *a, **k: json.dumps({"name": "Z Inc", "filings": {"recent": rec}}).encode())
    name, fl = m.list_filings("1", 4, today=m.date(2026, 12, 3))
    assert name == "Z Inc" and [x["acc"] for x in fl] == ["a", "b"]


def test_collect_saves_original_and_amendment(monkeypatch, tmp_path):
    fl = [{"form": "13F-HR", "acc": "0001-26-000001", "filed": "2026-08-01", "period": "2026-06-30"},
          {"form": "13F-HR/A", "acc": "0001-26-000002", "filed": "2026-09-01", "period": "2026-06-30"}]
    monkeypatch.setattr(m, "list_filings", lambda cik, q: ("Z Inc.", fl))
    monkeypatch.setattr(m, "fetch_filing", lambda cik, f: (b"<c/>", TABLE))
    st = {"top": {"list": [{"cik": "1", "name": "Z"}]}}
    s1 = m.collect({"quarters": 4}, st, str(tmp_path), m.time.time() + 100)
    assert s1["새공시"] == 2 and s1["수정본"] == 1
    d = tmp_path / "Z_Inc" / "2026-06-30"
    names = sorted(os.listdir(d))
    assert len(names) == 6 and any("_수정_" in n for n in names) and any("_원본_" in n for n in names)
    s2 = m.collect({"quarters": 4}, st, str(tmp_path), m.time.time() + 100)
    assert s2["새공시"] == 0                                    # 이미 받은 접수번호는 다시 받지 않음

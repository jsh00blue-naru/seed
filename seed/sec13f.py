"""미국 SEC 13F(기관투자자 분기 보유 종목 공시) 수집 — 원본 XML 을 그대로 보관하고, 보기 쉬운 한글 CSV 를 옆에 둔다.

대상: ① SEC 13F 자료집(분기별 zip)으로 보유 평가액 합계 상위 top_n 곳을 자동 선정,
      ② 설정 파일 pinned(기관 이름 일부)로 규모와 상관없이 따로 넣는 곳(유명 운용사·연기금).
받는 것: 기관별 최근 quarters 분기의 13F-HR(원본)·13F-HR/A(수정본). 수정본은 원본을 덮어쓰지 않고 따로 둔다.
드라이브 리서치자료/미국기관_13F/{기관}/{보고기준일}/
  {제출일}_{원본|수정}_{접수번호}_표지.xml   SEC 가 받은 표지 원본
  {제출일}_{원본|수정}_{접수번호}_정보표.xml  보유 종목 표 원본
  {제출일}_{원본|수정}_{접수번호}_종목.csv    정보표를 한글 열 이름으로 옮긴 것(값은 그대로)
진행 기록: 리서치자료/미국기관_13F/_진행/sec13f_v1.json — 받은 접수번호, 상위 목록(분기마다 새로 뽑음).
SEC 규칙: 초당 10건 이하, User-Agent 에 연락처(비밀값 SEC_USER_AGENT). 로그에는 건수만 찍는다.

실행: python3 -m seed.sec13f collect [--out sec_out] [--dest seed:리서치자료/미국기관_13F] [--budget-min 60]
"""
import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

from seed import sec

CONF = os.path.join(os.path.dirname(__file__), "data", "sec13f_config.json")
PROG = "_진행/sec13f_v1.json"
PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
FALLBACK_ZIP = "https://www.sec.gov/files/datastandardsinnovation/data/form-13f-data-sets/01jun2026-31aug2026_form13f.zip"
TOP_REFRESH_DAYS = 80
CSV_COLS = ["종목명", "종류", "CUSIP", "평가액(달러)", "수량", "수량구분", "풋콜", "투자재량"]
MONTHS = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}


def clean_name(name, limit=80):
    name = re.sub(r'[\\/:*?"<>|\r\n\t,.]+', " ", name).strip(" ._")
    return re.sub(r"\s+", "_", name)[:limit]


def norm(s):
    return " ".join(re.sub(r"[^A-Z0-9 ]+", " ", (s or "").upper()).split())


def rclone_cat(remote):
    try:
        r = subprocess.run(["rclone", "cat", remote], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout if r.returncode == 0 else None


# ───────────────────────── 상위 기관 선정 ─────────────────────────

def latest_zip_url():
    try:
        html = (sec.fetch(PAGE) or b"").decode("utf-8", "replace")
        links = re.findall(r'href="([^"]+_form13f\.zip)"', html)
        if links:
            u = links[0]
            return u if u.startswith("http") else "https://www.sec.gov" + u
    except Exception as e:
        print(f"자료집 목록 읽기 실패: {type(e).__name__}", flush=True)
    return FALLBACK_ZIP


def tsv_rows(zf, suffix):
    name = next((n for n in zf.namelist() if n.upper().endswith(suffix)), None)
    if not name:
        return []
    with zf.open(name) as f:
        return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace", newline=""), delimiter="\t"))


def load_filers(raw_zip):
    """자료집 → [{cik, name, value}] (기관마다 가장 큰 13F-HR 하나)."""
    zf = zipfile.ZipFile(io.BytesIO(raw_zip))
    sub = {r["ACCESSION_NUMBER"]: r for r in tsv_rows(zf, "SUBMISSION.TSV")}
    cover = {r["ACCESSION_NUMBER"]: r for r in tsv_rows(zf, "COVERPAGE.TSV")}
    best = {}
    for r in tsv_rows(zf, "SUMMARYPAGE.TSV"):
        s = sub.get(r["ACCESSION_NUMBER"])
        if not s or s.get("SUBMISSIONTYPE") != "13F-HR":
            continue
        try:
            v = int(float(r.get("TABLEVALUETOTAL") or 0))
        except ValueError:
            continue
        c = cover.get(r["ACCESSION_NUMBER"], {})
        cik = str(int(s["CIK"]))
        if cik not in best or v > best[cik]["value"]:
            best[cik] = {"cik": cik, "name": c.get("FILINGMANAGER_NAME", "").strip(), "value": v}
    return list(best.values())


def pick_targets(filers, top_n, pinned):
    ranked = sorted(filers, key=lambda f: -f["value"])
    chosen = {f["cik"]: {"cik": f["cik"], "name": f["name"]} for f in ranked[:top_n]}
    missing = []
    for p in pinned:
        key = norm(p)
        hits = [f for f in ranked if key and key in norm(f["name"])]
        if hits:
            h = hits[0]
            chosen.setdefault(h["cik"], {"cik": h["cik"], "name": h["name"]})
        else:
            missing.append(p)
    return list(chosen.values()), missing


# ───────────────────────── 기관별 공시 ─────────────────────────

def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def list_filings(cik, quarters, today=None):
    today = today or date.today()
    cutoff = today - timedelta(days=31 + 92 * quarters)
    raw = sec.fetch(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
    if not raw:
        return None, []
    d = json.loads(raw)
    rec = d.get("filings", {}).get("recent", {})
    out = []
    for i, form in enumerate(rec.get("form", [])):
        if form not in ("13F-HR", "13F-HR/A"):
            continue
        rep = parse_date(rec["reportDate"][i])
        if not rep or rep < cutoff:
            continue
        out.append({"form": form, "acc": rec["accessionNumber"][i], "filed": rec["filingDate"][i], "period": rec["reportDate"][i]})
    return d.get("name") or "", out


def strip_ns(tag):
    return tag.rsplit("}", 1)[-1]


def info_rows(xml_bytes):
    root = ET.fromstring(xml_bytes)
    rows = []
    for el in root.iter():
        if strip_ns(el.tag).lower() != "infotable":
            continue
        g = {}
        for e in el.iter():
            g.setdefault(strip_ns(e.tag).lower(), (e.text or "").strip())
        rows.append([g.get("nameofissuer", ""), g.get("titleofclass", ""), g.get("cusip", ""), g.get("value", ""),
                     g.get("sshprnamt", ""), g.get("sshprnamttype", ""), g.get("putcall", ""), g.get("investmentdiscretion", "")])
    return rows


def write_csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def fetch_filing(cik, f):
    """(표지 XML, 정보표 XML) 원본. 정보표가 없으면 정보표는 None."""
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['acc'].replace('-', '')}/"
    idx = sec.fetch(base + "index.json")
    if not idx:
        return None, None
    items = json.loads(idx).get("directory", {}).get("item", [])
    xmls = [(int(i.get("size") or 0), i["name"]) for i in items if i["name"].lower().endswith(".xml")]
    cover_name = next((n for _, n in xmls if n.lower() == "primary_doc.xml"), None)
    tables = sorted((x for x in xmls if x[1].lower() != "primary_doc.xml"), reverse=True)
    cover = sec.fetch(base + cover_name) if cover_name else None
    table = sec.fetch(base + tables[0][1]) if tables else None
    return cover, table


def save_filing(out, folder, f, cover, table):
    kind = "수정" if f["form"].endswith("/A") else "원본"
    d = os.path.join(out, folder, f["period"])
    os.makedirs(d, exist_ok=True)
    stem = f"{f['filed']}_{kind}_{f['acc']}"
    n = 0
    if cover:
        open(os.path.join(d, f"{stem}_표지.xml"), "wb").write(cover)
        n += 1
    if table:
        open(os.path.join(d, f"{stem}_정보표.xml"), "wb").write(table)
        open(os.path.join(d, f"{stem}_종목.csv"), "wb").write(write_csv(info_rows(table)))
        n += 1
    return n


def collect(cfg, state, out, deadline):
    stat = {"기관": 0, "새공시": 0, "수정본": 0, "표없음": 0, "실패": 0, "시간초과": 0}
    done = set(state.setdefault("done", []))
    for t in state["top"]["list"]:
        if time.time() > deadline:
            stat["시간초과"] += 1
            continue
        try:
            name, filings = list_filings(t["cik"], cfg.get("quarters", 4))
            if name is None:
                stat["실패"] += 1
                continue
            stat["기관"] += 1
            folder = clean_name(name or t["name"]) or f"CIK{t['cik']}"
            for f in sorted(filings, key=lambda x: x["filed"]):
                if f["acc"] in done:
                    continue
                cover, table = fetch_filing(t["cik"], f)
                if cover is None and table is None:
                    stat["실패"] += 1
                    continue
                if table is None:
                    stat["표없음"] += 1
                save_filing(out, folder, f, cover, table)
                done.add(f["acc"])
                stat["새공시"] += 1
                stat["수정본"] += f["form"].endswith("/A")
        except Exception as e:
            stat["실패"] += 1
            print(f"기관 처리 실패: {type(e).__name__}", flush=True)
    state["done"] = sorted(done)
    return stat


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect"])
    ap.add_argument("--out", default="sec_out")
    ap.add_argument("--dest", default="seed:리서치자료/미국기관_13F")
    ap.add_argument("--budget-min", type=float, default=60)
    ap.add_argument("--refresh-top", action="store_true", help="상위 목록을 지금 다시 뽑음")
    a = ap.parse_args(argv)
    sec.UA[0] = os.environ.get("SEC_USER_AGENT", "").strip()
    if not sec.UA[0]:
        print("SEC_USER_AGENT 없음 — 건너뜀")
        return 0
    cfg = json.load(open(CONF, encoding="utf-8"))
    raw = rclone_cat(f"{a.dest}/{PROG}")
    state = json.loads(raw) if raw else {}
    top = state.get("top")
    age = (date.today() - parse_date(top["date"])).days if top and parse_date(top.get("date")) else 9999
    if a.refresh_top or not top or age >= TOP_REFRESH_DAYS:
        url = latest_zip_url()
        z = sec.fetch(url, tries=3)
        if not z:
            print("13F 자료집을 받지 못함")
            if not top:
                return 1
        else:
            filers = load_filers(z)
            lst, missing = pick_targets(filers, cfg.get("top_n", 100), cfg.get("pinned", []))
            state["top"] = {"date": date.today().isoformat(), "list": lst}
            print(f"상위 선정: 자료집 기관 {len(filers)}곳 중 {len(lst)}곳(지정 이름 못 찾음 {len(missing)}: {', '.join(missing)})", flush=True)
    stat = collect(cfg, state, a.out, time.time() + a.budget_min * 60)
    os.makedirs(os.path.join(a.out, "_진행"), exist_ok=True)
    with open(os.path.join(a.out, PROG), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1, sort_keys=True)
    print("[13F] " + " ".join(f"{k}={v}" for k, v in stat.items()), flush=True)
    return 1 if stat["기관"] == 0 else 0


if __name__ == "__main__":
    sys.exit(main())

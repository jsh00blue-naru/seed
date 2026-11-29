"""옛 형식(영어 키, csv.gz) 그날의 상태 파일을 한글 CSV 로 바꿔 out/ 에 만든다. 한 번만 쓰는 도구.
사용: python3 tools/migrate_snapshot.py 원본.csv.gz KR 2026-11-27"""
import csv
import gzip
import io
import sys

sys.path.insert(0, ".")
from seed.table import Table  # noqa: E402

src, m, day = sys.argv[1:4]
api = "/market/v1/prices" if m == "KR" else "/market/v1/overseas/prices"
rows = list(csv.DictReader(io.StringIO(gzip.decompress(open(src, "rb").read()).decode("utf-8"))))
t = Table(api)
base = ["collected_at", "code", "name", "kind", "exch"]
for r in rows:
    t.add([("수집시각", r["collected_at"]), ("종목코드", r["code"]), ("종목명", r["name"]), ("종류", r["kind"]),
           ("시장", r["exch"])], {k: v for k, v in r.items() if k not in base + ["market"]})
kn = "국내" if m == "KR" else "미국"
print(t.save(f"out/01_그날상태/{m}/{day[:4]}/{day}_{kn}_상태.csv"), len(t))

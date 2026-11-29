"""메리츠 공식 설명서(openapi.json)가 바뀌었는지 확인하고, 바뀌었으면 한글 이름표·API 목록·항목설명을 새로 만든다.
사용: python3 tools/spec_update.py 새openapi.json
결과: SUMMARY.json(수집일지 한 줄, 결과 '변경'/'변경없음' — 실패로 치지 않음), CHANGED 파일(바뀌었을 때)."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

src = sys.argv[1]
spec = json.load(open(src, encoding="utf-8"))
ver = spec.get("info", {}).get("version", "")

old_api = [ln for ln in open("seed/data/api_list.txt", encoding="utf-8").read().splitlines() if ln and not ln.startswith("#")]
new_api = sorted(f"{m.upper()} {p}\t{(op.get('summary') or '').strip()}"
                 for p, ops in spec["paths"].items() for m, op in ops.items() if isinstance(op, dict))
old_paths = {x.split("\t")[0] for x in old_api}
new_paths = {x.split("\t")[0] for x in new_api}
added_api = sorted(new_paths - old_paths)
removed_api = sorted(old_paths - new_paths)

old_f = json.load(open("seed/data/fields.json", encoding="utf-8"))
subprocess.run([sys.executable, "tools/make_fields.py", src], check=True)
new_f = json.load(open("seed/data/fields.json", encoding="utf-8"))
added_fields = [f"{p} {k}" for p, v in new_f.items() for k in v["fields"] if k not in old_f.get(p, {}).get("fields", {})]

changed = bool(added_api or removed_api or added_fields or old_f != new_f)
if changed:
    open("seed/data/api_list.txt", "w", encoding="utf-8").write(f"# 메리츠 openapi.json 버전 {ver}\n" + "\n".join(new_api) + "\n")
    subprocess.run([sys.executable, "tools/make_guide.py"], check=True)
    open("CHANGED", "w").close()

parts = []
if added_api:
    parts.append("메리츠 새 API: " + ", ".join(added_api[:10]) + (" 외" if len(added_api) > 10 else ""))
if removed_api:
    parts.append("없어진 API: " + ", ".join(removed_api[:10]))
if added_fields:
    parts.append(f"새 항목 {len(added_fields)}개(한글 이름표 자동 반영)")
if changed and not parts:
    parts.append("설명 문구만 바뀜(한글 이름표 갱신)")
rec = {"시각": datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S"), "작업": "API설명서",
       "시장": "", "거래일": "", "결과": "변경" if changed else "변경없음", "걸린초": "", "호출": "",
       "내용": f"버전 {ver}" + (" / " + " / ".join(parts) if parts else "")}
json.dump(rec, open("SUMMARY.json", "w", encoding="utf-8"), ensure_ascii=False)
print(rec["내용"])

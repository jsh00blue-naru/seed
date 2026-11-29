"""메리츠 openapi.json(MIT) 에서 시세 API 응답 필드의 한글 이름·설명을 뽑아 seed/data/fields.json 으로 만든다.
실행: python3 tools/make_fields.py <openapi.json 경로>"""
import json
import sys


def props(schema):
    d = schema.get("properties", {}).get("data", {})
    d = d.get("items", d)
    return d.get("properties", {})


def main(src):
    spec = json.load(open(src, encoding="utf-8"))
    out = {}  # 응답 필드는 설명서 순서 그대로
    for path, ops in sorted(spec["paths"].items()):
        if not (path.startswith("/market/") or path.startswith("/reference/")):
            continue
        op = ops.get("get")
        if not op:
            continue
        try:
            sch = op["responses"]["200"]["content"]["application/json"]["schema"]
        except KeyError:
            continue
        f = {}
        for k, v in props(sch).items():
            f[k] = {"t": (v.get("title") or k).strip(), "d": " ".join((v.get("description") or "").split())[:300]}
        if f:
            out[path] = {"name": op.get("summary", ""), "fields": f}
    json.dump(out, open("seed/data/fields.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(out), "APIs")


if __name__ == "__main__":
    main(sys.argv[1])

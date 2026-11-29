"""사람이 읽는 CSV 만들기: 열 이름 한글, 날짜 YYYY-MM-DD, UTF-8(BOM).

메리츠 응답 필드의 한글 이름은 seed/data/fields.json(메리츠 openapi.json 에서 뽑음)에서 가져온다.
"""
import csv
import io
import json
import os

_FIELDS = None


def fields():
    global _FIELDS
    if _FIELDS is None:
        p = os.path.join(os.path.dirname(__file__), "data", "fields.json")
        with open(p, encoding="utf-8") as f:
            _FIELDS = json.load(f)
    return _FIELDS


def _fmap(api):
    """API 경로 하나 또는 여러 개의 필드 표를 합친다(앞의 것 우선)."""
    apis = [api] if isinstance(api, str) else list(api or [])
    m = {}
    for a in reversed(apis):
        m.update(fields().get(a, {}).get("fields", {}))
    return m


def titles(api_path, keys):
    """응답 키 목록 → 한글 열 이름 목록. 이름이 겹치면 뒤에 (원래키)를 붙인다."""
    f = _fmap(api_path)
    names = [(f.get(k) or {}).get("t") or k for k in keys]
    seen = {}
    for n in names:
        seen[n] = seen.get(n, 0) + 1
    return [f"{n}({k})" if seen[n] > 1 else n for n, k in zip(names, keys)]


def is_date_key(api_path, key):
    t = ((_fmap(api_path).get(key) or {}).get("t")) or ""
    return key.endswith("date") or key in ("bsdy", "date") or t.endswith("일자") or t.endswith("일")


def clean(v, date=False):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    if date and len(s) == 8 and s.isdigit():
        return "" if s == "00000000" else f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return s


class Table:
    """한 API 응답 행들을 한글 CSV 로. base 는 앞에 붙일 고정 열 [(한글이름, 값함수)]."""

    def __init__(self, api_path):
        self.api = api_path
        self.rows = []  # (base_values, data_dict)
        self.base_names = None

    def add(self, base, data):
        if self.base_names is None:
            self.base_names = [k for k, _ in base]
        self.rows.append(([v for _, v in base], data or {}))

    def __len__(self):
        return len(self.rows)

    def keys(self):
        ks, seen = [], set()
        order = list(_fmap(self.api))  # 설명서 순서 우선
        present = {k for _, d in self.rows for k in d}
        first_seen = []  # 설명서에 없는 표(종목정보 등)는 처음 나온 순서대로
        for _, d in self.rows:
            for k in d:
                if k not in first_seen:
                    first_seen.append(k)
        for k in order + first_seen:
            if k in present and k not in seen:
                seen.add(k)
                ks.append(k)
        first = [k for k in ks if k in ("date", "korea_date", "fnaf_yymm", "bsop_date")]
        return first + [k for k in ks if k not in first]  # 날짜 열을 맨 앞에

    def to_bytes(self):
        ks = self.keys()
        dk = {k: is_date_key(self.api, k) for k in ks}
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow((self.base_names or []) + titles(self.api, ks))
        for base, d in self.rows:
            w.writerow([clean(b) for b in base] + [clean(d.get(k), dk[k]) for k in ks])
        return ("﻿" + buf.getvalue()).encode("utf-8")

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(self.to_bytes())
        return path


def read_csv(path):
    """한글 CSV 를 (머리글, 행 목록) 으로 읽는다. 없으면 ([], [])."""
    if not os.path.exists(path):
        return [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = list(csv.reader(f))
    return (r[0], r[1:]) if r else ([], [])


def merge_save(path, header, rows, key_cols):
    """기존 파일과 합친다. key_cols(머리글 이름) 가 같은 행은 새 값으로 바꾸고, 키 순서로 정렬한다."""
    old_h, old_rows = read_csv(path)
    allh = list(old_h) + [h for h in header if h not in old_h]
    idx = {}
    for h, rs in ((old_h, old_rows), (header, rows)):
        pos = {name: i for i, name in enumerate(h)}
        for r in rs:
            rec = {name: r[i] for name, i in pos.items() if i < len(r)}
            idx[tuple(rec.get(k, "") for k in key_cols)] = rec
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(allh)
    for k in sorted(idx):
        rec = idx[k]
        w.writerow([rec.get(h, "") for h in allh])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(("﻿" + out.getvalue()).encode("utf-8"))
    return len(idx)

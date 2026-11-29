"""드라이브 00_안내/항목설명.csv 만들기 — seed 가 쓰는 API 의 열 이름(한글)·원래 키·설명."""
import csv
import io
import json

USED = [
    ("01_그날상태 국내", "/market/v1/prices"), ("01_그날상태 미국", "/market/v1/overseas/prices"),
    ("02_일봉 국내", "/market/v1/candles/days"), ("02_일봉 미국", "/market/v1/overseas/candles/days"),
    ("03 투자자", "/market/v1/investors"), ("03 투자자상세", "/market/v1/investors/detail"),
    ("03 프로그램", "/market/v1/program-trading/days"),
] + [(f"04_재무 {k}", f"/market/v1/financials/{p}") for k, p in (
    ("요약", "summary"), ("성장성", "growth"), ("수익성", "profitability"), ("가치", "valuation"),
    ("재무상태표", "balance-sheet"), ("손익계산서", "income-statement"), ("현금흐름", "cash-flow"), ("안정성", "stability"))] + [
    ("05 국내지수", "/market/v1/index/prices"), ("05 해외지수", "/market/v1/overseas/index/prices"),
    ("05 환율", "/market/v1/overseas/fx/prices"), ("05 원자재", "/market/v1/overseas/commodities/prices"),
    ("05 순위 외국인", "/market/v1/investors/rankings/foreign"), ("05 순위 기관", "/market/v1/investors/rankings/institutions"),
    ("05 순위 외국계", "/market/v1/investors/rankings/foreign-firms"), ("05 순위 프로그램매수", "/market/v1/rankings/program-buy"),
    ("05 순위 VI발동", "/market/v1/vi-stocks"),
]

f = json.load(open("seed/data/fields.json", encoding="utf-8"))
buf = io.StringIO()
w = csv.writer(buf, lineterminator="\n")
w.writerow(["자료", "열 이름", "원래 키", "설명"])
for label, api in USED:
    for k, v in f[api]["fields"].items():
        w.writerow([label, v["t"], k, v["d"]])
open("drive/00_안내/항목설명.csv", "wb").write(("﻿" + buf.getvalue()).encode("utf-8"))
print("ok")

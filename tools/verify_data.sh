#!/usr/bin/env bash
# 자동 검증에 쓸 원자료를 드라이브에서 받아 $1(기본 vdata) 에 드라이브와 같은 구조로 둔다.
# 가장 최근 국내·미국 상태 파일 날짜 기준: 상태·지수·순위(그날) + 국내 공시(최근 10개 파일)
set -u
V="${1:-vdata}"; S="seed:seed자료"; Y=$(TZ=Asia/Seoul date +%Y)
for M in KR US; do
  K=$([ $M = KR ] && echo 국내 || echo 미국)
  F=$( (rclone lsf "$S/01_그날상태/$M/$((Y-1))"; rclone lsf "$S/01_그날상태/$M/$Y") 2>/dev/null | grep "_${K}_상태.csv$" | sort | tail -1)
  [ -z "$F" ] && continue
  D=${F:0:10}; YY=${D:0:4}
  rclone copyto "$S/01_그날상태/$M/$YY/$F" "$V/01_그날상태/$M/$YY/$F"
  rclone copy "$S/05_시장/지수/$YY" "$V/05_시장/지수/$YY" --include "${D}_*"
  [ $M = KR ] && rclone copy "$S/05_시장/순위/$YY" "$V/05_시장/순위/$YY" --include "${D}_*"
done
for YY in $((Y-1)) $Y; do
  for f in $(rclone lsf "$S/07_공시/KR/$YY" 2>/dev/null | grep '_공시.csv$' | sort | tail -10); do
    rclone copyto "$S/07_공시/KR/$YY/$f" "$V/07_공시/KR/$YY/$f"
  done
done
find "$V" -type f | sed "s|^$V/||"

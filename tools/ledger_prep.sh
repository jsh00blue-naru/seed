#!/usr/bin/env bash
# 주목 종목 장부 준비: 장부 csv, 그 시장 상태 파일 날짜 목록(dates.txt), 직전 보고서 기준일의 상태·지수 파일(base/)
set -u
M="$1"; S="seed:seed자료"; Y=$(TZ=Asia/Seoul date +%Y)
K=$([ "$M" = KR ] && echo 국내 || echo 미국); KI=$([ "$M" = KR ] && echo 국내지수 || echo 미국지수)
mkdir -p led base
rclone copy "$S/11_장부" led --include "주목종목_장부.csv" --include "관찰목록.csv" 2>/dev/null || true
( rclone lsf "$S/01_그날상태/$M/$((Y-1))" 2>/dev/null; rclone lsf "$S/01_그날상태/$M/$Y" 2>/dev/null ) | grep "_${K}_상태.csv$" | cut -c1-10 | sort -u > dates.txt
RD=$(cat prev/보고서날짜.txt 2>/dev/null || true)
[ -z "$RD" ] && { echo "직전 보고서 없음"; exit 0; }
BD=$(awk -v r="$RD" '$0<r' dates.txt | tail -1)
[ -z "$BD" ] && { echo "기준일 없음"; exit 0; }
rclone copyto "$S/01_그날상태/$M/${BD:0:4}/${BD}_${K}_상태.csv" "base/01_그날상태/$M/${BD:0:4}/${BD}_${K}_상태.csv" 2>/dev/null || true
rclone copyto "$S/05_시장/지수/${BD:0:4}/${BD}_${KI}.csv" "base/05_시장/지수/${BD:0:4}/${BD}_${KI}.csv" 2>/dev/null || true
echo "보고서 $RD · 기준일 $BD · 날짜 $(wc -l < dates.txt)개"

#!/usr/bin/env bash
# 요약(09_요약)에 쓸 이전 자료를 드라이브에서 받아 $1(기본 prev) 에 둔다. 없어도 요약은 만들어진다.
#  - 국내 외국인·기관 순위 파일 최근 10개(연속 순매수)
#  - 가장 최근 보고서 폴더의 가람_보고서(어제 주목 종목 성적표) + 보고서날짜.txt
set -u
P="${1:-prev}"; S="seed:seed자료"; Y=$(TZ=Asia/Seoul date +%Y); T=$(TZ=Asia/Seoul date +%F)
mkdir -p "$P"
for who in 외국인 기관; do
  for YY in $((Y-1)) $Y; do
    for f in $(rclone lsf "$S/05_시장/순위/$YY" --files-only 2>/dev/null | grep "_${who}.csv$" | sort | tail -10); do
      rclone copyto "$S/05_시장/순위/$YY/$f" "$P/05_시장/순위/$YY/$f"
    done
  done
done
# 가람 보고서가 '완료'인 가장 최근 폴더(밤에 미리 만든 빈 폴더는 건너뜀).
# 가람 보고서가 없고 메모만 완료면 GitHub 자동 정리판(seed/fallback.py)으로 대신(A안, 2026-11-30)
for D in $( (rclone lsf "$S/10_분석/$((Y-1))" --dirs-only; rclone lsf "$S/10_분석/$Y" --dirs-only) 2>/dev/null | tr -d / | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' | awk -v t="$T" '$0<=t' | sort -r | head -4); do
  rm -rf "$P/rep"
  rclone copy "$S/10_분석/${D:0:4}/$D" "$P/rep" --drive-export-formats txt --include "*_분석*" --include "가람_보고서*" 2>/dev/null || true
  if [ -s "$P/rep/가람_보고서.txt" ] && head -3 "$P/rep/가람_보고서.txt" | grep -q '상태.*완료'; then
    mv "$P/rep/가람_보고서.txt" "$P/가람_보고서.txt" && echo "$D" > "$P/보고서날짜.txt"; break
  fi
  if python3 -m seed.fallback --dir "$P/rep" --out "$P/가람_보고서.txt"; then
    echo "$D" > "$P/보고서날짜.txt"; break
  fi
done
rm -rf "$P/rep"
find "$P" -type f | sed "s|^$P/||"

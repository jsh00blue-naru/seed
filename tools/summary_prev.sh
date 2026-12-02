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
# 가장 최근 보고서 폴더의 최종본(밤에 미리 만든 빈 폴더는 건너뜀). seed/fallback.py 가 만든다:
# 가람 보고서가 쓸 만하면 그것 + GitHub 일치 표, 아니면 메모로 자동 정리판(A안). 관찰 판단은 늘 일치 표(2026-12-02)
for D in $( (rclone lsf "$S/10_분석/$((Y-1))" --dirs-only; rclone lsf "$S/10_분석/$Y" --dirs-only) 2>/dev/null | tr -d / | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' | awk -v t="$T" '$0<=t' | sort -r | head -4); do
  rm -rf "$P/rep"
  rclone copy "$S/10_분석/${D:0:4}/$D" "$P/rep" --drive-export-formats txt --include "*_분석*" --include "가람_보고서*" 2>/dev/null || true
  if python3 -m seed.fallback --dir "$P/rep" --out "$P/가람_보고서.txt"; then
    echo "$D" > "$P/보고서날짜.txt"; break
  fi
done
rm -rf "$P/rep"
find "$P" -type f | sed "s|^$P/||"

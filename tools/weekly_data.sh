#!/usr/bin/env bash
# 주간 요약에 쓸 그 주(월~금) 자료를 드라이브에서 받아 $3(기본 wk) 에 둔다.  사용: weekly_data.sh KR|US 주마지막날짜 [폴더]
set -u
M="$1"; D="$2"; W="${3:-wk}"; S="seed:seed자료"; Y=${D:0:4}
K=$([ "$M" = KR ] && echo 국내 || echo 미국)
MON=$(date -d "$D -$(( $(date -d "$D" +%u) - 1 )) days" +%F)
INC=(); for i in 0 1 2 3 4; do d=$(date -d "$MON +$i days" +%F); [[ "$d" > "$D" ]] && break; INC+=(--include "${d}_*"); done
YS=$(echo "${MON:0:4} $Y" | tr ' ' '\n' | sort -u)
for YY in $YS; do
  rclone copy "$S/01_그날상태/$M/$YY" "$W/01_그날상태/$M/$YY" "${INC[@]}" --exclude "*시간외*" 2>/dev/null
  rclone copy "$S/05_시장/지수/$YY" "$W/05_시장/지수/$YY" "${INC[@]}" 2>/dev/null
  if [ "$M" = KR ]; then
    rclone copy "$S/05_시장/순위/$YY" "$W/05_시장/순위/$YY" --include "${D}_기간순매수.csv" 2>/dev/null
    rclone copy "$S/07_공시/KR/$YY" "$W/07_공시/KR/$YY" "${INC[@]}" 2>/dev/null
  else
    rclone copy "$S/05_시장/환율/$YY" "$W/05_시장/환율/$YY" "${INC[@]}" 2>/dev/null
    rclone copy "$S/05_시장/원자재/$YY" "$W/05_시장/원자재/$YY" "${INC[@]}" 2>/dev/null
  fi
done
find "$W" -type f | sed "s|^$W/||" | sort

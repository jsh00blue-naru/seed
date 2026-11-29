#!/usr/bin/env bash
# GitHub Actions 에서 rclone 준비. 비밀값 RCLONE_CONF 를 설정 파일로 쓴다(내용은 로그에 찍지 않는다).
set -euo pipefail
command -v rclone >/dev/null || curl -fsSL https://rclone.org/install.sh | sudo bash >/dev/null
mkdir -p ~/.config/rclone
printf '%s\n' "$RCLONE_CONF" > ~/.config/rclone/rclone.conf
chmod 600 ~/.config/rclone/rclone.conf
rclone listremotes | grep -q '^seed:$'

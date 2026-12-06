#!/bin/zsh
# 맥 시연 반복용: 봇 정지 → reset-demo(문서 초기본·상태 비움, 연결·전사 캐시 유지) → 봇 재시작.
# 봇 로그는 data/bot.log. 사용: zsh scripts/demo-reset.sh
cd "${0:A:h}/.." || exit 1
PY=.venv/bin/python
pkill -f "fastreqs run"
# 봇이 잠금을 놓을 때까지 reset-demo를 다시 시도한다(실행 중이면 거절된다).
for i in {1..15}; do $PY -m fastreqs reset-demo && break; sleep 1; done
[ $i -eq 15 ] && { echo "초기화 실패: 봇이 아직 실행 중입니다."; exit 1; }
CERT=$($PY -c 'import certifi; print(certifi.where())' 2>/dev/null)
[ -n "$CERT" ] && export SSL_CERT_FILE="$CERT"
nohup $PY -m fastreqs run > data/bot.log 2>&1 &
for i in {1..20}; do grep -q "연결 완료" data/bot.log 2>/dev/null && break; sleep 1; done
tail -1 data/bot.log

#!/bin/zsh
# 맥 시연 반복용: 봇 정지 → reset-demo(문서 초기본·상태 비움, 연결·전사 캐시 유지) → 봇 재시작.
# 봇 로그는 data/bot.log. 사용: zsh scripts/demo-reset.sh
cd "${0:A:h}/.." || exit 1
PY=.venv/bin/python
pkill -f "fastreqs run" && sleep 1
mkdir -p data && cp data/mvp.db "data/mvp.db.bak-$(date +%Y%m%d-%H%M%S)" 2>/dev/null
$PY -m fastreqs reset-demo || exit 1
CERT=$($PY -c 'import certifi; print(certifi.where())' 2>/dev/null)
[ -n "$CERT" ] && export SSL_CERT_FILE="$CERT"
nohup $PY -m fastreqs run > data/bot.log 2>&1 &
for i in {1..20}; do grep -q "연결 완료" data/bot.log 2>/dev/null && break; sleep 1; done
tail -1 data/bot.log

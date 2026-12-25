#!/usr/bin/env bash
set -euo pipefail

IMAGE="${1:-wylgogogo/trex_web:v26.12.25}"
PORT="${TREX_WEB_PORT:-5050}"

echo "正在启动 TRex Web Docker 容器 (镜像=${IMAGE}, 端口=${PORT})..."
docker rm -f trex-web >/dev/null 2>&1 || true

docker run -d \
  --name trex-web \
  --restart unless-stopped \
  --privileged \
  --net=host \
  --pid=host \
  -e "TREX_WEB_PORT=${PORT}" \
  -e "TREX_HOME=/app/trex" \
  -e "TREX_WEB_PCAP_PATH=/app/pcap_path" \
  -v /dev:/dev \
  -v /sys:/sys \
  -v /lib/modules:/lib/modules:ro \
  -v trex_web_dbs:/app/dbs \
  -v trex_web_logs:/app/logs \
  -v trex_web_conf:/app/conf \
  "${IMAGE}"

echo "启动完成，请访问 http://<主机IP>:${PORT} (默认账号: venus / venus)"

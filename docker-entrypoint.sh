#!/usr/bin/env bash
set -euo pipefail

mkdir -p /app/dbs /app/logs /app/pcap_path/av /app/pcap_path/ips /tmp/trex-bird

HOST_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
[ -z "${HOST_IP}" ] && HOST_IP="127.0.0.1"
PORT="${TREX_WEB_PORT:-5050}"

echo "=========================================="
echo " TRex Web All-in-One Docker 容器启动"
echo " 工作目录: /app"
echo " TRex_HOME: ${TREX_HOME:-/app/trex}"
echo " PCAP_PATH: ${TREX_WEB_PCAP_PATH:-/app/pcap_path}"
echo " 访问地址: http://${HOST_IP}:${PORT}"
echo " 默认管理员: venus / venus"
echo "=========================================="

cd /app
exec /app/venv/bin/python /app/app.py

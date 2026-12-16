#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "[错误] 请使用 root 权限运行: sudo bash install.sh"
  exit 1
fi

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${APP_DIR}/venv"
SERVICE_FILE="/etc/systemd/system/trex_web.service"
PORT="${TREX_WEB_PORT:-5050}"
BUILD_FRONTEND=0

for arg in "$@"; do
  case "$arg" in
    --build-frontend) BUILD_FRONTEND=1 ;;
  esac
done

echo "=========================================="
echo " TRex Web 系统服务安装脚本"
echo " 安装目录: ${APP_DIR}"
echo "=========================================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "[错误] 未检测到 python3，请先安装 Python 3.9+"
  exit 1
fi

if [ ! -d "${VENV_DIR}" ] || [ ! -x "${VENV_DIR}/bin/python" ]; then
  echo "[1/4] 创建虚拟环境..."
  python3 -m venv "${VENV_DIR}"
  "${VENV_DIR}/bin/pip" install --upgrade pip -q
fi

echo "[2/4] 安装 Python 运行依赖..."
"${VENV_DIR}/bin/pip" install -r "${APP_DIR}/requirements.txt"

if [ "${BUILD_FRONTEND}" -eq 1 ] || [ ! -f "${APP_DIR}/frontend/dist/index.html" ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "[3/4] 构建 Vue3 前端静态资源..."
    (cd "${APP_DIR}/frontend" && npm install && npm run build)
  else
    echo "[3/4] 未检测到 npm，使用仓库内置 frontend/dist 预构建产物。"
  fi
else
  echo "[3/4] 使用仓库内置 frontend/dist 预构建产物。"
fi

echo "[4/4] 写入并启动 systemd 服务 (${SERVICE_FILE})..."
cat > "${SERVICE_FILE}" <<EOF
[Unit]
Description=TRex Web Service
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=${APP_DIR}
Environment=PYTHONUNBUFFERED=1
Environment=TREX_WEB_PORT=${PORT}
ExecStart=${VENV_DIR}/bin/python ${APP_DIR}/app.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now trex_web.service
systemctl status trex_web.service --no-pager -l || true

HOST_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
[ -z "${HOST_IP}" ] && HOST_IP="127.0.0.1"

echo "=========================================="
echo " 安装完成！访问地址: http://${HOST_IP}:${PORT}"
echo " 默认管理员账号: venus / venus"
echo "=========================================="

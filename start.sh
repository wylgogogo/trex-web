#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${APP_DIR}/venv"
PORT="${TREX_WEB_PORT:-5050}"

echo "=========================================="
echo " TRex Web 一键启动脚本"
echo " 工作目录: ${APP_DIR}"
echo "=========================================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "[错误] 未检测到 python3，请先安装 Python 3.9+"
  exit 1
fi

if [ ! -d "${VENV_DIR}" ] || [ ! -x "${VENV_DIR}/bin/python" ]; then
  echo "[1/3] 正在初始化 Python 虚拟环境..."
  python3 -m venv "${VENV_DIR}"
  "${VENV_DIR}/bin/pip" install --upgrade pip -q
fi

if ! "${VENV_DIR}/bin/python" -c "import flask, flask_socketio, eventlet, yaml" >/dev/null 2>&1; then
  echo "[2/3] 正在安装 Python 运行依赖 (requirements.txt)..."
  "${VENV_DIR}/bin/pip" install -r "${APP_DIR}/requirements.txt"
else
  echo "[2/3] Python 依赖已就绪，跳过安装。"
fi

if [ ! -f "${APP_DIR}/frontend/dist/index.html" ]; then
  echo "[提示] 未检测到 frontend/dist/index.html，将回退旧版 HTML 模板。"
  if command -v npm >/dev/null 2>&1; then
    echo "       正在自动构建 Vue3 前端..."
    (cd "${APP_DIR}/frontend" && npm install && npm run build)
  fi
fi

# 检查 TRex 二进制提示（不阻塞 Web 启动）
TREX_FOUND=""
if [ -n "${TREX_HOME:-}" ] && [ -x "${TREX_HOME}/t-rex-64" ]; then
  TREX_FOUND="${TREX_HOME}"
else
  for d in /home/tmp/trex /opt/trex* /opt/trex/* /usr/local/trex* /root/trex* /home/*/trex* /home/*/trex_v*; do
    if [ -x "${d}/t-rex-64" ]; then
      TREX_FOUND="${d}"
      break
    fi
  done
fi

if [ -n "${TREX_FOUND}" ]; then
  echo "[3/3] 检测到 TRex 安装目录: ${TREX_FOUND}"
else
  echo "[提示] 未自动发现 t-rex-64；Web 控制台可正常启动，若需打流请安装 TRex 或设置 TREX_HOME=/path/to/trex"
fi

HOST_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
[ -z "${HOST_IP}" ] && HOST_IP="127.0.0.1"

echo "------------------------------------------"
echo " 访问地址: http://${HOST_IP}:${PORT}"
echo " 默认管理员: venus / venus"
echo "------------------------------------------"

cd "${APP_DIR}"
exec "${VENV_DIR}/bin/python" "${APP_DIR}/app.py"

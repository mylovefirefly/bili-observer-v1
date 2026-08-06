#!/usr/bin/env bash
# B 站视频实时数据观测站 - 一键启动（macOS / Linux）
set -e
cd "$(dirname "$0")"

echo "============================================================"
echo "  B 站视频实时数据观测站 - 一键启动"
echo "============================================================"

if [ ! -x ".venv/bin/python" ]; then
    echo "[1/3] 首次运行，正在创建 Python 虚拟环境..."
    python3 -m venv .venv
fi

echo "[2/3] 安装依赖（首次较慢，请稍候）..."
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt

echo "[3/3] 启动服务..."
.venv/bin/python -m app.main
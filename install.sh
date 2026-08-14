#!/usr/bin/env bash
# 一键安装 video-extractor
set -euo pipefail

echo "==> 安装系统依赖 (需要 sudo)"
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y ffmpeg python3-venv python3-tk
elif command -v brew >/dev/null 2>&1; then
  brew install ffmpeg python-tk
elif command -v dnf >/dev/null 2>&1; then
  sudo dnf install -y ffmpeg python3-virtualenv python3-tkinter
else
  echo "无法自动安装 ffmpeg, 请手动安装后重试"
  exit 1
fi

echo "==> 创建虚拟环境并安装 Python 依赖"
python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -e .

echo "==> 安装完成"
echo "用法: ./.venv/bin/video-extractor --help"
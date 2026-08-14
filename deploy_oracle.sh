#!/usr/bin/env bash
# Oracle Cloud Always Free 一键部署脚本
# 用法: bash deploy_oracle.sh
set -e

echo "===== 视频提取工具 · Oracle Cloud 部署 ====="

# 1. 安装依赖
echo ">>> 安装 ffmpeg / python3-pip / cloudflared ..."
apt-get update -qq
apt-get install -y -qq ffmpeg python3-pip curl >/dev/null

# cloudflared (deb 包, Oracle 是 Ubuntu aarch64 或 x86_64)
ARCH=$(dpkg --print-architecture)
curl -sL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${ARCH}.deb" -o /tmp/cloudflared.deb
dpkg -i /tmp/cloudflared.deb || (apt-get install -f -y -qq && dpkg -i /tmp/cloudflared.deb)

# 2. 拉取项目
echo ">>> 拉取代码 ..."
cd /root
rm -rf video-extractor
git clone --depth 1 https://github.com/mika0721721-lgtm/video-extractor.git
cd video-extractor

# 3. 安装 python 依赖
echo ">>> 安装 python 依赖 ..."
pip install -q -r requirements.txt

# 4. 启动后端 (gunicorn, 端口 8080)
echo ">>> 启动后端服务 :8080 ..."
pkill -f "gunicorn.*server:app" 2>/dev/null || true
setsid nohup gunicorn --bind 0.0.0.0:8080 --workers 2 --threads 4 --timeout 600 server:app \
  </dev/null >/tmp/server.log 2>&1 &

sleep 3
echo ">>> 后端自检: $(curl -s http://localhost:8080/api/ping)"

# 5. 创建 cloudflared 隧道 (持久域名, 需先登录一次)
echo ">>> 配置 cloudflared 隧道 ..."
if [ ! -f /root/.cloudflared/config.yml ]; then
  cloudflared tunnel login
  cloudflared tunnel create video-extractor
  TUNNEL_ID=$(cloudflared tunnel list | grep video-extractor | awk '{print $1}')
  cat > /root/.cloudflared/config.yml <<EOF
tunnel: $TUNNEL_ID
credentials-file: /root/.cloudflared/$TUNNEL_ID.json

ingress:
  - hostname: video-extractor.<你的域名>
    service: http://localhost:8080
  - service: http_status:404
EOF
  echo "已生成配置。请编辑 /root/.cloudflared/config.yml 把 <你的域名> 换成你的子域名"
  echo "然后在 Cloudflare 面板添加 CNAME: video-extractor 指向 $TUNNEL_ID.cfargotunnel.com"
fi

# 6. 开机自启 (systemd)
cat > /etc/systemd/system/video-extractor.service <<EOF
[Unit]
Description=video-extractor backend
After=network.target

[Service]
WorkingDirectory=/root/video-extractor
ExecStart=/usr/local/bin/gunicorn --bind 0.0.0.0:8080 --workers 2 --threads 4 --timeout 600 server:app
Restart=always

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable video-extractor
systemctl start video-extractor

echo "===== 部署完成 ====="
echo "后端已运行于 http://localhost:8080 (systemd 自启)"
echo "下一步: cloudflared tunnel run video-extractor 公开访问"
# video-extractor

全能视频提取工具（Python CLI）：**音频 / 视频帧 / 字幕 / 在线下载**。

## 功能

| 命令 | 说明 |
|---|---|
| `audio` | 从视频提取音频（mp3/wav/m4a/ogg/flac），支持起止时间截取片段，支持多文件/目录 |
| `frame` | 按时间点、间隔抽帧，支持缩放宽度，支持多文件/目录 |
| `subtitle` | 提取内嵌字幕（srt/ass/vtt），可列出字幕流，支持多文件/目录 |
| `download` | 用 yt-dlp 下载在线视频（YouTube/B站/TikTok 等） |
| `batch` | 批量处理目录下的所有视频 |
| `gui` | 图形界面（选文件/填参数/一键执行，支持批量） |
| `clip` | 截取视频片段（可缩放画质） |
| `web` | 启动 Python Web 后端服务 |

## 🌐 网页版

两种模式，同一页面自动切换：

| 模式 | 说明 |
|---|---|
| **Python 后端** | 部署 `server.py`（Flask），页面自动检测到后端 → 由服务器处理，**支持在线下载** |
| **本地模式** | 无后端时（如 GitHub Pages 静态托管），用浏览器内 [ffmpeg.wasm](https://ffmpeg.wasm.org) 处理，上传不上服务器 |

- 静态地址: `https://mika0721721-lgtm.github.io/video-extractor/`（本地模式）
- 启动后端: `python3 server.py`（默认 http://0.0.0.0:8080），或 `video-extractor web`

### 部署 Python 后端（长期在线）

**本地跑**
```bash
pip install -r requirements.txt   # flask + gunicorn + yt-dlp
python3 server.py                  # 默认 0.0.0.0:8080
```

**生产（gunicorn）**
```bash
gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 600 server:app
```

**免费云一键部署**（任选，配置已内置）：

| 平台 | 配置 | 免费特点 |
|---|---|---|
| Render | `render.yaml` | 免费但闲置 15 分钟休眠，首次访问需等唤醒 |
| Koyeb | `koyeb.yaml` | 免费持续在线不休眠，需 Docker Hub/GHCR 镜像 |
| Fly.io | `fly.toml` | 免费额度自动停起，`fly launch` 部署 |

Docker 部署：`docker build -t video-extractor . && docker run -p 8080:8080 video-extractor`

有后端后网页的"⬇️ 下载"页签自动出现，可在线下载 B站/YouTube 视频。

> GUI 需要 `tkinter`：Ubuntu 安装 `sudo apt install python3-tk`。

## 依赖

- Python ≥ 3.9
- [ffmpeg](https://ffmpeg.org)（音频/帧/字幕需要）
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)（下载需要，随 pip 自动安装）

## 安装

```bash
./install.sh          # 自动装 ffmpeg + 虚拟环境
```

或手动：

```bash
sudo apt install ffmpeg          # Ubuntu/Debian
python3 -m venv .venv
./.venv/bin/pip install -e .
```

## 用法

### 提取音频
```bash
video-extractor audio input.mp4 -f mp3
video-extractor audio input.mp4 -f m4a -s 1:30 -e 2:45   # 截取 1:30~2:45
```

### 提取帧
```bash
video-extractor frame input.mp4 --single 1:30            # 提取 1:30 的单帧
video-extractor frame input.mp4 --interval 5             # 每 5 秒一帧
video-extractor frame input.mp4 --times 0:05,1:30,3:00   # 指定时间点
video-extractor frame input.mp4 --single 1:30 -e .jpg -w 1280
```

### 提取字幕
```bash
video-extractor subtitle input.mp4 --list                # 查看字幕流
video-extractor subtitle input.mp4 --index 0 -f srt
```

### 下载在线视频
```bash
video-extractor download "https://www.youtube.com/watch?v=..." -r 1080
video-extractor download "https://www.bilibili.com/video/..." -a          # 只要音频
video-extractor download "URL1 URL2" -o downloads                         # 批量
video-extractor download "URL" --info                                     # 只查信息
```

### 批量处理目录
```bash
video-extractor batch ./videos --mode audio -f mp3                       # 全部提取音频
video-extractor batch ./videos --mode frame --interval 5 -e .jpg         # 全部按间隔抽帧
video-extractor batch ./videos --mode subtitle -r -o subs                # 递归扫描提取字幕
```

### 截取片段
```bash
video-extractor clip input.mp4 -s 1:30 -e 2:45 --height 720
```

### 图形界面
```bash
video-extractor gui
```

## 说明

- 输出默认与源视频同目录；`-o` 指定输出目录。
- 免费下载注意平台合规与版权。
- 代理可用 `--proxy http://127.0.0.1:7890`。
"""视频提取工具 Web 后端 (Flask).

提供与前端联动的 API:
- POST /api/audio    上传视频, 提取音频
- POST /api/frames   上传视频, 按间隔/时间点抽帧
- POST /api/subtitle 上传视频, 提取字幕
- POST /api/clip     上传视频, 截取片段
- POST /api/download 在线下载 (yt-dlp)
- GET  /api/info     URL 视频信息 (yt-dlp)

静态文件 (web/) 也由此服务器托管, 前后端同源.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from flask import Flask, jsonify, request, send_file, send_from_directory

from video_extractor.audio import extract_audio
from video_extractor.clip import extract_clip
from video_extractor.download import DownloadError, download_video, get_video_info
from video_extractor.frames import extract_frames
from video_extractor.subtitles import extract_subtitle
from video_extractor.utils import FFmpegError

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
MAX_UPLOAD = 2000 * 1024 * 1024  # 2GB

app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="")


def _save_upload(file_storage, workdir: Path) -> Path:
    """保存上传文件到临时工作目录, 返回路径."""
    name = Path(file_storage.filename or "upload.mp4").name
    src = workdir / name
    file_storage.save(src)
    return src


def _zip_files(workdir: Path, files: list[str]) -> io.BytesIO:
    """把多个输出文件打包成 zip 内存流."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            p = Path(f)
            zf.write(p, arcname=p.name)
    buf.seek(0)
    return buf


def _error(e: Exception) -> tuple:
    return jsonify({"error": str(e)}), 400


@app.errorhandler(404)
def not_found(_):
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/api/ping")
def ping():
    return jsonify({"ok": True})


@app.get("/api/info")
def info():
    url = request.args.get("url", "").strip()
    if not url:
        return _error(ValueError("缺少 url 参数"))
    try:
        data = get_video_info(url)
        return jsonify(data)
    except Exception as e:  # noqa: BLE001
        return _error(e)


@app.post("/api/audio")
def audio():
    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td)
        src = _save_upload(request.files["file"], workdir)
        fmt = request.form.get("fmt", "mp3")
        start = request.form.get("start") or None
        end = request.form.get("end") or None
        try:
            out = extract_audio(str(src), fmt=fmt, start=start, end=end)
        except (FFmpegError, ValueError) as e:
            return _error(e)
        return send_file(out, as_attachment=True, download_name=Path(out).name)


@app.post("/api/frames")
def frames():
    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td)
        src = _save_upload(request.files["file"], workdir)
        mode = request.form.get("mode", "interval")
        value = request.form.get("value", "5")
        ext = request.form.get("ext", ".png")
        width = request.form.get("width")
        width = int(width) if width else None
        try:
            saved = extract_frames(str(src), mode=mode, value=value, ext=ext, width=width)
        except (FFmpegError, ValueError) as e:
            return _error(e)
        if len(saved) == 1:
            return send_file(saved[0], as_attachment=True, download_name=Path(saved[0]).name)
        return send_file(
            _zip_files(workdir, saved),
            as_attachment=True,
            download_name=f"{src.stem}_frames.zip",
            mimetype="application/zip",
        )


@app.post("/api/subtitle")
def subtitle():
    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td)
        src = _save_upload(request.files["file"], workdir)
        fmt = request.form.get("fmt", "srt")
        try:
            out = extract_subtitle(str(src), fmt=fmt)
        except (FFmpegError, ValueError) as e:
            return _error(e)
        return send_file(out, as_attachment=True, download_name=Path(out).name)


@app.post("/api/clip")
def clip():
    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td)
        src = _save_upload(request.files["file"], workdir)
        start = request.form.get("start", "").strip()
        end = request.form.get("end", "").strip()
        height = request.form.get("quality")  # 1080/720/480/src
        height = None if height in (None, "", "src") else int(height)
        try:
            out = extract_clip(str(src), start=start, end=end, height=height)
        except (FFmpegError, ValueError) as e:
            return _error(e)
        return send_file(out, as_attachment=True, download_name=Path(out).name)


@app.post("/api/download")
def download():
    url = request.form.get("url", "").strip()
    audio_only = request.form.get("audio_only") == "1"
    subtitles = request.form.get("subtitles") == "1"
    quality = request.form.get("quality") or None
    if not url:
        return _error(ValueError("缺少 url"))
    with tempfile.TemporaryDirectory() as td:
        try:
            download_video(
                url,
                out_dir=td,
                audio_only=audio_only,
                subtitles=subtitles,
                quality=quality,
            )
        except (DownloadError, ValueError) as e:
            return _error(e)
        files = list(Path(td).iterdir())
        if not files:
            return _error(FFmpegError("下载成功但未找到输出文件"))
        if len(files) == 1:
            return send_file(files[0], as_attachment=True, download_name=files[0].name)
        return send_file(
            _zip_files(Path(td), [str(f) for f in files]),
            as_attachment=True,
            download_name=f"{url.split('/')[-1][:40]}.zip",
            mimetype="application/zip",
        )


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    print(f"视频提取工具后端启动: http://{host}:{port}")
    print(f"ffmpeg: {shutil.which('ffmpeg')}")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()

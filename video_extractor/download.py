"""通过 yt-dlp 从在线平台下载视频."""

from __future__ import annotations

from pathlib import Path

from .utils import info

try:
    import yt_dlp
except ImportError:  # pragma: no cover
    yt_dlp = None


class DownloadError(RuntimeError):
    """下载失败."""


def _require_ytdlp():
    if yt_dlp is None:
        raise DownloadError(
            "未安装 yt-dlp。请执行: pip install yt-dlp 或 pip install -r requirements.txt"
        )


def download_video(
    url: str,
    out_dir: str = "downloads",
    fmt: str = "best",
    audio_only: bool = False,
    subtitles: bool = False,
    quality: str | None = None,
    proxy: str | None = None,
) -> list[str]:
    """下载在线视频 (支持 YouTube/B站/TikTok 等 yt-dlp 支持的站点).

    Args:
        url: 视频链接 (可为单个 URL 或空格分隔的多个 URL).
        out_dir: 输出目录.
        fmt: 格式选择 best/bestvideo+bestaudio 等.
        audio_only: 只下载音频 (mp3).
        subtitles: 同时下载字幕.
        quality: 可选画质高度, 如 "1080"、"720".
        proxy: 可选代理, 如 "http://127.0.0.1:7890".

    Returns:
        下载成功的文件路径列表.
    """
    _require_ytdlp()
    urls = [u.strip() for u in url.split() if u.strip()]
    if not urls:
        raise DownloadError("URL 不能为空")

    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    format_selector = fmt
    if audio_only:
        format_selector = "bestaudio/best"
    elif quality:
        format_selector = f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best"

    opts: dict = {
        "format": format_selector,
        "outtmpl": str(out_root / "%(title)s.%(ext)s"),
        "noplaylist": True,
        "progress_hooks": [_progress_hook],
        "quiet": True,
        "no_warnings": True,
    }
    if audio_only:
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
    if subtitles:
        opts["writesubtitles"] = True
        opts["writeautomaticsub"] = True
        opts["subtitleslangs"] = ["zh-Hans", "zh", "en", "auto"]
        opts["subtitlesformat"] = "srt"
    if proxy:
        opts["proxy"] = proxy

    downloaded: list[str] = []
    for u in urls:
        info(f"开始下载: {u}")
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                result = ydl.extract_info(u, download=True)
                if result is None:
                    raise DownloadError(f"无法获取视频信息: {u}")
                title = result.get("title", "unknown")
                info(f"下载完成: {title}")
                downloaded.append(title)
        except yt_dlp.utils.DownloadError as e:
            raise DownloadError(f"下载失败 {u}: {e}")

    info(f"文件保存于: {out_root}")
    return downloaded


def _progress_hook(d):
    if d.get("status") == "downloading":
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        done = d.get("downloaded_bytes") or 0
        pct = (done / total * 100) if total else 0
        print(f"\r  下载中: {pct:5.1f}%", end="", flush=True)
    elif d.get("status") == "finished":
        print(f"\r  已下载: {d.get('filename', '')}")


def get_video_info(url: str, proxy: str | None = None) -> dict:
    """只查询视频信息 (标题/时长/分辨率) 而不下载."""
    _require_ytdlp()
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    if proxy:
        opts["proxy"] = proxy
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if info is None:
            raise DownloadError(f"无法获取信息: {url}")
        return {
            "title": info.get("title"),
            "duration": info.get("duration"),
            "resolution": info.get("resolution"),
            "uploader": info.get("uploader"),
            "formats": len(info.get("formats", [])),
        }
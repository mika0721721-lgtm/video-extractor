"""提取内嵌/外挂字幕."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .utils import (
    FFmpegError,
    ensure_ffprobe,
    info,
    resolve_output,
    run_ffmpeg,
)

SUBTITLE_CODEC_EXT = {
    "srt": ".srt",
    "ass": ".ass",
    "mov_text": ".srt",
    "webvtt": ".vtt",
    "subrip": ".srt",
}


def list_streams(video: str) -> list[dict]:
    """列出视频中的字幕流信息."""
    ffprobe = ensure_ffprobe()
    cmd = [
        ffprobe,
        "-v", "error",
        "-select_streams", "s",
        "-show_entries",
        "stream=index,codec_name,codec_type:stream_tags=language,title",
        "-of", "json",
        video,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(f"无法读取字幕流: {video}\n{proc.stderr[-500:]}")
    import json

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    return data.get("streams", [])


def extract_subtitle(
    video: str,
    stream_index: int | None = None,
    fmt: str = "srt",
    out_dir: str | None = None,
    quiet: bool = False,
) -> str:
    """从视频提取字幕流.

    Args:
        video: 输入视频路径.
        stream_index: 字幕流序号 (0 起), None 则自动选第一个.
        fmt: 输出格式 srt/ass/vtt.
        out_dir: 输出目录, 默认与源视频同目录.
        quiet: 静默 ffmpeg 日志.

    Returns:
        输出文件路径.
    """
    streams = list_streams(video)
    if not streams:
        raise FFmpegError(f"视频中没有字幕流: {video}")

    target = stream_index
    if target is None:
        target = streams[0]["index"]

    chosen = next((s for s in streams if s.get("index") == target), None)
    if chosen is None:
        raise FFmpegError(f"找不到字幕流 #{target}, 可用的: {[s['index'] for s in streams]}")

    out = resolve_output(video, out_dir, f"{Path(video).stem}_subtitle", f".{fmt}")
    args = ["-map", f"0:{target}", str(out)]
    run_ffmpeg(args, quiet=quiet)
    info(f"字幕已提取: {out} (语言: {chosen.get('tags', {}).get('language', '未知')})")
    return str(out)


def list_subtitles(video: str) -> list[str]:
    """打印所有字幕流信息, 返回可读描述列表."""
    streams = list_streams(video)
    if not streams:
        return ["该视频没有内嵌字幕流"]
    result = []
    for s in streams:
        tags = s.get("tags", {})
        desc = (
            f"#{s['index']} codec={s.get('codec_name')} "
            f"lang={tags.get('language', '-')} title={tags.get('title', '-')}"
        )
        result.append(desc)
    return result
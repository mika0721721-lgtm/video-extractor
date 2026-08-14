"""从视频截取片段."""

from __future__ import annotations

from pathlib import Path

from .utils import FFmpegError, info, parse_time, resolve_output, run_ffmpeg

_CLIP_HEIGHTS = {144, 240, 360, 480, 720, 1080}


def extract_clip(
    video: str,
    start: str,
    end: str,
    height: int | None = None,
    out_dir: str | None = None,
    crf: int = 23,
    quiet: bool = False,
) -> str:
    """截取视频片段并重新编码为 mp4.

    Args:
        video: 输入视频路径.
        start: 开始时间 (mm:ss / hh:mm:ss).
        end: 结束时间, 必须大于 start.
        height: 可选输出高度 (144/240/360/480/720/1080), None 保持原画.
        out_dir: 输出目录, 默认与源视频同目录.
        crf: x264 质量参数 (越小越清晰).
        quiet: 静默 ffmpeg 日志.

    Returns:
        输出文件路径.
    """
    s = parse_time(start)
    e = parse_time(end)
    if e <= s:
        raise ValueError(f"结束时间必须大于开始时间: {start} > {end}")

    if height is not None and height not in _CLIP_HEIGHTS:
        raise ValueError(f"不支持的画质高度: {height}, 可选 {sorted(_CLIP_HEIGHTS)}")

    out = resolve_output(video, out_dir, f"{Path(video).stem}_clip", ".mp4")
    args = ["-ss", start, "-to", end, "-i", video]
    if height is not None:
        args += ["-vf", f"scale=-2:{height}"]
    args += [
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", str(crf),
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(out),
    ]
    run_ffmpeg(args, quiet=quiet)
    info(f"片段已截取: {out}")
    return str(out)
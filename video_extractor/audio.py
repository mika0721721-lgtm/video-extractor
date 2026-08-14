"""从视频提取音频."""

from __future__ import annotations

from pathlib import Path

from .utils import FFmpegError, info, resolve_output, run_ffmpeg

AUDIO_FORMATS = {
    "mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", "2"],
    "wav": ["-vn", "-c:a", "pcm_s16le"],
    "m4a": ["-vn", "-c:a", "aac", "-b:a", "192k"],
    "ogg": ["-vn", "-c:a", "libvorbis", "-q:a", "4"],
    "flac": ["-vn", "-c:a", "flac"],
}


def extract_audio(
    video: str,
    fmt: str = "mp3",
    start: str | None = None,
    end: str | None = None,
    out_dir: str | None = None,
    quiet: bool = False,
) -> str:
    """从视频提取音频片段.

    Args:
        video: 输入视频路径.
        fmt: 输出格式 mp3/wav/m4a/ogg/flac.
        start/end: 可选起止时间 (mm:ss 或 hh:mm:ss).
        out_dir: 输出目录, 默认与源视频同目录.
        quiet: 静默 ffmpeg 日志.

    Returns:
        输出文件路径.
    """
    if fmt not in AUDIO_FORMATS:
        raise FFmpegError(f"不支持的音频格式: {fmt}, 可选 {sorted(AUDIO_FORMATS)}")

    out = resolve_output(video, out_dir, f"{Path(video).stem}_audio", f".{fmt}")
    args = []
    if start:
        args += ["-ss", start]
    if end:
        args += ["-to", end]
    args += ["-i", video, *AUDIO_FORMATS[fmt], str(out)]
    run_ffmpeg(args, quiet=quiet)
    info(f"音频已提取: {out}")
    return str(out)